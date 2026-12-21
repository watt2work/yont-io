"""Platform user management: every route needs `platform_admin`; every change is audited."""

from datetime import timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints

from .auth import ROLES, Principal, require_platform_admin
from .config import settings
from .db import connect
from .login import audit, find_or_create_user, is_admin_email, normalize

router = APIRouter(prefix="/admin")
ONLINE = "s.last_seen_at >= now() - interval '90 seconds'"
USER = f"""u.subject,u.email,u.display_name,u.roles,u.sites,u.status,u.platform_admin,u.created_at,
    u.last_login_at,u.ai_daily_quota,
    coalesce((SELECT array_agg(DISTINCT i.provider ORDER BY i.provider) FROM auth_identity i
              WHERE i.user_subject=u.subject), '{{}}') AS methods,
    EXISTS(SELECT 1 FROM sw_session s WHERE s.subject=u.subject AND s.expires_at>now() AND {ONLINE}) AS online"""


def iso(value):
    return value.astimezone(timezone.utc).isoformat() if value else None


def user_view(row, *, include_quota=False):
    sites = [site for site in row["sites"] if not settings.platform_sites or site in settings.platform_sites]
    view = {**row, "sites": sites, "created_at": iso(row["created_at"]), "last_login_at": iso(row["last_login_at"])}
    if include_quota:
        view["default_ai_daily_quota"] = settings.ai_daily_quota
    else:
        view.pop("ai_daily_quota", None)
    return view


def known_sites():
    return set(settings.platform_sites) or {settings.site_id}


def get_user(db, subject, lock=False):
    row = db.execute(
        f"SELECT {USER} FROM sw_user u WHERE u.subject=%s" + (" FOR UPDATE OF u" if lock else ""), (subject,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Kullanıcı bulunamadı.")
    return row


GrantEmail = Annotated[str, StringConstraints(
    strip_whitespace=True, max_length=254, pattern=r"^[^@\s*,;<>]{1,64}@[^@\s*,;<>]+\.[^@\s*,;<>]+$",
)]


class PlatformGrants(BaseModel):
    emails: list[GrantEmail] = Field(min_length=1, max_length=50)


@router.post("/users/platform-grants")
def grant_platform_access(body: PlatformGrants, actor: Principal = Depends(require_platform_admin)):
    addresses = sorted({normalize(address) for address in body.emails})
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(700312510)")
        for address in addresses:
            user, _ = find_or_create_user(db, address)
            if not user["active"]:
                raise HTTPException(409, address)
            if user["platform_admin_manual"]:
                continue
            db.execute("UPDATE sw_user SET platform_admin_manual=true, platform_admin=true WHERE subject=%s",
                       (user["subject"],))
            db.execute(
                "INSERT INTO sw_audit(subject,site_id,module,action,detail) VALUES (%s,NULL,'admin_users','platform_grant',%s)",
                (actor.subject, Jsonb({"target": user["subject"], "email": address})),
            )
    return {"count": len(addresses)}


@router.get("/users")
def list_users(
    q: str = Query("", max_length=100),
    status: Literal["active", "disabled"] | None = None,
    method: Literal["email", "google"] | None = None,
    page: int = Query(1, ge=1, le=100000),
    size: int = Query(50, ge=1, le=200),
    _: Principal = Depends(require_platform_admin),
):
    where, params = ["true"], []
    if q.strip():
        pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(u.email::text ILIKE %s OR u.display_name ILIKE %s OR u.subject ILIKE %s)")
        params += [pattern] * 3
    if status:
        where.append("u.status=%s")
        params.append(status)
    if method:
        where.append("EXISTS(SELECT 1 FROM auth_identity i WHERE i.user_subject=u.subject AND i.provider=%s)")
        params.append(method)
    clause = " AND ".join(where)
    with connect() as db:
        total = db.execute(f"SELECT count(*) AS n FROM sw_user u WHERE {clause}", params).fetchone()["n"]
        items = db.execute(
            f"""SELECT {USER} FROM sw_user u WHERE {clause}
                ORDER BY u.last_login_at DESC NULLS LAST, u.created_at DESC, u.subject LIMIT %s OFFSET %s""",
            [*params, size, (page - 1) * size],
        ).fetchall()
    return {"items": [user_view(r) for r in items], "total": total}


@router.get("/users/{subject}")
def user_detail(subject: str, _: Principal = Depends(require_platform_admin)):
    with connect() as db:
        user = get_user(db, subject)
        identities = db.execute(
            "SELECT provider,email,created_at FROM auth_identity WHERE user_subject=%s ORDER BY created_at",
            (subject,),
        ).fetchall()
        sessions = db.execute(
            """SELECT left(token_hash,12) AS id,method,created_at,last_seen_at,ip,user_agent FROM sw_session
               WHERE subject=%s AND expires_at>now() ORDER BY created_at DESC""",
            (subject,),
        ).fetchall()
        events = db.execute(
            """SELECT at,action,detail FROM sw_audit
               WHERE module IN ('auth','admin_users')
                 AND (subject=%s OR detail->>'target'=%s OR detail->>'email'=%s)
               ORDER BY id DESC LIMIT 50""",
            (subject, subject, user["email"]),
        ).fetchall()
    return {
        "user": user_view(user, include_quota=True),
        "identities": [{**i, "created_at": iso(i["created_at"])} for i in identities],
        "sessions": [{**s, "created_at": iso(s["created_at"]), "last_seen_at": iso(s["last_seen_at"])}
                     for s in sessions],
        "events": [{**e, "at": iso(e["at"])} for e in events],
    }


class Patch(BaseModel):
    roles: list[str] | None = Field(default=None, max_length=len(ROLES))
    sites: list[str] | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["active", "disabled"] | None = None
    platform_admin: bool | None = None
    ai_daily_quota: int | None = Field(default=None, strict=True, ge=1, le=1000)


@router.patch("/users/{subject}")
def update_user(subject: str, body: Patch, actor: Principal = Depends(require_platform_admin)):
    if body.roles is not None and not set(body.roles) <= ROLES:
        raise HTTPException(422, "Geçersiz rol.")
    if body.sites is not None and not set(body.sites) <= known_sites():
        raise HTTPException(422, "Bilinmeyen tesis.")
    if body.status == "disabled" and subject == actor.subject:
        raise HTTPException(409, "Kendi hesabınızı devre dışı bırakamazsınız.")
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(700312510)")  # serialises the last-administrator check
        user = get_user(db, subject, lock=True)
        changes = {}
        if body.roles is not None:
            changes["roles"] = sorted(set(body.roles))
        if body.sites is not None:
            changes["sites"] = sorted(set(body.sites))
        if changes:
            db.execute(
                "UPDATE sw_user SET roles=coalesce(%s,roles), sites=coalesce(%s,sites), local_override=true "
                "WHERE subject=%s",
                (changes.get("roles"), changes.get("sites"), subject),
            )
        if "ai_daily_quota" in body.model_fields_set:
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,2))", ("ai:" + subject,))
            db.execute("UPDATE sw_user SET ai_daily_quota=%s WHERE subject=%s", (body.ai_daily_quota, subject))
            changes["ai_daily_quota"] = body.ai_daily_quota
        if body.status is not None:
            changes["status"] = body.status
            db.execute("UPDATE sw_user SET active=%s WHERE subject=%s", (body.status == "active", subject))
            if body.status == "disabled":
                db.execute("DELETE FROM sw_session WHERE subject=%s", (subject,))
        if body.platform_admin is not None:
            changes["platform_admin"] = body.platform_admin
            db.execute(
                "UPDATE sw_user SET platform_admin_manual=%s, platform_admin=%s OR %s WHERE subject=%s",
                (body.platform_admin, body.platform_admin, bool(user["email"]) and is_admin_email(user["email"]),
                 subject),
            )
        # An unclaimed email grant cannot recover the console for the last administrator.
        remaining = db.execute(
            """SELECT count(*) AS n FROM sw_user u WHERE platform_admin AND active AND
               (email IS NULL OR last_login_at IS NOT NULL OR EXISTS
                (SELECT 1 FROM sw_session s WHERE s.subject=u.subject))"""
        ).fetchone()["n"]
        if remaining == 0:
            raise HTTPException(409, "Son platform yöneticisi kaldırılamaz.")
        db.execute(
            "INSERT INTO sw_audit(subject,site_id,module,action,detail) VALUES (%s,NULL,'admin_users','update',%s)",
            (actor.subject, Jsonb({"target": subject, "changes": changes})),
        )
        if body.status is not None and body.status != user["status"]:
            action = "user_disabled" if body.status == "disabled" else "user_enabled"
            audit(db, subject, action, None, user["email"], actor=actor.subject)
        return user_view(get_user(db, subject), include_quota=True)


@router.post("/users/{subject}/sessions/revoke")
def revoke_sessions(subject: str, actor: Principal = Depends(require_platform_admin)):
    with connect() as db:
        user = get_user(db, subject)
        revoked = db.execute("DELETE FROM sw_session WHERE subject=%s", (subject,)).rowcount
        audit(db, subject, "sessions_revoked", None, user["email"], actor=actor.subject, revoked=revoked)
    return {"revoked": revoked}


@router.get("/login-events")
def login_events(
    page: int = Query(1, ge=1, le=100000),
    size: int = Query(50, ge=1, le=200),
    _: Principal = Depends(require_platform_admin),
):
    with connect() as db:
        total = db.execute("SELECT count(*) AS n FROM sw_audit WHERE module='auth'").fetchone()["n"]
        rows = db.execute(
            """SELECT at,subject,action,detail FROM sw_audit WHERE module='auth'
               ORDER BY id DESC LIMIT %s OFFSET %s""",
            (size, (page - 1) * size),
        ).fetchall()
    items = [
        {"at": iso(r["at"]), "subject": r["subject"], "email": r["detail"].get("email"),
         "action": r["action"], "method": r["detail"].get("method"), "ip": r["detail"].get("ip")}
        for r in rows
    ]
    return {"items": items, "total": total}

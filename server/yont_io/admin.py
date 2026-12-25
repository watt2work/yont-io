from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .admin_access import directory, full_admin
from .auth import ROLES, Principal, get_principal, require_role
from .config import settings
from .db import connect
from .topology import site_readings
from .usage import read_usage, site_usage
from .workspace import MODULES, at_site, audit

router = APIRouter(prefix="/admin")


@router.get("/usage")
def usage(site_id: str | None = None, p: Principal = Depends(get_principal), view: Literal["usage"] | None = None):
    require_role(p, "admin", "fde")
    site = at_site(p, site_id)
    return site_usage(site) if view == "usage" else read_usage(site)


@router.get("/access")
def access(site_id: str | None = None, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    site = at_site(p, site_id)
    with connect() as db:
        users = directory(db, site)
        sources = db.execute(
            "SELECT cn,source_id,active,equipment_ids FROM sw_source WHERE site_id=%s ORDER BY cn", (site,)
        ).fetchall()
    return {"site_id": site, "items": users, "sources": sources}


class Rights(BaseModel):
    roles: list[str]
    equipment_ids: list[str] | None = None
    active: bool
    site_id: str


@router.patch("/access/users/{subject}")
def set_rights(subject: str, body: Rights, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    site = at_site(p, body.site_id)
    if p.equipment_ids is not None and (body.equipment_ids is None or not set(body.equipment_ids)<=p.equipment_ids):
        raise HTTPException(403, "Ekipman izni gerekli.")
    if subject==p.subject and (not body.active or ("admin" not in body.roles and not p.platform_admin)):
        raise HTTPException(409, "Kendi yönetici erişiminizi kaldıramazsınız.")
    if not set(body.roles) <= ROLES:
        raise HTTPException(422, "Geçersiz rol.")
    with connect() as db:
        current = db.execute(
            "SELECT sites,roles,equipment FROM sw_user WHERE subject=%s FOR UPDATE", (subject,)
        ).fetchone()
        if not current or set(current["sites"]) != {site}:
            raise HTTPException(404)
        if p.equipment_ids is not None and subject != p.subject and (
            "admin" in current["roles"]
            or current["equipment"] is None
            or not set(current["equipment"]) <= p.equipment_ids
        ):
            raise HTTPException(403, "Tesis genelinde yönetim izni gerekli.")
        if body.equipment_ids is not None:
            assets = db.execute(
                "SELECT id FROM sw_asset WHERE site_id=%s AND id=ANY(%s)", (site, body.equipment_ids)
            ).fetchall()
            if {a["id"] for a in assets} != set(body.equipment_ids):
                raise HTTPException(422, "Bilinmeyen ekipman.")
        db.execute(
            "UPDATE sw_user SET roles=%s,equipment=%s,active=%s,local_override=true WHERE subject=%s",
            (body.roles, body.equipment_ids, body.active, subject),
        )
        audit(
            db,
            p,
            site,
            "access",
            "grant",
            {"subject": subject, "roles": body.roles, "equipment": body.equipment_ids, "active": body.active},
        )
    return {"updated": True}


class SourceGrant(BaseModel):
    site_id: str
    active: bool
    equipment_ids: list[str] | None = Field(default=None, max_length=1000)


@router.patch("/access/sources/{source}")
def update_source(source: str, body: SourceGrant, p: Principal = Depends(get_principal)):
    full_admin(p)
    site = at_site(p, body.site_id)
    with connect() as db:
        equipment = None if body.equipment_ids is None else sorted(set(body.equipment_ids))
        if equipment is not None:
            assets = db.execute(
                "SELECT id FROM sw_asset WHERE site_id=%s AND id=ANY(%s)", (site, equipment)
            ).fetchall()
            if {a["id"] for a in assets} != set(equipment):
                raise HTTPException(422, "Bağlayıcı yalnız yetkili tesis ekipmanını kullanabilir.")
        row = db.execute(
            """UPDATE sw_source SET active=%s,equipment_ids=COALESCE(%s::text[],equipment_ids)
               WHERE site_id=%s AND source_id=%s RETURNING source_id,equipment_ids""",
            (body.active, equipment, site, source),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        audit(
            db,
            p,
            site,
            "access",
            "source",
            {"source": source, "active": body.active, "equipment_ids": row["equipment_ids"]},
        )
    return row


class Preferences(BaseModel):
    revision: int = Field(ge=1)
    module_order: list[str]
    disabled: list[str] = []
    language: Literal["tr", "en"] = "en"
    timezone: str = "Europe/Istanbul"
    display_name: str = Field(max_length=100)


@router.get("/portal")
def portal(site_id: str | None = None, p: Principal = Depends(get_principal)):
    require_role(p, "admin", "fde")
    at_site(p, site_id)
    with connect() as db:
        row = db.execute("SELECT preferences,revision FROM sw_install").fetchone()
    return {
        "language": "en",
        "timezone": "Europe/Istanbul",
        "display_name": settings.enterprise,
        "module_order": list(MODULES),
        "disabled": [],
        **row["preferences"],
        "revision": row["revision"],
    }


@router.patch("/portal")
def save_portal(body: Preferences, p: Principal = Depends(get_principal)):
    site = full_admin(p)
    if (
        len(body.module_order) != len(MODULES)
        or set(body.module_order) != set(MODULES)
        or not set(body.disabled) <= set(MODULES)
    ):
        raise HTTPException(422, "Modül listesi geçersiz.")
    try:
        ZoneInfo(body.timezone)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise HTTPException(422, "Saat dilimi geçersiz.") from e
    prefs = body.model_dump(exclude={"revision"})
    with connect() as db:
        row = db.execute(
            "UPDATE sw_install SET preferences=%s,revision=revision+1 WHERE revision=%s RETURNING revision",
            (Jsonb(prefs), body.revision),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Ayarlar başka bir oturumda değişti.")
        audit(db, p, site, "portal", "configure")
    return {**prefs, **row}


class DevSession(BaseModel):
    feedback_id: UUID | None = None
    tool: Literal["codex", "claude", "local"]
    task: str = Field(min_length=1, max_length=220)
    branch: str = Field(max_length=180)
    change_ref: str | None = Field(default=None, max_length=200)
    status: Literal["started", "completed", "failed"] = "started"
    cost: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=6)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    cost_source: str | None = Field(default=None, max_length=100)


@router.get("/development")
def development(site_id: str | None = None, p: Principal = Depends(get_principal)):
    require_role(p, "fde", "admin")
    site = at_site(p, site_id)
    with connect() as db:
        sessions = db.execute(
            """SELECT s.* FROM sw_ai_session s LEFT JOIN sw_feedback f ON f.id=s.feedback_id
               WHERE s.site_id=%s AND (%s OR NOT EXISTS(SELECT 1 FROM sw_dev_batch b WHERE b.session_id=s.id)) AND (s.feedback_id IS NULL OR f.equipment_id IS NULL OR %s OR f.equipment_id=ANY(%s))
               ORDER BY s.started_at DESC LIMIT 100""", (site, p.equipment_ids is None, p.equipment_ids is None, list(p.equipment_ids or []))
        ).fetchall()
        from .admin_billing import seat_list
        seats = [dict(subject=r["subject"],provider=r["provider"],expires_on=r["ends_on"])
                 for r in seat_list(db,site) if r["subject"]]
    return {"items": sessions, "seats": seats, "site_id": site}


@router.post("/development/sessions", status_code=201)
def dev_session(body: DevSession, p: Principal = Depends(get_principal)):
    require_role(p, "fde")
    site = at_site(p, None)
    if body.cost is not None and not (body.currency and body.cost_source):
        raise HTTPException(422, "Maliyet kaynağı ve para birimi gerekli.")
    with connect() as db:
        row = db.execute(
            """INSERT INTO sw_ai_session(id,site_id,owner,tool,task,branch,change_ref,status,
                      cost,currency,cost_source,finished_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                      RETURNING *""",
            (
                uuid4(),
                site,
                p.subject,
                body.tool,
                body.task,
                body.branch,
                body.change_ref,
                body.status,
                body.cost,
                body.currency,
                body.cost_source,
                None if body.status == "started" else datetime.now(timezone.utc),
            ),
        ).fetchone()
        if body.feedback_id:
            linked = db.execute(
                "SELECT equipment_id FROM sw_feedback WHERE id=%s AND site_id=%s", (body.feedback_id, site)
            ).fetchone()
            if not linked or (
                linked["equipment_id"]
                and p.equipment_ids is not None
                and linked["equipment_id"] not in p.equipment_ids
            ):
                raise HTTPException(404, "Geri bildirim bulunamadı.")
            db.execute("UPDATE sw_ai_session SET feedback_id=%s WHERE id=%s", (body.feedback_id, row["id"]))
            row["feedback_id"] = body.feedback_id
        audit(db, p, site, "development", "session")
    return row


class Seat(BaseModel):
    subject: str = Field(min_length=1, max_length=160)
    provider: Literal["codex", "claude", "local"]
    expires_on: date | None = None


@router.put("/development/seats")
def seat(body: Seat, p: Principal = Depends(get_principal)):
    site = full_admin(p)
    with connect() as db:
        row = db.execute(
            """INSERT INTO sw_ai_seat VALUES(%s,%s,%s,%s) ON CONFLICT(site_id,subject,provider)
                  DO UPDATE SET expires_on=EXCLUDED.expires_on RETURNING *""",
            (site, body.subject, body.provider, body.expires_on),
        ).fetchone()
        from .admin_billing import legacy_seat
        legacy_seat(db,site,body,p)
        audit(db, p, site, "development", "seat", {"subject": body.subject, "provider": body.provider})
    return row


@router.get("/system")
def system(site_id: str | None = None, p: Principal = Depends(get_principal)):
    require_role(p, "fde", "admin")
    site = at_site(p, site_id)
    with connect() as db:
        storage = db.execute("""SELECT pg_database_size(current_database()) AS database_bytes,
                        current_setting('server_version') AS postgres""").fetchone()
        extensions = [
            x["extname"] for x in db.execute("SELECT extname FROM pg_extension ORDER BY extname").fetchall()
        ]
        grants = None if p.equipment_ids is None else list(p.equipment_ids)
        sources = db.execute(
            """SELECT source_id,active FROM sw_source WHERE site_id=%s AND
               (%s::text[] IS NULL OR equipment_ids && %s) ORDER BY source_id""",
            (site, grants, grants),
        ).fetchall()
    return {
        "site_id": site,
        "storage": storage,
        "extensions": extensions,
        "items": sources,
        "topology": site_readings(site, [s["source_id"] for s in sources]) if grants is None else [],
        "quality_url": "/api/v1/sources/quality",
    }

import hashlib
import ipaddress
import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

import httpx
import psycopg
from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from .config import LOOPBACK, settings
from .db import connect, request_db, scope

router = APIRouter(prefix="/session")
ROLES = frozenset({"operator", "maintenance", "author", "analyst", "fde", "admin", "editor"})
PILOT_ROLES = ["operator", "author", "analyst", "maintenance"]


@dataclass(frozen=True)
class Principal:
    subject: str
    display_name: str
    roles: frozenset[str]
    sites: frozenset[str]
    equipment_ids: frozenset[str] | None = None
    email: str | None = None
    platform_admin: bool = False


@dataclass(frozen=True)
class SourcePrincipal:
    site_id: str
    source_id: str


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def user_principal(row):
    return Principal(row["subject"], row["display_name"], frozenset(row["roles"]), frozenset(row["sites"]),
                     None if row["equipment"] is None else frozenset(row["equipment"]),
                     row.get("email"), bool(row.get("platform_admin")))


def current_subject(db, subject, platform=False):
    from .admin_access import site_roles

    local = db.execute("SELECT * FROM sw_user WHERE subject=%s AND active", (subject,)).fetchone()
    if not local:
        raise HTTPException(403)
    local = site_roles(db, local, settings.site_id)
    if not platform:
        return user_principal(local)
    if not settings.identity_url:
        raise HTTPException(403)
    with connect(settings.identity_url) as authority:
        central = authority.execute("SELECT * FROM sw_user WHERE subject=%s AND active", (subject,)).fetchone()
    if not central:
        raise HTTPException(403)
    return intersect_site(user_principal(central), local)


def get_principal(request: Request) -> Principal:
    cookie = "yont_io_" + settings.platform_instance if settings.identity_url else settings.cookie_name
    return principal_for_token(request.cookies.get(cookie, ""), request)


def get_principal_shared(request: Request, db=Depends(request_db)) -> Principal:
    """`get_principal` on the request's shared connection: the handler that also depends on `request_db`
    reads and writes through the very same pooled connection (one checkout per request)."""
    cookie = "yont_io_" + settings.platform_instance if settings.identity_url else settings.cookie_name
    return principal_for_token(request.cookies.get(cookie, ""), request, db)


def require_platform_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if not principal.platform_admin:
        raise HTTPException(403, "Platform yöneticisi izni gerekli.")
    return principal


SESSION_ROW = """SELECT u.* FROM sw_session s JOIN sw_user u USING(subject)
                WHERE s.token_hash=%s AND s.expires_at>now() AND u.active
                  AND (%s<=0 OR coalesce(s.last_seen_at,s.created_at)>now()-make_interval(secs => %s))"""


def principal_for_token(raw, request, db=None):
    if not 32 <= len(raw) <= 128:
        raise HTTPException(401, "Oturum açın.")
    with scope(db, settings.identity_url or None) as conn:
        row = conn.execute(
            SESSION_ROW, (fingerprint(raw), settings.session_idle_seconds, settings.session_idle_seconds)
        ).fetchone()
        if row and not settings.platform_sites and not settings.identity_url:
            from .admin_access import site_roles
            from .admin_operations import check_connection

            row = site_roles(conn, row, settings.site_id)
            check_connection(conn, request, settings.site_id, row["roles"])
    if not row:
        raise HTTPException(401, "Oturum sona erdi.")
    if settings.platform_sites:
        # The directory can retain historical grants for rollback. Only installed peers are routable.
        row = dict(row, sites=[site for site in row["sites"] if site in settings.platform_sites])
        if row.get("platform_admin"):
            row["roles"] = sorted(ROLES)
    central = user_principal(row)
    principal = site_principal(central,request) if settings.identity_url else central
    request.state.principal = principal
    return principal


def site_principal(central,request=None):
    site = settings.site_id
    require_site(central, site)
    with connect() as db:
        row = db.execute("SELECT * FROM sw_user WHERE subject=%s", (central.subject,)).fetchone()
        if row is None:
            # The central directory provisions a first visit. Existing site restrictions always apply.
            db.execute(
                """INSERT INTO sw_user(subject,display_name,roles,sites,equipment) VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT(subject) DO NOTHING""",
                (central.subject, central.display_name, sorted(central.roles), [site],
                 None if central.equipment_ids is None else sorted(central.equipment_ids)),
            )
            row = db.execute("SELECT * FROM sw_user WHERE subject=%s", (central.subject,)).fetchone()
        elif not row["local_override"] and set(row["roles"]) != central.roles:
            # The copy follows the central grants until a site administrator edits it.
            row = db.execute(
                "UPDATE sw_user SET roles=%s WHERE subject=%s AND NOT local_override RETURNING *",
                (sorted(central.roles), central.subject),
            ).fetchone() or row
        from .admin_access import site_roles
        row = site_roles(db, row, site)
        principal=intersect_site(central,row)
        if request is not None:
            from .admin_operations import check_connection
            check_connection(db,request,site,principal.roles)
    return principal


def intersect_site(central, row):
    site = settings.site_id
    platform = central.platform_admin
    if not platform:
        require_site(central, site)
    if not row["active"] or (site not in row["sites"] and not platform):
        raise HTTPException(403, "Bu tesiste erişim kapalı.")
    equipment = central.equipment_ids
    if row["equipment"] is not None:
        local = frozenset(row["equipment"])
        equipment = local if equipment is None else equipment & local
    roles = ROLES if platform else central.roles.intersection(row["roles"])
    return Principal(central.subject, central.display_name, roles, frozenset({site}), equipment)


def require_site(principal, site):
    if site not in principal.sites:
        raise HTTPException(403, "Tesis izni gerekli.")


def require_asset(principal, site_id, equipment_id):
    require_site(principal, site_id)
    if principal.equipment_ids is not None and equipment_id not in principal.equipment_ids:
        raise HTTPException(403, "Ekipman izni gerekli.")


def require_role(principal, *roles):
    if not principal.roles.intersection(roles):
        raise HTTPException(403, "İşlem izni gerekli.")


def get_source_principal(request: Request):
    guard = request.headers.get("X-YONT-IO-Proxy-Token", "")
    if not settings.proxy_token or not secrets.compare_digest(guard.encode(), settings.proxy_token.encode()):
        raise HTTPException(401, "Doğrulanmış kaynak bağlantısı gerekli.")
    cn = request.headers.get("X-YONT-IO-Client-CN", "")
    with connect(lane="ingest") as db:
        row = db.execute("SELECT site_id,source_id FROM sw_source WHERE cn=%s AND active", (cn,)).fetchone()
    if not row:
        raise HTTPException(403, "Kaynak izni gerekli.")
    return SourcePrincipal(**row)


def authorize_source_write(db, principal, equipment_ids=()):
    # Shared registration lock lasts until the historian transaction has committed.
    row = db.execute(
        "SELECT active,equipment_ids FROM sw_source WHERE site_id=%s AND source_id=%s FOR SHARE",
        (principal.site_id, principal.source_id),
    ).fetchone()
    if (
        not row
        or not row["active"]
        or not row["equipment_ids"]
        or not set(equipment_ids) <= set(row["equipment_ids"])
    ):
        raise HTTPException(403, "Kaynağın ekipman yetkisi gerekli.")


def session_info(principal):
    catalog = settings.platform_sites
    sites = sorted(principal.sites.intersection(catalog) if catalog else principal.sites)
    return {
        "subject": principal.subject,
        "display_name": principal.display_name,
        "email": principal.email,
        "platform_admin": principal.platform_admin,
        "roles": sorted(principal.roles),
        "sites": sites,
        "site_id": settings.site_id if not catalog and settings.site_id in sites else None,
        **({"site_catalog": {site: catalog[site] for site in sites}} if catalog else {}),
        "enterprise": settings.enterprise,
        "synthetic": settings.synthetic,
        **({"simulation": "fleet-demo"} if settings.fleet_demo else {}),
        "equipment_ids": None if principal.equipment_ids is None else sorted(principal.equipment_ids),
    }


class Login(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=512)


def open_session(db, subject, max_life=28800, request=None, method=None):
    """Insert a session row and return the raw token (only its hash is stored)."""
    token = secrets.token_urlsafe(36)
    expires = datetime.now(timezone.utc) + timedelta(seconds=max_life)
    ip = client_ip(request) if request is not None else None
    agent = request.headers.get("user-agent", "")[:300] if request is not None else None
    db.execute("DELETE FROM sw_session WHERE expires_at <= now()")
    db.execute(
        """INSERT INTO sw_session(token_hash,subject,expires_at,last_seen_at,ip,user_agent,method)
           VALUES (%s,%s,%s,now(),%s,%s,%s)""",
        (fingerprint(token), subject, expires, ip, agent, method),
    )
    return token


def set_session_cookie(response, token, max_life=28800):
    response.set_cookie(
        settings.cookie_name,
        token,
        max_age=max_life,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def client_ip(request):
    """The caller's address. CF-Connecting-IP counts only behind Cloudflare (YONT_IO_TRUST_CF_CONNECTING_IP=1)."""
    if settings.trust_cf_ip:
        value = request.headers.get("cf-connecting-ip", "").strip()
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            pass
    return request.client.host if request.client else "unknown"


def issue(response, subject, name, roles, sites, max_life=28800, request=None, method=None):
    with connect() as db:
        db.execute(
            """INSERT INTO sw_user AS u(subject,display_name,roles,sites) VALUES (%s,%s,%s,%s)
              ON CONFLICT(subject) DO UPDATE SET display_name=EXCLUDED.display_name,
              roles=CASE WHEN u.local_override THEN u.roles ELSE EXCLUDED.roles END,
              sites=CASE WHEN u.local_override THEN u.sites ELSE EXCLUDED.sites END""",
            (subject, name, sorted(roles), list(sites)),
        )
        row = db.execute("SELECT active FROM sw_user WHERE subject=%s", (subject,)).fetchone()
        if not row["active"]:
            raise HTTPException(403, "Hesap devre dışı.")
        token = open_session(db, subject, max_life, request, method)
    return set_session_cookie(response, token, max_life)


class Beat(BaseModel):
    tab: UUID
    module: str = Field(pattern=r"^[a-z0-9][a-z0-9_.-]{0,79}$")
    site_id: str | None = None
    attentive: bool = False
    visible: bool = True


@router.post("/presence", status_code=204)
def mark_present(request: Request, beat: Beat | None = None, principal: Principal = Depends(get_principal_shared),
                 shared=Depends(request_db)):
    from .admin_analytics import track

    if beat and beat.site_id:
        require_site(principal, beat.site_id)
    if beat and not settings.platform_sites:
        beat.site_id = settings.site_id
    with scope(site_connection(shared)) as db:
        session = db.execute("""SELECT analytics_id,clock_timestamp() AS at FROM sw_session
            WHERE token_hash=%s AND subject=%s AND expires_at>now() FOR UPDATE""",
            (fingerprint(request.cookies[settings.cookie_name]), principal.subject)).fetchone()
        if not session:
            raise HTTPException(401)
        if not beat or beat.visible:
            db.execute("UPDATE sw_session SET last_seen_at=%s WHERE analytics_id=%s",
                       (session["at"],session["analytics_id"]))
        if beat:
            track(db,session["analytics_id"],principal.subject,beat,session["at"])
    return Response(status_code=204)


@router.get("/presence")
def presence(details: bool = False, principal: Principal = Depends(get_principal_shared),
             shared=Depends(request_db)):
    if details:
        require_role(principal, "admin")
    active_users = """FROM sw_session s JOIN sw_user u USING(subject)
                      WHERE u.active AND u.sites && %s::text[] AND s.expires_at>now()
                        AND s.last_seen_at>=now()-interval '90 seconds'"""
    with scope(site_connection(shared)) as db:
        sites = (list(principal.sites),)
        if details:
            users = db.execute(
                "SELECT u.subject,u.display_name,max(s.last_seen_at) AS last_seen_at " + active_users
                + " GROUP BY u.subject,u.display_name ORDER BY u.display_name,u.subject", sites
            ).fetchall()
            return {"count": len(users), "users": users}
        return db.execute("SELECT count(DISTINCT u.subject) AS count " + active_users, sites).fetchone()


@router.get("")
def me(request: Request, principal: Principal = Depends(get_principal_shared), shared=Depends(request_db)):
    return session_body(principal, request.cookies.get(settings.cookie_name, ""), site_connection(shared))


def site_connection(shared):
    """The shared request connection when it is the site database (not the central identity one)."""
    return None if settings.identity_url else shared


def session_body(principal, cookie, db=None):
    info = session_info(principal)
    with scope(db) as conn:
        prefs = conn.execute("SELECT preferences FROM sw_install").fetchone()["preferences"]
        # A local installation ID is a permission boundary, not a registered facility.
        if not settings.platform_sites and not settings.synthetic and not conn.execute(
            "SELECT 1 FROM sw_asset WHERE site_id=%s LIMIT 1", (settings.site_id,)
        ).fetchone():
            info.update(sites=[], site_id=None)
    if settings.platform_sites:
        # Site administrators can narrow the central membership in their own installation.
        def site_access(site):
            try:
                with httpx.Client(timeout=3, trust_env=False) as client:
                    response = client.get(settings.platform_peers[site] + "/api/v1/session",
                                          cookies={settings.cookie_name: cookie})
                if response.status_code == 200 and response.json().get("site_id") == site:
                    return site, "allowed"
                if response.status_code == 403:
                    return site, "denied"
            except (httpx.HTTPError, ValueError):
                pass
            return site, "unavailable"

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = dict(pool.map(site_access, info["sites"]))
        info["sites"] = [site for site, status in statuses.items() if status == "allowed"]
        info["site_catalog"] = {site: settings.platform_sites[site] for site in info["sites"]}
        info["unavailable_site_count"] = sum(status == "unavailable" for status in statuses.values())
    return {
        **info,
        "auth_mode": settings.mode,
        "preferences": {
            k: prefs[k]
            for k in ("display_name", "language", "timezone", "disabled", "module_order")
            if k in prefs
        },
    }


@router.get("/providers")
def providers():
    from .workspace import MODULES

    # Only presentation metadata for shipped modules is public before sign-in.
    styles = {}
    try:
        with connect() as db:
            row = db.execute("SELECT landing->'modules' AS modules FROM sw_install").fetchone()
        if row and row["modules"]:
            styles = {key: value for key, value in row["modules"].items() if key in MODULES}
    except psycopg.Error:
        pass  # The login method remains available during a database interruption.
    return {
        "methods": settings.enabled_methods,
        "synthetic": settings.synthetic,
        "module_appearance": styles,
        "mode": settings.mode,
        "login_url": "/api/v1/session/oidc" if settings.mode == "oidc" else "/api/v1/session/login",
    }


@router.post("/login")
def login(data: Login, request: Request):
    # The password pilot is the fallback until sign-in methods are configured; then it disappears.
    if settings.mode != "pilot" or settings.auth_methods:
        raise HTTPException(404)
    if request.url.hostname not in settings.pilot_hosts:
        raise HTTPException(403, "Pilot oturumu yerel köken gerektirir.")
    accounts = {
        "operator": ("Saha operatörü", settings.pilot_password, PILOT_ROLES),
        "engineer": ("Saha mühendisi", settings.engineer_password, ROLES),
    }
    name, expected, roles = accounts.get(data.username, ("", "-", []))
    if not secrets.compare_digest(data.password.encode(), expected.encode()) or not roles:
        raise HTTPException(401, "Kullanıcı adı veya parola geçersiz.")
    return issue(JSONResponse({"authenticated": True}), data.username, name, roles,
                 list(settings.platform_sites) or [settings.site_id], request=request, method="password")


class DevLogin(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")


@router.post("/dev")
def dev_login(data: DevLogin, request: Request):
    """Passwordless session for local development: absent (404) unless YONT_IO_DEV_LOGIN=1 and the host is loopback."""
    if not settings.dev_login or request.url.hostname not in LOOPBACK:
        raise HTTPException(404)
    from .login import is_admin_email

    email = data.email.strip().lower()
    response = issue(JSONResponse({"authenticated": True}), "dev:" + email, email, PILOT_ROLES,
                     list(settings.platform_sites) or [settings.site_id], request=request, method="dev")
    with connect() as db:  # the same rule as a real sign-in: an admin domain makes a platform administrator
        db.execute("UPDATE sw_user SET platform_admin=platform_admin_manual OR %s WHERE subject=%s",
                   (is_admin_email(email), "dev:" + email))
    return response


@router.post("/logout")
def logout(request: Request):
    raw = request.cookies.get(settings.cookie_name, "")
    with connect() as db:
        db.execute("DELETE FROM sw_session WHERE token_hash=%s", (fingerprint(raw),))
    response = JSONResponse({"authenticated": False})
    response.delete_cookie(settings.cookie_name, path="/")
    return response


def oidc():
    if settings.mode != "oidc":
        raise HTTPException(404, "Bu kurulumda OIDC yapılandırılmadı.")
    oauth = OAuth()
    return oauth.register(
        "keycloak",
        server_metadata_url=settings.oidc_issuer + "/.well-known/openid-configuration",
        client_id=settings.oidc_client_id,
        client_secret=settings.oidc_secret,
        client_kwargs={"scope": "openid profile", "code_challenge_method": "S256"},
    )


@router.get("/oidc")
async def oidc_start(request: Request, language: Literal["en", "tr"] = "en"):
    return await oidc().authorize_redirect(
        request,
        settings.origin_for_host(request.url.hostname) + "/api/v1/session/callback",
        ui_locales=language,
    )


@router.get("/callback")
async def oidc_callback(request: Request):
    try:
        token = await oidc().authorize_access_token(request)
    except OAuthError as e:
        raise HTTPException(401, "Kimlik doğrulanamadı.") from e
    claims = token.get("userinfo", {})
    if claims.get("iss") != settings.oidc_issuer or not claims.get("sub"):
        raise HTTPException(401, "Geçersiz kimlik kaynağı.")
    roles = set(claims.get("yont_io_roles", [])) & ROLES
    sites = set(claims.get("yont_io_sites", []))
    lifetime = int(claims["exp"] - datetime.now(timezone.utc).timestamp())
    if lifetime <= 0:
        raise HTTPException(401)
    return issue(
        RedirectResponse("/", status_code=303),
        claims["sub"],
        claims.get("name", claims["sub"]),
        roles,
        sites,
        min(lifetime, 28800),
        request=request,
        method="oidc",
    )

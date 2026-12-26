"""Email code and Google sign-in. Accounts are keyed by verified email; new users only get `operator`."""

import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import quote, urlsplit
from uuid import uuid4

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from psycopg.types.json import Jsonb
from pydantic import AfterValidator, BaseModel, Field

from . import mailer
from .auth import client_ip, open_session, principal_for_token, session_body, set_session_cookie
from .config import settings
from .db import connect
from .mailer import plain_address
from .ratelimit import DAY, HOUR, Limited, hit, network

router = APIRouter(prefix="/session")
CODE_TTL = 600
CODE_DIGITS = 8
log = logging.getLogger("yont_io.login")
MAX_ATTEMPTS = 5
# New addresses an hour: all together, and from one network (an office shares one).
NEW_ADDRESS_HOURLY = 60
NEW_NETWORK_HOURLY = 10
# For one address: codes and tries of one client a day, and codes of all other clients together an hour.
CLIENT_DAILY = 20
ADDRESS_HOURLY = 20
KNOWN_TTL = 180 * 86400
INVALID = "Kod geçersiz veya süresi doldu."
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
EmailAddress = Annotated[str, Field(max_length=254), AfterValidator(plain_address)]


def secret_key(purpose):
    return hmac.new(settings.session_secret.encode(), b"yont-io-login:" + purpose, hashlib.sha256).digest()


def keyed(purpose, *parts):
    """Keyed hash of `parts`. An address never holds the separator, so two different inputs never read alike."""
    return hmac.new(secret_key(purpose), "\0".join(parts).encode(), hashlib.sha256).hexdigest()


def normalize(address):
    return address.strip().lower()


def email_key(address):
    """Stable keyed hash of a normalised address: the only form of it kept in the rate table."""
    return keyed(b"email", normalize(address))


def host_cookie(name):
    # Browsers accept the prefix only from this very host over HTTPS.
    return ("__Host-" if settings.secure_cookies else "") + settings.cookie_name + name


def set_host_cookie(response, name, value, max_age):
    response.set_cookie(host_cookie(name), value, max_age=max_age, httponly=True, secure=settings.secure_cookies,
                        samesite="lax", path="/")


def flow_of(request):
    """The random value this browser got with its code, or an empty string."""
    value = request.cookies.get(host_cookie("_code"), "")
    return value if re.fullmatch(r"[A-Za-z0-9_-]{24}", value) else ""


def flow_key(address, flow):
    """Finds the codes of one browser for one address; `flow` is the random value of that browser's cookie."""
    return keyed(b"flow", normalize(address), flow)


def known_browser(address, request):
    """The random value this browser got when it signed in with `address`, or an empty string."""
    browser, _, proof = request.cookies.get(host_cookie("_known"), "").partition(".")
    valid = hmac.compare_digest(proof.encode(), keyed(b"known", address, browser).encode())
    return browser if valid else ""


def client_of(address, request):
    """Who counts for the limits of one address: a browser that signed in with it before, or a network."""
    browser = known_browser(address, request)
    return "known:" + browser if browser else network(client_ip(request), v6=48)


def code_hmac(address, code):
    return keyed(b"code", normalize(address), code)


def is_admin_email(address):
    """Exact domain match: `x@eviloperator.example` and `x@operator.example.evil` are not `operator.example`."""
    try:
        return plain_address(address.strip()).rpartition("@")[2] in settings.admin_email_domains
    except ValueError:
        return False


def audit(db, subject, action, method, email=None, ip=None, **detail):
    detail = {"email": email, "method": method, "ip": ip, **detail}
    db.execute(
        "INSERT INTO sw_audit(subject,site_id,module,action,detail) VALUES (%s,NULL,'auth',%s,%s)",
        (subject, action, Jsonb({k: v for k, v in detail.items() if v is not None})),
    )


def require_method(method):
    if method not in settings.enabled_methods:
        raise HTTPException(404)


def limited(error):
    return JSONResponse(
        {"detail": "Çok fazla deneme. Lütfen biraz sonra tekrar deneyin.", "retry_after": error.retry_after},
        status_code=429,
        headers={"Retry-After": str(error.retry_after)},
    )


class Start(BaseModel):
    email: EmailAddress


class Verify(Start):
    code: str = Field(max_length=16)


@router.post("/email/start", status_code=202)
def email_start(body: Start, request: Request, response: Response, tasks: BackgroundTasks):
    require_method("email")
    address, ip = normalize(body.email), client_ip(request)
    key, client = email_key(address), client_of(address, request)
    try:
        hit("login-ip", network(ip), 30, HOUR)
        hit("email-hour", f"{key}:{client}", 5, HOUR)
        hit("email-day", f"{key}:{client}", CLIENT_DAILY, DAY)
        if not client.startswith("known:"):
            hit("email-total", key, ADDRESS_HOURLY, HOUR)
    except Limited as error:
        return limited(error)
    # Every answer below carries the cookie, whether or not a code goes out.
    flow = flow_of(request) or secrets.token_urlsafe(18)
    set_host_cookie(response, "_code", flow, CODE_TTL)
    sent = {"status": "sent", "resend_after": 60}
    with connect() as db:
        user = db.execute("SELECT subject,active FROM sw_user WHERE email=%s", (address,)).fetchone()
    if not user:
        # Ceilings for addresses without an account. Existing accounts always receive their code.
        try:
            hit("login-new-network", network(ip, v4=24, v6=48), NEW_NETWORK_HOURLY, HOUR)
            hit("login-new", "all", NEW_ADDRESS_HOURLY, HOUR)
        except Limited:
            log.warning("Sign-in codes for new addresses reached an hourly ceiling")
            return sent
    code = f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"
    with connect() as db:
        if user and not user["active"]:
            # Same answer as for everybody else, but no code exists for a disabled account.
            audit(db, user["subject"], "login_failed", "email", address, ip, reason="disabled")
        else:
            pending = flow_key(address, flow)
            db.execute("DELETE FROM sw_login_code WHERE created_at < now() - interval '2 days'")
            db.execute(
                "UPDATE sw_login_code SET consumed_at=now() WHERE email_hash=%s AND consumed_at IS NULL", (pending,)
            )
            # Until it has an account, an address of an administrator domain gets one try per code.
            used = MAX_ATTEMPTS - 1 if not user and is_admin_email(address) else 0
            db.execute(
                """INSERT INTO sw_login_code(email_hash,code_hmac,expires_at,ip,attempts)
                   VALUES (%s,%s,now()+make_interval(secs => %s),%s,%s)""",
                (pending, code_hmac(address, code), CODE_TTL, ip, used),
            )
            audit(db, user["subject"] if user else "anonymous", "login_code_sent", "email", address, ip)
            tasks.add_task(mailer.send_login_code, address, code)
    return sent


def find_or_create_user(db, address, display_name=None):
    """The account that owns a verified address, created as a plain operator when it does not exist yet."""
    user = db.execute("SELECT * FROM sw_user WHERE email=%s FOR UPDATE", (address,)).fetchone()
    if user:
        return user, False
    subject = "u:" + str(uuid4())
    created = db.execute(
        """INSERT INTO sw_user(subject,display_name,roles,sites,email) VALUES (%s,%s,%s,%s,%s)
           ON CONFLICT(email) DO NOTHING RETURNING *""",
        (subject, display_name or address.split("@")[0], ["operator"],
         list(settings.platform_sites) or [settings.site_id], address),
    ).fetchone()
    if created:
        return created, True
    return db.execute("SELECT * FROM sw_user WHERE email=%s FOR UPDATE", (address,)).fetchone(), False


def link_identity(db, provider, provider_subject, subject, address):
    db.execute(
        """INSERT INTO auth_identity(provider,provider_subject,user_subject,email) VALUES (%s,%s,%s,%s)
           ON CONFLICT DO NOTHING""",
        (provider, provider_subject, subject, address),
    )


def finish_login(db, user, address, method, request):
    """Recompute the platform administrator flag, stamp the login and open the session; returns the token."""
    db.execute(
        "UPDATE sw_user SET platform_admin=platform_admin_manual OR %s, last_login_at=now() WHERE subject=%s",
        (is_admin_email(address), user["subject"]),
    )
    token = open_session(db, user["subject"], request=request, method=method)
    audit(db, user["subject"], "login_success", method, address, client_ip(request))
    return token


def invalid():
    return JSONResponse({"detail": INVALID}, status_code=400)


@router.post("/email/verify")
def email_verify(body: Verify, request: Request):
    require_method("email")
    address, ip = normalize(body.email), client_ip(request)
    try:
        hit("login-ip", network(ip), 30, HOUR)
        hit("email-try", f"{email_key(address)}:{client_of(address, request)}", CLIENT_DAILY, DAY)
    except Limited as error:
        return limited(error)
    pending, token = flow_key(address, flow_of(request)), None
    with connect() as db:
        row = db.execute(
            "SELECT * FROM sw_login_code WHERE email_hash=%s ORDER BY id DESC LIMIT 1 FOR UPDATE", (pending,)
        ).fetchone()
        now = datetime.now(timezone.utc)
        live = row and not row["consumed_at"] and row["expires_at"] > now and row["attempts"] < MAX_ATTEMPTS
        if not live:
            audit(db, "anonymous", "login_failed", "email", address, ip, reason="no_code")
        elif not hmac.compare_digest(row["code_hmac"], code_hmac(address, body.code.strip())):
            burned = row["attempts"] + 1 >= MAX_ATTEMPTS
            db.execute(
                "UPDATE sw_login_code SET attempts=attempts+1, consumed_at=CASE WHEN %s THEN now() END WHERE id=%s",
                (burned, row["id"]),
            )
            audit(db, "anonymous", "login_failed", "email", address, ip, reason="wrong_code")
        else:
            db.execute("UPDATE sw_login_code SET consumed_at=now() WHERE id=%s", (row["id"],))
            user, created = find_or_create_user(db, address)
            if not user["active"]:
                audit(db, user["subject"], "login_failed", "email", address, ip, reason="disabled")
            else:
                if created:
                    audit(db, user["subject"], "user_created", "email", address, ip)
                link_identity(db, "email", address, user["subject"], address)
                token = finish_login(db, user, address, "email", request)
    if token is None:
        return invalid()
    principal = principal_for_token(token, request)
    response = JSONResponse(session_body(principal, token))
    # A browser keeps its value for this address, so another sign-in starts no new count.
    browser = known_browser(address, request) or secrets.token_urlsafe(18)
    set_host_cookie(response, "_known", f"{browser}.{keyed(b'known', address, browser)}", KNOWN_TTL)
    return set_session_cookie(response, token)


# Google -----------------------------------------------------------------------------------------

_google = {}


def google_client():
    """The Google OAuth client. One instance per credential pair, so discovery metadata is fetched once."""
    pair = (settings.google_client_id, settings.google_client_secret)
    if pair not in _google:
        oauth = OAuth()
        oauth.register(
            "google",
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_id=pair[0],
            client_secret=pair[1],
            client_kwargs={"scope": "openid email profile"},
        )
        _google.clear()
        _google[pair] = oauth.google
    return _google[pair]


def safe_next(value):
    """Only a path on this very site: no scheme, host, protocol-relative or backslash tricks."""
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        return "/"
    parts = urlsplit(value)
    return value if not parts.scheme and not parts.netloc else "/"


def failure(code, request=None, email=None):
    if request is not None:
        with connect() as db:
            audit(db, "anonymous", "login_failed", "google", email, client_ip(request), reason=code)
    return RedirectResponse("/?login_error=" + quote(code), status_code=302)


@router.get("/google")
async def google_start(request: Request, next: str = "/"):
    require_method("google")
    request.session["login_next"] = safe_next(next)
    redirect = settings.origin_for_host(request.url.hostname) + "/api/v1/session/google/callback"
    return await google_client().authorize_redirect(request, redirect)


def google_account(claims, request):
    """Resolve the user for verified Google claims: identity, then verified email, then a new operator."""
    address, sub = plain_address(claims["email"]), str(claims["sub"])
    with connect() as db:
        ip = client_ip(request)
        identity = db.execute(
            "SELECT user_subject FROM auth_identity WHERE provider='google' AND provider_subject=%s", (sub,)
        ).fetchone()
        created = False
        if identity:
            user = db.execute("SELECT * FROM sw_user WHERE subject=%s FOR UPDATE", (identity["user_subject"],)).fetchone()
        else:
            user, created = find_or_create_user(db, address, claims.get("name"))
        if not user["active"]:
            audit(db, user["subject"], "login_failed", "google", address, ip, reason="disabled")
            return None
        if created:
            audit(db, user["subject"], "user_created", "google", address, ip)
        link_identity(db, "google", sub, user["subject"], address)
        return finish_login(db, user, user["email"] or address, "google", request)


@router.get("/google/callback")
async def google_callback(request: Request):
    require_method("google")
    target = safe_next(request.session.pop("login_next", "/"))
    try:
        token = await google_client().authorize_access_token(request)
    except OAuthError as error:
        return failure("google_denied" if error.error == "access_denied" else "google_failed", request)
    claims = token.get("userinfo") or {}
    if claims.get("iss") not in GOOGLE_ISSUERS or not claims.get("sub") or not claims.get("email"):
        return failure("google_failed", request)
    try:
        plain_address(claims["email"])
    except ValueError:
        return failure("google_failed", request)
    if claims.get("email_verified") not in (True, "true"):
        return failure("email_unverified", request, normalize(claims["email"]))
    cookie = await run_in_threadpool(google_account, claims, request)
    if cookie is None:
        return failure("disabled")
    return set_session_cookie(RedirectResponse(target, status_code=302), cookie)

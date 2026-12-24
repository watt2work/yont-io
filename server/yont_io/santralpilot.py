"""Access control and bounded decision studies for the enrolled lab machines."""

import hashlib
import hmac
import re
from datetime import datetime, timezone
from email.errors import HeaderParseError
from email.headerregistry import Address
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import mailer, report_voice
from .auth import Principal, client_ip, current_subject, get_principal, user_principal
from .config import env, settings
from .db import connect
from .decision_relay import DecisionRelay
from .login import EMAIL_PATTERN, email_key, normalize
from .ratelimit import HOUR, ai_quota, enforce, write_limit

router = APIRouter(prefix="/santralpilot")
cases = DecisionRelay()
User = Annotated[Principal, Depends(get_principal)]
MAC = "inference-mac"
GPU = "training-gpu"
ADAPTER = env("SP_ADAPTER_SHA256", "6f51047c0f922ab35d72ea3595f7e4048832f025632da6eb0edef050ea311f36")
if not re.fullmatch(r"[0-9a-f]{64}", ADAPTER):
    raise ValueError("Expected a lowercase SHA-256 digest in YONT_IO_SP_ADAPTER_SHA256")
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Decision(Strict):
    state: Literal["approved", "rejected", "revoked"]
    days: int = Field(default=7, ge=1, le=30)


class DemoRequest(Strict):
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    language: Literal["en", "tr"] = "en"


class Lease(Strict):
    lease: str = Field(min_length=32, max_length=128)


Milliseconds = Annotated[float, Field(ge=0, le=7_200_000, allow_inf_nan=False)]
Bytes = Annotated[int, Field(strict=True, ge=0, le=2**50)]


class Timing(Strict):
    host_ms: Milliseconds
    tool_ms: Milliseconds | None = None
    first_output_ms: Milliseconds | None = None
    model_ms: Milliseconds | None = None
    prompt_ms: Milliseconds | None = None
    decode_ms: Milliseconds | None = None
    output_tokens: int | None = Field(default=None, ge=0, le=4096)
    train_ms: Milliseconds | None = None
    design_ms: Milliseconds | None = None
    replay_ms: Milliseconds | None = None


class ResourceSample(Strict):
    ram_used: Bytes
    ram_total: Annotated[int, Field(strict=True, gt=0, le=2**50)]
    gpu_used: Bytes | None = None
    gpu_total: Bytes | None = None
    cpu_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    gpu_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    swap_used: Bytes | None = None
    load_1m: float | None = Field(default=None, ge=0, le=100000, allow_inf_nan=False)


class Finish(Lease):
    result: dict | None = None
    timing: Timing | None = None
    error: Literal["model_unavailable", "invalid_response", "execution_failed"] | None = None


def portal():
    if settings.identity_url:
        raise HTTPException(404)


@router.post("/demo-requests")
def request_demo(body: DemoRequest, request: Request):
    portal()
    if not settings.demo_recipient or not settings.mail_configured or settings.mail_transport == "file":
        raise HTTPException(503, "Demo request delivery unavailable")
    try:
        reply_to = Address(addr_spec=normalize(body.email))
    except (HeaderParseError, ValueError):
        raise HTTPException(422, "Enter one email address") from None
    key = email_key(reply_to.addr_spec)
    limit = "Demo request limit reached"
    enforce("demo-contact-ip", email_key(client_ip(request)), 10, HOUR, limit)
    enforce("demo-contact-address", key, 3, HOUR, limit)
    enforce("demo-contact-total", "portal", 90, HOUR, limit)
    with connect() as db:
        # Coalesce repeat submissions only after the team's mail transport accepted a message.
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,2))", ("demo-contact-sent:" + key,))
        recent = db.execute(
            "SELECT 1 FROM sw_rate_hit WHERE bucket='demo-contact-sent' AND key=%s AND at>now()-interval '1 hour'",
            (key,),
        ).fetchone()
        if not recent:
            preference = "Türkçe" if body.language == "tr" else "English"
            message = mailer.build(
                settings.demo_recipient, "SantralPilot AI · Demo",
                "A visitor requested a live SantralPilot AI demo on yont.io.\n"
                f"Reply to the visitor to arrange the demo.\nLanguage: {preference}\n",
            )
            message["Reply-To"] = reply_to
            try:
                mailer.send(message)
            except mailer.MailError:
                raise HTTPException(503, "Demo request delivery unavailable") from None
            db.execute("INSERT INTO sw_rate_hit(bucket,key) VALUES ('demo-contact-sent',%s)", (key,))
    return {"status": "sent"}


def machine(request: Request):
    portal()
    scheme, _, raw = request.headers.get("Authorization", "").partition(" ")
    if scheme != "Bearer" or not 32 <= len(raw) <= 128:
        raise HTTPException(401)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    for name, verifier in ((MAC, settings.sp_mac_verifier), (GPU, settings.sp_gpu_verifier)):
        if re.fullmatch("[a-f0-9]{64}", verifier or "") and hmac.compare_digest(digest, verifier):
            return name
    raise HTTPException(401)


Worker = Annotated[str, Depends(machine)]


def access(db, subject):
    return db.execute(
        """SELECT CASE WHEN state='approved' AND expires_at<=now() THEN 'expired'
                       ELSE state END AS state,expires_at FROM sw_sp_access WHERE subject=%s""",
        (subject,),
    ).fetchone() or {"state": "none", "expires_at": None}


def manager(p):
    return p.platform_admin if settings.platform_sites else "admin" in p.roles


def management(p):
    if not manager(p):
        raise HTTPException(403)


def allowed(db, p, kind):
    if not manager(p) and (kind != "trial" or access(db, p.subject)["state"] != "approved"):
        raise HTTPException(403)


@router.get("")
def status(p: User):
    portal()
    with connect() as db:
        grant = access(db, p.subject)
        workers = db.execute(
            "SELECT name,seen_at,seen_at>now()-interval '75 seconds' AS online FROM sw_sp_worker ORDER BY name"
        ).fetchall() if manager(p) or grant["state"] == "approved" else []
        return {"admin": manager(p), "access": grant["state"], "expires_at": grant["expires_at"],
                "workers": workers, "runs": []}


@router.post("/machine/telemetry")
def telemetry(body: ResourceSample, worker: Worker):
    portal()
    if (body.ram_used > body.ram_total or (worker == MAC and body.gpu_total is not None)
            or (body.gpu_total is not None and (body.gpu_total == 0 or (body.gpu_used or 0) > body.gpu_total))):
        raise HTTPException(422, "Invalid memory counters.")
    with connect() as db:
        db.execute("DELETE FROM sw_sp_resource WHERE observed_at < now()-interval '1 hour'")
        db.execute("""INSERT INTO sw_sp_resource(worker,slot,sample)
                   VALUES (%s,floor(extract(epoch FROM now())/5)::bigint,%s)
                   ON CONFLICT DO NOTHING""", (worker, Jsonb(body.model_dump(exclude_none=True))))
    return {"accepted": True}


@router.get("/resources")
def resources(p: User, minutes: int = Query(5, ge=1, le=60)):
    portal()
    with connect() as db:
        allowed(db, p, "trial")
        # Keep the latest real sample in each display bucket, with its original timestamp.
        rows = db.execute("""
            SELECT DISTINCT ON (worker,bucket) worker,observed_at,sample,
                floor(extract(epoch FROM observed_at)/%s)::bigint AS bucket
            FROM sw_sp_resource WHERE observed_at >= now()-make_interval(mins=>%s)
            ORDER BY worker,bucket,observed_at DESC""", (max(5, minutes), minutes)).fetchall()
        return {"server_time": datetime.now(timezone.utc), "samples": [
            {"worker": r["worker"], "at": r["observed_at"], **r["sample"]} for r in rows
        ]}


@router.post("/requests")
def apply(p: User):
    portal()
    write_limit(p)
    with connect() as db:
        updated = db.execute(
            """INSERT INTO sw_sp_access(subject,state) VALUES (%s,'pending')
              ON CONFLICT(subject) DO UPDATE SET state='pending',expires_at=NULL,requested_at=now()
              WHERE sw_sp_access.state IN ('rejected','revoked') OR
                 (sw_sp_access.state='approved' AND sw_sp_access.expires_at<=now()) RETURNING subject""",
            (p.subject,),
        ).fetchone()
        if updated:
            db.execute(
                "INSERT INTO sw_sp_access_event(subject,actor,state) VALUES(%s,%s,'pending')",
                (p.subject, p.subject),
            )
        return {"access": access(db, p.subject)["state"]}


@router.get("/requests")
def requests(p: User):
    portal()
    management(p)
    with connect() as db:
        return db.execute("""SELECT a.subject,u.display_name,CASE WHEN state='approved' AND expires_at<=now()
                    THEN 'expired' ELSE state END AS state,requested_at,expires_at FROM sw_sp_access a
                    JOIN sw_user u USING(subject) ORDER BY (state='pending') DESC,requested_at DESC""").fetchall()


@router.put("/requests/{subject}")
def decide(subject: str, body: Decision, p: User):
    portal()
    management(p)
    before = "approved" if body.state == "revoked" else "pending"
    with connect() as db:
        row = db.execute(
            """UPDATE sw_sp_access SET state=%s,expires_at=CASE WHEN %s='approved'
                 THEN now()+make_interval(days=>%s) END WHERE subject=%s AND state=%s RETURNING subject""",
            (body.state, body.state, body.days, subject, before),
        ).fetchone()
        if not row:
            raise HTTPException(409)
        db.execute(
            "INSERT INTO sw_sp_access_event(subject,actor,state) VALUES(%s,%s,%s)",
            (subject, p.subject, body.state),
        )
        return {"access": body.state}


def authorized(db, owner):
    try:
        if settings.platform_sites:
            user = db.execute("SELECT * FROM sw_user WHERE subject=%s AND active", (owner,)).fetchone()
            return bool(user and manager(user_principal(user)))
        return manager(current_subject(db, owner))
    except HTTPException:
        return False


def case_permission(db):
    # Use the existing live account and management check at lease and completion.
    return lambda subject: authorized(db, subject)


@router.post("/cases/{operation}/{key}")
async def decision_case(operation: Literal["train", "infer", "review", "speech"], key: str, request: Request, p: User):
    portal()
    management(p)
    if request.headers.get("X-YONT-IO-Case") != "1":
        raise HTTPException(403)
    async for chunk in request.stream():
        if chunk:
            raise HTTPException(422)
    await run_in_threadpool(ai_quota, p)
    result = await run_in_threadpool(
        cases.run, p.subject, operation, key, request.headers.get("X-Model", ""), request.headers.get("X-Label", "")
    )
    if operation == "speech":
        return await report_voice.synthesize(report_voice.SpeechRequest(text=result))
    return result


@router.post("/machine/case-result")
def decision_result(body: Finish, worker: Worker):
    portal()
    with connect() as db:
        return cases.finish(worker, body.lease, None if body.error else body.result, case_permission(db))


@router.post("/machine/lease")
def claim(request: Request):
    worker = machine(request)
    adapter = request.headers.get("X-SantralPilot-Adapter", "")
    if worker == MAC and adapter != ADAPTER:
        raise HTTPException(409, "Unexpected SantralPilot adapter.")
    with connect() as db:
        db.execute(
            """INSERT INTO sw_sp_worker(name,seen_at,adapter) VALUES(%s,now(),%s)
                   ON CONFLICT(name) DO UPDATE SET seen_at=now(),adapter=excluded.adapter""",
            (worker, adapter if worker == MAC else ""),
        )
        # Only the independent, in-memory decision relay is eligible for dispatch.
        if request.headers.get("X-SantralPilot-Cases") == "1":
            return cases.claim(worker, case_permission(db))
        return None

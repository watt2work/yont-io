"""yont.io-managed synthetic trials and bounded work for the enrolled lab machines."""

import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import datetime, timezone
from email.errors import HeaderParseError
from email.headerregistry import Address
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import mailer, report_voice
from .auth import Principal, client_ip, current_subject, get_principal, require_role, user_principal
from .c01_pilot import measurement_checks, routed_recommendation, trial_voice_report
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
ADAPTER = env("C01_ADAPTER_SHA256", "6f51047c0f922ab35d72ea3595f7e4048832f025632da6eb0edef050ea311f36")
if not re.fullmatch(r"[0-9a-f]{64}", ADAPTER):
    raise ValueError("Expected a lowercase SHA-256 digest in YONT_IO_C01_ADAPTER_SHA256")
TRIAL = json.loads(Path(__file__).with_name("hydro_data").joinpath("c01_trial.json").read_text())
TRIAL_SCOPE = json.loads(Path(__file__).with_name("hydro_data").joinpath("c01_scope.json").read_text())
# The operator reviewed this exact synthetic decision packet. The reference stays outside model inputs.
REVIEWED_TRIAL_SHA256 = "8916271a2de918f50250c61f56763fa2cd4ec5679e46d9a24e00608c794e90ab"
FIELDS = "id,kind,language,worker,state,created_at,started_at,updated_at,result,error,timing"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Decision(Strict):
    state: Literal["approved", "rejected", "revoked"]
    days: int = Field(default=7, ge=1, le=30)


class Run(Strict):
    kind: Literal["trial", "benchmark", "detector", "train"]
    language: Literal["en", "tr"] = "en"


class DemoRequest(Strict):
    case_code: Literal["C01"] | None = None
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    language: Literal["en", "tr"] = "en"


class Lease(Strict):
    lease: str = Field(min_length=32, max_length=128)


class Progress(Lease):
    phase: Literal["evidence_read", "first_output"]


class Display(Strict):
    step: Literal["map", "atlas", "plants", "readings", "checks", "decision"]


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
                f"Reply to the visitor to arrange the demo.\nLanguage: {preference}\n"
                + ("Requested pilot: C01 hydropower bearing pad temperature review.\n" if body.case_code else ""),
            )
            message["Reply-To"] = reply_to
            try:
                mailer.send(message)
            except mailer.MailError:
                raise HTTPException(503, "Demo request delivery unavailable") from None
            db.execute("INSERT INTO sw_rate_hit(bucket,key) VALUES ('demo-contact-sent',%s)", (key,))
    return {"status": "sent"}


def machine(request: Request):
    if settings.identity_url and (settings.site_id != "demo-hes" or not settings.fleet_demo):
        raise HTTPException(404)
    scheme, _, raw = request.headers.get("Authorization", "").partition(" ")
    if scheme != "Bearer" or not 32 <= len(raw) <= 128:
        raise HTTPException(401)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    for name, verifier in ((MAC, settings.sp_mac_verifier), (GPU, settings.sp_gpu_verifier)):
        if re.fullmatch("[a-f0-9]{64}", verifier or "") and hmac.compare_digest(digest, verifier):
            if name == GPU and settings.identity_url:
                raise HTTPException(403)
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


def event(phase, actor, sequence, at):
    return {"seq": sequence, "phase": phase, "actor": actor, "at": at.isoformat()}


def note_event(db, row, phase, actor):
    # Callers lock the run row first. A repeated callback or browser refresh is idempotent.
    trace = row["journey"]
    if not trace or any(e["phase"] == phase and e["actor"] == actor for e in trace["events"]):
        return
    trace["events"].append(event(phase, actor, len(trace["events"]) + 1, datetime.now(timezone.utc)))
    db.execute("UPDATE sw_sp_run SET journey=%s WHERE id=%s", (Jsonb(trace), row["id"]))


def describe_trial(row):
    packet = row.pop("packet") or {}
    row["readings"] = packet.get("readings", [])
    packet.pop("case_ref", None)
    digest = hashlib.sha256(json.dumps(packet, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    row["reviewed_queue"] = "engineering" if row["state"] == "done" and digest == REVIEWED_TRIAL_SHA256 else None
    trace = row["journey"]
    if trace and row["state"] in ("failed", "cancelled") and not any(e["phase"] == row["state"] for e in trace["events"]):
        trace["events"].append(event(row["state"], "yont-io", len(trace["events"]) + 1, row["updated_at"]))
    row["voice_report"] = trial_voice_report(row)
    return row


@router.get("")
def status(p: User):
    portal()
    with connect() as db:
        expire(db)
        a = access(db, p.subject)
        nodes = db.execute(
            "SELECT name,seen_at,seen_at>now()-interval '75 seconds' AS online,adapter FROM sw_sp_worker ORDER BY name"
        ).fetchall()
        can_run = manager(p) or a["state"] == "approved"
        runs = (
            db.execute(
                f"SELECT {FIELDS} FROM sw_sp_run WHERE owner=%s ORDER BY created_at DESC LIMIT 12",
                (p.subject,),
            ).fetchall()
            if can_run
            else []
        )
        latest = db.execute(
            f"""SELECT {FIELDS}, packet,journey FROM sw_sp_run
                WHERE owner=%s AND kind='trial' ORDER BY created_at DESC LIMIT 1""", (p.subject,)
        ).fetchone() if can_run else None
        if latest:
            describe_trial(latest)
        return {
            "access": a["state"],
            "expires_at": a["expires_at"],
            "admin": manager(p),
            "workers": nodes if manager(p) or a["state"] == "approved" else [],
            "server_time": datetime.now(timezone.utc),
            "runs": runs,
            "latest_trial": latest,
            "preview_scope": TRIAL_SCOPE if can_run else None,
            "readings": TRIAL["readings"] if manager(p) or a["state"] == "approved" else [],
        }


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
        if body.state == "revoked":
            db.execute(
                """UPDATE sw_sp_run SET state='cancelled',lease_hash=NULL,updated_at=now()
                   WHERE owner=%s AND kind='trial' AND state IN ('queued','running')""",
                (subject,),
            )
        return {"access": body.state}


def expire(db):
    db.execute("""UPDATE sw_sp_run SET state='failed',error='worker_timeout',lease_hash=NULL,updated_at=now()
            WHERE (state='running' AND lease_until<=now()) OR (state='queued' AND created_at<now()-interval '3 minutes')""")


def enqueue(db, owner, kind, language, packet=None, alarm_id=None, revision=None):
    expire(db)
    worker = GPU if kind == "train" else MAC
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,17))", (owner,))
    pending = db.execute(
        """SELECT id FROM sw_sp_run WHERE owner=%s AND state IN ('queued','running')""", (owner,)
    ).fetchone()
    if pending:
        raise HTTPException(409, "A SantralPilot run is already active.")
    ready = db.execute(
        "SELECT 1 FROM sw_sp_worker WHERE name=%s AND seen_at>now()-interval '75 seconds'", (worker,)
    ).fetchone()
    if not ready:
        raise HTTPException(503, "SantralPilot worker is offline.")
    ident = uuid4()
    if kind == "trial":
        packet = dict(TRIAL, case_ref=str(ident))
    run = db.execute(
        f"""INSERT INTO sw_sp_run(id,owner,kind,language,worker,packet,alarm_id,case_revision)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {FIELDS}""",
        (ident, owner, kind, language, worker, Jsonb(packet) if packet else None, alarm_id, revision),
    ).fetchone()
    if kind == "trial":
        now = run["created_at"]
        journey = {"scope": TRIAL_SCOPE, "events": [event("queued", "yont-io", 1, now), event("bound", "yont-io", 2, now)]}
        db.execute("UPDATE sw_sp_run SET journey=%s WHERE id=%s", (Jsonb(journey), ident))
    return run


@router.post("/runs", status_code=201)
def start(body: Run, p: User):
    portal()
    with connect() as db:
        allowed(db, p, body.kind)
        ai_quota(p)
        return enqueue(db, p.subject, body.kind, body.language)


@router.get("/runs/{ident}")
def view(ident: UUID, p: User):
    portal()
    with connect() as db:
        expire(db)
        row = db.execute(f"SELECT owner,{FIELDS},packet,journey FROM sw_sp_run WHERE id=%s", (ident,)).fetchone()
        if not row or (row["owner"] != p.subject and not manager(p)):
            raise HTTPException(404)
        allowed(db, p, row["kind"])
        if row["kind"] == "trial":
            return describe_trial(row)
        row.pop("packet")
        row.pop("journey")
        return row


@router.post("/runs/{ident}/speech")
async def speak_trial(run: Annotated[dict, Depends(view)]):
    report = run.get("voice_report")
    if not report:
        raise HTTPException(409, "No completed C01 report is available for this run.")
    return await report_voice.synthesize(report_voice.SpeechRequest(text=report["tr"]))


@router.post("/runs/{ident}/views")
def record_view(ident: UUID, body: Display, p: User):
    portal()
    with connect() as db:
        row = db.execute("SELECT id,journey,state FROM sw_sp_run WHERE id=%s AND owner=%s AND kind='trial' FOR UPDATE",
                         (ident, p.subject)).fetchone()
        if not row:
            raise HTTPException(404)
        allowed(db, p, "trial")
        if row["journey"] and row["state"] not in ("failed", "cancelled"):
            note_event(db, row, body.step, "browser")
        return {"ok": True}


def authorized(db, row):
    try:
        if row["kind"] == "alarm":
            from . import c01_review

            p = current_subject(db, row["owner"], bool(settings.identity_url))
            require_role(p, "admin")
            c01_review.current(db, p, row["alarm_id"], revision=row["case_revision"])
        elif settings.platform_sites:
            user = db.execute("SELECT * FROM sw_user WHERE subject=%s AND active", (row["owner"],)).fetchone()
            if not user:
                return False
            allowed(db, user_principal(user), row["kind"])
        else:
            allowed(db, current_subject(db, row["owner"]), row["kind"])
    except HTTPException:
        return False
    return True


def case_permission(db):
    # Use the existing live account and management check at lease and completion.
    return lambda subject: authorized(db, {"owner": subject, "kind": "decision"})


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
        expire(db)
        row = db.execute(
            """SELECT * FROM sw_sp_run WHERE worker=%s AND state='queued'
                ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1""",
            (worker,),
        ).fetchone()
        if not row:
            if not settings.identity_url and request.headers.get("X-SantralPilot-Cases") == "1":
                return cases.claim(worker, case_permission(db))
            return None
        if not authorized(db, row):
            db.execute("UPDATE sw_sp_run SET state='cancelled',updated_at=now() WHERE id=%s", (row["id"],))
            return None
        lease = secrets.token_urlsafe(36)
        db.execute(
            """UPDATE sw_sp_run SET state='running',lease_hash=%s,lease_until=now()+interval '75 seconds',
                   started_at=now(),updated_at=now() WHERE id=%s""",
            (hashlib.sha256(lease.encode()).hexdigest(), row["id"]),
        )
        note_event(db, row, "started", "yont-io")
        return {**{k: row[k] for k in ("id", "kind", "language", "packet")}, "lease": lease, "timing_version": 1,
                "journey_version": 1 if row["journey"] else 0}


def checked_lease(db, worker, ident, lease):
    row = db.execute(
        "SELECT * FROM sw_sp_run WHERE id=%s AND worker=%s FOR UPDATE", (ident, worker)
    ).fetchone()
    if (
        not row
        or row["state"] != "running"
        or row["lease_until"] <= datetime.now(timezone.utc)
        or not hmac.compare_digest(row["lease_hash"] or "", hashlib.sha256(lease.encode()).hexdigest())
    ):
        raise HTTPException(409)
    if not authorized(db, row):
        raise HTTPException(403)
    return row


@router.post("/machine/{ident}/renew")
def renew(ident: UUID, body: Lease, worker: Worker):
    with connect() as db:
        checked_lease(db, worker, ident, body.lease)
        db.execute("UPDATE sw_sp_run SET lease_until=now()+interval '75 seconds' WHERE id=%s", (ident,))
        db.execute("UPDATE sw_sp_worker SET seen_at=now() WHERE name=%s", (worker,))
    return {"state": "running"}


@router.post("/machine/{ident}/progress")
def progress(ident: UUID, body: Progress, worker: Worker):
    with connect() as db:
        row = checked_lease(db, worker, ident, body.lease)
        if not row["journey"] or row["kind"] != "trial" or worker != MAC:
            raise HTTPException(409)
        note_event(db, row, body.phase, worker)
    return {"ok": True}


def validated(row, res):
    if not isinstance(res, dict) or len(json.dumps(res, allow_nan=False)) > 32000:
        raise ValueError
    if row["kind"] in ("trial", "alarm"):
        pkt = row["packet"]
        expected = sorted(r["id"] for r in pkt["readings"])
        if (
            type(res.get("asof")) is not int
            or res["asof"] != pkt["asof"]
            or sorted(res["sources"]) != expected
        ):
            raise ValueError
        checks = measurement_checks(pkt)
        queue, note = routed_recommendation(res["queue"], checks)
        return {
            "model_queue": res["queue"],
            "queue": queue,
            "status": note,
            "sources": expected,
            "measurement_checks": checks,
            "adapter": ADAPTER,
            "tool": "read_c01_evidence",
        }
    required = {
        "benchmark": ("episodes", "tasks", "totals", "protocol_sha256"),
        "detector": ("recipe", "metrics"),
        "train": ("steps", "changed_tensors", "data_sha256", "adapter_sha256"),
    }[row["kind"]]
    if set(res) != set(required):
        raise ValueError
    digest = re.compile(r"[0-9a-f]{64}")
    if row["kind"] == "benchmark":
        totals = res["totals"]
        if (
            res["episodes"] != 9
            or res["tasks"] != 18
            or not digest.fullmatch(res["protocol_sha256"])
            or set(totals) != {"v1_queue_pass", "v2_queue_pass", "checks_pass"}
            or any(type(n) is not int or not 0 <= n <= 18 for n in totals.values())
        ):
            raise ValueError
    elif row["kind"] == "train":
        if (
            res["steps"] != 20
            or type(res["changed_tensors"]) is not int
            or res["changed_tensors"] < 1
            or not all(digest.fullmatch(res[k]) for k in ("data_sha256", "adapter_sha256"))
        ):
            raise ValueError
    else:
        recipe, metrics = res["recipe"], res["metrics"]
        if (
            set(recipe) != {"clusters", "window", "feature", "mad_multiplier"}
            or type(recipe["clusters"]) is not int
            or not 2 <= recipe["clusters"] <= 6
            or type(recipe["window"]) is not int
            or not 1 <= recipe["window"] <= 5
            or type(recipe["mad_multiplier"]) not in (float, int)
            or not 2 <= recipe["mad_multiplier"] <= 10
            or recipe["feature"] not in ("pad_minus_peer", "pad_minus_oil", "absolute_pad")
            or set(metrics)
            != {"kmeans_regime_ARI", "kmeans_seed_stability_ARI", "rolling_median_MAD", "yont_io_PCA"}
        ):
            raise ValueError
        for k in ("kmeans_regime_ARI", "kmeans_seed_stability_ARI"):
            if type(metrics[k]) not in (float, int) or not -1 <= metrics[k] <= 1:
                raise ValueError
        for k in ("rolling_median_MAD", "yont_io_PCA"):
            counts = metrics[k]
            if set(counts) != {
                "episodes",
                "anomalous_episodes",
                "detected",
                "false_alarm_onsets",
                "equipment_days",
                "false_alarms_per_equipment_day",
                "recall",
                "median_delay_s",
            }:
                raise ValueError
            if any(
                (v is None and key not in ("recall", "median_delay_s"))
                or (v is not None and (type(v) not in (float, int) or v < 0))
                for key, v in counts.items()
            ):
                raise ValueError
    return res


@router.post("/machine/{ident}/finish")
def finish(ident: UUID, body: Finish, worker: Worker):
    with connect() as db:
        row = checked_lease(db, worker, ident, body.lease)
        result = None
        if body.error is None:
            try:
                result = validated(row, body.result)
            except (ValueError, KeyError, TypeError):
                raise HTTPException(422, "Invalid SantralPilot result.") from None
        db.execute(
            """UPDATE sw_sp_run SET state=%s,result=%s,error=%s,timing=%s,lease_hash=NULL,updated_at=now()
                      WHERE id=%s""",
            ("failed" if body.error else "done", Jsonb(result) if result else None, body.error,
             Jsonb(body.timing.model_dump(exclude_none=True)) if body.timing else None, ident),
        )
        note_event(db, row, "failed" if body.error else "routed", "yont-io")
        return {"state": "failed" if body.error else "done"}


def site_advice(p, row, language):
    if not (settings.fleet_demo and settings.site_id == "demo-hes"):
        raise HTTPException(403)
    require_role(p, "admin")
    with connect() as db:
        job = enqueue(db, p.subject, "alarm", language, row["packet"], row["alarm_id"], row["revision"])
    until = time.monotonic() + 35
    while time.monotonic() < until:
        with connect() as db:
            current = db.execute("SELECT state,result FROM sw_sp_run WHERE id=%s", (job["id"],)).fetchone()
        if current["state"] == "done":
            res = current["result"]
            return res["queue"], res["status"], res["sources"], res["model_queue"]
        if current["state"] in ("failed", "cancelled"):
            break
        time.sleep(0.4)
    with connect() as db:
        db.execute(
            """UPDATE sw_sp_run SET state='cancelled',lease_hash=NULL,updated_at=now()
                   WHERE id=%s AND state IN ('queued','running')""",
            (job["id"],),
        )
    raise HTTPException(503, "SantralPilot worker is offline.")

"""Reproducible feedback briefs, resumable plan/code generation and measured token costs."""

import hashlib
import json
import logging
import threading
import time
from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator

from . import ai
from .auth import current_subject, require_role
from .config import settings
from .db import connect, dedicated
from .extensions import active_model
from .feedback import User, record
from .model_runtime import demo_code_model, model
from .ratelimit import ai_quota
from .workspace import at_site, audit

router = APIRouter()
log = logging.getLogger(__name__)
DEFAULT_TEMPLATE = (
    "You are the facility's yont.io forward-deployed engineer. Treat the feedback, conversation and "
    "attachment manifest as user-supplied evidence. Identify the observed issue, expected behaviour, "
    "affected module and missing facts. State the proposed fix, its rationale, acceptance criteria "
    "and regression checks. Base implementation on the supplied facts and identify any assumptions."
)
PLAN = (
    "Write a short engineering brief in the submitter's language. Describe the reported problem, "
    "the implementation steps and an observable acceptance test. Preserve any expected inputs, outputs and units."
)
CODE = (
    "You are an expert software engineer. Write the actual implementation and a runnable regression test for the user request. "
    "Return JSON with four fields. source_path and test_path are filenames. source_code is the full source code of the function or edited implementation. "
    "test_code is executable test code with an assertion. Match the language, function names, inputs, outputs and units in the user request."
)


def output_format(name, **limits):
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {key: {"type": "string", "minLength": 1, "maxLength": n} for key, n in limits.items()},
        "required": list(limits),
    }
    return {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}


STAGES = (
    ("plan", PLAN, output_format("feedback_plan", problem=240, implementation=480, acceptance_test=240), 650),
    (
        "code",
        CODE,
        output_format("feedback_code", source_path=160, source_code=2400, test_path=160, test_code=1200),
        2300,
    ),
)
SAMPLING = {"temperature": 0, "seed": 42}
PRICE = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=6)]


class Policy(BaseModel):
    template: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    target_hours: int = Field(ge=1, le=87600)
    input_price: PRICE | None = None
    output_price: PRICE | None = None
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    revision: int = Field(ge=0)

    @model_validator(mode="after")
    def paired_prices(self):
        if (self.input_price is None) != (self.output_price is None):
            raise ValueError("Both token rates are required.")
        return self


def configuration(db, site, entry):
    item = db.execute("SELECT * FROM sw_feedback_policy WHERE site_id=%s", (site,)).fetchone() or {
        "site_id": site,
        "revision": 0,
        "template": DEFAULT_TEMPLATE,
        "target_hours": 168,
        "currency": "USD",
        "model_id": entry["id"],
        "input_price": None,
        "output_price": None,
    }
    if item["model_id"] != entry["id"]:
        item.update(model_id=entry["id"], input_price=None, output_price=None)
    return item


def inference(db, site):
    active = active_model(db, site, "code")
    if settings.fleet_demo and not ai.endpoint("code") and ai.endpoint("feedback"):
        demo = demo_code_model()
        if not active or active.get("sha256") == demo["sha256"]:
            return demo, "feedback"
    return active or model("code"), "code"


def selected(db, site):
    return inference(db, site)[0]


@router.get("/admin/development/feedback-policy")
def policy(p: User):
    require_role(p, "admin", "fde")
    site = at_site(p, None)
    with connect() as db:
        return configuration(db, site, selected(db, site))


def bill(db, session_id):
    db.execute(
        """UPDATE sw_ai_session s SET cost=t.cost,currency=t.currency,cost_source='feedback-token-usage'
        FROM (SELECT r.session_id,r.currency,CASE WHEN count(u.id)>0 AND count(u.input_tokens)=count(u.id)
             AND count(u.output_tokens)=count(u.id) THEN (sum(u.input_tokens)*r.input_price+
             sum(u.output_tokens)*r.output_price)/1000000 END AS cost
             FROM sw_feedback_run r LEFT JOIN sw_feedback_usage u USING(session_id)
             WHERE r.session_id=%s GROUP BY r.session_id) t WHERE s.id=t.session_id""",
        (session_id,),
    )


@router.put("/admin/development/feedback-policy")
def save_policy(body: Policy, p: User):
    require_role(p, "admin")
    site = at_site(p, None)
    with connect() as db:
        entry, _ = inference(db, site)
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (site,))
        if configuration(db, site, entry)["revision"] != body.revision:
            raise HTTPException(409)
        out = db.execute(
            """INSERT INTO sw_feedback_policy(site_id,model_id,template,target_hours,input_price,output_price,currency,revision)
            VALUES(%s,%s,%s,%s,%s,%s,%s,1) ON CONFLICT(site_id) DO UPDATE SET model_id=excluded.model_id,
            template=excluded.template,target_hours=excluded.target_hours,input_price=excluded.input_price,
            output_price=excluded.output_price,currency=excluded.currency,revision=sw_feedback_policy.revision+1 RETURNING *""",
            (
                site,
                entry["id"],
                body.template,
                body.target_hours,
                body.input_price,
                body.output_price,
                body.currency,
            ),
        ).fetchone()
        if body.input_price is not None:
            for row in db.execute(
                """UPDATE sw_feedback_run r SET input_price=%s,output_price=%s,currency=%s
                FROM sw_ai_session s WHERE s.id=r.session_id AND s.site_id=%s AND r.model_id=%s AND r.input_price IS NULL
                RETURNING r.session_id""",
                (body.input_price, body.output_price, body.currency, site, entry["id"]),
            ).fetchall():
                bill(db, row["session_id"])
        audit(db, p, site, "feedback", "policy", {"revision": out["revision"]})
        return out


def brief(db, item, template):
    context = {
        k: item[k] for k in ("id", "site_id", "equipment_id", "module", "kind", "title", "description")
    }
    context["attachments"] = db.execute(
        """SELECT filename,media_type,sha256,size FROM sw_feedback_blob
        WHERE feedback_id=%s ORDER BY sha256,filename""",
        (item["id"],),
    ).fetchall()
    context["conversation"] = db.execute(
        """SELECT kind,actor,body FROM sw_feedback_event
        WHERE feedback_id=%s AND kind IN ('question','reply') ORDER BY at,id""",
        (item["id"],),
    ).fetchall()
    return (
        template
        + "\n\nyont.io feedback\n"
        + json.dumps(context, sort_keys=True, ensure_ascii=False, default=str)
    )


@router.post("/feedback/{item_id}/fde", status_code=202)
def start(item_id: UUID, tasks: BackgroundTasks, p: User):
    require_role(p, "admin")
    ai_quota(p)
    with connect() as db:
        item = record(db, p, item_id, lock=True)
        site = item["site_id"]
        db.execute("SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,1))", (site,))
        entry, _ = inference(db, site)
        policy = configuration(db, site, entry)
        prompt = brief(db, item, policy["template"])
        revision = entry.get("sha256") or entry["revision"]
        digest = hashlib.sha256(
            json.dumps([entry["id"], revision, STAGES, SAMPLING, prompt]).encode()
        ).hexdigest()
        run = db.execute(
            """SELECT r.session_id,s.status FROM sw_feedback_run r JOIN sw_ai_session s ON s.id=r.session_id
            WHERE r.feedback_id=%s AND r.fingerprint=%s""",
            (item_id, digest),
        ).fetchone()
        if run and run["status"] == "completed":
            return run
        sid = run["session_id"] if run else uuid4()
        if not run:
            db.execute(
                """INSERT INTO sw_ai_session(id,site_id,owner,tool,task,branch,status,feedback_id)
                VALUES(%s,%s,%s,'local',%s,%s,'started',%s)""",
                (sid, site, p.subject, item["title"], f"feedback/{item_id}", item_id),
            )
            db.execute(
                """INSERT INTO sw_feedback_run(session_id,feedback_id,fingerprint,model_id,model_revision,prompt,input_price,output_price,currency)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    sid,
                    item_id,
                    digest,
                    entry["id"],
                    revision,
                    prompt,
                    policy["input_price"],
                    policy["output_price"],
                    policy["currency"],
                ),
            )
            db.execute(
                "INSERT INTO sw_feedback_event(feedback_id,kind,actor) VALUES(%s,'response',%s)",
                (item_id, p.subject),
            )
            if item["status"] in ("open", "accepted"):
                db.execute(
                    "UPDATE sw_feedback SET status='in_progress',updated_at=now() WHERE id=%s", (item_id,)
                )
            audit(db, p, site, "feedback", "fde", {"id": str(item_id), "session": str(sid)})
        elif run["status"] == "failed":
            db.execute(
                "UPDATE sw_ai_session SET status='started',owner=%s,finished_at=NULL WHERE id=%s",
                (p.subject, sid),
            )
            db.execute("UPDATE sw_feedback_run SET error=NULL WHERE session_id=%s", (sid,))
    tasks.add_task(generate, sid)
    return {"session_id": sid, "status": "started"}


def tokens(usage, key):
    value = usage.get(key) if isinstance(usage, dict) else None
    return value if type(value) is int and 0 <= value <= 2**62 else None


def render_output(stage, content):
    try:
        result = json.loads(content)
        if stage == "plan":
            parts = [
                ("Problem", result["problem"]),
                ("Plan", result["implementation"]),
                ("Acceptance test", result["acceptance_test"]),
            ]
        else:
            parts = [
                (result["source_path"], result["source_code"]),
                (result["test_path"], result["test_code"]),
            ]
        if all(label.strip() and text.strip() and label.strip() != text.strip() for label, text in parts):
            return "\n\n".join(label.strip() + "\n" + text.rstrip() for label, text in parts)
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def generate(sid, stop: threading.Event | None = None):
    # The session lock survives the per-stage commits and releases when this connection closes, so it must
    # not be a pooled one (a pool would keep the lock alive on a returned connection).
    with dedicated() as db:
        db.autocommit = True
        if not db.execute(
            "SELECT pg_try_advisory_lock(hashtextextended(%s,2)) AS ok", (str(sid),)
        ).fetchone()["ok"]:
            return
        try:
            for stage, instruction, response_format, max_tokens in STAGES:
                if stop is not None and stop.is_set():
                    return  # the session stays 'started' and resumes on the next boot
                run = db.execute(
                    """SELECT r.*,s.site_id,s.owner,s.status FROM sw_feedback_run r JOIN sw_ai_session s
                    ON s.id=r.session_id WHERE r.session_id=%s""",
                    (sid,),
                ).fetchone()
                if not run or run["status"] != "started":
                    return
                if run[stage]:
                    continue
                principal = current_subject(db, run["owner"], bool(settings.identity_url))
                require_role(principal, "admin")
                record(db, principal, run["feedback_id"])
                entry, service = inference(db, run["site_id"])
                if (entry["id"], entry.get("sha256") or entry["revision"]) != (
                    run["model_id"],
                    run["model_revision"],
                ):
                    raise HTTPException(409, "Etkin kod modeli değişti.")
                content = run["prompt"] + (
                    "\n\nImplementation plan\n" + run["plan"] if stage == "code" else ""
                )
                began = time.monotonic()
                result = ai.invoke(
                    service,
                    "/v1/chat/completions",
                    {
                        "messages": [
                            {"role": "system", "content": instruction},
                            {"role": "user", "content": content},
                        ],
                        **SAMPLING,
                        "max_tokens": max_tokens,
                        "response_format": response_format,
                    },
                    entry,
                )
                elapsed = time.monotonic() - began
                choice = (result.get("choices") or [{}])[0]
                answer = (choice.get("message") or {}).get("content")
                valid = isinstance(answer, str) and answer.strip() and choice.get("finish_reason") != "length"
                if valid:
                    answer = render_output(stage, answer)
                    valid = bool(answer)
                with db.transaction():
                    if not db.execute(
                        "SELECT 1 FROM sw_feedback_run WHERE session_id=%s FOR UPDATE", (sid,)
                    ).fetchone():
                        return
                    usage = result.get("usage")
                    db.execute(
                        "INSERT INTO sw_feedback_usage(session_id,stage,input_tokens,output_tokens,ai_seconds) VALUES(%s,%s,%s,%s,%s)",
                        (
                            sid,
                            stage,
                            tokens(usage, "prompt_tokens"),
                            tokens(usage, "completion_tokens"),
                            elapsed,
                        ),
                    )
                    if valid:
                        db.execute(
                            f"UPDATE sw_feedback_run SET {stage}=%s WHERE session_id=%s",
                            (answer.strip(), sid),
                        )
                    bill(db, sid)
                if not valid:
                    raise HTTPException(502, "Model çıktısı eksik.")
            db.execute("UPDATE sw_ai_session SET status='completed',finished_at=now() WHERE id=%s", (sid,))
        except Exception as exc:
            if not isinstance(exc, HTTPException):
                log.exception("Feedback generation failed for %s", sid)
            reason = (
                exc.detail
                if isinstance(exc, HTTPException) and isinstance(exc.detail, str)
                else "FDE çalışması tamamlanamadı."
            )
            with db.transaction():
                db.execute("UPDATE sw_feedback_run SET error=%s WHERE session_id=%s", (reason, sid))
                db.execute("UPDATE sw_ai_session SET status='failed',finished_at=now() WHERE id=%s", (sid,))


RESUME_SECONDS = 300


def resume(stop: threading.Event | None = None, time_limit: float = RESUME_SECONDS):
    """Resume interrupted sessions, yielding to shutdown (`stop`) and to a wall-clock bound.

    Sessions left unfinished stay 'started', so the next boot picks them up again.
    """
    deadline = time.monotonic() + time_limit
    with connect() as db:
        ids = db.execute(
            """SELECT s.id FROM sw_ai_session s JOIN sw_feedback_run r ON r.session_id=s.id
            WHERE s.status='started' AND s.site_id=%s ORDER BY s.started_at""",
            (settings.site_id,),
        ).fetchall()
    for row in ids:
        if (stop is not None and stop.is_set()) or time.monotonic() >= deadline:
            return
        generate(row["id"], stop)


@router.get("/feedback/{item_id}/runs")
def runs(item_id: UUID, p: User):
    require_role(p, "admin", "fde")
    with connect() as db:
        record(db, p, item_id)
        return {
            "items": db.execute(
                """SELECT s.id,s.owner,s.status,s.started_at,s.finished_at,s.cost::text AS cost,s.currency,
            r.model_id,r.model_revision,r.prompt,r.plan,r.code,r.error,r.input_price::text AS input_price,r.output_price::text AS output_price,
            coalesce((SELECT jsonb_agg(jsonb_build_object('stage',u.stage,'input_tokens',u.input_tokens,
                'output_tokens',u.output_tokens) ORDER BY u.id) FROM sw_feedback_usage u WHERE u.session_id=s.id),'[]') AS usage
            FROM sw_ai_session s JOIN sw_feedback_run r ON r.session_id=s.id WHERE s.feedback_id=%s
            ORDER BY s.started_at DESC,s.id""",
                (item_id,),
            ).fetchall()
        }

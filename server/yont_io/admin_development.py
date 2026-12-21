"""Feedback work queues and the metering of FDE sessions."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import feedback_fde
from .admin_access import Name, directory
from .auth import Principal, get_principal, require_role
from .db import connect
from .feedback import Module, record
from .workspace import at_site, audit

router = APIRouter(prefix="/admin/development")
User = Annotated[Principal, Depends(get_principal)]


def dev_scope(p):
    require_role(p, "admin", "fde")
    if p.equipment_ids is not None:
        raise HTTPException(403)
    return at_site(p, None)


def engineers(db, site):
    return [u for u in directory(db, site) if u["active"] and "fde" in u["effective_roles"]]


@router.get("/board")
def board(p: User):
    site = dev_scope(p)
    with connect() as db:
        items = db.execute(
            """SELECT f.id,f.title,f.module,d.subject AS fde FROM sw_feedback f
            LEFT JOIN sw_module_fde d ON d.module=f.module AND d.site_id=f.site_id
            WHERE f.site_id=%s AND f.status IN ('open','accepted','in_progress') AND NOT EXISTS (
              SELECT 1 FROM sw_batch_item i JOIN sw_ai_session s ON s.id=i.session_id
              WHERE i.feedback_id=f.id AND s.status IN ('started','completed'))
            ORDER BY f.created_at,f.id""",
            (site,),
        ).fetchall()
        sessions = db.execute(
            """SELECT s.id,s.task,s.owner,s.tool,s.status,s.started_at,s.finished_at,b.prompt,
            coalesce(m.module,b.module,f.module) module,r.model_id, m.model,m.input_tokens,m.output_tokens,
            m.ai_seconds,m.added,m.removed,m.billing,ARRAY(SELECT feedback_id FROM sw_batch_item WHERE session_id=s.id) items
            FROM sw_ai_session s LEFT JOIN sw_dev_batch b ON b.session_id=s.id LEFT JOIN sw_feedback f ON f.id=s.feedback_id
            LEFT JOIN sw_ai_measure m ON m.session_id=s.id LEFT JOIN sw_feedback_run r ON r.session_id=s.id
            WHERE s.site_id=%s ORDER BY s.started_at DESC,s.id""",
            (site,),
        ).fetchall()
        return {
            "feedback": items,
            "sessions": sessions,
            "engineers": [u["subject"] for u in engineers(db, site)],
            "assignments": db.execute(
                "SELECT module,subject FROM sw_module_fde WHERE site_id=%s ORDER BY module", (site,)
            ).fetchall(),
        }


class Assignment(BaseModel):
    module: Module
    subject: Name


@router.put("/module-fde")
def assign(body: Assignment, p: User):
    site = dev_scope(p)
    require_role(p, "admin")
    with connect() as db:
        if body.subject not in {u["subject"] for u in engineers(db, site)}:
            raise HTTPException(422)
        db.execute(
            """INSERT INTO sw_module_fde VALUES(%s,%s,%s) ON CONFLICT(site_id,module)
                      DO UPDATE SET subject=excluded.subject""",
            (site, body.module, body.subject),
        )
        audit(db, p, site, "development", "assign_module", body.model_dump())
    return body


class Batch(Assignment):
    feedback_ids: list[UUID] = Field(min_length=1, max_length=4)
    tool: Literal["codex", "claude", "local"]


@router.post("/batches", status_code=201)
def start_batch(body: Batch, p: User):
    site = dev_scope(p)
    if "admin" not in p.roles and p.subject != body.subject:
        raise HTTPException(403)
    if len(set(body.feedback_ids)) != len(body.feedback_ids):
        raise HTTPException(422)
    with connect() as db:
        assignee = db.execute(
            "SELECT subject FROM sw_module_fde WHERE site_id=%s AND module=%s FOR SHARE", (site, body.module)
        ).fetchone()
        if (
            not assignee
            or assignee["subject"] != body.subject
            or body.subject not in {u["subject"] for u in engineers(db, site)}
        ):
            raise HTTPException(409)
        items = [record(db, p, i, lock=True) for i in sorted(body.feedback_ids)]
        if any(
            i["site_id"] != site
            or i["module"] != body.module
            or i["status"] not in ("open", "accepted", "in_progress")
            for i in items
        ):
            raise HTTPException(422)
        existing = db.execute(
            """SELECT DISTINCT s.id FROM sw_batch_item i JOIN sw_ai_session s ON s.id=i.session_id
            WHERE i.feedback_id=ANY(%s) AND s.status IN ('started','completed')""",
            (body.feedback_ids,),
        ).fetchall()
        if existing:
            if len(existing) == 1:
                sid = existing[0]["id"]
                same = db.execute(
                    """SELECT s.owner,s.tool,array_agg(i.feedback_id ORDER BY i.feedback_id) ids
                    FROM sw_ai_session s JOIN sw_batch_item i ON i.session_id=s.id WHERE s.id=%s GROUP BY s.id""",
                    (sid,),
                ).fetchone()
                if same["ids"] == sorted(body.feedback_ids) and (same["owner"], same["tool"]) == (
                    body.subject,
                    body.tool,
                ):
                    return {"id": sid}
            raise HTTPException(409)
        template = feedback_fde.configuration(db, site, feedback_fde.selected(db, site))["template"]
        prompt = template + "\n\n" + "\n\n".join(feedback_fde.brief(db, item, "").strip() for item in items)
        sid = uuid4()
        db.execute(
            """INSERT INTO sw_ai_session(id,site_id,owner,tool,task,status) VALUES(%s,%s,%s,%s,%s,'started')""",
            (sid, site, body.subject, body.tool, " · ".join(i["title"] for i in items)[:220]),
        )
        db.execute("INSERT INTO sw_dev_batch VALUES(%s,%s,%s)", (sid, body.module, prompt))
        for item in items:
            db.execute("INSERT INTO sw_batch_item VALUES(%s,%s)", (sid, item["id"]))
            db.execute(
                "UPDATE sw_feedback SET status='in_progress',updated_at=now() WHERE id=%s AND status<>'in_progress'",
                (item["id"],),
            )
            db.execute(
                "INSERT INTO sw_feedback_event(feedback_id,kind,actor) VALUES(%s,'response',%s)",
                (item["id"], body.subject),
            )
        audit(db, p, site, "development", "batch", {"id": str(sid), "count": len(items)})
        return {"id": sid}


class Meter(BaseModel):
    module: Module
    model: Name | None = None
    input_tokens: int | None = Field(default=None, ge=0, le=10**15)
    output_tokens: int | None = Field(default=None, ge=0, le=10**15)
    ai_seconds: float | None = Field(default=None, ge=0, le=10**8)
    added: int | None = Field(default=None, ge=0, le=2**31 - 1)
    removed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    billing: Literal["api", "subscription", "local"]
    status: Literal["started", "completed", "failed"]


@router.put("/sessions/{sid}/measure")
def meter(sid: UUID, body: Meter, p: User):
    site = dev_scope(p)
    with connect() as db:
        row = db.execute(
            """SELECT s.owner,s.status,b.module,r.session_id AS generated FROM sw_ai_session s
            LEFT JOIN sw_dev_batch b ON b.session_id=s.id LEFT JOIN sw_feedback_run r ON r.session_id=s.id
            WHERE s.id=%s AND s.site_id=%s FOR UPDATE OF s""",
            (sid, site),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        if row["owner"] != p.subject and "admin" not in p.roles:
            raise HTTPException(403)
        if (
            row["generated"]
            or row["module"]
            and row["module"] != body.module
            or row["status"] != "started"
            and row["status"] != body.status
        ):
            raise HTTPException(409)
        db.execute(
            """INSERT INTO sw_ai_measure VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(session_id)
            DO UPDATE SET module=excluded.module,model=excluded.model,input_tokens=excluded.input_tokens,
            output_tokens=excluded.output_tokens,ai_seconds=excluded.ai_seconds,added=excluded.added,
            removed=excluded.removed,billing=excluded.billing""",
            (
                sid,
                body.module,
                body.model,
                body.input_tokens,
                body.output_tokens,
                body.ai_seconds,
                body.added,
                body.removed,
                body.billing,
            ),
        )
        db.execute(
            """UPDATE sw_ai_session SET status=%s,finished_at=CASE WHEN %s='started' THEN NULL
            ELSE coalesce(finished_at,now()) END WHERE id=%s""",
            (body.status, body.status, sid),
        )
        audit(db, p, site, "development", "meter", {"id": str(sid)})
    return {"id": sid}

"""Pull-based execution with a separate, authenticated worker and a short job lease."""

import json
import secrets
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .artifacts import DataSelection, checked, scoped_samples
from .auth import Principal, current_subject, fingerprint, get_principal
from .config import settings
from .db import connect

router = APIRouter()


def worker_site(request: Request):
    guard = request.headers.get("X-YONT-IO-Proxy-Token", "")
    cn = request.headers.get("X-YONT-IO-Client-CN", "")
    if not settings.proxy_token or not secrets.compare_digest(guard.encode(), settings.proxy_token.encode()):
        raise HTTPException(401)
    if cn != settings.site_id + ".artifact-worker":
        raise HTTPException(403)
    return settings.site_id


@router.post("/artifacts/{ident}/jobs", status_code=202)
def enqueue(ident: UUID, selector: DataSelection, p: Principal = Depends(get_principal)):
    with connect() as db:
        row = checked(db, p, ident)
        if not row["source_python"]:
            raise HTTPException(422, "Bu sürümde Python işlevi yok.")
        scoped_samples(db, ident, selector, p)
        return db.execute(
            """INSERT INTO sw_artifact_job(id,artifact_id,digest,site_id,subject,selector,state,platform)
              VALUES (%s,%s,%s,%s,%s,%s,'queued',%s) RETURNING id,state""",
            (uuid4(), ident, row["digest"], row["site_id"], p.subject, Jsonb(selector.model_dump()), bool(settings.identity_url)),
        ).fetchone()


@router.get("/artifact-jobs/{ident}")
def job_info(ident: UUID, p: Principal = Depends(get_principal)):
    with connect() as db:
        job = db.execute(
            "SELECT * FROM sw_artifact_job WHERE id=%s AND subject=%s", (ident, p.subject)
        ).fetchone()
        if not job:
            raise HTTPException(404)
        acl = checked(db, p, job["artifact_id"])
        if acl["status"] != "published" or acl["digest"] != job["digest"]:
            raise HTTPException(410)
        return {k: job[k] for k in ("id", "state", "result", "reason", "digest", "updated_at")}


@router.post("/worker/jobs/lease")
def lease(site: str = Depends(worker_site)):
    with connect() as db:
        row = db.execute(
            """SELECT * FROM sw_artifact_job WHERE site_id=%s AND
                    (state='queued' OR (state='running' AND expires_at<=now())) ORDER BY created_at
                    LIMIT 1 FOR UPDATE SKIP LOCKED""",
            (site,),
        ).fetchone()
        if not row:
            return {"job": None}
        try:
            p = current_subject(db, row["subject"], row["platform"])
            artifact = checked(db, p, row["artifact_id"])
            if artifact["digest"] != row["digest"]:
                raise HTTPException(409)
            payload = scoped_samples(db, row["artifact_id"], DataSelection(**row["selector"]), p)
        except HTTPException:
            db.execute(
                "UPDATE sw_artifact_job SET state='cancelled', reason='scope_or_release_changed',updated_at=now() WHERE id=%s",
                (row["id"],),
            )
            return {"job": None}
        token = secrets.token_urlsafe(32)
        db.execute(
            """UPDATE sw_artifact_job SET state='running',lease_hash=%s,expires_at=now()+interval '45 seconds',
                  updated_at=now() WHERE id=%s""",
            (fingerprint(token), row["id"]),
        )
        return {
            "job": {
                "id": row["id"],
                "lease": token,
                "digest": row["digest"],
                "source": artifact["source_python"],
                "runtime_digest": artifact["runtime_digest"],
                "input": payload,
            }
        }


class Completion(BaseModel):
    lease: str = Field(min_length=32, max_length=128)
    result: dict | None = None
    failure: str | None = Field(default=None, max_length=256)


@router.post("/worker/jobs/{ident}/complete")
def complete(ident: UUID, body: Completion, site: str = Depends(worker_site)):
    if (body.result is None) == (body.failure is None):
        raise HTTPException(422)
    if body.result is not None:
        try:
            raw = json.dumps(body.result, allow_nan=False)
        except (ValueError, TypeError) as e:
            raise HTTPException(422, "Geçersiz JSON sonucu.") from e
        if len(raw.encode()) > 1048576:
            raise HTTPException(413)
    with connect() as db:
        row = db.execute(
            "SELECT *,expires_at>now() AS live FROM sw_artifact_job WHERE id=%s AND site_id=%s FOR UPDATE",
            (ident, site),
        ).fetchone()
        if not row or row["lease_hash"] != fingerprint(body.lease):
            raise HTTPException(409)
        if row["state"] in {"succeeded", "failed", "cancelled"}:
            return {"state": row["state"]}
        if row["state"] != "running" or not row["live"]:
            raise HTTPException(409)
        try:
            p = current_subject(db, row["subject"], row["platform"])
            artifact = checked(db, p, row["artifact_id"])
            if artifact["status"] != "published" or artifact["digest"] != row["digest"]:
                raise HTTPException(409)
        except HTTPException:
            db.execute(
                "UPDATE sw_artifact_job SET state='cancelled',reason='scope_or_release_changed',updated_at=now() WHERE id=%s",
                (ident,),
            )
            return {"state": "cancelled"}
        state = "succeeded" if body.result is not None else "failed"
        db.execute(
            "UPDATE sw_artifact_job SET state=%s,result=%s,reason=%s,updated_at=now() WHERE id=%s",
            (state, Jsonb(body.result) if body.result is not None else None, body.failure, ident),
        )
        return {"state": state}

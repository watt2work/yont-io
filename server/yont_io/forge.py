"""Verified Forgejo events connect work records, FDE sessions and releases."""

import hashlib
import hmac
import json
import re
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from psycopg.types.json import Jsonb
from starlette.concurrency import run_in_threadpool

from .config import settings
from .db import connect

router = APIRouter()
WORK_ID = re.compile(r"(?:YONT-IO-Feedback:\s*|(?:^|/)feedback/)([a-f0-9-]{36})(?:\b|$)", re.I)
COMMIT = re.compile(r"^[a-f0-9]{40,64}$")


def track(delivery, event, body):
    allowed = set(settings.forge_repositories)
    data = json.loads(body)
    repository = data.get("repository", {}).get("full_name")
    if repository not in allowed:
        raise HTTPException(403, "Kurum deposu eşleşmedi.")
    digest = hashlib.sha256(body).hexdigest()
    obj = data.get("workflow_run") or data.get("release") or {}
    branch = str(data.get("ref") or obj.get("head_branch") or "")
    message = str((data.get("head_commit") or {}).get("message") or obj.get("body") or "")
    pr = data.get("pull_request") or {}
    matched = WORK_ID.search(branch) or WORK_ID.search(message) or WORK_ID.search(str((pr.get("head") or {}).get("ref",""))) or WORK_ID.search(str(pr.get("body","")))
    ident = None
    if matched:
        try:
            ident = UUID(matched.group(1))
        except ValueError:
            pass
    site = settings.site_id
    with connect() as db:
        row = db.execute(
            """INSERT INTO sw_forge_delivery(id,digest,event,feedback_id,site_id)
                          VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            (delivery, digest, event, ident, site),
        ).fetchone()
        if not row:
            old = db.execute("SELECT digest FROM sw_forge_delivery WHERE id=%s", (delivery,)).fetchone()
            if old["digest"] != digest:
                raise HTTPException(409, "Teslim kimliği farklı içerikle yinelendi.")
            return {"status": "duplicate"}
        if event == "pull_request" and data.get("action") == "closed" and pr.get("merged") is True:
            number = pr.get("number") or data.get("number")
            when = datetime.fromisoformat(pr["merged_at"])
            if type(number) is not int or number<=0 or not when.tzinfo:
                raise ValueError("Invalid merge record")
            related = db.execute("""SELECT id FROM sw_ai_session s WHERE s.site_id=%s AND
                (s.feedback_id=%s OR EXISTS (SELECT 1 FROM sw_batch_item b WHERE b.session_id=s.id AND b.feedback_id=%s))
                ORDER BY s.started_at DESC LIMIT 1""",(site,ident,ident)).fetchone() if ident else None
            db.execute("""INSERT INTO sw_merged_pr(site_id,repo,number,merged_at,session_id,added,removed)
                VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(site_id,repo,number) DO NOTHING""",
                (site,repository,number,when,related["id"] if related else None,pr.get("additions"),pr.get("deletions")))
        if not ident:
            return {"status": "recorded"}
        issue = db.execute(
            "SELECT status,change_ref,test_ref FROM sw_feedback WHERE id=%s AND site_id=%s FOR UPDATE",
            (ident, site),
        ).fetchone()
        if not issue:
            return {"status": "recorded"}
        changed = None
        sha = str(data.get("after") or obj.get("head_sha") or "")
        if (
            event == "push"
            and COMMIT.fullmatch(sha)
            and issue["status"] in {"accepted", "in_progress", "tested"}
        ):
            db.execute(
                """UPDATE sw_feedback SET change_ref=%s,updated_at=now(),
                    status=CASE WHEN status='accepted' OR (status='tested' AND change_ref IS DISTINCT FROM %s)
                                THEN 'in_progress' ELSE status END,
                    test_ref=CASE WHEN change_ref IS DISTINCT FROM %s THEN NULL ELSE test_ref END
                    WHERE id=%s AND status IN ('accepted','in_progress','tested')""",
                (sha, sha, sha, ident),
            )
            db.execute(
                "UPDATE sw_ai_session SET change_ref=%s WHERE feedback_id=%s AND site_id=%s",
                (sha, ident, site),
            )
            changed = "change"
        elif (
            event == "workflow_run"
            and obj.get("conclusion") == "success"
            and issue["status"] == "in_progress"
            and sha == issue["change_ref"]
        ):
            db.execute(
                "UPDATE sw_feedback SET test_ref=%s,status='tested',updated_at=now() WHERE id=%s",
                ("forgejo-run/" + str(obj["id"]), ident),
            )
            changed = "test"
        elif (
            event == "release"
            and data.get("action") == "published"
            and issue["status"] == "tested"
            and issue["test_ref"]
        ):
            # A signed release must explicitly name the previously tested commit.
            target = str(obj.get("target_commitish", ""))
            if COMMIT.fullmatch(target) and target == issue["change_ref"]:
                db.execute(
                    "UPDATE sw_feedback SET release_ref=%s,status='released',updated_at=now() WHERE id=%s",
                    (str(obj["tag_name"]), ident),
                )
                changed = "release"
        db.execute(
            "INSERT INTO sw_audit(subject,site_id,module,action,detail) VALUES('forgejo',%s,'feedback',%s,%s)",
            (site, event, Jsonb({"id": str(ident), "delivery": delivery, "applied": changed})),
        )
    return {"status": "recorded", "feedback_id": ident, "applied": changed}


@router.post("/integrations/forgejo")
async def webhook(request: Request):
    secret = settings.forge_webhook_secret
    if not secret:
        raise HTTPException(503, "Forgejo bağlantısı yapılandırılmadı.")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 1_048_576:
            raise HTTPException(413)
    sig = request.headers.get("x-forgejo-signature") or request.headers.get("x-gitea-signature", "")
    if not hmac.compare_digest(
        sig.encode(), hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest().encode()
    ):
        raise HTTPException(401)
    event = request.headers.get("x-forgejo-event") or request.headers.get("x-gitea-event", "")
    delivery = request.headers.get("x-forgejo-delivery") or request.headers.get("x-gitea-delivery", "")
    if not re.fullmatch(r"[a-zA-Z0-9-]{1,150}", delivery) or not re.fullmatch(r"[a-z_]{1,50}", event):
        raise HTTPException(422)
    try:
        return await run_in_threadpool(track, delivery, event, bytes(raw))
    except (ValueError, AttributeError, TypeError, KeyError) as e:
        raise HTTPException(422, "Geçersiz Forgejo teslimi.") from e

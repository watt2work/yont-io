"""Facility feedback, private binary attachments and the submitter conversation."""

import hashlib
import io
import secrets
import zipfile
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from .auth import Principal, get_principal, require_asset, require_role, require_site
from .db import connect
from .ratelimit import write_limit
from .workspace import allowed_asset, at_site, audit

router = APIRouter(prefix="/feedback")
User = Annotated[Principal, Depends(get_principal)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Module = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_.-]{0,79}$")]
Category = Literal["bug", "suggestion", "question", "feature", "artifacts"]
MAX_FILE = 16 * 1024 * 1024
MAX_FILES = 8
BLOB_FIELDS = "id,filename,media_type,size,sha256"
TRANSITIONS = {
    "open": {"accepted", "closed"},
    "accepted": {"in_progress", "closed"},
    "in_progress": {"tested"},
    "tested": {"released", "in_progress"},
    "released": {"rolled_back", "closed"},
    "rolled_back": {"in_progress", "closed"},
    "closed": {"in_progress"},
}


def manager(p):
    return bool(p.roles.intersection({"admin", "fde"}))


def record(db, p, item_id, *, lock=False, edit=False):
    row = db.execute(
        "SELECT * FROM sw_feedback WHERE id=%s" + (" FOR UPDATE" if lock else ""), (item_id,)
    ).fetchone()
    if not row or (row["owner"] != p.subject and not manager(p)):
        raise HTTPException(404)
    require_site(p, row["site_id"])
    if row["equipment_id"]:
        require_asset(p, row["site_id"], row["equipment_id"])
    if edit and row["owner"] != p.subject:
        require_role(p, "admin")
    if (
        row["alarm_equipment"]
        and p.equipment_ids is not None
        and row["alarm_equipment"] not in p.equipment_ids
    ):
        row["alarm_id"] = row["alarm_equipment"] = None
    return row


class Content(BaseModel):
    title: Title
    description: str = Field(max_length=8000)
    kind: Category
    module: Module = "general"
    blob_ids: list[UUID] = Field(default_factory=list, max_length=MAX_FILES)


class FeedbackInput(Content):
    site_id: str
    equipment_id: str | None = None
    id: UUID | None = None


class Edit(Content):
    revision: int = Field(ge=1)


def blob_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] in (b"PK\x03\x04", b"PK\x05\x06") and zipfile.is_zipfile(io.BytesIO(data)):
        return "application/zip"
    raise HTTPException(422, "PNG, JPEG, GIF, WebP veya ZIP dosyası seçin.")


def stage(p, site, blob_id, filename, data):
    mime = blob_type(data)
    digest = hashlib.sha256(data).hexdigest()
    name = filename.replace("\\", "/").split("/")[-1].strip()
    if not name or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise HTTPException(422, "Geçersiz dosya adı.")
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (site + "/" + p.subject,))
        db.execute(
            "DELETE FROM sw_feedback_blob WHERE feedback_id IS NULL AND created_at < now()-interval '1 day'"
        )
        old = db.execute(
            f"SELECT {BLOB_FIELDS},site_id,uploader FROM sw_feedback_blob WHERE id=%s", (blob_id,)
        ).fetchone()
        if old:
            if (old["site_id"], old["uploader"], old["sha256"], old["filename"]) != (
                site,
                p.subject,
                digest,
                name,
            ):
                raise HTTPException(409)
            return {k: old[k] for k in BLOB_FIELDS.split(",")}
        count = db.execute(
            "SELECT count(*) AS n FROM sw_feedback_blob WHERE site_id=%s AND uploader=%s AND feedback_id IS NULL",
            (site, p.subject),
        ).fetchone()["n"]
        if count >= 4 * MAX_FILES:
            raise HTTPException(429, "Bekleyen dosya sınırına ulaşıldı.")
        return db.execute(
            f"""INSERT INTO sw_feedback_blob(id,site_id,uploader,filename,media_type,size,sha256,payload)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {BLOB_FIELDS}""",
            (blob_id, site, p.subject, name, mime, len(data), digest, data),
        ).fetchone()


@router.put("/blobs/{blob_id}")
async def upload(
    blob_id: UUID,
    request: Request,
    p: User,
    site_id: str,
    filename: Annotated[str, Query(min_length=1, max_length=240)],
):
    site = at_site(p, site_id)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_FILE:
            raise HTTPException(413, "Dosya başına sınır 16 MiB.")
        data.extend(chunk)
    return await run_in_threadpool(stage, p, site, blob_id, filename, bytes(data))


def bind_blobs(db, p, item, ids, category):
    if len(set(ids)) != len(ids):
        raise HTTPException(422)
    rows = db.execute(
        """SELECT id FROM sw_feedback_blob WHERE site_id=%s AND id=ANY(%s::uuid[])
           AND (feedback_id=%s OR (feedback_id IS NULL AND uploader=%s)) ORDER BY id FOR UPDATE""",
        (item["site_id"], ids, item["id"], p.subject),
    ).fetchall()
    if len(rows) != len(ids):
        raise HTTPException(422, "Ek dosya bu kayda ait değil.")
    db.execute(
        "DELETE FROM sw_feedback_blob WHERE feedback_id=%s AND NOT (id=ANY(%s::uuid[]))", (item["id"], ids)
    )
    db.execute("UPDATE sw_feedback_blob SET feedback_id=%s WHERE id=ANY(%s::uuid[])", (item["id"], ids))

    if category == "artifacts":
        db.execute(
            """INSERT INTO sw_study_scan(id,digest,state,attempted_at)
               SELECT id,sha256,'pending','-infinity'::timestamptz FROM sw_feedback_blob
               WHERE feedback_id=%s AND media_type='application/zip' ON CONFLICT(id) DO NOTHING""",
            (item["id"],),
        )


@router.get("/{item_id}/blobs/{blob_id}")
def download(item_id: UUID, blob_id: UUID, p: User, preview: bool = False):
    with connect() as db:
        record(db, p, item_id)
        obj = db.execute(
            """SELECT b.filename,b.media_type,
                      CASE WHEN b.media_type <> 'application/zip'
                             OR (f.kind <> 'artifacts' AND s.id IS NULL)
                             OR (s.digest=b.sha256 AND s.state='clean') THEN b.payload END AS payload
               FROM sw_feedback_blob b JOIN sw_feedback f ON f.id=b.feedback_id
               LEFT JOIN sw_study_scan s ON s.id=b.id WHERE b.id=%s AND f.id=%s""",
            (blob_id, item_id),
        ).fetchone()
    if not obj:
        raise HTTPException(404)
    if obj["payload"] is None:
        raise HTTPException(409, "ZIP taraması onaylanmadı.")
    disposition = "inline" if preview and obj["media_type"].startswith("image/") else "attachment"
    return Response(
        bytes(obj["payload"]),
        media_type=obj["media_type"],
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(obj['filename'], safe='')}",
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("")
def listing(
    p: User,
    site_id: str | None = None,
    before: AwareDatetime | None = None,
    before_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
):
    site = at_site(p, site_id)
    if (before is None) != (before_id is None):
        raise HTTPException(422)
    with connect() as db:
        rows = db.execute(
            """SELECT f.*, u.display_name AS submitted_by,
               coalesce((SELECT s.owner FROM sw_ai_session s WHERE s.feedback_id=f.id OR EXISTS (SELECT 1 FROM sw_batch_item i WHERE i.session_id=s.id AND i.feedback_id=f.id) ORDER BY started_at DESC,id LIMIT 1), (SELECT d.subject FROM sw_module_fde d WHERE d.site_id=f.site_id AND d.module=f.module)) AS fde,
               coalesce((SELECT jsonb_agg(to_jsonb(c)) FROM
                 (SELECT currency,sum(cost)::text AS total FROM sw_ai_session WHERE feedback_id=f.id AND cost IS NOT NULL GROUP BY currency) c),'[]') AS costs,
               EXISTS(SELECT 1 FROM sw_ai_session s WHERE s.feedback_id=f.id AND cost IS NULL) AS cost_pending,
               (SELECT count(*) FROM sw_feedback_blob b WHERE b.feedback_id=f.id) AS attachment_count,
               coalesce((SELECT jsonb_agg(jsonb_build_object('at',e.at,'kind',e.kind,'status',e.status) ORDER BY e.at,e.id)
                   FROM sw_feedback_event e WHERE e.feedback_id=f.id AND e.kind IN ('status','snapshot','response','question','route')),'[]') AS events
               FROM sw_feedback f LEFT JOIN sw_user u ON u.subject=f.owner
               WHERE f.site_id=%s AND (f.owner=%s OR %s) AND (f.equipment_id IS NULL OR %s OR f.equipment_id=ANY(%s))
               AND (%s::timestamptz IS NULL OR (f.created_at,f.id)<(%s,%s))
               ORDER BY f.created_at DESC,f.id DESC LIMIT %s""",
            (
                site,
                p.subject,
                manager(p),
                p.equipment_ids is None,
                list(p.equipment_ids or []),
                before,
                before,
                before_id,
                limit + 1,
            ),
        ).fetchall()
    page = rows[:limit]
    for row in page:
        row.pop("create_hash")
        if (
            row["alarm_equipment"]
            and p.equipment_ids is not None
            and row["alarm_equipment"] not in p.equipment_ids
        ):
            row["alarm_id"] = row["alarm_equipment"] = None
    return {
        "items": page,
        "next": {"before": page[-1]["created_at"], "before_id": page[-1]["id"]}
        if len(rows) > limit
        else None,
    }


@router.get("/{item_id}")
def detail(item_id: UUID, p: User):
    with connect() as db:
        row = record(db, p, item_id)
        row.pop("create_hash")
        row["blobs"] = db.execute(
            """SELECT b.id,b.filename,b.media_type,b.size,b.sha256,
                      CASE WHEN b.media_type='application/zip' AND (%s OR s.id IS NOT NULL) THEN coalesce(s.state,'pending') END AS scan_state,
                      s.reason AS scan_reason,
                      (s.state='clean' AND c.active AND %s) IS TRUE AS card_available
               FROM sw_feedback_blob b LEFT JOIN sw_study_scan s ON s.id=b.id AND s.digest=b.sha256
               LEFT JOIN sw_study_card c ON c.id=s.id
               WHERE b.feedback_id=%s ORDER BY b.created_at,b.id""",
            (row["kind"] == "artifacts", row["kind"] == "artifacts", item_id),
        ).fetchall()
        row["messages"] = db.execute(
            """SELECT kind,actor,body,at FROM sw_feedback_event WHERE feedback_id=%s
            AND kind IN ('question','reply') ORDER BY at,id""",
            (item_id,),
        ).fetchall()
        return row


@router.post("", status_code=201)
def create(body: FeedbackInput, p: User):
    site = at_site(p, body.site_id)
    write_limit(p)
    ident = body.id or uuid4()
    digest = hashlib.sha256(body.model_dump_json(exclude={"id"}).encode()).hexdigest()
    with connect() as db:
        if body.equipment_id:
            allowed_asset(db, p, site, body.equipment_id)
        item = db.execute(
            """INSERT INTO sw_feedback(id,site_id,equipment_id,owner,title,description,kind,module,create_hash,target_hours)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce((SELECT target_hours FROM sw_feedback_policy WHERE site_id=%s),168))
               ON CONFLICT(id) DO NOTHING RETURNING *""",
            (
                ident,
                site,
                body.equipment_id,
                p.subject,
                body.title,
                body.description,
                body.kind,
                body.module,
                digest,
                site,
            ),
        ).fetchone()
        if not item:
            existing = record(db, p, ident)
            if (
                existing["owner"] != p.subject
                or existing["site_id"] != site
                or not secrets.compare_digest(existing["create_hash"] or "", digest)
            ):
                raise HTTPException(409)
            existing.pop("create_hash")
            return existing
        bind_blobs(db, p, item, body.blob_ids, body.kind)
        audit(db, p, site, "feedback", "create", {"id": str(ident)})
        item.pop("create_hash")
        return item


@router.put("/{item_id}")
def edit(item_id: UUID, body: Edit, p: User):
    with connect() as db:
        row = record(db, p, item_id, lock=True, edit=True)
        if row["content_revision"] != body.revision:
            raise HTTPException(409)
        bind_blobs(db, p, row, body.blob_ids, body.kind)
        out = db.execute(
            """UPDATE sw_feedback SET title=%s,description=%s,kind=%s,module=%s,updated_at=now(),
            content_revision=content_revision+1 WHERE id=%s RETURNING content_revision""",
            (body.title, body.description, body.kind, body.module, item_id),
        ).fetchone()
        audit(db, p, row["site_id"], "feedback", "edit", {"id": str(item_id)})
        return out


@router.delete("/{item_id}", status_code=204)
def remove(item_id: UUID, p: User):
    with connect() as db:
        row = record(db, p, item_id, lock=True, edit=True)
        # Finish accounting for in-flight inference before detaching its audit session.
        for run in db.execute(
            "SELECT session_id FROM sw_feedback_run WHERE feedback_id=%s ORDER BY session_id", (item_id,)
        ).fetchall():
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,2))", (str(run["session_id"]),))
        db.execute(
            """UPDATE sw_ai_session SET status='failed',finished_at=now()
            WHERE status='started' AND id IN (SELECT session_id FROM sw_feedback_run WHERE feedback_id=%s)""",
            (item_id,),
        )
        db.execute("UPDATE sw_ai_session SET feedback_id=NULL WHERE feedback_id=%s", (item_id,))
        db.execute("DELETE FROM sw_feedback WHERE id=%s", (item_id,))
        audit(db, p, row["site_id"], "feedback", "delete", {"id": str(item_id)})


class Change(BaseModel):
    status: Literal["accepted", "in_progress", "tested", "released", "rolled_back", "closed"]
    change_ref: str | None = Field(default=None, max_length=300)
    test_ref: str | None = Field(default=None, max_length=300)
    release_ref: str | None = Field(default=None, max_length=300)
    resolution: str | None = Field(default=None, max_length=2000)


@router.patch("/{item_id}")
def transition(item_id: UUID, body: Change, p: User):
    require_role(p, "admin", "fde")
    with connect() as db:
        old = record(db, p, item_id, lock=True)
        if body.status not in TRANSITIONS.get(old["status"], set()):
            raise HTTPException(409, "Geçersiz durum geçişi.")
        merged = {
            k: getattr(body, k) or old[k] for k in ("change_ref", "test_ref", "release_ref", "resolution")
        }
        if body.status == "tested" and not (merged["change_ref"] and merged["test_ref"]):
            raise HTTPException(422, "Değişiklik ve test kanıtı gerekli.")
        if body.status == "released" and not merged["release_ref"]:
            raise HTTPException(422, "Sürüm kaydı gerekli.")
        if body.status == "rolled_back" and not body.resolution:
            raise HTTPException(422, "Geri alma gerekçesi gerekli.")
        if body.status == "in_progress" and old["status"] in {"closed", "rolled_back", "tested"}:
            merged["test_ref"] = merged["release_ref"] = None
        row = db.execute(
            """UPDATE sw_feedback SET status=%s,change_ref=%s,test_ref=%s,release_ref=%s,
            resolution=%s,updated_at=now() WHERE id=%s RETURNING *""",
            (body.status, *merged.values(), item_id),
        ).fetchone()
        audit(db, p, old["site_id"], "feedback", body.status, {"id": str(item_id)})
        row.pop("create_hash")
        return row


class Message(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    kind: Literal["question", "reply"]


@router.post("/{item_id}/messages", status_code=201)
def message(item_id: UUID, body: Message, p: User):
    write_limit(p)
    with connect() as db:
        row = record(db, p, item_id, lock=True)
        if body.kind == "question":
            require_role(p, "admin")
        elif row["owner"] != p.subject:
            raise HTTPException(403)
        return db.execute(
            """INSERT INTO sw_feedback_event(feedback_id,kind,actor,body) VALUES(%s,%s,%s,%s)
            RETURNING kind,actor,body,at""",
            (item_id, body.kind, p.subject, body.body),
        ).fetchone()


class Routing(BaseModel):
    alarm_id: UUID


@router.put("/{item_id}/alarm")
def route_alarm(item_id: UUID, body: Routing, p: User):
    require_role(p, "admin")
    with connect() as db:
        row = record(db, p, item_id, lock=True)
        alarm = db.execute(
            "SELECT equipment_id FROM alarms WHERE site_id=%s AND alarm_id=%s",
            (row["site_id"], body.alarm_id),
        ).fetchone()
        if not alarm:
            raise HTTPException(404)
        unit = alarm["equipment_id"]
        require_asset(p, row["site_id"], unit)
        if row["equipment_id"] and row["equipment_id"] != unit:
            raise HTTPException(422, "Seçilen alarm başka bir ekipmana ait.")
        if row["alarm_id"] != body.alarm_id:
            db.execute(
                "UPDATE sw_feedback SET alarm_id=%s,alarm_equipment=%s WHERE id=%s",
                (body.alarm_id, unit, item_id),
            )
            db.execute(
                "INSERT INTO sw_feedback_event(feedback_id,kind,actor) VALUES(%s,'route',%s)",
                (item_id, p.subject),
            )
            db.execute(
                """INSERT INTO sw_event_activity(site_id,equipment_id,alarm_id,actor,action,detail)
                VALUES(%s,%s,%s,%s,'feedback',%s)""",
                (row["site_id"], unit, body.alarm_id, p.subject, str(item_id)),
            )
        return {"alarm_id": body.alarm_id, "equipment_id": unit}

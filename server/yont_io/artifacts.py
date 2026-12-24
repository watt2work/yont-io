import base64
import binascii
import json
import secrets
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .auth import (
    Principal,
    current_subject,
    fingerprint,
    get_principal,
    require_asset,
    require_role,
    require_site,
)
from .config import settings
from .db import connect
from .domain.historian import EFFECTIVE, of_series
from .workspace import allowed_asset, at_site, audit

router = APIRouter()
viewer = APIRouter()
COLUMNS = "id,site_id,author,title,description,version,equipment_ids,digest,status,reviewed_by,created_at,runtime_digest,(source_python IS NOT NULL) AS has_python"


class ArtifactDraft(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(max_length=2000)
    version: str = Field(min_length=1, max_length=60)
    source_html: str = Field(min_length=1, max_length=250000)
    source_python: str | None = Field(default=None, min_length=1, max_length=120000)
    runtime_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    site_id: str
    equipment_ids: list[str] = Field(min_length=1, max_length=30)


class Review(BaseModel):
    decision: Literal["publish", "withdraw"]
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    signature: str | None = Field(default=None, max_length=500)


def digest_of(data):
    keys = ("title", "description", "version", "source_html", "site_id", "equipment_ids")
    if data.get("source_python") is not None:
        keys += ("source_python",)
    if data.get("runtime_digest"):
        keys += ("runtime_digest",)
    return fingerprint(
        json.dumps({k: data[k] for k in keys}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )


def verify(digest, signature):
    if not settings.signing_public_key_path:
        raise HTTPException(503, "Yayın doğrulama anahtarı yapılandırılmadı.")
    key = serialization.load_pem_public_key(Path(settings.signing_public_key_path).read_bytes())
    try:
        key.verify(base64.b64decode(signature, validate=True), bytes.fromhex(digest))
    except (InvalidSignature, TypeError, ValueError, binascii.Error) as e:
        raise HTTPException(422, "Paket imzası doğrulanamadı.") from e


def checked(db, p, ident, lock=False):
    row = db.execute(
        "SELECT * FROM sw_artifact WHERE id=%s" + (" FOR UPDATE" if lock else ""), (ident,)
    ).fetchone()
    if not row:
        raise HTTPException(404)
    require_site(p, row["site_id"])
    for asset in row["equipment_ids"]:
        require_asset(p, row["site_id"], asset)
    if row["status"] != "published" and row["author"] != p.subject and "fde" not in p.roles:
        raise HTTPException(404)
    return row


@router.get("/artifacts")
def listing(site_id: str | None = None, p: Principal = Depends(get_principal)):
    site = at_site(p, site_id)
    with connect() as db:
        rows = db.execute(
            f"""SELECT {COLUMNS} FROM sw_artifact WHERE site_id=%s AND
               (status='published' OR author=%s OR %s) AND (%s OR equipment_ids<@%s::text[])
               ORDER BY created_at DESC LIMIT 200""",
            (site, p.subject, "fde" in p.roles, p.equipment_ids is None, list(p.equipment_ids or [])),
        ).fetchall()
    return {"artifacts": rows}


@router.post("/artifacts", status_code=201)
def create(body: ArtifactDraft, p: Principal = Depends(get_principal)):
    require_role(p, "author", "fde")
    site = at_site(p, body.site_id)
    if body.runtime_digest and not body.source_python:
        raise HTTPException(422, "Python çalışma ortamı için Python işlevi gerekli.")
    data = body.model_dump()
    data["equipment_ids"] = sorted(set(data["equipment_ids"]))
    try:
        with connect() as db:
            for asset in data["equipment_ids"]:
                allowed_asset(db, p, site, asset)
            row = db.execute(
                f"""INSERT INTO sw_artifact(id,site_id,author,title,description,version,source_html,equipment_ids,digest,source_python,runtime_digest)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {COLUMNS}""",
                (
                    uuid4(),
                    site,
                    p.subject,
                    body.title,
                    body.description,
                    body.version,
                    body.source_html,
                    data["equipment_ids"],
                    digest_of(data),
                    body.source_python,
                    body.runtime_digest,
                ),
            ).fetchone()
            audit(db, p, site, "artifacts", "draft", {"digest": row["digest"]})
    except UniqueViolation as e:
        raise HTTPException(409, "Bu ad ve sürüm zaten kaydedildi.") from e
    return row


@router.post("/artifacts/{ident}/review")
def review(ident: UUID, body: Review, p: Principal = Depends(get_principal)):
    require_role(p, "fde")
    with connect() as db:
        row = checked(db, p, ident, True)
        if row["digest"] != body.digest or digest_of(row) != body.digest:
            raise HTTPException(409, "İncelenen içerik değişti.")
        if body.decision == "withdraw":
            status, signature = "withdrawn", None
        else:
            signature = body.signature
            if not signature and settings.mode == "pilot" and settings.signing_key_path:
                # A real installation receives the detached signature from its separate release job.
                key = serialization.load_pem_private_key(
                    Path(settings.signing_key_path).read_bytes(), password=None
                )
                signature = base64.b64encode(key.sign(bytes.fromhex(body.digest))).decode()
            if not signature:
                raise HTTPException(422, "Yayın işinin imzası gerekli.")
            verify(body.digest, signature)
            status = "published"
        updated = db.execute(
            f"UPDATE sw_artifact SET status=%s,signature=%s,reviewed_by=%s WHERE id=%s RETURNING {COLUMNS}",
            (status, signature, p.subject, ident),
        ).fetchone()
        db.execute("DELETE FROM sw_preview_ticket WHERE artifact_id=%s", (ident,))
        audit(db, p, row["site_id"], "artifacts", status, {"digest": body.digest})
    return updated


@router.get("/artifacts/{ident}/preview")
def preview(ident: UUID, p: Principal = Depends(get_principal)):
    if not settings.artifact_origin:
        raise HTTPException(503, "Ayrı artifact kökeni yapılandırılmadı.")
    with connect() as db:
        row = checked(db, p, ident)
        if row["status"] == "withdrawn":
            raise HTTPException(410)
        if row["status"] == "published":
            verify(row["digest"], row["signature"])
        ticket = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sw_preview_ticket WHERE expires_at<=now()")
        db.execute(
            """INSERT INTO sw_preview_ticket(token_hash,artifact_id,subject,digest,expires_at,platform)
               VALUES(%s,%s,%s,%s,now()+interval '45 seconds',%s)""",
            (fingerprint(ticket), ident, p.subject, row["digest"], bool(settings.identity_url)),
        )
    return RedirectResponse(
        settings.artifact_origin + "/artifact-view/" + ticket,
        status_code=303,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@viewer.get("/artifact-view/{ticket}", include_in_schema=False)
def rendered(ticket: str, request: Request):
    from urllib.parse import urlsplit

    if not settings.artifact_origin or request.url.hostname != urlsplit(settings.artifact_origin).hostname:
        raise HTTPException(404)
    with connect() as db:
        t = db.execute(
            "DELETE FROM sw_preview_ticket WHERE token_hash=%s AND expires_at>now() RETURNING *",
            (fingerprint(ticket),),
        ).fetchone()
        if not t:
            raise HTTPException(410)
        p = current_subject(db, t["subject"], t["platform"])
        row = checked(db, p, t["artifact_id"])
        if row["status"] == "withdrawn" or row["digest"] != t["digest"]:
            raise HTTPException(410)
        if row["status"] == "published":
            verify(row["digest"], row["signature"])
    policy = (
        "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors " + " ".join(settings.allowed_origins)
    )
    return HTMLResponse(
        row["source_html"],
        headers={
            "Content-Security-Policy": policy,
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


class DataSelection(BaseModel):
    equipment_id: str = Field(min_length=1, max_length=120)
    signal: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=120, ge=1, le=900)


@router.post("/artifacts/{ident}/data")
def artifact_data(ident: UUID, q: DataSelection, p: Principal = Depends(get_principal)):
    with connect() as db:
        return scoped_samples(db, ident, q, p)


def scoped_samples(db, ident, q, p):
    row = checked(db, p, ident)
    if row["status"] != "published":
        raise HTTPException(409, "Yayınlanmış sürüm gerekli.")
    verify(row["digest"], row["signature"])
    if q.equipment_id not in row["equipment_ids"]:
        raise HTTPException(403, "Paket veri kapsamı dışında.")
    allowed_asset(db, p, row["site_id"], q.equipment_id)
    samples = db.execute(
        f"""SELECT s.source,s.equipment_id,historian_record_id(n.stem,m.seq) AS record_id,m.revision,m.source_time,
                  s.signal,m.value,s.unit,m.quality FROM historian_series s
                  CROSS JOIN LATERAL {of_series(EFFECTIVE, "DESC", first="%(limit)s")} m
                  JOIN historian_names n ON n.id=m.name_id WHERE s.site_id=%(site)s AND s.equipment_id=%(equipment)s
                  AND (%(signal)s::text IS NULL OR s.signal=%(signal)s)
                  ORDER BY source_time DESC,source,record_id LIMIT %(limit)s""",
        {"site": row["site_id"], "equipment": q.equipment_id, "signal": q.signal, "limit": q.limit},
    ).fetchall()
    return {"digest": row["digest"], "samples": list(reversed(samples))}

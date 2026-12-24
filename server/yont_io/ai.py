import json
import time
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .auth import ROLES, Principal, get_principal, require_asset, require_role
from .config import settings
from .db import connect
from .domain.historian import EFFECTIVE, of_series
from .extensions import active_model, catalog_models
from .model_runtime import catalog, model, normalized
from .ratelimit import ai_quota
from .workspace import allowed_asset, at_site, audit

router = APIRouter(prefix="/ai")
Task = Literal["generate", "code", "embed"]


def endpoint(task):
    url = settings.llama_urls.get(task, "")
    loc = urlsplit(url)
    if loc.scheme == "https" or (loc.scheme == "http" and loc.hostname in {"127.0.0.1", "localhost", "::1"}):
        return url
    return None


def invoke(task, path, body, entry=None, *, loopback_url=None):
    url = loopback_url or endpoint(task)
    if loopback_url and urlsplit(url).hostname not in {"127.0.0.1","localhost","::1"}:
        raise HTTPException(503, "This request requires the site-local model service.")
    if not url:
        raise HTTPException(503, "İşletmenin yerel model hizmeti yapılandırılmadı.")
    try:
        resp = httpx.post(
            url + path, json={"model": (entry or model(task))["id"], **body}, timeout=120, trust_env=False
        )
        resp.raise_for_status()
        return resp.json()
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(503, "Yerel model hizmeti yanıt vermedi.") from e


def measured_invoke(p, site, module, task, path, body, entry=None, *, loopback_url=None):
    from .feedback_fde import tokens
    started = datetime.now(UTC)
    timer = time.monotonic()
    entry = entry or model(task)
    result = invoke(task,path,body,entry=entry,**({"loopback_url":loopback_url} if loopback_url else {}))
    elapsed = time.monotonic()-timer
    usage = result.get("usage")
    with connect() as db:
        db.execute("""INSERT INTO sw_model_call(site_id,owner,module,model,started_at,input_tokens,output_tokens,ai_seconds)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            (site,p.subject,module,entry["id"],started,tokens(usage,"prompt_tokens"),
             0 if task=="embed" else tokens(usage,"completion_tokens"),elapsed))
    return result


@router.get("/models")
def models(p: Principal = Depends(get_principal)):
    site = at_site(p, None)
    with connect() as db:
        extra = catalog_models(db, site)
    active = {e["task"]: e["id"] for e in extra}
    return {
        "models": [
            {
                **{
                    k: m.get(k)
                    for k in ("id", "task", "revision", "sha256", "bytes", "dimensions", "license", "runner")
                },
                "configured": endpoint(m["task"]) is not None,
                "active": m["id"] == active.get(m["task"], model(m["task"])["id"]),
            }
            for m in [*catalog(), *extra]
        ]
    }


def embed(text, query=False, *, p, site):
    if query:
        text = "Instruct: Retrieve the relevant maintenance evidence for the equipment.\nQuery: " + text
    try:
        data = measured_invoke(p,site,"ai","embed", "/v1/embeddings", {"input": [text], "encoding_format": "float"})
        return normalized(data["data"][0]["embedding"], 1024)
    except (KeyError, IndexError, ValueError, TypeError) as e:
        raise HTTPException(502, "Geçersiz embedding yanıtı.") from e


def scope(db, p, site):
    for key, value in (
        ("site_id", site),
        ("roles", ",".join(sorted(p.roles))),
        ("all_equipment", "true" if p.equipment_ids is None else "false"),
        ("equipment", ",".join(p.equipment_ids or [])),
    ):
        db.execute("SELECT set_config(%s,%s,true)", ("yont_io." + key, value))


def vector_space(db):
    if not db.execute("SELECT to_regclass('sw_vector_1024') IS NOT NULL AS ok").fetchone()["ok"]:
        raise HTTPException(503, "pgvector içeren veri profili gerekli.")


def vector_value(v):
    return "[" + ",".join(str(x) for x in v) + "]"


class Document(BaseModel):
    id: UUID | None = None
    revision: int = Field(default=0, ge=0)
    site_id: str
    equipment_id: str
    title: str = Field(min_length=1, max_length=240)
    body: str = Field(min_length=1, max_length=8000)
    allowed_roles: list[str] = Field(default_factory=list, max_length=6)


@router.post("/documents", status_code=201)
def document(item: Document, p: Principal = Depends(get_principal)):
    require_role(p, "fde", "author")
    require_asset(p, item.site_id, item.equipment_id)
    if not set(item.allowed_roles) <= ROLES or (
        item.allowed_roles and not p.roles.intersection(item.allowed_roles)
    ):
        raise HTTPException(422, "Geçersiz belge rolü.")
    ident = item.id or uuid4()
    with connect() as db:
        scope(db, p, item.site_id)
        allowed_asset(db, p, item.site_id, item.equipment_id)
        vector_space(db)
        # Share the site generation lock with profile activation and concurrent edits.
        db.execute(
            "SELECT active_dimension FROM sw_index_profile WHERE site_id=%s FOR SHARE", (item.site_id,)
        )
        old = db.execute("SELECT * FROM sw_doc WHERE id=%s FOR UPDATE", (ident,)).fetchone()
        if item.id and (
            not old
            or old["site_id"] != item.site_id
            or (old["allowed_roles"] and not p.roles.intersection(old["allowed_roles"]))
        ):
            raise HTTPException(404)
        if old:
            require_asset(p, old["site_id"], old["equipment_id"])
        if (old["revision"] if old else 0) != item.revision:
            raise HTTPException(409, "Belge revizyonu değişti.")
        embedding = embed(item.body,p=p,site=item.site_id)
        rev = item.revision + 1
        db.execute(
            """INSERT INTO sw_doc(id,site_id,equipment_id,title,body,allowed_roles,revision)
              VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET
              equipment_id=EXCLUDED.equipment_id,title=EXCLUDED.title,body=EXCLUDED.body,
              allowed_roles=EXCLUDED.allowed_roles,revision=EXCLUDED.revision,changed_at=now()""",
            (ident, item.site_id, item.equipment_id, item.title, item.body, item.allowed_roles, rev),
        )
        db.execute(
            "INSERT INTO sw_doc_revision(id,revision,site_id,title,body,equipment_id,allowed_roles) VALUES(%s,%s,%s,%s,%s,%s,%s)",
            (ident, rev, item.site_id, item.title, item.body, item.equipment_id, item.allowed_roles),
        )
        for dim in (1024, 768):
            db.execute(
                f"""INSERT INTO sw_vector_{dim} VALUES(%s,%s,%s,%s::vector)
                          ON CONFLICT(doc_id) DO UPDATE SET revision=EXCLUDED.revision,model_digest=EXCLUDED.model_digest,vector=EXCLUDED.vector""",
                (ident, rev, model("embed")["sha256"], vector_value(normalized(embedding, dim))),
            )
        audit(db, p, item.site_id, "ai", "document", {"id": str(ident), "revision": rev})
    return {"id": ident, "revision": rev}


class Search(BaseModel):
    site_id: str
    equipment_id: str
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)


@router.post("/search")
def search(q: Search, p: Principal = Depends(get_principal)):
    require_asset(p, q.site_id, q.equipment_id)
    ai_quota(p)
    return find_documents(q, p)


def find_documents(q, p):
    with connect() as db:
        scope(db, p, q.site_id)
        allowed_asset(db, p, q.site_id, q.equipment_id)
        vector_space(db)
        dim = db.execute(
            "SELECT active_dimension FROM sw_index_profile WHERE site_id=%s", (q.site_id,)
        ).fetchone()["active_dimension"]
        v = vector_value(normalized(embed(q.query, query=True,p=p,site=q.site_id), dim))
        # Materializing the authorized corpus gives exact top-k even for selective ACLs.
        rows = db.execute(
            f"""WITH permitted AS MATERIALIZED (SELECT d.id,d.title,d.body,d.revision,v.vector FROM sw_doc d
                        JOIN sw_vector_{dim} v ON v.doc_id=d.id AND v.revision=d.revision WHERE d.site_id=%s
                        AND d.equipment_id=%s AND (cardinality(d.allowed_roles)=0 OR d.allowed_roles && %s::text[]))
                        SELECT id,title,revision,body, 1-(vector <=> %s::vector) AS score FROM permitted
                        ORDER BY score DESC,id LIMIT %s""",
            (q.site_id, q.equipment_id, list(p.roles), v, q.limit),
        ).fetchall()
    return {"results": rows, "dimension": dim, "model_revision": model("embed")["revision"]}


class Switch(BaseModel):
    site_id: str
    dimension: Literal[1024, 768]
    generation: int = Field(ge=1)


@router.post("/profiles/switch")
def switch(x: Switch, p: Principal = Depends(get_principal)):
    require_role(p, "fde")
    site = at_site(p, x.site_id)
    if p.equipment_ids is not None:
        raise HTTPException(403, "Tesis geneli geçiş yetkisi gerekli.")
    with connect() as db:
        scope(db, p, site)
        vector_space(db)
        old = db.execute("SELECT * FROM sw_index_profile WHERE site_id=%s FOR UPDATE", (site,)).fetchone()
        if old["generation"] != x.generation:
            raise HTTPException(409, "Profil nesli değişti.")
        # Revision history covers all documents at this site irrespective of the FDE's document-read grants.
        gap = db.execute(
            f"""WITH heads AS (SELECT id,max(revision) AS rev FROM sw_doc_revision WHERE site_id=%s GROUP BY id)
                   SELECT 1 FROM heads LEFT JOIN sw_vector_{x.dimension} v ON v.doc_id=heads.id
                   AND v.revision=heads.rev AND v.model_digest=%s WHERE v.doc_id IS NULL LIMIT 1""",
            (site, model("embed")["sha256"]),
        ).fetchone()
        if gap:
            raise HTTPException(409, "Belge vektörleri güncel değil.")
        row = db.execute(
            "UPDATE sw_index_profile SET active_dimension=%s,generation=generation+1 WHERE site_id=%s RETURNING *",
            (x.dimension, site),
        ).fetchone()
        audit(db, p, site, "ai", "switch", {"from": old["active_dimension"], "to": x.dimension})
    return row


class Ask(Search):
    task: Literal["generate", "code"] = "generate"
    language: Literal["tr", "en"] = "en"


@router.post("/ask")
def ask(q: Ask, request: Request, p: Principal = Depends(get_principal)):
    require_asset(p, q.site_id, q.equipment_id)
    ai_quota(p)
    if q.task == "code":
        require_role(p, "fde", "author")
    # Only current authorized document revisions and bounded equipment readings leave this API process.
    records = find_documents(q, p)["results"] if q.task == "generate" else []
    with connect() as db:
        allowed_asset(db, p, q.site_id, q.equipment_id)
        samples = (
            db.execute(
                f"""SELECT s.source,historian_record_id(n.stem,m.seq) AS record_id,m.revision,s.signal,m.value,s.unit,
               m.quality,m.source_time FROM historian_series s
               CROSS JOIN LATERAL {of_series(EFFECTIVE, "DESC", first="6")} m JOIN historian_names n ON n.id=m.name_id
               WHERE s.site_id=%s AND s.equipment_id=%s ORDER BY m.source_time DESC,s.signal LIMIT 6""",
                (q.site_id, q.equipment_id),
            ).fetchall()
            if q.task == "generate"
            else []
        )
    sources = [{"id": str(r["id"]), "revision": r["revision"], "type": "document"} for r in records]
    sources.extend(
        {"source": r["source"], "id": r["record_id"], "revision": r["revision"], "type": "measurement"}
        for r in samples
    )
    evidence = json.dumps({"documents": records, "measurements": samples}, ensure_ascii=False, default=str)
    instruction = (
        "Prepare a draft. Cite only supplied source IDs. Preserve units, time and uncertainty. "
        "For code return a draft for review. Language: " + q.language + "."
    )
    with connect() as db:
        selected = active_model(db, q.site_id, q.task) or model(q.task)
    res = measured_invoke(
        p,q.site_id,"ai",q.task,
        "/v1/chat/completions",
        {
            "messages": [
                {"role": "system", "content": instruction},
                {"role": "user", "content": q.query + "\nEvidence:\n" + evidence},
            ],
            "temperature": 0,
            "max_tokens": 512,
        },
        entry=selected,
    )
    try:
        answer = res["choices"][0]["message"]["content"]
    except (KeyError, TypeError, IndexError) as e:
        raise HTTPException(502, "Geçersiz model yanıtı.") from e
    fresh = get_principal(request)
    require_asset(fresh, q.site_id, q.equipment_id)
    if q.task == "code":
        require_role(fresh, "fde", "author")
    with connect() as db:
        scope(db, fresh, q.site_id)
        for record in records:
            visible = db.execute(
                """SELECT 1 FROM sw_doc WHERE id=%s AND revision=%s AND site_id=%s AND equipment_id=%s
                    AND (cardinality(allowed_roles)=0 OR allowed_roles && %s::text[])""",
                (record["id"], record["revision"], q.site_id, q.equipment_id, list(fresh.roles)),
            ).fetchone()
            if not visible:
                raise HTTPException(409, "Yanıt hazırlanırken belge kapsamı değişti.")
    return {
        "draft": answer,
        "sources": sources,
        "model_id": selected["id"],
        "model_revision": selected["revision"],
    }

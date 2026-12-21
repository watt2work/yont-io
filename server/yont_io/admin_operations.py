"""Site module database controls, blob inventory and scheduled maintenance."""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

from croniter import croniter
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .admin_access import full_admin
from .admin_billing import refresh_prices
from .admin_development import User
from .admin_price_sources import SourceError
from .config import settings
from .db import connect
from .workspace import MODULES, audit

IDLE_SECONDS = 10
router = APIRouter(prefix="/admin")
log = logging.getLogger(__name__)
JOBS = {"blob-cleanup": "15 2 * * *", "storage-inventory": "0 * * * *", "pricing-import": "0 3 * * *"}
PATH_MODULE = {
    "artifact-cards": "artifacts",
    "artifact-jobs": "artifacts",
    "hydro-cases": "artifacts",
    "hydro-monitor": "events",
    "cfb-monitor": "artifacts",
    "plant-card": "plants",
    "condition": "explorer",
    "notifications": "events",
    "artifact-view": "artifacts",
    "scenes": "plants",
}
SHARED = {
    "series": "trend",
    "kpis": "map",
    "assets": "plants",
    "dictionary": "explorer",
    "sources": "explorer",
}


# API areas that belong to no module and are never switched off with one. A prefix that is in none of
# MODULES, PATH_MODULE, SHARED or here is refused: a new area must be classified before it can be served.
UNGATED = frozenset({"activity", "admin", "extensions", "ingest", "integrations", "modules", "session", "worker", "santralpilot"})


def connection_modules(db, site):
    from .extensions import active_modules

    return sorted(set(active_modules(db, MODULES, site)) | {"ai"})


def check_connection(db, request, site, roles):
    path = request.url.path.removeprefix("/api/v1/").strip("/").split("/")
    prefix = path[0]
    declared = request.headers.get("X-YONT-IO-Module", "")
    required = set()
    if prefix in MODULES or prefix == "ai":
        required.add(prefix)
    elif path == ["cfb-monitor", "access"] or (path == ["cfb-monitor"] and declared == "events"):
        required.add("events")
    elif prefix in PATH_MODULE:
        required.add(PATH_MODULE[prefix])
    elif prefix == "activity" and len(path) > 1:
        required.add(path[1])
    elif prefix in SHARED:
        # Shared queries may serve multiple workspaces or installation management.
        if declared != "admin" or not set(roles).intersection({"admin", "fde"}):
            required.add(declared if declared in MODULES or declared == "ai" else SHARED[prefix])
    elif prefix not in UNGATED and path != ["openapi.json"]:
        raise HTTPException(404, "Bilinmeyen API alanı.")
    if declared and declared not in ("admin", "dashboard", "facilities") and (required or prefix in SHARED):
        required.add(declared)
    if required and not module_connections_enabled(db, site, required):
        raise HTTPException(503, "Modülün veritabanı bağlantısı yönetimden kapatıldı.")


def module_connections_enabled(db, site, modules):
    return db.execute(
        """SELECT 1 FROM sw_module_connection WHERE site_id=%s
           AND module=ANY(%s) AND NOT enabled LIMIT 1""",
        (site, sorted(modules)),
    ).fetchone() is None


class Switch(BaseModel):
    module: str | None = Field(default=None, max_length=80)
    enabled: bool


@router.get("/connections")
def connections(p: User):
    site = full_admin(p)
    with connect() as db:
        rows = {
            r["module"]: r["enabled"]
            for r in db.execute("SELECT module,enabled FROM sw_module_connection WHERE site_id=%s", (site,))
        }
        database = db.execute(
            "SELECT current_database() AS name,current_setting('server_version') AS version"
        ).fetchone()
        return {
            "database": database,
            "items": [{"module": m, "enabled": rows.get(m, True)} for m in connection_modules(db, site)],
        }


@router.put("/connections")
def switch(body: Switch, p: User):
    site = full_admin(p)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,8))", (site,))
        modules = connection_modules(db, site)
        if body.module and body.module not in modules:
            raise HTTPException(422)
        for m in [body.module] if body.module else modules:
            db.execute(
                """INSERT INTO sw_module_connection VALUES(%s,%s,%s) ON CONFLICT(site_id,module)
               DO UPDATE SET enabled=excluded.enabled""",
                (site, m, body.enabled),
            )
        audit(db, p, site, "connections", "change", body.model_dump())
    return body


OBJECTS = """FROM (
    SELECT b.id,b.filename,b.media_type,b.size,b.sha256,b.created_at,b.uploader,b.feedback_id,c.state AS scan,
        NULL::text AS equipment_id,CASE WHEN b.feedback_id IS NULL THEN 'staged' ELSE 'attachment' END AS kind
    FROM sw_feedback_blob b LEFT JOIN sw_study_scan c ON c.id=b.id WHERE b.site_id=%(s)s
    UNION ALL
    SELECT wave_id,equipment_id || '/' || axis || '/' || wave_id::text,'application/octet-stream',
        octet_length(data),sha256,window_start,source,NULL::uuid,NULL::text,equipment_id,'waveform'
    FROM condition_waves WHERE site_id=%(s)s
) AS object"""


@router.get("/storage")
def storage(
    p: User,
    q: str = "",
    page: Annotated[int, Query(ge=1)] = 1,
    kind: Literal["attachment", "staged", "waveform"] | None = None,
):
    site = full_admin(p)
    args = {"s": site, "q": q[:200], "kind": kind}
    where = (
        OBJECTS
        + """ WHERE (%(kind)s::text IS NULL OR kind=%(kind)s)
                AND (strpos(lower(filename),lower(%(q)s))>0 OR strpos(sha256,lower(%(q)s))>0)"""
    )
    with connect() as db:
        totals = db.execute("SELECT count(*) count,coalesce(sum(size),0) bytes " + where, args).fetchone()
        pages = max(1, (totals["count"] + 29) // 30)
        page = min(page, pages)
        rows = db.execute(
            "SELECT * " + where + " ORDER BY created_at DESC,id LIMIT 30 OFFSET %(offset)s",
            {**args, "offset": (page - 1) * 30},
        ).fetchall()
    return {"items": rows, **totals, "page": page, "pages": pages}


def next_run(expression):
    if len(expression.split()) != 5:
        raise HTTPException(422, "Beş alanlı UTC cron ifadesi gerekli.")
    try:
        return croniter(expression, datetime.now(UTC), max_years_between_matches=8).get_next(datetime)
    except (ValueError, KeyError, OverflowError) as exc:
        raise HTTPException(422, "Geçersiz cron ifadesi.") from exc


def install_jobs(db, site):
    for job, expr in JOBS.items():
        db.execute(
            """INSERT INTO sw_cron VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (site, job, True, expr, next_run(expr)),
        )
    # Adopt the provider-backed schedule on installations with the old file-only default.
    # Retain schedules and opt-outs explicitly saved by a facility administrator.
    db.execute(
        """UPDATE sw_cron c SET enabled=true WHERE site_id=%s AND job='pricing-import'
           AND NOT enabled AND expression=%s AND NOT EXISTS (
             SELECT 1 FROM sw_audit a WHERE a.site_id=c.site_id AND a.module='cron'
             AND a.action='schedule' AND a.detail->>'job'=c.job)""",
        (site, JOBS["pricing-import"]),
    )


class Schedule(BaseModel):
    expression: str = Field(min_length=5, max_length=80)
    enabled: bool


@router.get("/cron")
def schedules(p: User, page: Annotated[int, Query(ge=1)] = 1):
    site = full_admin(p)
    with connect() as db:
        items = db.execute("SELECT * FROM sw_cron WHERE site_id=%s ORDER BY job", (site,)).fetchall()
        count = db.execute("SELECT count(*) n FROM sw_cron_log WHERE site_id=%s", (site,)).fetchone()["n"]
        logs = db.execute(
            "SELECT * FROM sw_cron_log WHERE site_id=%s ORDER BY id DESC LIMIT 25 OFFSET %s",
            (site, (page - 1) * 25),
        ).fetchall()
    return {"items": items, "logs": logs, "page": page, "pages": max(1, (count + 24) // 25)}


@router.put("/cron/{job}")
def schedule(job: str, body: Schedule, p: User):
    site = full_admin(p)
    due = next_run(body.expression)
    with connect() as db:
        row = db.execute(
            """UPDATE sw_cron SET enabled=%s,expression=%s,next_at=%s WHERE site_id=%s AND job=%s
                          RETURNING *""",
            (body.enabled, body.expression, due, site, job),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        audit(db, p, site, "cron", "schedule", {"job": job, **body.model_dump()})
    return row


def run_job(db, site, job):
    row = db.execute(
        "INSERT INTO sw_cron_log(site_id,job,state) VALUES(%s,%s,'running') RETURNING id", (site, job)
    ).fetchone()
    try:
        with db.transaction():
            if job == "blob-cleanup":
                detail = str(
                    db.execute(
                        """DELETE FROM sw_feedback_blob WHERE site_id=%s AND feedback_id IS NULL
                    AND created_at<now()-interval '1 day'""",
                        (site,),
                    ).rowcount
                )
            elif job == "storage-inventory":
                size = db.execute(
                    "SELECT count(*) n,coalesce(sum(size),0) bytes " + OBJECTS,
                    {"s": site},
                ).fetchone()
                detail = f"{size['n']} objects · {size['bytes']} B"
            elif job == "pricing-import":
                detail = refresh_prices(db, site)
            else:
                raise ValueError("Unknown job")
        state = "completed"
    except Exception as exc:
        detail = str(exc) if isinstance(exc, SourceError) else type(exc).__name__
        state = "failed"
        log.warning("Maintenance job %s failed (%s)", job, type(exc).__name__, exc_info=True)
    return db.execute(
        "UPDATE sw_cron_log SET ended_at=clock_timestamp(),state=%s,detail=%s WHERE id=%s RETURNING *",
        (state, detail, row["id"]),
    ).fetchone()


@router.post("/cron/{job}/run")
def manual(job: Literal["blob-cleanup", "storage-inventory", "pricing-import"], p: User):
    site = full_admin(p)
    with connect() as db:
        db.execute("SELECT 1 FROM sw_cron WHERE site_id=%s AND job=%s FOR UPDATE", (site, job))
        result = run_job(db, site, job)
        audit(db, p, site, "cron", "run", {"job": job, "state": result["state"]})
        return result


def run_due():
    with connect() as db:
        row = db.execute(
            """SELECT * FROM sw_cron WHERE site_id=%s AND enabled AND next_at<=now()
                          ORDER BY next_at LIMIT 1 FOR UPDATE SKIP LOCKED""",
            (settings.site_id,),
        ).fetchone()
        if row:
            run_job(db, settings.site_id, row["job"])
            db.execute(
                "UPDATE sw_cron SET next_at=%s WHERE site_id=%s AND job=%s",
                (next_run(row["expression"]), settings.site_id, row["job"]),
            )


async def scheduler(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(run_due)
        except Exception:
            # A failing tick must never end the loop; the next tick retries.
            log.exception("Facility scheduler tick failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=IDLE_SECONDS)
        except TimeoutError:
            pass

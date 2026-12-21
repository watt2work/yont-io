import logging
import math
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field

from yont_io.auth import get_principal, require_asset, require_role
from yont_io.config import settings

from . import conditioning as conditions
from .conditioning import WorkerUnavailable
from .store import connect, lock_stream

log = logging.getLogger(__name__)
router = APIRouter(prefix="/condition")
session = Depends(get_principal)


class Scope(BaseModel):
    site_id: str
    equipment_id: str


class Process(Scope):
    source: str
    epoch: str
    through: AwareDatetime


class Training(Scope):
    method: Literal["pca", "logistic"]
    horizon_seconds: int = Field(300, ge=0, le=86400)
    epoch: str = "condition-training-v1"


class Decision(Scope):
    reason: str = Field(min_length=1, max_length=4000)
    signature: str | None = None


class Approval(Decision):
    role: Literal["maintenance", "fde"]


class Label(Scope):
    horizon_seconds: int = Field(300, ge=0, le=86400)
    label: Literal[0, 1]
    healthy: bool = False
    provenance: str = Field(min_length=1, max_length=4000)


def write(p, q, roles, operation, serialize=True):
    require_asset(p, q.site_id, q.equipment_id)
    require_role(p, *roles)
    try:
        with connect(settings.database_url) as db:
            if serialize:
                lock_stream(db, q.site_id, q.equipment_id)
            return operation(db)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (RuntimeError, TimeoutError) as exc:
        log.warning("Condition operation unavailable (%s)", type(exc).__name__, exc_info=True)
        message = str(exc) if isinstance(exc, WorkerUnavailable) else "Durum izleme hizmeti şu anda kullanılamıyor."
        raise HTTPException(503, message) from exc


@router.get("/overview")
def overview(site_id: str, equipment_id: str, p=session):
    require_asset(p, site_id, equipment_id)
    key = (site_id, equipment_id)
    with connect(settings.database_url) as db:

        def fetch(select):
            return db.execute(select, key).fetchall()

        where = " WHERE site_id=%s AND equipment_id=%s "
        return {
            "features": fetch(
                "SELECT feature_id,epoch,window_start,version,revision,input_digest,outputs,wave_id FROM condition_features"
                + where
                + "ORDER BY window_start DESC,revision DESC LIMIT 200"
            ),
            "models": fetch(
                """SELECT model_id,method,feature_version,sha256,metrics,state,trained_by,created_at,
                 (SELECT coalesce(jsonb_agg(jsonb_build_object('role',role_name,'subject',subject)), '[]'::jsonb) FROM condition_approvals a WHERE a.model_id=m.model_id) AS approvals FROM condition_models m"""
                + where
                + "ORDER BY created_at DESC LIMIT 50"
            ),
            "scores": fetch("SELECT * FROM condition_scores" + where + "ORDER BY created_at DESC LIMIT 200"),
            "rules": fetch("SELECT * FROM condition_rules" + where + "ORDER BY last_window DESC"),
            "waves": fetch(
                "SELECT wave_id,epoch,window_start,axis,unit,sample_rate,metadata,sha256 FROM condition_waves"
                + where
                + "ORDER BY window_start DESC LIMIT 100"
            ),
        }


@router.post("/replay")
def replay(q: Scope, p=session):
    if settings.mode != "pilot":
        raise HTTPException(403, "The synthetic replay requires the pilot installation")
    return write(
        p, q, ("maintenance", "fde", "admin"), lambda db: conditions.replay(db, q.site_id, q.equipment_id)
    )


@router.post("/process")
def process(q: Process, p=session):
    return write(
        p,
        q,
        ("maintenance", "fde", "admin"),
        lambda db: {
            "windows": conditions.process_windows(db, q.site_id, q.equipment_id, q.source, q.epoch, q.through)
        },
    )


@router.post("/train")
def train(q: Training, p=session):
    def run(db):
        model = conditions.train(
            db, q.site_id, q.equipment_id, q.method, q.horizon_seconds, q.epoch, p.subject
        )
        return {k: model[k] for k in ("model_id", "state", "method", "metrics", "sha256")}

    return write(p, q, ("maintenance", "fde", "admin"), run, serialize=False)


@router.post("/score")
def score(q: Scope, p=session):
    return write(
        p,
        q,
        ("maintenance", "fde", "admin"),
        lambda db: {"scored": conditions.score_jobs(db, q.site_id, q.equipment_id)},
        serialize=False,
    )


def get_model(db, q, mid):
    model = db.execute(
        "SELECT * FROM condition_models WHERE site_id=%s AND equipment_id=%s AND model_id=%s FOR UPDATE",
        (q.site_id, q.equipment_id, mid),
    ).fetchone()
    if not model:
        raise HTTPException(404, "Unknown model")
    return model


@router.post("/models/{mid}/approve")
def approve(mid: UUID, q: Approval, p=session):
    def run(db):
        conditions.approve(db, get_model(db, q, mid), q.role, p.subject, q.reason)
        return {"model_id": mid, "role": q.role, "subject": p.subject}

    return write(p, q, (q.role,), run)


@router.post("/models/{mid}/activate")
def activate(mid: UUID, q: Decision, p=session):
    return write(
        p,
        q,
        ("fde", "admin"),
        lambda db: conditions.activate(db, get_model(db, q, mid), p.subject, q.reason, q.signature),
    )


@router.post("/features/{fid}/labels")
def label(fid: UUID, q: Label, p=session):
    def record(db):
        if q.healthy and q.label:
            raise ValueError("Positive fault windows cannot be healthy")
        if not db.execute(
            "SELECT 1 FROM condition_features WHERE site_id=%s AND equipment_id=%s AND feature_id=%s",
            (q.site_id, q.equipment_id, fid),
        ).fetchone():
            raise HTTPException(404, "Unknown feature window")
        existing = db.execute(
            "SELECT coalesce(max(revision),0) AS revision FROM condition_labels WHERE feature_id=%s AND horizon_seconds=%s",
            (fid, q.horizon_seconds),
        ).fetchone()
        return db.execute(
            """INSERT INTO condition_labels(site_id,equipment_id,feature_id,horizon_seconds,revision,healthy,label,provenance,author)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                q.site_id,
                q.equipment_id,
                fid,
                q.horizon_seconds,
                existing["revision"] + 1,
                q.healthy,
                q.label,
                q.provenance,
                p.subject,
            ),
        ).fetchone()

    return write(p, q, ("maintenance",), record)


@router.get("/waves/{wave_id}/plot.svg")
def wave_plot(
    wave_id: UUID, site_id: str, equipment_id: str, p=session,
    theme: Literal["light", "dark"] = "dark", language: Literal["en", "tr"] = "en",
):
    require_asset(p, site_id, equipment_id)
    with connect(settings.database_url) as db:
        wave = db.execute(
            "SELECT * FROM condition_waves WHERE site_id=%s AND equipment_id=%s AND wave_id=%s",
            (site_id, equipment_id, wave_id),
        ).fetchone()
        if not wave:
            raise HTTPException(404, "Unknown waveform")
        samples = conditions.wave_input(wave)["samples"]
    # Render only numeric samples; labels are taken from the sampling contract.
    maximum = max(abs(x) for x in samples) or 1
    count = len(samples)
    step = max(1, math.ceil(count / 2048))
    points = " ".join(
        f"{20 + i * 760 / (count - 1):.2f},{80 - 60 * samples[i] / maximum:.2f}"
        for i in range(0, count, step)
    )
    background, ink, line, grid = (
        ("#101e34", "#edf3ff", "#3b82f6", "#91a5c5") if theme == "dark"
        else ("#ffffff", "#0b1426", "#3b82f6", "#607696")
    )
    rate = f'{wave["sample_rate"]:g}'
    duration = f'{count / wave["sample_rate"]:.2f}'
    title = f"Vibration waveform, {rate} Hz, {count} samples"
    if language == "tr":
        duration = duration.replace(".", ",")
        title = f'Titreşim dalgası, {rate.replace(".", ",")} Hz, {count} örnek'
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 165" role="img" lang="{language}">'
        f'<title>{title}</title><rect width="800" height="165" fill="{background}"/>'
        f'<path d="M20 80H780" stroke="{grid}"/><polyline points="{points}" fill="none" stroke="{line}" stroke-width="1.5"/>'
        f'<g fill="{ink}" font-size="14"><text x="20" y="155">0 s</text>'
        f'<text x="780" y="155" text-anchor="end">{duration} s</text></g></svg>'
    )
    return Response(
        content=svg, media_type="image/svg+xml", headers={"Content-Security-Policy": "default-src 'none'"}
    )


@router.get("/features/{fid}")
def feature(fid: UUID, site_id: str, equipment_id: str, p=session):
    require_asset(p, site_id, equipment_id)
    with connect(settings.database_url) as db:
        record = db.execute(
            "SELECT * FROM condition_features WHERE site_id=%s AND equipment_id=%s AND feature_id=%s",
            (site_id, equipment_id, fid),
        ).fetchone()
    if not record:
        raise HTTPException(404, "Unknown feature")
    return record

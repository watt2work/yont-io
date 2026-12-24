from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field, ValidationError

from yont_io.auth import (
    authorize_source_write,
    get_principal,
    get_source_principal,
    require_asset,
    require_role,
    require_site,
)
from yont_io.config import settings

from .actions import DomainError, request_action
from .batch import ingest_batch
from .condition_api import router as condition_router
from .dictionary import SENSOR_AT, dictionary_at, save_sensor, save_signal
from .historian import of_series
from .sources import reconcile
from .store import connect

router = APIRouter()
user_session = Depends(get_principal)
source_session = Depends(get_source_principal)
CHART_FIELDS = (
    "source", "source_time", "epoch", "record_id", "revision", "quality",
    "normalized_value", "normalized_unit", "withdrawn",
)


class SeriesQuery(BaseModel):
    site_id: str
    equipment_id: str
    signal: str | None = None
    source: str | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    known_at: AwareDatetime | None = None
    order: Literal["asc", "desc"] = "asc"
    history: bool = False
    projection: Literal["full", "chart"] = "full"
    limit: int = Field(default=1200, ge=1, le=10000)


@router.post("/series/query")
def series(q: SeriesQuery, p=user_session):
    require_asset(p, q.site_id, q.equipment_id)
    if q.start and q.end and q.start >= q.end:
        raise HTTPException(422, "Invalid UTC interval")
    params = {**q.model_dump(), "rows": q.limit + 1}
    tags = "".join(f" AND s.{col}=%({col})s" for col in ("source", "signal") if params[col] is not None)
    known = "received_at<=coalesce(%(known_at)s::timestamptz,now())"
    # Subqueries, not joins: the newest page then stops after a page of the index instead of reading the series.
    where = f"""(SELECT true FROM historian_ledger l
        WHERE (l.name_id,l.seq,l.revision)=(m.name_id,m.seq,m.revision) AND l.{known})"""
    if q.start is not None:
        where += " AND m.source_time>=%(start)s"
    if q.end is not None:
        where += " AND m.source_time<%(end)s"
    if not q.history:
        where += f""" AND NOT m.withdrawn AND NOT EXISTS (SELECT 1 FROM historian_ledger newer WHERE
            (newer.name_id,newer.seq)=(m.name_id,m.seq) AND newer.revision>m.revision AND newer.revision>1
            AND newer.{known} OFFSET 0)"""
    with connect(settings.database_url) as db:
        latest_page = q.order == "desc" or (q.start is None and q.end is None)
        time_order = "DESC" if latest_page else "ASC"
        # OFFSET 0 keeps the name and the receipt a lookup by key for each row of the page. The planner expects a
        # handful of rows here; as plain joins it scans every name for each of the thousands that do come.
        query = (
            f"""WITH page AS (SELECT s.site_id,s.source,s.epoch,historian_record_id(n.stem,m.seq) AS record_id,
               m.revision,s.equipment_id,s.signal,m.source_time,m.value,s.unit,m.quality,m.withdrawn,l.received_at
               FROM historian_series s CROSS JOIN LATERAL {of_series(where, time_order, first="%(rows)s")} m
               CROSS JOIN LATERAL (SELECT stem FROM historian_names WHERE id=m.name_id OFFSET 0) n
               CROSS JOIN LATERAL (SELECT received_at FROM historian_ledger
                WHERE (name_id,seq,revision)=(m.name_id,m.seq,m.revision) OFFSET 0) l
               WHERE s.site_id=%(site_id)s AND s.equipment_id=%(equipment_id)s{tags}
               ORDER BY source_time {time_order},source,signal,epoch,record_id,revision LIMIT %(rows)s)
               SELECT m.*,d.sensor_id,d.revision AS calibration_revision,d.document AS calibration_document,
               CASE WHEN d.scale IS NOT NULL AND d.unit=m.unit THEN m.value*d.scale+d.offset_value
                    WHEN m.unit='kW' THEN m.value/1000 ELSE m.value END AS normalized_value,
               CASE WHEN d.unit=m.unit THEN d.normalized_unit WHEN m.unit='kW' THEN 'MW' ELSE m.unit END normalized_unit
               FROM page m LEFT JOIN LATERAL ("""
            + SENSOR_AT.replace("%s", "%(known_at)s")
            + f""") d ON true
               ORDER BY m.source_time {time_order},m.source,m.signal,m.epoch,m.record_id,m.revision"""
        )
        rows = db.execute(query, params).fetchall()
    page = rows[: q.limit]
    if latest_page and q.order == "asc":
        page.sort(
            key=lambda r: (
                r["source_time"],
                r["source"],
                r["signal"],
                r["epoch"],
                r["record_id"],
                r["revision"],
            )
        )
    if q.projection == "chart":
        page = [{field: row[field] for field in CHART_FIELDS} for row in page]
    return {"samples": page, "truncated": len(rows) > q.limit}


@router.get("/events")
def events(site_id: str, equipment_id: str | None = None, p=user_session):
    require_site(p, site_id)
    with connect(settings.database_url) as db:
        if equipment_id:
            require_asset(p, site_id, equipment_id)
            rows = db.execute(
                "SELECT * FROM alarms WHERE site_id=%s AND equipment_id=%s ORDER BY opened_at DESC",
                (site_id, equipment_id),
            ).fetchall()
        elif p.equipment_ids is not None:
            rows = db.execute(
                "SELECT * FROM alarms WHERE site_id=%s AND equipment_id=ANY(%s) ORDER BY opened_at DESC",
                (site_id, list(p.equipment_ids)),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM alarms WHERE site_id=%s ORDER BY opened_at DESC", (site_id,)
            ).fetchall()
    return {"events": rows}


class HumanAction(BaseModel):
    site_id: str
    action_id: UUID
    action: Literal["comment", "acknowledge", "open_case", "handover", "accept_handover", "close_case"]
    details: dict[str, str] = Field(default_factory=dict)


@router.post("/events/{alarm_id}/actions")
def act(alarm_id: UUID, request: HumanAction, p=user_session):
    require_site(p, request.site_id)
    roles = (
        ("maintenance", "admin") if request.action == "close_case" else ("operator", "maintenance", "admin")
    )
    require_role(p, *roles)
    with connect(settings.database_url) as db:
        match = db.execute(
            "SELECT equipment_id FROM alarms WHERE site_id=%s AND alarm_id=%s", (request.site_id, alarm_id)
        ).fetchone()
        if not match:
            raise HTTPException(404, "Unknown alarm")
        require_asset(p, request.site_id, match["equipment_id"])
    try:
        return request_action(
            settings.database_url,
            settings.journal_url,
            request.site_id,
            alarm_id,
            request.action_id,
            request.action,
            request.details,
            p.subject,
        )
    except DomainError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


def get_stream(db, site_id, stream_id):
    stream = db.execute(
        "SELECT * FROM streams WHERE site_id=%s AND equipment_id=%s", (site_id, stream_id)
    ).fetchone()
    if not stream:
        raise HTTPException(404, "Unknown stream")
    return stream


@router.get("/events/streams/{stream_id}/checkpoint")
def checkpoint(stream_id: str, site_id: str, p=user_session):
    require_asset(p, site_id, stream_id)
    with connect(settings.database_url) as db:
        return get_stream(db, site_id, stream_id)


@router.get("/events/streams/{stream_id}/changes")
def changes(
    stream_id: str,
    site_id: str,
    generation: UUID,
    through: int = Query(ge=0),
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    p=user_session,
):
    require_asset(p, site_id, stream_id)
    with connect(settings.database_url) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        stream = get_stream(db, site_id, stream_id)
        if stream["generation"] != generation or through > stream["seq"] or after > through:
            raise HTTPException(409, "Stream checkpoint invalid. Fetch snapshot.")
        rows = db.execute(
            """SELECT * FROM event_changes WHERE site_id=%s AND equipment_id=%s AND generation=%s
            AND seq>%s AND seq<=%s ORDER BY seq LIMIT %s""",
            (site_id, stream_id, generation, after, through, limit),
        ).fetchall()
        if after < through and (not rows or rows[0]["seq"] != after + 1):
            raise HTTPException(410, "History expired. Fetch snapshot.")
    return {"changes": rows, "through": through, "next_after": rows[-1]["seq"] if rows else after}


@router.get("/events/streams/{stream_id}/snapshot")
def snapshot(stream_id: str, site_id: str, p=user_session):
    require_asset(p, site_id, stream_id)
    with connect(settings.database_url) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        stream = get_stream(db, site_id, stream_id)
        alarms = db.execute(
            "SELECT * FROM alarms WHERE site_id=%s AND equipment_id=%s ORDER BY opened_at",
            (site_id, stream_id),
        ).fetchall()
        cases = db.execute(
            """SELECT c.* FROM maintenance_cases c JOIN alarms a USING(alarm_id)
                    WHERE a.site_id=%s AND a.equipment_id=%s ORDER BY c.case_id""",
            (site_id, stream_id),
        ).fetchall()
    return {"checkpoint": stream, "events": alarms, "cases": cases}


class Measurement(BaseModel):
    model_config = {"extra": "forbid", "allow_inf_nan": False}
    site_id: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=200)
    equipment_id: str = Field(min_length=1, max_length=200)
    epoch: str = Field(min_length=1, max_length=200)
    record_id: str = Field(min_length=1, max_length=300)
    revision: int = Field(ge=1, le=2147483647)
    signal: str = Field(min_length=1, max_length=200)
    source_time: AwareDatetime
    value: float | None
    unit: str = Field(min_length=1, max_length=64)
    quality: str = Field(min_length=1, max_length=128)
    withdrawn: bool = False


class SnapshotManifest(BaseModel):
    site_id: str
    source: str
    epoch: str
    start: AwareDatetime
    end: AwareDatetime
    expected_count: int = Field(ge=0)
    expected_digest: str = Field(pattern="^[0-9a-f]{64}$")


@router.post("/ingest/measurements")
def ingest_measurements(payload: dict, source_principal=source_session):
    records = payload.get("records", [payload])
    if not isinstance(records, list) or not 1 <= len(records) <= 1000:
        raise HTTPException(422, "Batch must contain 1–1000 records")
    for record in records:
        try:
            checked = Measurement.model_validate(record)
        except ValidationError as exc:
            raise HTTPException(422, str(exc)) from exc
        if checked.site_id != source_principal.site_id or checked.source != source_principal.source_id:
            raise HTTPException(403, "Certificate binding differs from measurement")
    with connect(settings.database_url) as db:
        authorize_source_write(db, source_principal, {record["equipment_id"] for record in records})
        # HTTP recovery stays quiet. The isolated fleet simulator also uses this transport
        # for its current tick and explicitly separates that tick from catch-up batches.
        live_tick = settings.mode == "pilot" and settings.fleet_demo and payload.get("live_demo_tick") is True
        receipts = ingest_batch(db, records, historical=not live_tick)
    return {"receipts": receipts}


@router.post("/ingest/reconcile")
def reconcile_manifest(q: SnapshotManifest, sp=source_session):
    if q.site_id != sp.site_id or q.source != sp.source_id:
        raise HTTPException(403, "Certificate binding differs from source snapshot")
    if q.start >= q.end:
        raise HTTPException(422, "Invalid snapshot interval")
    with connect(settings.database_url) as db:
        authorize_source_write(db, sp)
        return reconcile(
            db, q.site_id, q.source, q.epoch, q.start, q.end, q.expected_count, q.expected_digest
        )


@router.get("/sources/quality")
def source_quality(site_id: str, p=user_session):
    require_site(p, site_id)
    require_role(p, "fde", "admin")
    if p.equipment_ids is not None:
        raise HTTPException(403, "Site-wide source inspection requires all-equipment access")
    with connect(settings.database_url) as db:
        sources = db.execute(
            """SELECT source,epoch,count(*) AS records,max(received_at) AS last_received
            FROM historian_ledger l JOIN historian_names n ON n.id=l.name_id
            WHERE site_id=%s GROUP BY source,epoch ORDER BY source,epoch""",
            (site_id,),
        ).fetchall()
        checks = db.execute(
            """SELECT DISTINCT ON(source,epoch) * FROM source_reconciliations
            WHERE site_id=%s ORDER BY source,epoch,checked_at DESC""",
            (site_id,),
        ).fetchall()
        conflicts = db.execute(
            """SELECT source,epoch,count(*) AS count FROM source_conflicts
            WHERE site_id=%s GROUP BY source,epoch""",
            (site_id,),
        ).fetchall()
    return {"sources": sources, "latest_checks": checks, "conflicts": conflicts}


@router.get("/dictionary")
def dictionary(
    site_id: str,
    equipment_id: str,
    at: AwareDatetime | None = None,
    known_at: AwareDatetime | None = None,
    p=user_session,
):
    require_asset(p, site_id, equipment_id)
    with connect(settings.database_url) as db:
        return dictionary_at(db, site_id, equipment_id, at, known_at)


class Calibration(BaseModel):
    model_config = {"allow_inf_nan": False}
    site_id: str
    equipment_id: str
    signal: str
    source: str
    assignment_id: str
    revision: int = Field(ge=1)
    sensor_id: str
    unit: str
    normalized_unit: str
    scale: float
    offset_value: float = 0
    document: str = Field(min_length=1)
    valid_from: AwareDatetime
    valid_until: AwareDatetime | None = None


@router.post("/dictionary/sensors")
def record_calibration(q: Calibration, p=user_session):
    require_role(p, "fde", "admin")
    require_asset(p, q.site_id, q.equipment_id)
    if q.valid_until is not None and q.valid_until <= q.valid_from:
        raise HTTPException(422, "Invalid validity interval")
    try:
        with connect(settings.database_url) as db:
            return save_sensor(
                db,
                q.site_id,
                q.equipment_id,
                q.signal,
                q.source,
                q.assignment_id,
                q.revision,
                q.model_dump(),
                p.subject,
            )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


class SignalDefinition(BaseModel):
    """What a signal means. The normal range describes healthy operation; alarm limits belong to rules."""

    model_config = {"allow_inf_nan": False, "extra": "forbid"}
    site_id: str
    equipment_id: str
    signal: str = Field(min_length=1)
    revision: int = Field(ge=1)
    kind: Literal["measured", "derived", "state"]
    unit: str = Field(min_length=1)
    description_tr: str = Field(min_length=1)
    description_en: str = Field(min_length=1)
    normal_low: float | None = None
    normal_high: float | None = None
    derivation: str | None = Field(default=None, min_length=1)
    states: dict[str, int] | None = None
    document: str = Field(min_length=1)
    valid_from: AwareDatetime
    valid_until: AwareDatetime | None = None


@router.post("/dictionary/signals")
def record_signal(q: SignalDefinition, p=user_session):
    require_role(p, "fde", "admin")
    require_asset(p, q.site_id, q.equipment_id)
    if q.valid_until is not None and q.valid_until <= q.valid_from:
        raise HTTPException(422, "Invalid validity interval")
    if q.normal_low is not None and q.normal_high is not None and q.normal_low > q.normal_high:
        raise HTTPException(422, "Normal range is inverted")
    if (q.kind == "derived") != (q.derivation is not None) or (q.kind == "state") != (q.states is not None):
        raise HTTPException(422, "Derived signals need a derivation and state signals need state codes")
    try:
        with connect(settings.database_url) as db:
            return save_signal(db, q.site_id, q.equipment_id, q.signal, q.revision, q.model_dump(), p.subject)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


class KpiQuery(BaseModel):
    site_id: str
    equipment_id: str
    source: str
    start: AwareDatetime
    end: AwareDatetime
    known_at: AwareDatetime | None = None


@router.post("/kpis/query")
def calculate_kpis(q: KpiQuery, p=user_session):
    """Integrate one independent source over its measured, quality-valid sample intervals."""
    from datetime import timedelta

    require_asset(p, q.site_id, q.equipment_id)
    duration = (q.end - q.start).total_seconds()
    if not 0 < duration <= 86400:
        raise HTTPException(422, "Select an interval of at most 24 hours")
    with connect(settings.database_url) as db:
        defs = {
            k["kpi_id"]: k for k in dictionary_at(db, q.site_id, q.equipment_id, q.start, q.known_at)["kpis"]
        }
        if not {"capacity_ratio", "generated_energy"} <= defs.keys():
            raise HTTPException(409, "KPI definition unavailable for this equipment and interval")
        sample_seconds = defs["generated_energy"]["parameters"]["sample_seconds"]
        capacity = defs["capacity_ratio"]["parameters"]["installed_capacity_mw"]
        result = db.execute(
            """WITH raw AS (
            SELECT m.* FROM historian_records m
            WHERE m.site_id=%s AND m.equipment_id=%s AND m.source=%s AND m.signal='active_power'
              AND m.source_time>=%s AND m.source_time<%s AND NOT m.withdrawn AND m.received_at<=coalesce(%s::timestamptz,now())
              AND NOT EXISTS(SELECT 1 FROM historian_ledger n WHERE (n.name_id,n.seq)=(m.name_id,m.seq)
                    AND n.revision>m.revision AND n.revision>1 AND n.received_at<=coalesce(%s::timestamptz,now()) OFFSET 0)
            ), points AS (
            SELECT m.source_time,CASE WHEN count(*)=1 AND bool_and(m.quality='good') THEN max(
                CASE WHEN d.unit=m.unit AND d.normalized_unit='MW' THEN m.value*d.scale+d.offset_value
                    WHEN m.unit='kW' THEN m.value/1000 WHEN m.unit='MW' THEN m.value END) END AS mw
            FROM raw m LEFT JOIN LATERAL ("""
            + SENSOR_AT
            + """) d ON true GROUP BY m.source_time
            ), spans AS (
            SELECT mw,source_time, greatest(0, extract(epoch FROM least(source_time+%s::interval,
                lead(source_time,1,%s) OVER (ORDER BY source_time),%s)-greatest(source_time,%s))) AS seconds
            FROM points
            ) SELECT sum(seconds) FILTER (WHERE mw IS NOT NULL)::float8 AS valid_seconds,
                sum(mw*seconds/3600)::float8 AS energy_mwh,
                (array_agg(mw ORDER BY source_time DESC))[1] AS latest_mw FROM spans""",
            (
                q.site_id,
                q.equipment_id,
                q.source,
                q.start - timedelta(seconds=sample_seconds),
                q.end,
                q.known_at,
                q.known_at,
                q.known_at,
                timedelta(seconds=sample_seconds),
                q.end,
                q.end,
                q.start,
            ),
        ).fetchone()
    valid = result["valid_seconds"] or 0
    return {
        "site_id": q.site_id,
        "equipment_id": q.equipment_id,
        "source": q.source,
        "start": q.start,
        "end": q.end,
        "valid_seconds": valid,
        "missing_seconds": duration - valid,
        "coverage": valid / duration,
        "generated_energy": {
            "value": result["energy_mwh"],
            "unit": "MWh",
            "revision": defs["generated_energy"]["revision"],
        },
        "capacity_ratio": {
            "value": None if result["latest_mw"] is None else result["latest_mw"] * 100 / capacity,
            "unit": "%",
            "revision": defs["capacity_ratio"]["revision"],
        },
    }


router.include_router(condition_router)


class WaveUpload(BaseModel):
    model_config = {"allow_inf_nan": False}
    site_id: str
    equipment_id: str
    source: str
    epoch: str
    window_start: AwareDatetime
    axis: Literal["radial-x"]
    unit: Literal["mm/s"]
    sample_rate: float = Field(gt=80, le=500000)
    samples: int = Field(ge=16, le=65536)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    data_base64: str = Field(max_length=699052)


@router.post("/ingest/waves")
def upload_wave(payload: WaveUpload, sp=source_session):
    import base64
    import binascii
    import hashlib

    from .conditioning import ingest_wave

    if (payload.site_id, payload.source) != (sp.site_id, sp.source_id):
        raise HTTPException(403, "Certificate binding differs from waveform")
    try:
        data = base64.b64decode(payload.data_base64, validate=True)
        if len(data) != payload.samples * 8 or hashlib.sha256(data).hexdigest() != payload.sha256:
            raise ValueError("Wave length or SHA-256 mismatch")
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(422, str(exc)) from exc
    with connect(settings.database_url) as db:
        authorize_source_write(db, sp, [payload.equipment_id])
        try:
            return ingest_wave(db, payload, data)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

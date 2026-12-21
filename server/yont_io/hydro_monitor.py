"""Populate and evaluate the isolated fleet demo's synthetic hydro historian channels."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from functools import cache

from psycopg.types.json import Jsonb

from .auth import SourcePrincipal, authorize_source_write
from .config import settings
from .db import dedicated
from .domain.batch import ingest_batch
from .domain.dictionary import save_sensor
from .domain.store import digest

SITE = "demo-hes"
EQUIPMENT = "generator-1"
ORIGINAL_SOURCE = "fleet-demo"
ORIGINAL_EPOCH = "demo-v1"
EXTENSION_SOURCE = "synthetic-hydro-extension"
EXTENSION_EPOCH = "hydro-monitor-synthetic-v1"
PROVENANCE = "synthetic/fleet-demo"
CASES = tuple(f"C{i:02}" for i in range(1, 18))
CADENCE_SECONDS = 15
WINDOW_SECONDS = 7 * CADENCE_SECONDS
REPLAY_SECONDS = 180
POLL_SECONDS = 5
TICKS_PER_STEP = 3
SCORE_RETENTION = timedelta(hours=1)
MODEL_RETENTION = timedelta(days=7)
LOCK = 820361451
log = logging.getLogger(__name__)


def configured():
    return settings.fleet_demo and settings.mode == "pilot" and settings.site_id == SITE


def installed_equipment(db):
    return db.execute(
        """SELECT equipment.id,equipment.name,equipment.kind FROM sw_asset equipment
           JOIN sw_asset site ON site.site_id=equipment.site_id AND site.id=site.site_id
           WHERE (equipment.site_id,equipment.id)=(%s,%s)
             AND equipment.kind='generator' AND equipment.technology='hydro'
             AND site.kind='site' AND site.technology='hydro'""",
        (SITE, EQUIPMENT),
    ).fetchone()


@cache
def channels():
    from .hydro_stream_models import channel_inventory

    return {row["tag"]: row for row in channel_inventory()}


def extension_channel(channel):
    return channel["source"] == EXTENSION_SOURCE


def install_tags(db):
    """Create only missing synthetic assignments. The seed never rewrites existing records."""
    extension = [row for row in channels().values() if extension_channel(row)]
    db.execute(
        """INSERT INTO sw_source(cn,site_id,source_id,equipment_ids) VALUES(%s,%s,%s,%s)
           ON CONFLICT(site_id,source_id) DO NOTHING""",
        (f"{SITE}.{EXTENSION_SOURCE}", SITE, EXTENSION_SOURCE, [EQUIPMENT]),
    )
    db.execute(
        """UPDATE sw_asset SET signals=signals || ARRAY(
              SELECT tag FROM unnest(%s::text[]) AS tag WHERE NOT tag=ANY(sw_asset.signals))
           WHERE (site_id,id)=(%s,%s)""",
        ([row["tag"] for row in extension], SITE, EQUIPMENT),
    )
    existing = {
        row["signal"]
        for row in db.execute(
            """SELECT DISTINCT signal FROM sensor_versions WHERE (site_id,equipment_id,source)=(%s,%s,%s)""",
            (SITE, EQUIPMENT, EXTENSION_SOURCE),
        )
    }
    for channel in extension:
        tag, sensor, unit = (channel[key] for key in ("tag", "sensor_id", "unit"))
        if tag in existing:
            continue
        spec = {
            "sensor_id": sensor, "unit": unit, "normalized_unit": unit, "scale": 1,
            "offset_value": 0, "document": f"{PROVENANCE}/hydro-monitor-v1/{sensor}",
            "valid_from": datetime(1970, 1, 1, tzinfo=UTC), "valid_until": None,
        }
        save_sensor(db, SITE, EQUIPMENT, tag, EXTENSION_SOURCE, sensor, 1, spec, PROVENANCE)


def window_readings(db, start, end):
    """Read canonical committed measurements from the historian, with source and meter identities."""
    return db.execute(
        """SELECT DISTINCT ON (m.source,m.signal,m.source_time)
                  m.signal AS tag,m.value,m.source_time AS timestamp,m.quality,m.unit,m.source
           FROM all_measurements m
           WHERE (m.site_id,m.equipment_id)=(%s,%s) AND m.source_time BETWEEN %s AND %s
             AND mod(extract(epoch FROM m.source_time),%s)=0
             AND (m.source,m.epoch) IN ((%s,%s),(%s,%s))
             AND m.signal=ANY(%s) AND NOT m.withdrawn
             AND NOT EXISTS (
                 SELECT 1 FROM source_records r
                 WHERE (r.site_id,r.source,r.epoch,r.record_id)=(m.site_id,m.source,m.epoch,m.record_id)
                   AND r.revision>m.revision
             )
           ORDER BY m.source,m.signal,m.source_time,m.revision DESC""",
        (SITE, EQUIPMENT, start, end, CADENCE_SECONDS, ORIGINAL_SOURCE, ORIGINAL_EPOCH,
         EXTENSION_SOURCE, EXTENSION_EPOCH, list(channels())),
    ).fetchall()


def add_extension_readings(db, at):
    from .hydro_stream_models import synthetic_readings

    readings = window_readings(db, at, at)
    base = {
        row["tag"]: row["value"]
        for row in readings
        if row["source"] == ORIGINAL_SOURCE and row["quality"] == "good" and row["value"] is not None
    }
    originals = {tag for tag, channel in channels().items() if not extension_channel(channel)}
    if not originals <= base.keys():
        return False
    stored = {row["tag"] for row in readings if row["source"] == EXTENSION_SOURCE}
    samples = synthetic_readings(at, site_key=SITE, cadence_seconds=CADENCE_SECONDS, existing=base)
    rows = [
        {
            "site_id": SITE, "equipment_id": EQUIPMENT, "source": EXTENSION_SOURCE,
            "epoch": EXTENSION_EPOCH, "record_id": f"{row['tag']}-{int(at.timestamp())}", "revision": 1,
            "signal": row["tag"], "source_time": at.isoformat(), "value": row["value"],
            "unit": row["unit"], "quality": row["quality"],
        }
        for row in samples
        if row["source"] == EXTENSION_SOURCE and row["tag"] not in stored
    ]
    if rows:
        authorize_source_write(db, SourcePrincipal(SITE, EXTENSION_SOURCE), [EQUIPMENT])
        receipts = ingest_batch(db, rows, historical=True)
        if any(entry["result"] not in ("accepted", "duplicate") for entry in receipts):
            raise RuntimeError("Synthetic hydro extension conflicted with historian records")
    return True


@cache
def model_packages():
    from .hydro_stream_models import reference_model

    return {case: reference_model(case, cadence_seconds=CADENCE_SECONDS) for case in CASES}


def install_models(db, models):
    for case, model in models.items():
        version = model["version"]
        db.execute(
            """UPDATE sw_hydro_monitor_model SET active=false
               WHERE (site_id,equipment_id,case_id)=(%s,%s,%s) AND active AND version<>%s""",
            (SITE, EQUIPMENT, case, version),
        )
        db.execute(
            """INSERT INTO sw_hydro_monitor_model(site_id,equipment_id,case_id,version,package,active)
               VALUES(%s,%s,%s,%s,%s,true)
               ON CONFLICT(site_id,equipment_id,case_id,version) DO UPDATE SET active=true
               WHERE NOT sw_hydro_monitor_model.active""",
            (SITE, EQUIPMENT, case, version, Jsonb(model)),
        )


def next_ticks(db, now, version):
    """Use the persisted model window as the restart cursor, with a bounded recent catch-up."""
    previous = db.execute(
        """SELECT max(window_end) AS last FROM sw_hydro_monitor_score
           WHERE (site_id,equipment_id,case_id,version)=(%s,%s,'C01',%s)""",
        (SITE, EQUIPMENT, version),
    ).fetchone()["last"]
    floor = now - timedelta(seconds=REPLAY_SECONDS)
    return [
        row["source_time"]
        for row in db.execute(
            """SELECT DISTINCT source_time FROM measurements
               WHERE (site_id,equipment_id,source,epoch,signal)=(%s,%s,%s,%s,'active_power')
                 AND source_time > %s AND source_time <= %s
                 AND mod(extract(epoch FROM source_time),%s)=0
               ORDER BY source_time LIMIT %s""",
            (SITE, EQUIPMENT, ORIGINAL_SOURCE, ORIGINAL_EPOCH, max(floor, previous or floor),
             now, CADENCE_SECONDS, TICKS_PER_STEP),
        )
    ]


def save_scores(db, end, models):
    from .hydro_stream_models import predict_case_window

    start = end - timedelta(seconds=WINDOW_SECONDS)
    readings = window_readings(db, start, end)
    evidence = digest(readings)
    params = [
        (
            SITE, EQUIPMENT, case, model["version"], start, end,
            Jsonb(predict_case_window(case, readings, model=model)), evidence,
        )
        for case, model in models.items()
    ]
    with db.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO sw_hydro_monitor_score(site_id,equipment_id,case_id,version,window_start,
                 window_end,result,input_sha256) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (site_id,equipment_id,case_id,version,window_end) DO NOTHING""",
            params,
        )


def prune(db, now):
    db.execute(
        "DELETE FROM sw_hydro_monitor_score WHERE (site_id,equipment_id)=(%s,%s) AND window_end<%s",
        (SITE, EQUIPMENT, now - SCORE_RETENTION),
    )
    db.execute(
        """DELETE FROM sw_hydro_monitor_model m WHERE (m.site_id,m.equipment_id)=(%s,%s)
           AND NOT m.active AND m.created_at<%s AND NOT EXISTS (
               SELECT 1 FROM sw_hydro_monitor_score s
               WHERE (s.site_id,s.equipment_id,s.case_id,s.version)=(m.site_id,m.equipment_id,m.case_id,m.version)
           )""",
        (SITE, EQUIPMENT, now - MODEL_RETENTION),
    )


class Monitor:
    def __init__(self):
        self.ready = False

    def step(self, now=None):
        if not configured():
            return 0
        models = model_packages()
        now = now or datetime.now(UTC)
        with dedicated() as db:
            db.autocommit = True
            if not db.execute("SELECT pg_try_advisory_lock(%s) AS acquired", (LOCK,)).fetchone()["acquired"]:
                return 0
            if not installed_equipment(db):
                return 0
            if not self.ready:
                with db.transaction():
                    install_tags(db)
                    install_models(db, models)
                self.ready = True
            ticks = next_ticks(db, now, models["C01"]["version"])
            for tick in ticks:
                # Commit inputs before reading them back. A restart resumes the same deterministic tick.
                with db.transaction():
                    applied = add_extension_readings(db, tick)
                if applied:
                    with db.transaction():
                        save_scores(db, tick, models)
            prune(db, now)
        return len(ticks)


async def run(stop):
    monitor = Monitor()
    while not stop.is_set():
        try:
            await asyncio.to_thread(monitor.step)
        except Exception:
            log.exception("Synthetic hydro monitor step failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
        except TimeoutError:
            pass

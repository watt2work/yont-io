"""Persist and score historian observations for the registered synthetic CFB simulator."""

import asyncio
import logging
import math
import os
from datetime import UTC, datetime, timedelta
from functools import cache

from psycopg.types.json import Jsonb

from .auth import SourcePrincipal, authorize_source_write
from .cfb_features import channel_inventory
from .cfb_synthetic import CADENCE_SECONDS, CASES, GENERATOR_VERSION, synthetic_frame
from .config import settings
from .db import dedicated
from .domain.batch import ingest_batch
from .domain.dictionary import save_sensor
from .domain.store import digest

SITE = "demo-termik"
EQUIPMENT = "cfb-sim-1"
SOURCE = "synthetic-cfb"
EPOCH = GENERATOR_VERSION
PROVENANCE = "synthetic/cfb"
SCOPE = (SITE, EQUIPMENT)
WINDOW_SECONDS = 7 * CADENCE_SECONDS
REPLAY_SECONDS = 180
POLL_SECONDS = 5
TICKS_PER_STEP = 3
SCORE_RETENTION = timedelta(hours=2)
LOCK = 820361452
log = logging.getLogger(__name__)


def configured():
    return (
        settings.fleet_demo and settings.mode == "pilot" and settings.site_id == SITE
        and os.getenv("YONT_IO_CFB_MONITOR_ENABLED") == "1"
    )


def installed_equipment(db):
    return db.execute(
        """SELECT equipment.id,equipment.name,equipment.kind FROM sw_asset equipment
           JOIN sw_asset site ON (site.site_id,site.id)=(equipment.site_id,equipment.site_id)
           JOIN sw_source source ON source.site_id=equipment.site_id AND source.source_id=%s
           WHERE (equipment.site_id,equipment.id)=(%s,%s)
             AND equipment.kind='simulator' AND equipment.technology='cfb'
             AND equipment.attributes @> '{"synthetic":true,"plants_model":"solid-fuel-cfb-v1"}'
             AND site.kind='site' AND source.active AND equipment.id=ANY(source.equipment_ids)""",
        (SOURCE, *SCOPE),
    ).fetchone()


@cache
def channels():
    return {row["tag"]: row for row in channel_inventory()}


def install_tags(db):
    """Register missing dictionary roles without changing independently stored assignments."""
    db.execute(
        """UPDATE sw_asset SET signals=signals || ARRAY(
               SELECT tag FROM unnest(%s::text[]) AS tag WHERE NOT tag=ANY(sw_asset.signals))
           WHERE (site_id,id)=(%s,%s) AND NOT signals @> %s::text[]""",
        (list(channels()), *SCOPE, list(channels())),
    )
    existing = {
        row["signal"] for row in db.execute(
            "SELECT DISTINCT signal FROM sensor_versions WHERE (site_id,equipment_id,source)=(%s,%s,%s)",
            (*SCOPE, SOURCE),
        )
    }
    for tag, channel in channels().items():
        if tag in existing:
            continue
        sensor, unit = channel["sensor_id"], channel["unit"]
        spec = {
            "sensor_id": sensor, "unit": unit, "normalized_unit": unit, "scale": 1,
            "offset_value": 0, "document": f"{PROVENANCE}/{EPOCH}/{sensor}",
            "valid_from": datetime(1970, 1, 1, tzinfo=UTC), "valid_until": None,
        }
        save_sensor(db, *SCOPE, tag, SOURCE, sensor, 1, spec, PROVENANCE)


def window_readings(db, start, end, tags=None, *, epoch=None):
    """Read the effective revision of each measurement within the requested replay epoch."""
    epoch = EPOCH if epoch is None else epoch
    return db.execute(
        """SELECT DISTINCT ON (m.signal,m.source_time)
                  m.site_id,m.equipment_id,m.signal AS tag,m.value,m.source_time AS timestamp,
                  m.quality,m.unit,m.source,m.record_id,m.revision
           FROM all_measurements m
           WHERE (m.site_id,m.equipment_id,m.source,m.epoch)=(%s,%s,%s,%s)
             AND m.signal=ANY(%s) AND m.source_time BETWEEN %s AND %s
             AND mod(extract(epoch FROM m.source_time),%s)=0
             AND NOT m.withdrawn AND NOT EXISTS (
                 SELECT 1 FROM source_records r
                 WHERE (r.site_id,r.source,r.epoch,r.record_id)=(m.site_id,m.source,m.epoch,m.record_id)
                   AND r.revision>m.revision
             )
           ORDER BY m.signal,m.source_time,m.revision DESC,m.record_id""",
        (*SCOPE, SOURCE, epoch, list(tags if tags is not None else channels()), start, end, CADENCE_SECONDS),
    ).fetchall()


def record_id(tag, stamp):
    return f"{tag}:{stamp}"


def append_frame(db, at):
    authorize_source_write(db, SourcePrincipal(SITE, SOURCE), [EQUIPMENT])
    stamp = int(at.timestamp())
    existing = {
        row["record_id"] for row in db.execute(
            "SELECT DISTINCT record_id FROM source_records WHERE (site_id,source,epoch)=(%s,%s,%s) AND record_id=ANY(%s)",
            (SITE, SOURCE, EPOCH, [record_id(tag, stamp) for tag in channels()]),
        )
    }
    if len(existing) == len(channels()):
        return
    values = synthetic_frame(stamp)
    rows = []
    for tag, channel in channels().items():
        identity = record_id(tag, stamp)
        if identity not in existing:
            value = values.get(tag)
            good = type(value) in (float, int) and math.isfinite(value)
            rows.append({
                "site_id": SITE, "equipment_id": EQUIPMENT, "source": SOURCE, "epoch": EPOCH,
                "record_id": identity, "revision": 1, "signal": tag, "source_time": at.isoformat(),
                "value": value if good else None, "quality": "good" if good else "bad", "unit": channel["unit"],
            })
    receipts = ingest_batch(db, rows, historical=True, evaluate_rules=False)
    if any(entry["result"] not in ("accepted", "duplicate") for entry in receipts):
        raise RuntimeError("Synthetic CFB frame conflicted with a historian receipt")


@cache
def model_packages():
    from .cfb_models import reference_model

    models = {case: reference_model(case) for case in CASES}
    if any(model_epoch(package) != EPOCH for package in models.values()):
        raise RuntimeError("CFB release packages do not match the installed replay generator")
    return models


def model_epoch(package):
    return package["dataset"]["version"]


def window_seconds(package):
    return (package["window"]["samples"] - 1) * package["window"]["cadence_seconds"]


def install_models(db, models):
    """Activate released packages transactionally and retain the prior versions for replay evidence."""
    rejected = [case_id for case_id, package in models.items() if package.get("eligible") is False]
    if rejected:
        raise RuntimeError(f"Ineligible CFB packages cannot be activated: {', '.join(rejected)}")
    for case_id, package in models.items():
        version = package["version"]
        db.execute(
            """INSERT INTO sw_cfb_monitor_model(site_id,equipment_id,case_id,version,package)
               VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (*SCOPE, case_id, version, Jsonb(package)),
        )
        stored = db.execute(
            """SELECT package FROM sw_cfb_monitor_model
               WHERE (site_id,equipment_id,case_id,version)=(%s,%s,%s,%s)""",
            (*SCOPE, case_id, version),
        ).fetchone()["package"]
        if stored != package:
            raise RuntimeError(f"Immutable CFB package mismatch for {case_id}/{version}")
        db.execute(
            """UPDATE sw_cfb_monitor_model SET active=false
               WHERE (site_id,equipment_id,case_id)=(%s,%s,%s) AND active AND version<>%s""",
            (*SCOPE, case_id, version),
        )
        db.execute(
            """UPDATE sw_cfb_monitor_model SET active=true
               WHERE (site_id,equipment_id,case_id,version)=(%s,%s,%s,%s) AND NOT active""",
            (*SCOPE, case_id, version),
        )


def next_ticks(db, now, models):
    """Restart on the earliest active package still missing a score inside the bounded replay period."""
    floor = int(now.timestamp()) // CADENCE_SECONDS * CADENCE_SECONDS - REPLAY_SECONDS
    cutoff = datetime.fromtimestamp(floor, UTC)
    rows = db.execute(
        """SELECT m.case_id,m.version,
                  (SELECT s.window_end FROM sw_cfb_monitor_score s
                   WHERE (s.site_id,s.equipment_id,s.case_id,s.version)=(m.site_id,m.equipment_id,m.case_id,m.version)
                   ORDER BY s.window_end DESC LIMIT 1) AS latest
           FROM sw_cfb_monitor_model m WHERE (m.site_id,m.equipment_id)=(%s,%s) AND m.active""",
        SCOPE,
    ).fetchall()
    if {row["case_id"]: row["version"] for row in rows} != {case: model["version"] for case, model in models.items()}:
        return []
    cursors = {row["case_id"]: max(cutoff, row["latest"] or cutoff) for row in rows}
    first = int(min(cursors.values()).timestamp()) + CADENCE_SECONDS
    stop = min(int(now.timestamp()) + 1, first + TICKS_PER_STEP * CADENCE_SECONDS)
    ticks = [datetime.fromtimestamp(stamp, UTC) for stamp in range(first, stop, CADENCE_SECONDS)]
    return [(tick, [case_id for case_id, cursor in cursors.items() if cursor < tick]) for tick in ticks]


def score_state(result):
    if result["status"] != "ok":
        return "insufficient"
    return "alarm" if result["anomaly"] else "normal"


def save_scores(db, end, due_models):
    from .cfb_models import predict_case_window

    longest = max(window_seconds(package) for package in due_models.values())
    required_tags = {}
    for package in due_models.values():
        required_tags.setdefault(model_epoch(package), set()).update(package["channels"])
    readings = {
        epoch: window_readings(db, end - timedelta(seconds=longest), end, tags, epoch=epoch)
        for epoch, tags in required_tags.items()
    }
    entries = []
    for case_id, package in due_models.items():
        start = end - timedelta(seconds=window_seconds(package))
        tags = set(package["channels"])
        evidence = [
            row for row in readings[model_epoch(package)] if row["tag"] in tags and row["timestamp"] >= start
        ]
        result = predict_case_window(case_id, evidence, model=package)
        entries.append((*SCOPE, case_id, package["version"], start, end, score_state(result), Jsonb(result), digest(evidence)))
    with db.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO sw_cfb_monitor_score(site_id,equipment_id,case_id,version,window_start,
                 window_end,state,result,input_sha256) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (site_id,equipment_id,case_id,version,window_end) DO NOTHING""",
            entries,
        )


class Monitor:
    def __init__(self):
        self.installed = False

    def step(self, now=None):
        if not configured():
            return 0
        now = now or datetime.now(UTC)
        with dedicated() as db:
            db.autocommit = True
            if not db.execute("SELECT pg_try_advisory_lock(%s) AS acquired", (LOCK,)).fetchone()["acquired"]:
                return 0
            if not installed_equipment(db):
                return 0
            models = model_packages()
            if not self.installed:
                with db.transaction():
                    authorize_source_write(db, SourcePrincipal(SITE, SOURCE), [EQUIPMENT])
                    install_tags(db)
                    install_models(db, models)
                self.installed = True
            ticks = next_ticks(db, now, models)
            for tick, cases in ticks:
                with db.transaction():
                    if not installed_equipment(db):
                        return 0
                    append_frame(db, tick)
                # A restart skips committed raw records and resumes missing scores from the cursor.
                with db.transaction():
                    authorize_source_write(db, SourcePrincipal(SITE, SOURCE), [EQUIPMENT])
                    save_scores(db, tick, {case: models[case] for case in cases})
            if ticks:
                db.execute(
                    "DELETE FROM sw_cfb_monitor_score WHERE (site_id,equipment_id)=(%s,%s) AND window_end<%s",
                    (*SCOPE, now - SCORE_RETENTION),
                )
        return len(ticks)


async def run(stop):
    monitor = Monitor()
    while not stop.is_set():
        try:
            await asyncio.to_thread(monitor.step)
        except Exception:
            log.exception("Synthetic CFB monitor step failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
        except TimeoutError:
            pass

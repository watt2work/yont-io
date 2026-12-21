"""Transactional historian and ordered equipment event streams."""

import hashlib
import json
import logging
import math
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..migrate import migrate


def connect(url):
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=4)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, default=str)


def digest(value):
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def identifier(*parts):
    return uuid5(NAMESPACE_URL, encoded(parts))


def lock_stream(db, site, equipment):
    db.execute(
        "INSERT INTO streams(site_id,equipment_id,generation,seq) VALUES (%s,%s,%s,0) ON CONFLICT DO NOTHING",
        (site, equipment, uuid4()),
    )
    return db.execute(
        "SELECT * FROM streams WHERE site_id=%s AND equipment_id=%s FOR UPDATE", (site, equipment)
    ).fetchone()


def transition(db, alarm, kind, payload, transition_id=None, publish=True):
    site, equipment = alarm["site_id"], alarm["equipment_id"]
    stream = db.execute(
        "UPDATE streams SET seq=seq+1 WHERE site_id=%s AND equipment_id=%s RETURNING *", (site, equipment)
    ).fetchone()
    case = None
    if alarm["case_id"]:
        case = db.execute("SELECT * FROM maintenance_cases WHERE case_id=%s", (alarm["case_id"],)).fetchone()
    projection = json.loads(encoded({"alarm": alarm, "case": case}))
    tid = transition_id or identifier("alarm-transition", str(alarm["alarm_id"]), kind, digest(payload))
    db.execute(
        """INSERT INTO event_changes(transition_id,site_id,equipment_id,generation,seq,alarm_id,
        revision,kind,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            tid,
            site,
            equipment,
            stream["generation"],
            stream["seq"],
            alarm["alarm_id"],
            alarm["revision"],
            kind,
            Jsonb({**payload, "projection": projection}),
        ),
    )
    if publish:
        db.execute(
            "INSERT INTO event_outbox(transition_id,site_id,equipment_id) VALUES (%s,%s,%s)",
            (tid, site, equipment),
        )


def evaluate(db, row, historical=False):
    from .explorer import evaluate_custom

    evaluate_custom(db, row, historical)
    if row["signal"] != "bearing_temperature" or row["withdrawn"]:
        return
    site, equipment, at = row["site_id"], row["equipment_id"], row["source_time"]
    quality = row["quality"] != "good" or row["value"] is None
    signal = "bearing_temperature.quality" if quality else row["signal"]
    candidates = db.execute(
        """SELECT * FROM alarms WHERE site_id=%s AND equipment_id=%s
        AND signal=%s AND NOT evidence ? 'explorer_rule_id' AND (closed_at IS NULL OR closed_at >= %s) ORDER BY opened_at LIMIT 1""",
        (site, equipment, signal, at),
    ).fetchone()
    evidence = {
        k: str(row[k])
        for k in ("source", "epoch", "record_id", "revision", "source_time", "quality", "value", "unit")
    }
    from .dictionary import SENSOR_AT

    calibration = db.execute(
        "WITH m(site_id,equipment_id,signal,source,source_time) AS (VALUES (%s::text,%s::text,%s::text,%s::text,%s::timestamptz)) SELECT d.* FROM m JOIN LATERAL ("
        + SENSOR_AT
        + ") d ON true",
        (site, equipment, row["signal"], row["source"], at, None),
    ).fetchone()
    measured = row["value"]
    if calibration and calibration["unit"] == row["unit"]:
        evidence["sensor_id"] = calibration["sensor_id"]
        evidence["calibration_revision"] = calibration["revision"]
        evidence["calibration_document"] = calibration["document"]
        if measured is not None:
            measured = measured * calibration["scale"] + calibration["offset_value"]
            evidence["normalized_value"] = measured
    evidence["rule"] = "sensor-quality-v1" if quality else "bearing-thermal-v1"
    if quality or measured >= 80:
        if candidates is None:
            aid = identifier(site, equipment, signal, row["source"], row["epoch"], row["record_id"])
            alarm = db.execute(
                """INSERT INTO alarms(alarm_id,site_id,equipment_id,signal,state,opened_at,evidence)
                VALUES (%s,%s,%s,%s,'open',%s,%s) RETURNING *""",
                (aid, site, equipment, signal, at, Jsonb(evidence)),
            ).fetchone()
            transition(db, alarm, "opened", evidence, publish=not historical)
        elif at < candidates["opened_at"]:
            evidence["previous_opened_at"] = candidates["opened_at"].isoformat()
            alarm = db.execute(
                "UPDATE alarms SET opened_at=%s, revision=revision+1 WHERE alarm_id=%s RETURNING *",
                (at, candidates["alarm_id"]),
            ).fetchone()
            transition(db, alarm, "corrected", evidence, publish=not historical)
    elif candidates and candidates["opened_at"] <= at and candidates["state"] == "open" and measured <= 75:
        normal(db, candidates, at, evidence, historical)
    if not quality:
        bad = db.execute(
            """SELECT * FROM alarms WHERE site_id=%s AND equipment_id=%s AND signal=%s
            AND NOT evidence ? 'explorer_rule_id' AND state='open' AND opened_at<=%s""",
            (site, equipment, "bearing_temperature.quality", at),
        ).fetchone()
        if bad:
            normal(db, bad, at, evidence, historical)


def normal(db, alarm, at, evidence, historical):
    alarm = db.execute(
        """UPDATE alarms SET state='normal',closed_at=%s,revision=revision+1
                        WHERE alarm_id=%s RETURNING *""",
        (at, alarm["alarm_id"]),
    ).fetchone()
    transition(db, alarm, "returned_to_normal", evidence, publish=not historical)


def ingest(db, row, historical=False):
    row = dict(row)
    hash_value = digest(row)
    timestamp = row["source_time"]
    if isinstance(timestamp, str):
        timestamp = datetime.fromisoformat(timestamp)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("source_time requires an offset")
    row["source_time"] = timestamp.astimezone(UTC)
    row.setdefault("withdrawn", False)
    if row["value"] is not None and not math.isfinite(row["value"]):
        raise ValueError("nonfinite value")
    from .sources import reopen_ranges

    db.execute(
        "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))",
        (encoded([row["site_id"], row["source"], row["epoch"]]),),
    )
    keys = tuple(row[k] for k in ("site_id", "source", "epoch", "record_id", "revision"))
    lock_stream(db, row["site_id"], row["equipment_id"])
    inserted = db.execute(
        """INSERT INTO source_records(site_id,source,epoch,record_id,revision,digest)
        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING digest""",
        (*keys, hash_value),
    ).fetchone()
    if inserted:
        db.execute("SELECT pg_advisory_xact_lock_shared(22876420)")
        frozen = db.execute(
            """SELECT 1 FROM archive_periods WHERE (%s>=period_start AND %s<period_end) OR EXISTS (
                           SELECT 1 FROM all_measurements m WHERE (m.site_id,m.source,m.epoch,m.record_id)=(%s,%s,%s,%s)
                           AND m.source_time>=period_start AND m.source_time<period_end)""",
            (timestamp, timestamp, *keys[:4]),
        ).fetchone()
        target = "measurement_corrections" if frozen else "measurements"
        db.execute(
            f"""INSERT INTO {target} VALUES (%(site_id)s,%(source)s,%(epoch)s,%(record_id)s,
            %(revision)s,%(equipment_id)s,%(signal)s,%(source_time)s,%(value)s,%(unit)s,%(quality)s,%(withdrawn)s)""",
            row,
        )
        newest = db.execute(
            """SELECT max(revision) AS rev FROM source_records
              WHERE (site_id,source,epoch,record_id)=(%s,%s,%s,%s)""",
            keys[:4],
        ).fetchone()
        db.execute(
            """INSERT INTO explorer_tags(site_id,equipment_id,source,name) VALUES (%s,%s,%s,%s)
               ON CONFLICT DO NOTHING""",
            (row["site_id"], row["equipment_id"], row["source"], row["signal"]),
        )
        if row["revision"] == newest["rev"]:
            evaluate(db, row, historical)
        from .conditioning import enqueue

        enqueue(db, [row], historical)
        result = "accepted"
    else:
        original = db.execute(
            """SELECT digest FROM source_records WHERE (site_id,source,epoch,record_id,revision)
                           =(%s,%s,%s,%s,%s)""",
            keys,
        ).fetchone()
        result = "duplicate" if original["digest"] == hash_value else "conflict"
        if result == "conflict":
            db.execute(
                "INSERT INTO source_conflicts VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (*keys, hash_value, Jsonb(json.loads(encoded(row)))),
            )
    db.execute(
        """INSERT INTO measurement_receipts VALUES (%s,%s,%s,%s,%s,%s,%s,true)
       ON CONFLICT(site_id,source,epoch,record_id,revision,digest) DO UPDATE SET pending=true""",
        (*keys, hash_value, result),
    )
    if result != "duplicate":
        reopen_ranges(db, row["site_id"], row["source"], [(row["epoch"], row["record_id"])])
    return {"result": result, "digest": hash_value}


def seed_demo(db, site):
    if not db.execute(
        "INSERT INTO domain_seeds VALUES (%s,'replay-v1') ON CONFLICT DO NOTHING RETURNING version", (site,)
    ).fetchone():
        return
    start = datetime(2026, 11, 26, 10, tzinfo=UTC)
    for second in range(120):
        for source, signal, value, unit in [
            ("pg-report", "active_power", 48.0, "MW"),
            ("opcua-report", "active_power", 48000.0, "kW"),
            ("pg-report", "bearing_temperature", round(69 + max(0, second - 45) * 0.23, 2), "°C"),
        ]:
            bad = signal == "bearing_temperature" and 28 <= second < 32
            ingest(
                db,
                {
                    "site_id": site,
                    "equipment_id": "generator-1",
                    "source": source,
                    "signal": signal,
                    "epoch": "synthetic-v1",
                    "record_id": f"{signal}-{second}",
                    "revision": 1,
                    "source_time": start + timedelta(seconds=second),
                    "value": None if bad else value,
                    "unit": unit,
                    "quality": "bad" if bad else "good",
                },
                historical=True,
            )


def initialize(database_url, journal_url, site_id, seed=False):
    with connect(database_url) as db:
        db.execute("SELECT pg_advisory_xact_lock(22876419)")
        migrate(db, "domain")
        if db.execute("SELECT 1 FROM pg_extension WHERE extname='timescaledb'").fetchone():
            db.execute(
                "SELECT create_hypertable('measurements','source_time',if_not_exists=>TRUE,migrate_data=>TRUE)"
            )
            for table in ("condition_features", "condition_scores"):
                db.execute(
                    f"SELECT create_hypertable('{table}','window_start',if_not_exists=>TRUE,migrate_data=>TRUE)"
                )
        from .explorer import backfill

        if db.execute(
            "INSERT INTO domain_seeds VALUES (%s,'tag-catalog-v1') ON CONFLICT DO NOTHING RETURNING version",
            (site_id,),
        ).fetchone():
            db.execute(
                """INSERT INTO explorer_tags(site_id,equipment_id,source,name,created_at)
                   SELECT site_id,equipment_id,source,signal,min(first_seen) FROM (
                     SELECT site_id,equipment_id,source,signal,coalesce(min(received_at),min(source_time)) AS first_seen
                     FROM all_measurements LEFT JOIN source_records USING(site_id,source,epoch,record_id,revision)
                     WHERE site_id=%s GROUP BY 1,2,3,4
                     UNION ALL SELECT site_id,equipment_id,source,signal,min(recorded_at) FROM sensor_versions
                     WHERE site_id=%s GROUP BY 1,2,3,4
                   ) inventory GROUP BY 1,2,3,4 ORDER BY min(first_seen),1,2,3,4 ON CONFLICT DO NOTHING""",
                (site_id, site_id),
            )
        backfill(db, site_id)
        if seed:
            from .dictionary import seed_dictionary

            seed_dictionary(db, site_id)
            seed_demo(db, site_id)
    try:
        with connect(journal_url) as journal:
            ensure_journal(journal)
    except psycopg.OperationalError:
        logging.getLogger(__name__).warning(
            "Independent human journal unavailable; decisions will await confirmation"
        )


def ensure_journal(journal):
    if journal.execute("SELECT to_regclass('human_journal') AS relation").fetchone()["relation"]:
        return
    journal.execute("SELECT pg_advisory_xact_lock(22876419)")
    journal.execute("""CREATE TABLE IF NOT EXISTS human_journal(
            action_id uuid PRIMARY KEY,digest text NOT NULL,body jsonb NOT NULL,
            journal_seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,recorded_at timestamptz NOT NULL DEFAULT now())""")

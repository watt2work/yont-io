"""Versioned numerical condition monitoring. Rule decisions commit independently of model scoring."""

import hashlib
import json
import logging
import math
import os
import struct
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from ..config import settings
from .historian import EFFECTIVE
from .store import Jsonb, digest, encoded, identifier, lock_stream, transition

VERSION = "hes-bearing-5m-fft-v1"
RULE = "bearing-rise-v1"
STEP = timedelta(minutes=5)
SIZE = 300
ROOT = Path(__file__).resolve().parents[3]
WORKER = "yont-io-condition.exe" if os.name == "nt" else "yont-io-condition"
log = logging.getLogger(__name__)


class WorkerUnavailable(RuntimeError):
    """The numerical worker could not run; the message is safe to show to clients."""


class WorkerRejected(ValueError):
    """The numerical worker refused the input; the message is safe to show to clients."""


def cpu(command, data):
    configured = settings.condition_binary
    bins = (
        [Path(configured)]
        if configured
        else [ROOT / "analytics" / "target" / profile / WORKER for profile in ("release", "debug")]
    )
    binary = next((p for p in bins if p.is_file()), None)
    if not binary:
        log.error(
            "Condition worker binary not found in %s; build it with "
            "cargo build --locked --manifest-path analytics/Cargo.toml",
            [str(p) for p in bins],
        )
        raise WorkerUnavailable("Durum izleme çözümleyicisi şu anda kullanılamıyor.")
    try:
        task = subprocess.run(
            [str(binary), command], input=encoded(data), text=True, capture_output=True, timeout=90, check=False
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        log.exception("Condition worker %s did not run", command)
        raise WorkerUnavailable("Durum izleme çözümleyicisi şu anda kullanılamıyor.") from exc
    if task.returncode:
        log.error("Condition worker %s rejected its input: %s", command, task.stderr[-500:].strip())
        raise WorkerRejected("Durum izleme çözümleyicisi girdiyi işleyemedi.")
    return json.loads(task.stdout)


def enqueue(db, rows, historical):
    """What ingest leaves for the condition worker; nothing where none runs."""
    if settings.condition_queue:
        mark_windows(db, rows, historical)


def mark_windows(db, rows, historical):
    windows = set()
    changed = [r for r in rows if r["revision"] > 1]
    if changed:
        old = db.execute(
            """SELECT DISTINCT s.site_id,s.equipment_id,s.source,s.epoch,s.signal,l.source_time
            FROM unnest(%s::text[],%s::text[],%s::text[],%s::text[]) ids(site_id,source,epoch,record_id)
            JOIN historian_names n ON (n.site_id,n.source,n.epoch,n.stem)=
                (ids.site_id,ids.source,ids.epoch,historian_stem(ids.record_id))
            JOIN historian_ledger l ON (l.name_id,l.seq)=(n.id,historian_seq(ids.record_id))
            JOIN historian_series s ON s.id=l.series_id""",
            tuple([r[k] for r in changed] for k in ("site_id", "source", "epoch", "record_id")),
        ).fetchall()
        rows = [*rows, *old]
    for row in rows:
        if row["signal"] not in ("bearing_temperature", "active_power"):
            continue
        at = row["source_time"]
        if isinstance(at, str):
            at = datetime.fromisoformat(at)
        bucket = datetime.fromtimestamp(math.floor(at.timestamp() / SIZE) * SIZE, UTC)
        windows.add((row["site_id"], row["equipment_id"], row["source"], row["epoch"], bucket, historical))
    if windows:
        with db.cursor() as cur:
            cur.executemany(
                """INSERT INTO condition_dirty VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT
                (site_id,equipment_id,source,epoch,window_start) DO UPDATE SET historical=condition_dirty.historical AND excluded.historical""",
                sorted(windows),
            )


def put_wave(db, site, equipment, source, epoch, start, data, rate, axis="radial-x", unit="mm/s"):
    if (
        not 16 <= len(data) <= 65536
        or not all(map(math.isfinite, data))
        or not math.isfinite(rate)
        or rate <= 80
    ):
        raise ValueError("Unsupported wave or sample rate for the 8–40 Hz feature")
    raw = struct.pack(f"<{len(data)}d", *data)
    sha = hashlib.sha256(raw).hexdigest()
    wid = identifier("wave", site, equipment, source, epoch, start.isoformat(), sha)
    meta = {
        "samples": len(data),
        "encoding": "float64-le",
        "analysis_hz": [8, 40],
        "passband_hz": [1, min(100, rate / 2)],
        "duration_seconds": len(data) / rate,
    }
    db.execute(
        """INSERT INTO condition_waves VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(wave_id) DO NOTHING""",
        (wid, site, equipment, source, epoch, start, axis, unit, rate, Jsonb(meta), sha, raw),
    )
    return wid


def wave_input(wave):
    if not wave:
        return None
    if hashlib.sha256(wave["data"]).hexdigest() != wave["sha256"]:
        raise ValueError("Wave digest mismatch")
    return {
        "samples": list(struct.unpack(f"<{wave['metadata']['samples']}d", wave["data"])),
        "rate_hz": wave["sample_rate"],
        "analysis_hz": wave["metadata"]["analysis_hz"],
        "passband_hz": wave["metadata"]["passband_hz"],
    }


def signal_window(db, site, equipment, source, epoch, start):
    from .dictionary import SENSOR_AT

    rows = db.execute(
        """SELECT m.record_id,m.revision,m.signal,m.source_time,m.value,m.unit,m.quality,
        d.revision AS calibration_revision,d.sensor_id,d.scale,d.offset_value,d.normalized_unit,d.unit AS cal_unit
        FROM historian_records m LEFT JOIN LATERAL ("""
        + SENSOR_AT
        + f""") d ON true
        WHERE (m.site_id,m.equipment_id,m.source,m.epoch)=(%s,%s,%s,%s) AND m.signal=ANY(%s)
        AND m.source_time>=%s AND m.source_time<%s AND {EFFECTIVE}
        ORDER BY m.source_time,m.signal,m.record_id""",
        (None, site, equipment, source, epoch, ["bearing_temperature", "active_power"], start, start + STEP),
    ).fetchall()
    samples = {}
    refs = []
    seen = set()
    for r in rows:
        offset = (r["source_time"] - start).total_seconds()
        sec = int(offset)
        sample = samples.setdefault(sec, {"second": sec, "temperature": None, "power": None})
        field = "temperature" if r["signal"] == "bearing_temperature" else "power"
        key = (sec, field)
        value = r["value"]
        if r["quality"] != "good" or key in seen or sec != offset:
            value = None
        elif value is not None:
            if r["cal_unit"] == r["unit"]:
                value = value * r["scale"] + r["offset_value"]
            elif field == "power" and r["unit"] == "kW":
                value /= 1000
            elif r["unit"] != ("°C" if field == "temperature" else "MW"):
                value = None
        sample[field] = value
        seen.add(key)
        refs.append([r["record_id"], r["revision"], r["sensor_id"], r["calibration_revision"]])
    return list(samples.values()), refs


def persist_feature(db, site, equipment, source, epoch, start, samples, refs, wave, outputs):
    input_data = {
        "source": source,
        "epoch": epoch,
        "samples": samples,
        "measurements": refs,
        "wave_sha256": wave["sha256"] if wave else None,
    }
    sha = digest(input_data)
    prior = db.execute(
        """SELECT * FROM condition_features WHERE (site_id,equipment_id,source,epoch,version,window_start)
        =(%s,%s,%s,%s,%s,%s) ORDER BY revision DESC LIMIT 1""",
        (site, equipment, source, epoch, VERSION, start),
    ).fetchone()
    if prior and prior["input_digest"] == sha:
        return prior, False
    revision = (prior["revision"] if prior else 0) + 1
    fid = identifier("feature", site, equipment, source, epoch, str(start), VERSION, revision, sha)
    return db.execute(
        """INSERT INTO condition_features(feature_id,window_start,site_id,equipment_id,source,epoch,version,
        revision,input_digest,inputs,outputs,wave_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (
            fid,
            start,
            site,
            equipment,
            source,
            epoch,
            VERSION,
            revision,
            sha,
            Jsonb(input_data),
            Jsonb(outputs),
            wave["wave_id"] if wave else None,
        ),
    ).fetchone(), True


def decide(db, feature, policy, opened, returned, evidence, historical):
    site, equipment, source, epoch, at = (
        feature[k] for k in ("site_id", "equipment_id", "source", "epoch", "window_start")
    )
    key = (site, equipment, source, epoch, policy)
    state = db.execute(
        """SELECT * FROM condition_rules WHERE (site_id,equipment_id,source,epoch,policy)=(%s,%s,%s,%s,%s) FOR UPDATE""",
        key,
    ).fetchone()
    alarm_id = state["alarm_id"] if state else None
    if state and at <= state["last_window"]:
        db.execute(
            "INSERT INTO condition_reviews(feature_id,policy,reason) VALUES (%s,%s,'historical correction') ON CONFLICT DO NOTHING",
            (feature["feature_id"], policy),
        )
        return
    if opened and not alarm_id:
        alarm_id = identifier("condition-alarm", *key, str(at))
        alarm = db.execute(
            """INSERT INTO alarms(alarm_id,site_id,equipment_id,signal,state,opened_at,evidence)
            VALUES (%s,%s,%s,%s,'open',%s,%s) RETURNING *""",
            (alarm_id, site, equipment, policy, at + STEP, Jsonb(evidence)),
        ).fetchone()
        transition(db, alarm, "opened", evidence, publish=not historical)
    elif returned and alarm_id:
        alarm = db.execute(
            "UPDATE alarms SET state='normal',closed_at=%s,revision=revision+1 WHERE alarm_id=%s RETURNING *",
            (at + STEP, alarm_id),
        ).fetchone()
        transition(db, alarm, "returned_to_normal", evidence, publish=not historical)
        alarm_id = None
    db.execute(
        """INSERT INTO condition_rules VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(site_id,equipment_id,source,epoch,policy)
        DO UPDATE SET last_window=excluded.last_window,alarm_id=excluded.alarm_id""",
        (*key, at, alarm_id),
    )


def apply_rule(db, feature, historical):
    f = feature
    previous = db.execute(
        """SELECT feature_id,outputs FROM condition_features WHERE (site_id,equipment_id,source,epoch,version,window_start)
        =(%s,%s,%s,%s,%s,%s) ORDER BY revision DESC LIMIT 1""",
        (f["site_id"], f["equipment_id"], f["source"], f["epoch"], VERSION, f["window_start"] - STEP),
    ).fetchone()
    windows = [previous, f] if previous else [f]
    eligible = len(windows) == 2 and all(
        w["outputs"]["stable"] and w["outputs"]["coverage"] == 1 for w in windows
    )
    slopes = [w["outputs"]["slope_c_per_min"] for w in windows]
    evidence = {
        "rule": RULE,
        "feature_version": VERSION,
        "source": f["source"],
        "epoch": f["epoch"],
        "feature_ids": [str(w["feature_id"]) for w in windows],
        "slopes_c_per_min": slopes,
        "open_above": 0.5,
        "return_below": 0.15,
        "coverage": f["outputs"]["coverage"],
    }
    decide(
        db,
        f,
        RULE,
        eligible and all(v > 0.5 for v in slopes),
        eligible and all(v < 0.15 for v in slopes),
        evidence,
        historical,
    )


def queue_scores(db, f, historical):
    if f["outputs"]["vector"] is not None:
        db.execute(
            """INSERT INTO condition_score_jobs(feature_id,model_id,historical) SELECT %s,model_id,%s FROM condition_models
            WHERE site_id=%s AND equipment_id=%s AND state IN('shadow','active') ON CONFLICT DO NOTHING""",
            (f["feature_id"], historical, f["site_id"], f["equipment_id"]),
        )


def process_windows(db, site, equipment, source, epoch, through, limit=60):
    lock_stream(db, site, equipment)
    jobs = db.execute(
        """SELECT * FROM condition_dirty WHERE (site_id,equipment_id,source,epoch)=(%s,%s,%s,%s)
        AND window_start+interval '5 minutes'<=%s ORDER BY window_start LIMIT %s FOR UPDATE SKIP LOCKED""",
        (site, equipment, source, epoch, through, limit),
    ).fetchall()
    batch = []
    for job in jobs:
        start = job["window_start"]
        samples, refs = signal_window(db, site, equipment, source, epoch, start)
        wave = db.execute(
            """SELECT * FROM condition_waves WHERE (site_id,equipment_id,source,epoch,window_start)=(%s,%s,%s,%s,%s)
            ORDER BY wave_id LIMIT 1""",
            (site, equipment, source, epoch, start),
        ).fetchone()
        batch.append((job, samples, refs, wave))
    outputs = (
        cpu("features", [{"samples": samples, "wave": wave_input(wave)} for _, samples, _, wave in batch])
        if batch
        else []
    )
    for (job, samples, refs, wave), out in zip(batch, outputs, strict=True):
        feature, changed = persist_feature(
            db, site, equipment, source, epoch, job["window_start"], samples, refs, wave, out
        )
        if changed:
            apply_rule(db, feature, job["historical"])
            queue_scores(db, feature, job["historical"])
        db.execute(
            "DELETE FROM condition_dirty WHERE (site_id,equipment_id,source,epoch,window_start)=(%s,%s,%s,%s,%s)",
            (site, equipment, source, epoch, job["window_start"]),
        )
    return len(jobs)


def training_replay(db, site, equipment):
    """Reproducible test labels and frozen wave/sample inputs, independent of actual maintenance labels."""
    source, epoch = "pg-report", "condition-training-v1"
    begin = datetime(2026, 11, 23, 0, tzinfo=UTC)
    windows = []
    for i in range(80):
        label = int(i % 5 == 3)
        power = 46 + 2 * math.sin(i / 4)
        slope = 0.06 * math.cos(i / 2) + 0.33 * label
        t = 57 + 1.3 * math.sin(i / 4) + 2 * label
        amp = 0.6 + 0.15 * math.sin(i / 3) + 0.6 * label
        samples = [
            {"second": sec, "temperature": t + slope * sec / 60, "power": power} for sec in range(SIZE)
        ]
        data = [
            amp * math.sin(2 * math.pi * 16 * k / 256) + 0.08 * math.sin(2 * math.pi * 52 * k / 256)
            for k in range(512)
        ]
        at = begin + i * STEP
        wid = put_wave(db, site, equipment, source, epoch, at, data, 256)
        wave = db.execute("SELECT * FROM condition_waves WHERE wave_id=%s", (wid,)).fetchone()
        windows.append((at, samples, wave, label))
    outputs = cpu("features", [{"samples": s, "wave": wave_input(w)} for _, s, w, _ in windows])
    for (at, samples, wave, label), out in zip(windows, outputs, strict=True):
        f, _ = persist_feature(
            db, site, equipment, source, epoch, at, samples, ["synthetic-labeled-window-v1"], wave, out
        )
        db.execute(
            """INSERT INTO condition_labels(site_id,equipment_id,feature_id,horizon_seconds,revision,healthy,label,provenance,author)
            VALUES (%s,%s,%s,300,1,%s,%s,'synthetic-scenario-v1','synthetic-fixture') ON CONFLICT DO NOTHING""",
            (site, equipment, f["feature_id"], not label, label),
        )
    return len(windows)


def replay(db, site, equipment):
    from .batch import ingest_batch

    lock_stream(db, site, equipment)
    if not db.execute(
        "INSERT INTO domain_seeds VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING version",
        (site, "condition-v1/" + equipment),
    ).fetchone():
        return {"scenario": "condition-v1", "status": "already_loaded"}
    source, epoch = "pg-report", "condition-rule-v1"
    start = datetime(2026, 11, 25, 10, tzinfo=UTC)
    for idx in range(4):
        at = start + idx * STEP
        rows = []
        for sec in range(SIZE):
            total = idx * SIZE + sec
            for signal, value, unit in [
                ("bearing_temperature", 60 + min(total, 600) * 0.01, "°C"),
                ("active_power", 48.0, "MW"),
            ]:
                rows.append(
                    {
                        "site_id": site,
                        "equipment_id": equipment,
                        "source": source,
                        "epoch": epoch,
                        "record_id": f"{signal}-{total}",
                        "revision": 1,
                        "source_time": (at + timedelta(seconds=sec)).isoformat(),
                        "signal": signal,
                        "unit": unit,
                        "quality": "good",
                        "value": value,
                    }
                )
        ingest_batch(db, rows, historical=True)
        mark_windows(db, rows, historical=True)  # processed right below, also without a worker
        put_wave(
            db,
            site,
            equipment,
            source,
            epoch,
            at,
            [math.sin(2 * math.pi * 16 * k / 256) for k in range(512)],
            256,
        )
    complete = process_windows(db, site, equipment, source, epoch, start + 4 * STEP)
    return {
        "scenario": "condition-v1",
        "status": "loaded",
        "rule_windows": complete,
        "training_windows": training_replay(db, site, equipment),
    }


def train(db, site, equipment, method, horizon, epoch, actor):
    sql = """SELECT f.feature_id,f.window_start,f.input_digest,f.outputs,l.healthy,l.label,
        l.revision AS label_revision,l.provenance FROM (
        SELECT DISTINCT ON(window_start) * FROM condition_features WHERE site_id=%s AND equipment_id=%s
          AND epoch=%s AND version=%s ORDER BY window_start,revision DESC) f
        LEFT JOIN LATERAL (SELECT * FROM condition_labels WHERE feature_id=f.feature_id AND horizon_seconds=%s
          ORDER BY revision DESC LIMIT 1) l ON true
        WHERE f.outputs->'vector'<>'null'::jsonb ORDER BY f.window_start LIMIT 20001"""
    rows = db.execute(sql, (site, equipment, epoch, VERSION, horizon)).fetchall()
    examples = [
        {
            "at": int(r["window_start"].timestamp()),
            "x": r["outputs"]["vector"],
            "healthy": bool(r["healthy"]),
            "label": r["label"],
        }
        for r in rows
    ]
    outcome = cpu("train", {"method": method, "horizon_seconds": horizon, "rows": examples})
    artifact = outcome["model"]
    manifest = {
        "epoch": epoch,
        "feature_version": VERSION,
        "horizon_seconds": horizon,
        "rows": [
            [str(r["feature_id"]), r["input_digest"], r["label_revision"], r["provenance"]] for r in rows
        ],
    }
    model = db.execute(
        """INSERT INTO condition_models(model_id,site_id,equipment_id,method,feature_version,artifact,sha256,
         metrics,data_manifest,state,trained_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'shadow',%s) RETURNING *""",
        (
            uuid4(),
            site,
            equipment,
            method,
            VERSION,
            Jsonb(artifact),
            digest(artifact),
            Jsonb(outcome["metrics"]),
            Jsonb(manifest),
            actor,
        ),
    ).fetchone()
    for r in rows:
        if int(r["window_start"].timestamp()) >= outcome["metrics"]["test_first"]:
            db.execute(
                "INSERT INTO condition_score_jobs(feature_id,model_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                (r["feature_id"], model["model_id"]),
            )
    return model


def score_jobs(db, site, equipment, limit=100):
    # Multiple scoring workers serialize per equipment without taking the independent rule stream lock.
    if not db.execute(
        "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS got",
        (encoded(["score", site, equipment]),),
    ).fetchone()["got"]:
        return 0
    jobs = db.execute(
        """SELECT f.*,m.model_id,m.state,m.sha256,m.signature,m.artifact,m.method,j.historical
        FROM condition_score_jobs j JOIN condition_features f USING(feature_id) JOIN condition_models m USING(model_id)
        WHERE f.site_id=%s AND f.equipment_id=%s AND j.status='pending'
        ORDER BY f.window_start,m.model_id LIMIT %s FOR UPDATE OF j SKIP LOCKED""",
        (site, equipment, limit),
    ).fetchall()
    groups = {}
    for job in jobs:
        if job["state"] == "retired":
            db.execute(
                "UPDATE condition_score_jobs SET status='retired' WHERE model_id=%s AND feature_id=%s",
                (job["model_id"], job["feature_id"]),
            )
            continue
        groups.setdefault(job["model_id"], []).append(job)
    total = 0
    prepared = []
    for mid, group in groups.items():
        first = group[0]
        if digest(first["artifact"]) != first["sha256"]:
            raise ValueError("Model artifact checksum mismatch")
        if first["state"] == "active":
            from yont_io.artifacts import verify

            verify(first["sha256"], first["signature"])
        scores = cpu(
            "score", {"model": first["artifact"], "vectors": [j["outputs"]["vector"] for j in group]}
        )
        prepared.append((mid, group, scores))
    for mid, group, scores in prepared:
        if group[0]["state"] == "active":
            lock_stream(db, site, equipment)
            latest = db.execute("SELECT state FROM condition_models WHERE model_id=%s", (mid,)).fetchone()
            if latest["state"] != "active":
                for j in group:
                    db.execute(
                        "UPDATE condition_score_jobs SET status='retired' WHERE model_id=%s AND feature_id=%s",
                        (mid, j["feature_id"]),
                    )
                continue
        for j, result in zip(group, scores, strict=True):
            sid = identifier("score", str(mid), str(j["feature_id"]))
            evidence = {
                "score_id": str(sid),
                "model_id": str(mid),
                "model_sha256": j["sha256"],
                "feature_id": str(j["feature_id"]),
                "feature_version": VERSION,
                "score": result["value"],
                "threshold": j["artifact"]["threshold"],
                "contributions": dict(zip(j["artifact"]["names"], result["contributions"], strict=True)),
            }
            db.execute(
                """INSERT INTO condition_scores(score_id,window_start,site_id,equipment_id,model_id,feature_id,value,evidence,mode)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (
                    sid,
                    j["window_start"],
                    site,
                    equipment,
                    mid,
                    j["feature_id"],
                    result["value"],
                    Jsonb(evidence),
                    j["state"],
                ),
            )
            if j["state"] == "active":
                decide(
                    db,
                    j,
                    "model-" + j["method"],
                    result["alarm"],
                    not result["alarm"],
                    evidence,
                    j["historical"],
                )
            db.execute(
                "UPDATE condition_score_jobs SET status='complete' WHERE model_id=%s AND feature_id=%s",
                (mid, j["feature_id"]),
            )
            total += 1
    return total


def approve(db, model, role, actor, reason):
    if model["state"] != "shadow":
        raise ValueError("Only shadow models accept new approval")
    existing = db.execute(
        "SELECT * FROM condition_approvals WHERE model_id=%s", (model["model_id"],)
    ).fetchall()
    if any(r["subject"] == actor and r["role_name"] != role for r in existing):
        raise ValueError("The maintenance and FDE reviews require distinct signers")
    if not db.execute(
        "SELECT 1 FROM condition_scores WHERE model_id=%s AND mode='shadow' LIMIT 1", (model["model_id"],)
    ).fetchone():
        raise ValueError("Run the shadow evaluation before approval")
    db.execute(
        """INSERT INTO condition_approvals(model_id,role_name,subject,reason,sha256) VALUES (%s,%s,%s,%s,%s)
        ON CONFLICT(model_id,role_name) DO NOTHING""",
        (model["model_id"], role, actor, reason, model["sha256"]),
    )


def activate(db, model, actor, reason, signature=None):
    import base64

    from cryptography.hazmat.primitives import serialization

    from yont_io.artifacts import verify
    from yont_io.config import settings

    if model["state"] == "active":
        return {"model_id": model["model_id"], "state": "active"}
    approvals = db.execute(
        "SELECT * FROM condition_approvals WHERE model_id=%s AND sha256=%s",
        (model["model_id"], model["sha256"]),
    ).fetchall()
    if {a["role_name"] for a in approvals} != {"maintenance", "fde"}:
        raise ValueError("Maintenance and FDE approvals required")
    signature = signature or model["signature"]
    if not signature and settings.mode == "pilot" and settings.signing_key_path:
        key = serialization.load_pem_private_key(Path(settings.signing_key_path).read_bytes(), password=None)
        signature = base64.b64encode(key.sign(bytes.fromhex(model["sha256"]))).decode()
    if not signature or digest(model["artifact"]) != model["sha256"]:
        raise ValueError("An intact and signed model artifact is required")
    verify(model["sha256"], signature)
    site, equipment, method = (model[k] for k in ("site_id", "equipment_id", "method"))
    previous = db.execute(
        """UPDATE condition_models SET state='retired' WHERE site_id=%s AND equipment_id=%s AND method=%s
        AND state='active' RETURNING model_id""",
        (site, equipment, method),
    ).fetchone()
    db.execute(
        "UPDATE condition_models SET state='active',signature=%s WHERE model_id=%s",
        (signature, model["model_id"]),
    )
    db.execute(
        "INSERT INTO condition_releases(release_id,site_id,equipment_id,model_id,previous_id,subject,reason) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (
            uuid4(),
            site,
            equipment,
            model["model_id"],
            previous["model_id"] if previous else None,
            actor,
            reason,
        ),
    )
    return {
        "model_id": model["model_id"],
        "state": "active",
        "previous_id": previous["model_id"] if previous else None,
    }


def immutable_copy(root, sha, data):
    from tempfile import NamedTemporaryFile

    folder = Path(root).resolve() / sha[:2]
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    output = folder / (sha + ".f64le")
    if not output.exists():
        tmp = NamedTemporaryFile(dir=folder, delete=False)
        temporary = Path(tmp.name)
        try:
            # The handle is closed before the unlink below: Windows refuses to delete an open file.
            with tmp:
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            try:
                os.link(temporary, output)
            except FileExistsError:
                pass
        finally:
            temporary.unlink(missing_ok=True)
        if os.name != "nt":  # Windows cannot open a directory for fsync; the file itself was synced above.
            fd = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    if hashlib.sha256(output.read_bytes()).hexdigest() != sha:
        raise ValueError("Immutable waveform copy failed readback")
    return output


def ingest_wave(db, scope, data):
    samples = struct.unpack(f"<{scope.samples}d", data)
    at = scope.window_start.astimezone(UTC)
    if at.timestamp() % SIZE:
        raise ValueError("Wave must identify the aligned five-minute feature interval")
    lock_stream(db, scope.site_id, scope.equipment_id)
    existing = db.execute(
        """SELECT * FROM condition_waves WHERE (site_id,equipment_id,source,epoch,window_start,axis)
        =(%s,%s,%s,%s,%s,%s)""",
        (scope.site_id, scope.equipment_id, scope.source, scope.epoch, at, scope.axis),
    ).fetchone()
    if existing and (
        existing["sha256"] != scope.sha256
        or existing["sample_rate"] != scope.sample_rate
        or existing["unit"] != scope.unit
    ):
        raise ValueError("Wave identity already has different content or sampling metadata")
    wid = put_wave(
        db,
        scope.site_id,
        scope.equipment_id,
        scope.source,
        scope.epoch,
        at,
        samples,
        scope.sample_rate,
        scope.axis,
        scope.unit,
    )
    destinations = set()
    for root in settings.wave_roots:
        destinations.add(immutable_copy(root, scope.sha256, data))
    for path in destinations:
        db.execute(
            "INSERT INTO condition_wave_copies(wave_id,location) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (wid, str(path)),
        )
    db.execute(
        """INSERT INTO condition_dirty VALUES (%s,%s,%s,%s,%s,true) ON CONFLICT DO NOTHING""",
        (scope.site_id, scope.equipment_id, scope.source, scope.epoch, at),
    )
    return {
        "wave_id": wid,
        "sha256": scope.sha256,
        "verified_file_copies": len(destinations),
        "duration_seconds": scope.samples / scope.sample_rate,
        "result": "duplicate" if existing else "accepted",
    }

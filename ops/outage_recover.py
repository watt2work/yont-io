"""Recover an actual broker outage while reading both source backlogs and maintaining 1 kHz live MQTT traffic."""

import concurrent.futures
import json
import os
import shutil
import ssl
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from yont_io.domain.load_run import SOURCES, fixtures
from yont_io.domain.store import connect, encoded

base = Path(os.getenv("YONT_IO_OUTAGE_DIR", "ops/.local/outage"))
pki = Path(os.environ["EDGE_PKI"])
db_url = os.environ["YONT_IO_DATABASE_URL"]
epoch = "outage-live-v1"
finished = threading.Event()


def tls(source):
    ctx = ssl.create_default_context(cafile=pki / "ca.crt")
    ctx.load_cert_chain(pki / f"hes-a.{source}.crt", pki / f"hes-a.{source}.key")
    return ctx


def https_client(source):
    return httpx.Client(
        base_url="https://localhost:" + os.environ["EDGE_HTTPS_PORT"],
        verify=tls(source),
        timeout=90,
        trust_env=False,
    )


def read_backlog(source, directory):
    count = 0
    with https_client(source) as client, (directory / (source + ".ndjson")).open() as f:
        for line in f:
            rows = json.loads(line)
            if count % 25000 == 0 and shutil.disk_usage(base).free < 3 * 1024**3:
                raise RuntimeError("physical storage reserve reached")
            # Same source/epoch/identity/revision payloads can be replayed after a lost HTTP response.
            for attempt in range(4):
                try:
                    answer = client.post("/api/v1/ingest/measurements", json={"records": rows})
                    answer.raise_for_status()
                    break
                except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                    transient = not isinstance(exc, httpx.HTTPStatusError) or exc.response.status_code >= 500
                    if not transient or attempt == 3:
                        raise
                    time.sleep(2**attempt)
            receipts = answer.json()["receipts"]
            if len(receipts) != len(rows) or any(
                r["result"] != "accepted"
                if os.getenv("YONT_IO_REQUIRE_INSERTS") == "1"
                else r["result"] not in ("accepted", "duplicate")
                for r in receipts
            ):
                raise RuntimeError("backlog identity or status mismatch")
            count += len(rows)
            if count % 50000 == 0:
                print(
                    json.dumps({"source": source, "backfill": count, "at": datetime.now(UTC).isoformat()}),
                    flush=True,
                )
    return count


def publish_live():
    clients = {}
    counts = {s: 0 for s in SOURCES}
    blocked = []
    try:
        for src in SOURCES:
            c = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2, client_id=f"outage-live-{src}", protocol=mqtt.MQTTv5
            )
            c.tls_set_context(tls(src))
            c.connect(os.getenv("EDGE_BROKER_HOST", "localhost"), int(os.environ["EDGE_BROKER_PORT"]))
            c.loop_start()
            clients[src] = c
        start = time.monotonic()
        cycle = 0
        max_delay = 0.0
        with (base / "live-ticks.ndjson").open("x") as sink:
            while not finished.is_set() or cycle < 65:
                time.sleep(max(0, start + cycle - time.monotonic()))
                stamp = datetime.now(UTC).isoformat()
                for src, c in clients.items():
                    rows = fixtures(src, cycle, stamp, live=True, site="hes-a")
                    for r in rows:
                        r["epoch"] = epoch
                    if src == "pg-report":
                        rows[0]["signal"] = "active_power"
                        rows[0]["value"] = round(48 + cycle % 100 / 1000, 3)
                    topic = f"yont-io/v1/hes-a/in/{src}/telemetry"
                    # Subdivide by size to keep every production broker packet below its configured 128 KiB quota.
                    for chunk in (rows[:250], rows[250:]):
                        msg = c.publish(topic, encoded({"records": chunk}), qos=1, retain=False)
                        msg.wait_for_publish(10)
                        if not msg.is_published():
                            raise TimeoutError("live PUBACK timeout")
                        counts[src] += len(chunk)
                latency = time.monotonic() - (start + cycle)
                max_delay = max(max_delay, latency)
                if latency > 1:
                    blocked.append(latency)
                sink.write(
                    json.dumps({"cycle": cycle, "source_time": stamp, "broker_ack_seconds": latency}) + "\n"
                )
                sink.flush()
                cycle += 1
        return {
            "published": counts,
            "live_cycles": cycle,
            "source_late_cycles": len(blocked),
            "max_tick_delay_seconds": max_delay,
        }
    finally:
        for c in clients.values():
            c.disconnect()
            c.loop_stop()


def preflight():
    """Require committed live-path rows from both sources before starting an outage."""
    stamp = datetime.now(UTC).isoformat()
    deadline = time.monotonic() + 30
    for source in SOURCES:
        row = fixtures(source, 0, stamp, live=True, site="hes-a")[0]
        row.update(epoch="outage-preflight-" + stamp, signal="active_power", value=48.0)
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
        client.tls_set_context(tls(source))
        client.connect(os.getenv("EDGE_BROKER_HOST", "localhost"), int(os.environ["EDGE_BROKER_PORT"]))
        client.loop_start()
        try:
            publication = client.publish(
                f"yont-io/v1/hes-a/in/{source}/telemetry", encoded({"records": [row]}), qos=1
            )
            publication.wait_for_publish(10)
            with connect(db_url) as db:
                while not db.execute(
                    "SELECT 1 FROM source_records WHERE site_id=%s AND source=%s AND epoch=%s AND record_id=%s",
                    (row["site_id"], source, row["epoch"], row["record_id"]),
                ).fetchone():
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"{source} live ingest preflight did not commit")
                    time.sleep(0.25)
        finally:
            client.disconnect()
            client.loop_stop()


def recover():
    replay = os.getenv("YONT_IO_REPLAY_ONLY") == "1"
    start_marker = "browser-armed.json" if replay else "broker-restarted.txt"
    while not (base / start_marker).exists() or not (base / "relay-subscribed").exists():
        time.sleep(0.25)
    directory = Path(os.getenv("YONT_IO_CAPTURE_DIR", base / "run"))
    manifest = json.loads((directory / "manifest.json").read_text())
    extra = Path(os.environ["YONT_IO_EXTRA_CAPTURE_DIR"]) if os.getenv("YONT_IO_EXTRA_CAPTURE_DIR") else None
    extra_manifest = json.loads((extra / "manifest.json").read_text()) if extra else None
    with connect(db_url) as db:
        before = db.execute(
            "SELECT pg_current_wal_lsn()::text AS lsn,pg_database_size(current_database()) AS size"
        ).fetchone()
    start = time.monotonic()
    wall_start = datetime.now(UTC).isoformat()
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as workers:
        live = workers.submit(publish_live)
        backlog = {s: workers.submit(read_backlog, s, directory) for s in SOURCES}
        try:
            counts = {s: f.result() for s, f in backlog.items()}
            window_drain = time.monotonic() - start
            prefix_counts = {}
            if extra:
                prefix = {s: workers.submit(read_backlog, s, extra) for s in SOURCES}
                prefix_counts = {s: f.result() for s, f in prefix.items()}
            drain = time.monotonic() - start
            end = datetime.now(UTC).isoformat()
            (base / "drained.json").write_text(
                json.dumps({"start": wall_start, "end": end, "drain_seconds": drain})
            )
        finally:
            finished.set()
        live_stats = live.result()

    def verify_cut(cut):
        result = {}
        for source in SOURCES:
            with https_client(source) as client:
                query = {
                    "site_id": "hes-a",
                    "source": source,
                    "epoch": "outage-v1",
                    "start": cut["start"],
                    "end": (datetime.fromisoformat(cut["last"]) + timedelta(microseconds=1)).isoformat(),
                    "expected_count": cut["count"] // 2,
                    "expected_digest": cut["digests"][source],
                }
                response = client.post("/api/v1/ingest/reconcile", json=query)
                response.raise_for_status()
                result[source] = response.json()
                if not result[source]["verified"]:
                    raise RuntimeError(f"{source} digest mismatch")
        return result

    checks = verify_cut(manifest)
    prefix_checks = verify_cut(extra_manifest) if extra_manifest else {}
    # Application commit verification is independent of MQTT PUBACK.
    deadline = time.monotonic() + 240
    with connect(db_url) as db:
        while True:
            actual = {
                r["source"]: r["n"]
                for r in db.execute(
                    "SELECT source,count(*) AS n FROM source_records WHERE epoch=%s GROUP BY source", (epoch,)
                )
            }
            if actual == live_stats["published"]:
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"live accepted counts {actual}")
            time.sleep(0.5)
        growth = db.execute(
            "SELECT pg_database_size(current_database())-%s AS database_bytes, pg_wal_lsn_diff(pg_current_wal_lsn(),%s)::bigint AS cluster_wal_bytes",
            (before["size"], before["lsn"]),
        ).fetchone()
        versions = db.execute(
            "SELECT version() AS postgres,current_setting('timescaledb.license') AS license"
        ).fetchone()
    result = {
        "run_type": "sealed-source-replay" if replay else "physical-broker-outage",
        "broker_stopped": None if replay else (base / "broker-stopped.txt").read_text().strip(),
        "broker_restarted": None if replay else (base / "broker-restarted.txt").read_text().strip(),
        "source_capture": manifest,
        "recovery_started": wall_start,
        "backlog_drained": end,
        "drain_seconds": drain,
        "continuous_window_drain_seconds": window_drain,
        "additional_prefix_accepted": prefix_counts,
        "additional_prefix_checks": prefix_checks,
        "accepted_backlog": counts,
        "central_digest_checks": checks,
        "live": live_stats,
        "live_committed": actual,
        "platform": versions,
        "storage": growth,
    }
    (base / "recovery_complete.json").write_text(json.dumps(result, default=str, indent=2) + "\n")
    print(json.dumps(result, default=str), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--preflight"]:
        preflight()
    else:
        recover()

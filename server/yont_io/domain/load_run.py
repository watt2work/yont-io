"""Measure the historian storage path with a durable two-source backlog and concurrent 1 Hz live batches.

Only creates and drops uniquely named scratch databases. Source files live in a temporary directory.
"""

import argparse
import concurrent.futures
import hashlib
import json
import math
import os
import shutil
import tempfile
import threading
import time
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from .batch import ingest_batch
from .store import connect, digest, encoded, initialize

SOURCES = ("pg-report", "opcua-report")
SITE = "synthetic-load"
EQUIPMENT = "generator-1"
MIN_FREE = 3 * 1024**3


def fixtures(source, second, at, live=False, site=SITE):
    unit = "MW" if source == SOURCES[0] else "kW"
    multiplier = 1 if unit == "MW" else 1000
    prefix = "live" if live else "historical"
    return [
        {
            "site_id": site,
            "equipment_id": EQUIPMENT,
            "signal": f"power-{source}-{i:03d}",
            "source": source,
            "epoch": "load-v1",
            "record_id": f"{prefix}-{second:06d}-{i:03d}",
            "revision": 1,
            "source_time": at,
            "value": (48 + i / 100) * multiplier,
            "unit": unit,
            "quality": "good",
        }
        for i in range(500)
    ]


def framed(hash_state, row, first):
    if not first:
        hash_state.update(b",")
    hash_state.update(encoded(row).encode())


def safe_space(directory):
    if shutil.disk_usage(directory).free < MIN_FREE:
        raise RuntimeError("Physical storage reserve reached; stopping scoped load test")


def run(primary, journal, directory, seconds, https=False):
    site = "hes-a" if https else SITE
    directory = Path(directory)
    safe_space(directory)
    started = datetime.now(UTC)
    start = (started - timedelta(seconds=seconds + 3)).replace(microsecond=0)
    expected = {}
    paths = {}
    for source in SOURCES:
        state = hashlib.sha256(b"[")
        path = directory / (source + ".jsonl")
        paths[source] = path
        with path.open("x") as f:
            first = True
            for second in range(seconds):
                if second % 25 == 0:
                    safe_space(directory)
                rows = fixtures(source, second, (start + timedelta(seconds=second)).isoformat(), site=site)
                for row in rows:
                    framed(state, [row["record_id"], row["revision"], digest(row)], first)
                    first = False
                f.write(encoded(rows) + "\n")
            f.flush()
            os.fsync(f.fileno())
        state.update(b"]")
        expected[source] = state.hexdigest()
    dbs = []
    services = ExitStack()
    try:
        for base in (primary, journal):
            name = "yont_io_load_" + uuid4().hex
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
            dbs.append((base, name))
        url, jurl = (make_conninfo(base, dbname=name) for base, name in dbs)
        with connect(url) as db:
            if db.execute("SELECT 1 FROM pg_available_extensions WHERE name='timescaledb'").fetchone():
                db.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
            engine = db.execute(
                "SELECT version() AS postgres,(SELECT extversion FROM pg_extension WHERE extname='timescaledb') AS timescale"
            ).fetchone()
        initialize(url, jurl, site)
        clients, reader = {}, None
        if https:
            from .load_https import transport

            clients, reader = services.enter_context(transport(url, jurl, directory, SOURCES))

        def deliver(db, rows, historical=False):
            if not clients:
                return ingest_batch(db, rows, historical=historical)
            response = clients[rows[0]["source"]].post("/api/v1/ingest/measurements", json={"records": rows})
            response.raise_for_status()
            return response.json()["receipts"]

        with connect(url) as db:
            before = db.execute(
                "SELECT pg_current_wal_lsn() AS lsn, pg_database_size(current_database()) AS bytes"
            ).fetchone()
        stop = threading.Event()
        latencies = []
        read_latencies = []
        wall = time.monotonic()

        def live():
            count = 0
            with connect(url) as db:
                while not stop.is_set() or count == 0:
                    scheduled = wall + count
                    if stop.wait(max(0, scheduled - time.monotonic())) and count:
                        break
                    source_time = datetime.now(UTC)
                    for src in SOURCES:
                        with db.transaction():
                            rows = fixtures(src, count, source_time.isoformat(), True, site)
                            received = deliver(db, rows)
                            if any(r["result"] != "accepted" for r in received):
                                raise RuntimeError("Duplicate or conflicting live row")
                    latencies.append((datetime.now(UTC) - source_time).total_seconds())
                    if reader:
                        result = reader.post(
                            "/api/v1/series/query",
                            json={
                                "site_id": site,
                                "equipment_id": EQUIPMENT,
                                "signal": "power-pg-report-000",
                                "source": "pg-report",
                                "start": source_time.isoformat(),
                                "limit": 1,
                            },
                        )
                        result.raise_for_status()
                        observed = result.json()["samples"]
                        if not observed or observed[0]["record_id"] != f"live-{count:06d}-000":
                            raise RuntimeError(
                                "Authenticated historian read did not see the scheduled live sample"
                            )
                        read_latencies.append((datetime.now(UTC) - source_time).total_seconds())
                    count += 1
            return count * 1000

        def backfill(source):
            total = 0
            with connect(url) as db, paths[source].open() as batches:
                for line in batches:
                    if total % 10000 == 0:
                        safe_space(directory)
                    with db.transaction():
                        receipts = deliver(db, json.loads(line), historical=True)
                        if any(r["result"] != "accepted" for r in receipts):
                            raise RuntimeError("Unexpected backlog receipt")
                    total += len(receipts)
            return total

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            producer = pool.submit(live)
            tasks = [pool.submit(backfill, source) for source in SOURCES]
            try:
                historical = sum(t.result() for t in tasks)
            finally:
                stop.set()
            live_rows = producer.result()
        duration = time.monotonic() - wall
        with connect(url) as db:
            after = db.execute(
                """SELECT pg_wal_lsn_diff(pg_current_wal_lsn(),%s)::bigint AS wal,
                pg_database_size(current_database()) AS bytes""",
                (before["lsn"],),
            ).fetchone()
            actual = {}
            for source in SOURCES:
                state = hashlib.sha256(b"[")
                n = 0
                with db.cursor(name="load_manifest") as cursor:
                    cursor.execute(
                        """SELECT record_id,revision,digest FROM source_records WHERE site_id=%s
                        AND source=%s AND record_id LIKE 'historical-%%' ORDER BY record_id,revision""",
                        (site, source),
                    )
                    for row in cursor:
                        framed(state, [row["record_id"], row["revision"], row["digest"]], n == 0)
                        n += 1
                state.update(b"]")
                actual[source] = {
                    "actual_digest": state.hexdigest(),
                    "expected_digest": expected[source],
                    "rows": n,
                }
                if n != seconds * 500 or state.hexdigest() != expected[source]:
                    raise RuntimeError("Source manifest differs from durable ledger")
            raw_checks = db.execute(
                """SELECT source,count(*) AS examined,count(*) FILTER (WHERE
              source_time<>%s::timestamptz+split_part(record_id,'-',2)::int*interval '1 second'
              OR signal<>('power-'||source||'-'||split_part(record_id,'-',3))
              OR abs(value-((48+split_part(record_id,'-',3)::numeric/100)*CASE WHEN source='pg-report' THEN 1 ELSE 1000 END))>1e-8
              OR value IS NULL OR unit<>CASE WHEN source='pg-report' THEN 'MW' ELSE 'kW' END
              OR quality<>'good' OR withdrawn OR revision<>1 OR epoch<>'load-v1' OR equipment_id<>%s)
              AS mismatches FROM measurements WHERE site_id=%s AND record_id LIKE 'historical-%%' GROUP BY source ORDER BY source""",
                (start, EQUIPMENT, site),
            ).fetchall()
            if len(raw_checks) != len(SOURCES) or any(
                r["mismatches"] or r["examined"] != seconds * 500 for r in raw_checks
            ):
                raise RuntimeError("Raw historian values differ from the source fixture")
            counts = db.execute("""SELECT (SELECT count(*) FROM measurements) raw,(SELECT count(*) FROM source_records) ledger,
                (SELECT count(*) FROM measurement_receipts) receipts,(SELECT count(*) FROM source_conflicts) conflicts""").fetchone()
            if (
                any(counts[k] != historical + live_rows for k in ("raw", "ledger", "receipts"))
                or counts["conflicts"]
            ):
                raise RuntimeError("Durable counts differ from source")
        return {
            "measured_at": started.isoformat(),
            "scope": "PostgreSQL committed batch path, accelerated source backlog, 1 Hz live scheduling",
            "raw_validation": raw_checks,
            "transport": "mTLS HTTPS into yont.io API" if https else "direct storage call",
            "authenticated_api_read_p95_seconds": round(
                sorted(read_latencies)[math.ceil(len(read_latencies) * 0.95) - 1], 3
            )
            if read_latencies
            else None,
            "engine": engine,
            "signals": 1000,
            "backlog_seconds": seconds,
            "backlog_rows": historical,
            "live_rows": live_rows,
            "elapsed_seconds": round(duration, 3),
            "backlog_rows_per_second": round(historical / duration, 2),
            "combined_rows_per_second": round((historical + live_rows) / duration, 2),
            "live_committed_batches": len(latencies),
            "live_batch_commit_seconds_p95": round(
                sorted(latencies)[max(0, math.ceil(len(latencies) * 0.95) - 1)], 3
            ),
            "database_growth_bytes": after["bytes"] - before["bytes"],
            "cluster_wal_bytes": after["wal"],
            "source_file_bytes": sum(p.stat().st_size for p in paths.values()),
            "counts": counts,
            "sources": actual,
        }
    finally:
        services.close()
        for base, name in reversed(dbs):
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--https",
        action="store_true",
        help="Route writes through a scoped real mTLS gateway and verify authenticated API reads",
    )
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--directory", type=Path, default=Path.cwd())
    args = parser.parse_args()
    if not 1 <= args.seconds <= 1800:
        parser.error("seconds must be 1–1800")
    with tempfile.TemporaryDirectory(dir=args.directory, prefix=".yont-io-load-") as temp:
        print(
            json.dumps(
                run(
                    os.environ["YONT_IO_DATABASE_URL"],
                    os.environ["YONT_IO_JOURNAL_URL"],
                    temp,
                    args.seconds,
                    args.https,
                ),
                indent=2,
            )
        )

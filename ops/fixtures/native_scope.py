"""Verify a native site-B sensor mapping across both encrypted sources, MQTT receipts and HTTPS cuts."""

import json
import os
import sqlite3
import subprocess
import time
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
EDGE = ROOT / "edge/target/debug/yont-io-edge"
SOURCES = ("pg-report", "opcua-report")
WINDOW = ("2026-11-26T09:59:00Z", "2026-11-26T10:02:00Z")


def main():
    site = os.environ["YONT_IO_SITE_ID"]
    equipment = os.environ["EDGE_EQUIPMENT_ID"]
    assert site == "hes-b" and equipment == "generator-2"
    snapshots = {}
    proof = {}
    relays = []
    try:
        for source in SOURCES:
            record = json.loads(subprocess.check_output([EDGE, "scan", source, *WINDOW], text=True))
            assert record["records"] == 2
            snapshots[source] = record["snapshot"]
            relays.append(subprocess.Popen([EDGE, "relay", source], stdout=subprocess.DEVNULL))
        deadline = time.monotonic() + 30
        with sqlite3.connect(os.environ["EDGE_SPOOL"]) as db:
            while db.execute("SELECT count(*) FROM message WHERE state='replay'").fetchone()[0] != 4:
                if time.monotonic() > deadline:
                    raise TimeoutError("expected four matching source-specific MQTT application receipts")
                time.sleep(0.25)
        for source in SOURCES:
            result = json.loads(
                subprocess.check_output([EDGE, "backfill", source, str(snapshots[source])], text=True)
            )
            assert result["verified"]
            proof[source] = {"mqtt_receipts": 2, "https_digest_verified": True}
        with psycopg.connect(os.environ["YONT_IO_DATABASE_URL"]) as db:
            rows = db.execute(
                "SELECT site_id,equipment_id,source,count(*) FROM measurements WHERE epoch='fixture-v1' GROUP BY 1,2,3 ORDER BY source"
            ).fetchall()
            assert rows == [(site, equipment, source, 2) for source in sorted(SOURCES)]
        wrong = subprocess.run(
            [EDGE, "status", "pg-report"],
            env={**os.environ, "YONT_IO_SITE_ID": "hes-a"},
            capture_output=True,
            text=True,
        )
        assert wrong.returncode and "spool belongs to another site" in wrong.stderr
        print(
            json.dumps(
                {"site": site, "equipment": equipment, "sources": proof, "cross_scope_spool_denied": True},
                indent=2,
            )
        )
    finally:
        for process in relays:
            process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    main()

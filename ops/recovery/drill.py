"""Full pgBackRest backup + named-WAL-target restoration with independent decision replay."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from psycopg import sql

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "server"))
from app_check import authenticated  # noqa: E402
from yont_io.config import settings  # noqa: E402
from yont_io.domain.actions import recover_actions, request_action, rotate_publication_epoch  # noqa: E402
from yont_io.domain.store import connect, ingest, initialize  # noqa: E402
from yont_io.install import initialize_install  # noqa: E402
from yont_io.notifications import install as install_mail  # noqa: E402

project = "yont-io-pitr-" + uuid4().hex[:10]
docker = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"
os.environ["PATH"] = str(Path(docker).parent) + ":" + os.environ["PATH"]
compose = [
    docker,
    "compose",
    "-p",
    project,
    "-f",
    str(root / "ops/recovery/compose.yaml"),
    "--env-file",
    str(root / "ops/.local/env"),
]


def command(*argv):
    completed = subprocess.run([*compose, *argv], check=True, capture_output=True, text=True)
    return completed.stdout.strip()


def pgbr(*argv):
    return command("exec", "-T", "-u", "postgres", "primary", "pgbackrest", "--stanza=yont_io", *argv)


def run():
    source = urlsplit(os.environ["YONT_IO_DATABASE_URL"])
    from urllib.parse import quote

    cached = (
        subprocess.run(
            [docker, "image", "inspect", "local/yont-io-pgbackrest:17.12-ts2.32.1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )
    command("up", "--no-build" if cached else "--build", "-d", "primary")
    host = command("port", "primary", "5432")
    credentials = "postgresql://postgres:" + quote(source.password, safe="") + "@"
    url = credentials + host + "/drill"
    deadline = time.monotonic() + 90
    while True:
        try:
            with connect(url) as db:
                extensions = db.execute(
                    "SELECT count(*) AS n FROM pg_extension WHERE extname IN ('timescaledb','postgis','vector')"
                ).fetchone()["n"]
                if extensions == 3:
                    break
        except psycopg.OperationalError:
            pass
        if time.monotonic() > deadline:
            raise TimeoutError("new recovery primary not ready")
        time.sleep(1)
    jsource = os.environ["YONT_IO_JOURNAL_URL"]
    jname = "pitr_journal_" + uuid4().hex[:12]
    jparts = urlsplit(jsource)
    journal = urlunsplit((jparts.scheme, jparts.netloc, "/" + jname, "", ""))
    with psycopg.connect(jsource, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(jname)))
    settings.database_url, settings.journal_url, settings.instance_id = url, journal, project
    settings.seed = True
    initialize_install()
    initialize(url, journal, "hes-a")
    install_mail()
    pgbr("stanza-create")
    pgbr("check")
    pgbr("--type=full", "backup")
    mark = "yont_io_before_actions_" + uuid4().hex[:12]
    row = {
        "site_id": "hes-a",
        "equipment_id": "generator-1",
        "source": "pg-report",
        "epoch": mark,
        "record_id": "temperature",
        "revision": 1,
        "signal": "bearing_temperature",
        "source_time": datetime.now(UTC).isoformat(),
        "value": 86.0,
        "unit": "°C",
        "quality": "good",
    }
    with connect(url) as db:
        ingest(db, row)
        alarm = db.execute("SELECT alarm_id FROM alarms WHERE evidence->>'epoch'=%s", (mark,)).fetchone()[
            "alarm_id"
        ]
    with connect(url) as db:
        restore_mark_utc = db.execute(
            "SELECT clock_timestamp() AS at,pg_create_restore_point(%s)", (mark,)
        ).fetchone()["at"]
    # A real source delta committed after the target is recovered from its independent reporting copy.
    source_delta = {
        **row,
        "signal": "active_power",
        "value": 48.0,
        "unit": "MW",
        "record_id": "after-mark-power",
        "source_time": datetime.now(UTC).isoformat(),
    }
    with connect(url) as db:
        assert ingest(db, source_delta)["result"] == "accepted"
    for kind, details in [("acknowledge", {}), ("open_case", {"owner": "pilot-operator"})]:
        aid = uuid4()
        assert (
            request_action(url, journal, "hes-a", alarm, aid, kind, details, "pilot-operator")["status"]
            == "confirmed"
        )
    with connect(url) as db:
        db.execute("SELECT pg_switch_wal()")
    pgbr("check")
    info = json.loads(pgbr("--output=json", "info"))[0]
    version = command("exec", "-T", "primary", "pgbackrest", "version")
    cut_utc = datetime.now(UTC)
    recovery_started = time.monotonic()
    command("stop", "primary")
    # PostgreSQL is stopped in recovered. Do not permit --delta or overwrite a populated destination.
    command(
        "run",
        "--rm",
        "--no-deps",
        "--user",
        "postgres",
        "--entrypoint",
        "pgbackrest",
        "recovered",
        "--stanza=yont_io",
        "--type=name",
        f"--target={mark}",
        "--target-action=promote",
        "restore",
    )
    command("--profile", "restore", "up", "-d", "recovered")
    recovered = credentials + command("port", "recovered", "5432") + "/drill"
    deadline = time.monotonic() + 90
    while True:
        try:
            with connect(recovered) as db:
                if not db.execute("SELECT pg_is_in_recovery() AS standby").fetchone()["standby"]:
                    break
        except psycopg.OperationalError:
            pass
        if time.monotonic() > deadline:
            raise TimeoutError("restore promotion")
        time.sleep(1)
    with connect(recovered) as db:
        before = db.execute("SELECT acknowledged,case_id FROM alarms WHERE alarm_id=%s", (alarm,)).fetchone()
        assert not before["acknowledged"] and before["case_id"] is None
        before_count = db.execute("SELECT count(*) AS n FROM human_actions").fetchone()["n"]
        assert before_count == 0
    with connect(recovered) as db:
        assert not db.execute(
            "SELECT 1 FROM source_records WHERE epoch=%s AND record_id=%s", (mark, source_delta["record_id"])
        ).fetchone()
        assert ingest(db, source_delta, historical=True)["result"] == "accepted"
        assert ingest(db, source_delta, historical=True)["result"] == "duplicate"
    applied = recover_actions(recovered, journal, "hes-a")
    assert applied == 2 and recover_actions(recovered, journal, "hes-a") == 0
    recovery_id = uuid4()
    assert rotate_publication_epoch(recovered, "hes-a", recovery_id)
    assert not rotate_publication_epoch(recovered, "hes-a", recovery_id)
    with connect(recovered) as db:
        after = db.execute("SELECT acknowledged,case_id FROM alarms WHERE alarm_id=%s", (alarm,)).fetchone()
        assert after["acknowledged"] and after["case_id"]
        outbox = db.execute("SELECT count(*) AS n FROM event_outbox WHERE status='pending'").fetchone()["n"]
        assert outbox == 0
    file_record = None
    if snapshot_info := os.getenv("YONT_IO_RESTIC_SNAPSHOT_RECORD"):
        index = json.loads(Path(snapshot_info).read_text())
        valid = re.fullmatch
        if (
            not valid(r"[a-f0-9]{64}", index["snapshot"])
            or not valid(r"[a-f0-9]{64}", index["sha256"])
            or Path(index["filename"]).name != index["filename"]
        ):
            raise ValueError("Invalid recovery snapshot descriptor")
        relative = "accept-" + project
        subprocess.run(
            [
                docker,
                "compose",
                "--env-file",
                "ops/.local/utility.env",
                "-f",
                "ops/utility/compose.yaml",
                "--profile",
                "restore",
                "run",
                "--rm",
                "-T",
                "files",
                "restore",
                index["snapshot"],
                "--target",
                "/restored/" + relative,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        recovered_file = root / "ops/.local/restic-restored" / relative / index["filename"]
        with recovered_file.open("rb") as recovered_bytes:
            recovered_sha = hashlib.file_digest(recovered_bytes, "sha256").hexdigest()
        assert recovered_sha == index["sha256"]
        file_record = {"bytes": recovered_file.stat().st_size, "source_and_restore_sha256": recovered_sha}
    portal = authenticated(recovered, journal, project, alarm, source_delta)
    elapsed = time.monotonic() - recovery_started
    rpo = (cut_utc - restore_mark_utc).total_seconds()
    assert 0 <= rpo <= 300 and elapsed <= 14400
    return {
        "scratch_project": project,
        "pgbackrest": version,
        "restored_at_utc": datetime.now(UTC).isoformat(),
        "chosen_restore_mark_utc": restore_mark_utc.isoformat(),
        "fault_started_utc": cut_utc.isoformat(),
        "time_from_target_to_loss_seconds": round(rpo, 3),
        "time_from_stopping_primary_to_verified_portal_seconds": round(elapsed, 3),
        "application_checks": portal,
        "restic_file": file_record,
        "source_after_mark_missing_before_replay": True,
        "source_replay_accepted_once": True,
        "backup": info["backup"][-1]["label"],
        "archive": info["archive"],
        "target": mark,
        "alarm_recovered": str(alarm),
        "primary_actions_at_target": before_count,
        "journal_actions_replayed": applied,
        "second_replay": 0,
        "ack_restored": True,
        "case_restored": True,
        "pending_outbox_after_rotation": outbox,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))

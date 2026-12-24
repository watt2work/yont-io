"""Run the Events Playwright suite against two disposable local PostgreSQL databases.

Source .local/pilot.env, build web/dist, then run .venv/bin/python tests/core/events_browser.py.
"""

import os
import secrets
import socket
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "tests")]
from support import install_test_provider  # noqa: E402

install_test_provider()


@contextmanager
def database(base):
    if conninfo_to_dict(base).get("host") not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Browser fixtures require local PostgreSQL.")
    name = "events_browser_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
        try:
            yield make_conninfo(base, dbname=name)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def seed(data, journal):
    from yont_io.domain import initialize
    from yont_io.domain.store import ingest
    from yont_io.install import initialize_install

    initialize_install()
    initialize(data, journal, "hes-a", seed=True)
    start = datetime.now(UTC) - timedelta(hours=2)
    with psycopg.connect(data, row_factory=dict_row) as db:
        tags = db.execute(
            "SELECT id FROM explorer_tags WHERE equipment_id='generator-1' AND name='active_power' ORDER BY source"
        )
        db.execute(
            """INSERT INTO explorer_rules(site_id,equipment_id,name,operator,threshold,tag_ids,created_at,severity)
               VALUES('hes-a','generator-1','Generator load excursion','gt',55,%s,%s,'critical')""",
            ([t["id"] for t in tags], start - timedelta(minutes=1)),
        )
        for i in range(49):
            stamp = (start + timedelta(minutes=2 * i)).isoformat()
            for source, signal, value, unit in [
                ("pg-report", "bearing_temperature", 83 if i % 4 in (0, 1) else 71, "°C"),
                ("opcua-report", "active_power", 50 + i % 3, "kW"),
                ("pg-report", "active_power", 59 if i % 2 == 0 else 47, "MW"),
            ]:
                ingest(
                    db,
                    dict(
                        site_id="hes-a",
                        equipment_id="generator-1",
                        signal=signal,
                        source=source,
                        quality="good",
                        unit=unit,
                        value=value,
                        epoch="console-test",
                        revision=1,
                        record_id=f"{signal}-{i}",
                        source_time=stamp,
                    ),
                    historical=True,
                )


def main():
    if not (ROOT / "web/dist/index.html").is_file():
        raise SystemExit("Build the portal with npm --prefix web run build first.")
    with ExitStack() as stack, TemporaryDirectory() as directory:
        data, journal = (
            stack.enter_context(database(os.environ["YONT_IO_" + key + "_URL"]))
            for key in ("DATABASE", "JOURNAL")
        )
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        source_file = Path(directory) / "source"
        proxy = secrets.token_urlsafe(32)
        source_file.write_text(proxy)
        os.environ.update(
            YONT_IO_DATABASE_URL=data,
            YONT_IO_JOURNAL_URL=journal,
            YONT_IO_INSTANCE_ID="events-test",
            YONT_IO_SITE_ID="hes-a",
            YONT_IO_ENTERPRISE="HES A",
            YONT_IO_PUBLIC_ORIGIN=origin,
            YONT_IO_PROXY_TOKEN=proxy,
            YONT_IO_SEED="1",
            YONT_IO_MODE="pilot",
            YONT_IO_FLEET_DEMO="0",
            YONT_IO_PLATFORM_SITES="{}",
            YONT_IO_PLATFORM_PEERS="{}",
            YONT_IO_PLATFORM_IDENTITY_URL="",
            YONT_IO_PACKAGE_FILE="",
        )
        seed(data, journal)
        os.environ.update(
            YONT_IO_SEED="0",
            YONT_IO_FLEET_DEMO="1",
            YONT_IO_E2E_URL=origin,
            YONT_IO_E2E_EVENTS_ISOLATED="1",
            YONT_IO_E2E_EVENTS_SOURCE_FILE=str(source_file),
        )
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "--app-dir",
                "tests/core",
                "fixture_server:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
            ],
            cwd=ROOT,
        )
        try:
            with httpx.Client(timeout=2, trust_env=False) as client:
                for _ in range(100):
                    if server.poll() is not None:
                        raise RuntimeError("Fixture API exited before becoming ready.")
                    try:
                        if client.get(origin + "/health/ready").is_success:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.2)
                else:
                    raise RuntimeError("Fixture API was not ready in time.")
            return subprocess.run(
                ["npm", "--prefix", "web", "run", "test:e2e", "--", "tests/events.spec.ts", *sys.argv[1:]],
                cwd=ROOT,
                check=False,
            ).returncode
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    raise SystemExit(main())

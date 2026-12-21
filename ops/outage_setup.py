"""Give the acceptance run its own app and journal databases, credentials and ports."""

import json
import os
import secrets
import shlex
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

base = Path(os.getenv("YONT_IO_OUTAGE_DIR", "ops/.local/outage"))
base.mkdir(parents=True, exist_ok=True)
target = base / "pilot.env"
if target.exists():
    raise SystemExit("Existing outage installation configuration retained.")
suffix = secrets.token_hex(5)
env = {
    "YONT_IO_MODE": "pilot",
    "YONT_IO_INSTANCE_ID": f"outage-{suffix}",
    "YONT_IO_SITE_ID": os.getenv("YONT_IO_OUTAGE_SITE_ID", "hes-a"),
    "YONT_IO_ENTERPRISE": "Synthetic blackout acceptance",
    "YONT_IO_SEED": "0",
    "YONT_IO_PUBLIC_ORIGIN": "http://127.0.0.1:" + os.getenv("YONT_IO_OUTAGE_API_PORT", "58110"),
    "YONT_IO_SESSION_SECRET": secrets.token_hex(32),
    "YONT_IO_PROXY_TOKEN": secrets.token_hex(32),
    "YONT_IO_PILOT_PASSWORD": secrets.token_hex(24),
    "YONT_IO_ENGINEER_PASSWORD": secrets.token_hex(24),
    "YONT_IO_BACKEND_PORT": os.getenv("YONT_IO_OUTAGE_API_PORT", "58110"),
    "EDGE_HTTPS_PORT": os.getenv("YONT_IO_OUTAGE_TLS_PORT", "58453"),
    "EDGE_BROKER_PORT": os.getenv("YONT_IO_TEST_BROKER_PORT", "59883"),
    "EDGE_PKI": os.environ["EDGE_PKI"],
}
if broker_host := os.getenv("YONT_IO_LAB_BROKER_HOST"):
    env["EDGE_BROKER_HOST"] = broker_host
    env["YONT_IO_LAB_EXTERNAL_BROKER"] = "1"
for key in ["YONT_IO_DATABASE_URL", "YONT_IO_JOURNAL_URL"]:
    source = os.environ[key]
    name = f"outage_{suffix}"
    with psycopg.connect(source, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    url = urlsplit(source)
    env[key] = urlunsplit((url.scheme, url.netloc, "/" + name, url.query, url.fragment))
with psycopg.connect(env["YONT_IO_DATABASE_URL"]) as db:
    db.execute("CREATE EXTENSION timescaledb")
equipment = os.getenv("YONT_IO_OUTAGE_EQUIPMENT_ID", "generator-1")
package = base / "package.json"
package.write_text(
    json.dumps(
        {
            "assets": [
                {
                    "id": equipment,
                    "name": "Outage acceptance generator",
                    "kind": "generator",
                    "capacity_mw": 60,
                    "signals": ["active_power", "bearing_temperature"],
                }
            ],
            "sources": [
                {"id": source, "equipment_ids": [equipment]} for source in ("pg-report", "opcua-report")
            ],
        }
    )
)
env["YONT_IO_PACKAGE_FILE"] = str(package.resolve())
with os.fdopen(os.open(target, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "w") as f:
    for k, v in env.items():
        f.write(f"export {k}={shlex.quote(v)}\n")

"""Provision a local pilot tracking role/database and start the loopback MLflow service for this installation."""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]


def main():
    dsn = os.environ["YONT_IO_DATABASE_URL"]
    origin = urlsplit(dsn)
    if os.getenv("YONT_IO_MODE") != "pilot" or origin.hostname not in ("127.0.0.1", "localhost"):
        raise SystemExit("Use the local synthetic pilot environment")
    instance = os.environ["YONT_IO_INSTANCE_ID"]
    if not instance.replace("-", "").replace("_", "").isalnum():
        raise SystemExit("Invalid instance")
    folder = ROOT / ".local" / ("mlflow-" + instance)
    folder.mkdir(exist_ok=True, parents=True, mode=0o700)
    role = "yont_io_mlflow_" + instance.replace("-", "_")
    database = role
    config = folder / "credentials.json"
    with psycopg.connect(dsn, autocommit=True) as db:
        if not config.exists():
            existing = db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
            if existing:
                raise SystemExit("Tracking role already exists without matching local credentials")
            secret = secrets.token_hex(32)
            file = os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(file, "w") as out:
                json.dump({"password": secret}, out)
        secret = json.loads(config.read_text())["password"]
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
            db.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(secret))
            )
        found = db.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=%s", (database,)
        ).fetchone()
        if found and found[0] != role:
            raise SystemExit("Tracking database belongs to a different role")
        if not found:
            db.execute(
                sql.SQL("CREATE DATABASE {} OWNER {} TEMPLATE template0").format(
                    sql.Identifier(database), sql.Identifier(role)
                )
            )
    port = int(os.getenv("YONT_IO_MLFLOW_PORT", "55050"))
    base = f"http://127.0.0.1:{port}"
    uri = f"postgresql+psycopg://{role}:{quote(secret, safe='')}@{origin.hostname}:{origin.port or 5432}/{database}"
    env = {
        **os.environ,
        "YONT_IO_MLFLOW_DATABASE_URL": uri,
        "YONT_IO_MLFLOW_ARTIFACTS": str(folder / "artifacts"),
        "YONT_IO_MLFLOW_PORT": str(port),
        "MLFLOW_DISABLE_TELEMETRY": "true",
    }
    with httpx.Client(trust_env=False, timeout=1) as http:
        try:
            if http.get(base + "/health").is_success:
                if not (folder / "service.pid").exists():
                    raise SystemExit("Tracking port belongs to another service")
                print(base)
                return
        except httpx.TransportError:
            pass
        uv = shutil.which("uv")
        if not uv:
            raise SystemExit("uv is required for the pinned tracking runtime")
        runtime = folder / "runtime"
        interpreter = runtime / "bin/python"
        lock = ROOT / "analytics/tracking_server.py.lock"
        fingerprint = hashlib.sha256(lock.read_bytes()).hexdigest()
        ready = runtime / "yont-io-lock.sha256"
        entry = str(ROOT / "analytics/tracking_server.py")
        if not interpreter.exists() or not ready.exists() or ready.read_text().strip() != fingerprint:
            if not interpreter.exists():
                subprocess.run(
                    [uv, "venv", "--python", str(ROOT / ".venv/bin/python"), str(runtime)], check=True
                )
            requirements = folder / "requirements.txt"
            subprocess.run(
                [
                    uv,
                    "export",
                    "--locked",
                    "--script",
                    entry,
                    "--format",
                    "requirements-txt",
                    "--output-file",
                    str(requirements),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            sync = [uv, "pip", "sync", "--python", str(interpreter), "--require-hashes", str(requirements)]
            if wheelhouse := os.getenv("YONT_IO_WHEELHOUSE"):
                sync.extend(["--offline", "--no-index", "--find-links", wheelhouse, "--no-build"])
            subprocess.run(sync, check=True)
            ready.write_text(fingerprint + "\n")
        env["PATH"] = str(runtime / "bin") + os.pathsep + env["PATH"]
        with (folder / "service.log").open("ab") as log:
            proc = subprocess.Popen(
                [str(interpreter), entry],
                cwd=folder,
                env=env,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
        (folder / "service.pid").write_text(str(proc.pid))
        for _ in range(120):
            if proc.poll() is not None:
                raise SystemExit("Tracking process exited. Inspect its local service log.")
            try:
                if http.get(base + "/health").is_success:
                    print(base)
                    return
            except httpx.TransportError:
                pass
            time.sleep(0.5)
        raise SystemExit("Tracking readiness timed out")


if __name__ == "__main__":
    main()

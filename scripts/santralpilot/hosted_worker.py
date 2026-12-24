"""Run bounded decision requests for an enrolled worker."""
import argparse
import fcntl
import json
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx
from host_metrics import monitor

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
PORTAL = os.environ.get("YONT_IO_PUBLIC_ORIGIN", "").rstrip("/")
PRIVATE = Path(os.environ.get("YONT_IO_WORKER_HOME", Path.home() / ".local/share/yont-io/hosted"))
ADAPTER = os.environ.get("YONT_IO_SP_ADAPTER_SHA256") or "6f51047c0f922ab35d72ea3595f7e4048832f025632da6eb0edef050ea311f36"
TRAIN_PYTHON = Path.home() / ".unsloth/studio/unsloth_studio/bin/python"
AUTHORITY = "/api/v1/santralpilot/machine"


def decision(lane, packet):
    # Only fixed cases. No server-provided executable, path, URL or text prompt.
    from yont_io.decision_cases import ask, packets

    operation = packet["operation"]
    if operation == "review" and lane == "inference-mac":
        key = packet["key"]
        with httpx.Client(base_url="http://127.0.0.1:18602", trust_env=False, timeout=23) as local:
            def query(body):
                response = local.post("/v1/chat/completions", json=body)
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"]

            return {"choice": ask(packets[key].facts, key.split("-")[0], query)}
    if packet["kind"] not in ("well", "route", "basin") or len(json.dumps(packet)) > 8192:
        raise ValueError("Invalid case")
    if operation == "train" and lane == "training-gpu" and 12 <= len(packet["rows"]) <= 32:
        python = TRAIN_PYTHON
    elif operation == "infer" and lane == "inference-mac" and len(packet["observations"]) == 2:
        python = sys.executable
    else:
        raise ValueError("Unexpected case operation")
    output = subprocess.check_output(
        [python, SCRIPTS / "rehearsal_classifier.py"], input=json.dumps(packet, allow_nan=False).encode(),
        timeout=42, stderr=subprocess.DEVNULL,
    )
    return json.loads(output)


def handle_decision(client, lane, job):
    try:
        response = {"result": decision(lane, job["packet"])}
    except (KeyError, ValueError, TypeError, IndexError, OSError, subprocess.SubprocessError, httpx.HTTPError):
        response = {"error": "execution_failed"}
    client.post(AUTHORITY + "/case-result", json={"lease": job["lease"], **response}).raise_for_status()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane", choices=("inference-mac", "training-gpu"))
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--staging-port",
        type=int,
        choices=range(1024, 65536),
        metavar="PORT",
        help="Use loopback and a separate staging.key",
    )
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "server"))
    os.umask(0o077)
    if (args.lane == "inference-mac") != (platform.system() == "Darwin"):
        parser.error("Choose this host's processing lane")
    key = PRIVATE / ("staging.key" if args.staging_port else "worker.key")
    if key.stat().st_mode & 0o077 or key.stat().st_uid != os.getuid():
        raise ValueError("The worker key must be private to this account")
    if not re.fullmatch("[0-9a-f]{64}", ADAPTER):
        parser.error("Invalid adapter digest")
    if args.lane == "training-gpu" and not TRAIN_PYTHON.is_file():
        parser.error("Training runtime unavailable")
    if args.check:
        print(args.lane, "verified")
        return
    if not args.staging_port:
        from urllib.parse import urlsplit

        target = urlsplit(PORTAL)
        if (target.scheme != "https" or not target.hostname or target.username is not None
                or target.path or target.query or target.fragment):
            parser.error("Set YONT_IO_PUBLIC_ORIGIN to the HTTPS origin of your own portal")
    with (PRIVATE / (key.stem + ".lock")).open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        headers = {
            "Authorization": "Bearer " + key.read_text().strip(),
            "User-Agent": "Watt2Work-SantralPilot/1.0",
            "X-SantralPilot-Cases": "1",
        }
        if args.lane == "inference-mac":
            headers["X-SantralPilot-Adapter"] = ADAPTER
        origin = f"http://127.0.0.1:{args.staging_port}" if args.staging_port else PORTAL
        with httpx.Client(
            base_url=origin, headers=headers, timeout=10, follow_redirects=False, trust_env=False
        ) as client, monitor(client, AUTHORITY + "/telemetry", args.lane):
            while True:
                try:
                    response = client.post(AUTHORITY + "/lease")
                    response.raise_for_status()
                    job = response.json()
                    if job and job["kind"] == "decision":
                        handle_decision(client, args.lane, job)
                except httpx.HTTPError as error:
                    print(AUTHORITY, type(error).__name__, flush=True)
                    time.sleep(10)
                time.sleep(2)


if __name__ == "__main__":
    main()

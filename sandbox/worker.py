#!/usr/bin/env python3
"""Authenticated pull worker. The app never executes artifact code."""

import argparse
import json
import ssl
import subprocess
import time
from pathlib import Path
from urllib import request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--gateway", required=True)
parser.add_argument("--pki", type=Path, required=True)
parser.add_argument("--site", required=True)
machine = parser.add_mutually_exclusive_group()
machine.add_argument(
    "--vm", help="Optional local Lima validation VM. Otherwise run on the dedicated Linux worker."
)
machine.add_argument("--podman-machine", help="Run the job in this dedicated local Podman machine.")
parser.add_argument("--once", action="store_true")
args = parser.parse_args()
if not args.gateway.startswith("https://"):
    parser.error("Worker service requires an HTTPS gateway")
tls = ssl.create_default_context(cafile=str(args.pki / "ca.crt"))
tls.load_cert_chain(
    args.pki / f"{args.site}.artifact-worker.crt", args.pki / f"{args.site}.artifact-worker.key"
)
base = args.gateway.rstrip("/") + "/api/v1/worker/jobs"


def post(path, data):
    req = request.Request(
        base + path, headers={"Content-Type": "application/json"}, data=json.dumps(data).encode()
    )
    with request.urlopen(req, context=tls, timeout=15) as response:
        return json.load(response)


while True:
    try:
        job = post("/lease", {})["job"]
        if job:
            cmd = ["/usr/bin/python3", "/opt/yont-io-worker/oci.py"]
            if args.vm:
                cmd = ["limactl", "shell", "--workdir", "/tmp", args.vm, "sudo", "-n", *cmd]
            elif args.podman_machine:
                cmd = [
                    "podman",
                    "machine",
                    "ssh",
                    args.podman_machine,
                    "sudo",
                    "-n",
                    "env",
                    "YONT_IO_WORKER_SYSTEMD_SCOPE=1",
                    *cmd,
                ]
            try:
                result = subprocess.run(
                    cmd,
                    input=json.dumps(
                        {
                            "source": job["source"],
                            "input": job["input"],
                            "runtime_digest": job.get("runtime_digest"),
                        }
                    ),
                    capture_output=True,
                    text=True,
                    timeout=16,
                )
                if result.returncode:
                    raise ValueError("sandbox_failed")
                value = json.loads(result.stdout)
                if not isinstance(value, dict):
                    raise ValueError("invalid_output")
                completion = {"lease": job["lease"], "result": value}
            except (subprocess.TimeoutExpired, ValueError, OSError):
                completion = {"lease": job["lease"], "failure": "sandbox_failed"}
            outcome = post("/" + str(job["id"]) + "/complete", completion)
            print(json.dumps({"job": job["id"], "state": outcome["state"]}), flush=True)
        if args.once:
            break
        if not job:
            time.sleep(0.5)
    except OSError:
        if args.once:
            raise
        time.sleep(1)

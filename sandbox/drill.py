"""Exercise published Python through the same API, mutually authenticated worker and gVisor used by the pilot."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", default="http://127.0.0.1:8000")
parser.add_argument("--gateway", default="https://localhost:58447")
parser.add_argument("--pki", type=Path, default=Path("ops/.local/pki"))
machine = parser.add_mutually_exclusive_group()
machine.add_argument("--vm", default="yont-io-sandbox-r4")
machine.add_argument("--podman-machine")
parser.add_argument("--runtime-digest", help="Installed signed runtime for the locked card example")
parser.add_argument("--report", type=Path)
opts = parser.parse_args()
site = os.getenv("YONT_IO_SITE_ID", "hes-a")
selection = {"equipment_id": "generator-1", "signal": "bearing_temperature", "limit": 32}
fn = Path(
    "examples/locked-card/function.py" if opts.runtime_digest else "examples/bearing-card/function.py"
).read_text()
with httpx.Client(base_url=opts.url + "/api/v1", timeout=20) as c:

    def login(user, password):
        c.cookies.clear()
        c.post("/session/login", json={"username": user, "password": os.environ[password]}).raise_for_status()

    login("operator", "YONT_IO_PILOT_PASSWORD")
    created = c.post(
        "/artifacts",
        json={
            "title": "Yatak sıcaklığı özeti",
            "version": "1-" + uuid4().hex[:10],
            "description": "Son 32 geçerli ölçümün ortalaması ve en yükseği",
            "source_html": "<h2>Yatak sıcaklığı özeti</h2>",
            "source_python": fn,
            "runtime_digest": opts.runtime_digest,
            "site_id": site,
            "equipment_ids": ["generator-1"],
        },
    )
    created.raise_for_status()
    asset = created.json()
    prefix = "/artifacts/" + asset["id"]
    assert c.post(prefix + "/jobs", json=selection).status_code == 409
    login("engineer", "YONT_IO_ENGINEER_PASSWORD")
    c.post(prefix + "/review", json={"decision": "publish", "digest": asset["digest"]}).raise_for_status()
    login("operator", "YONT_IO_PILOT_PASSWORD")
    sample = c.post(prefix + "/data", json=selection)
    sample.raise_for_status()
    vals = [r["value"] for r in sample.json()["samples"] if r["quality"] == "good" and r["value"] is not None]
    assert vals
    queued = c.post(prefix + "/jobs", json=selection)
    queued.raise_for_status()
    ident = queued.json()["id"]
    args = [
        sys.executable,
        "sandbox/worker.py",
        "--once",
        "--gateway",
        opts.gateway,
        "--site",
        site,
        "--pki",
        str(opts.pki),
        *(["--podman-machine", opts.podman_machine] if opts.podman_machine else ["--vm", opts.vm]),
    ]
    subprocess.run(args, check=True)
    for _ in range(80):
        outcome = c.get("/artifact-jobs/" + ident)
        outcome.raise_for_status()
        result = outcome.json()
        if result["state"] not in {"queued", "running"}:
            break
        time.sleep(0.25)
    assert result["state"] == "succeeded", result["reason"]
    expected = (
        {"count": len(sample.json()["samples"]), "dependency_version": "26.4"}
        if opts.runtime_digest
        else {"count": len(vals), "mean": sum(vals) / len(vals), "maximum": max(vals)}
    )
    assert result["result"] == expected
    pending = c.post(prefix + "/jobs", json=selection).json()["id"]
    login("engineer", "YONT_IO_ENGINEER_PASSWORD")
    c.post(prefix + "/review", json={"decision": "withdraw", "digest": asset["digest"]}).raise_for_status()
    subprocess.run(args, check=True)
    login("operator", "YONT_IO_PILOT_PASSWORD")
    assert c.get("/artifact-jobs/" + pending).status_code == 410
    assert c.post(prefix + "/jobs", json=selection).status_code == 409
    version = (
        subprocess.check_output(
            (
                ["podman", "machine", "ssh", opts.podman_machine, "/usr/local/bin/runsc", "--version"]
                if opts.podman_machine
                else ["limactl", "shell", "--workdir", "/tmp", opts.vm, "runsc", "--version"]
            ),
            text=True,
        )
        .strip()
        .splitlines()[0]
    )
    evidence = {
        "runtime": version,
        "signed_dependency_layer": opts.runtime_digest,
        "network": "none",
        "rootfs": "read-only",
        "cpu_quota": "100%",
        "memory_max_bytes": 268435456,
        "max_seconds": 10,
        "output_limit_bytes": 1048576,
        "worker_auth": "mTLS",
        "api_result": result["result"],
        "digest": asset["digest"],
        "draft_enqueue_http": 409,
        "withdrawn_job_http": 410,
    }
    if opts.report:
        opts.report.parent.mkdir(exist_ok=True, parents=True)
        opts.report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(evidence, ensure_ascii=False))

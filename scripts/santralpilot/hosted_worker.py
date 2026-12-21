"""Run yont.io's bounded C01 jobs on the enrolled Mac or GPU, over outbound HTTPS."""

import argparse
import fcntl
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

import httpx
from host_metrics import monitor

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
PORTAL = os.environ.get("YONT_IO_PUBLIC_ORIGIN", "").rstrip("/")
MODEL = "http://127.0.0.1:18917"
ALIAS = "santralpilot-c01"


def artifact_pin(name, default):
    key = f"YONT_IO_C01_{name}_SHA256"
    value = os.environ.get(key) or default
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError(f"Expected a lowercase SHA-256 digest in {key}")
    return value


ADAPTER = artifact_pin("ADAPTER", "6f51047c0f922ab35d72ea3595f7e4048832f025632da6eb0edef050ea311f36")
BASE = artifact_pin("BASE", "7008451fb69ae25734fcdcc945ffe375c1e04c6d38ea22370562de16f20f6f56")
DATA = artifact_pin("DATA", "814fe4eddcf5e4db287799110f43193de14485544da2d3520b6b93aef47f161d")
LAB = Path(os.environ.get("YONT_IO_C01_HOME", Path.home() / ".local/share/yont-io/c01"))
PRIVATE = LAB / "hosted"
MANIFEST = LAB / "exports/bundle.json"
TRAIN_PYTHON = Path.home() / ".unsloth/studio/unsloth_studio/bin/python"
ANALYTICS = PRIVATE / "analytics/bin/python"
BIN = PRIVATE / "yont-io-condition"
AUTHORITY = "/api/v1/santralpilot/machine"
HES = "/sites/demo-hes" + AUTHORITY


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inputs(lane):
    if lane == "training-gpu":
        if not TRAIN_PYTHON.is_file() or sha(LAB / "pilot/train.jsonl") != DATA:
            raise ValueError("Frozen training inputs unavailable")
        return
    b = json.loads(MANIFEST.read_bytes())
    if b["alias"] != ALIAS or b["base"]["sha256"] != BASE or b["adapter"]["sha256"] != ADAPTER:
        raise ValueError("Unexpected model package")
    for key in ("base", "adapter", "server"):
        if sha(MANIFEST.parent / b[key]["path"]) != b[key]["sha256"]:
            raise ValueError("Model package integrity check failed")
    with httpx.Client(base_url=MODEL, trust_env=False, timeout=6) as client:
        r = client.get("/v1/models")
        r.raise_for_status()
        if ALIAS not in [m["id"] for m in r.json()["data"]]:
            raise ValueError("Local model unavailable")


def elapsed_ms(start):
    return round((time.monotonic() - start) * 1000, 2)


def triage(job, timing, report=None):
    from yont_io.c01_pilot import model_recommendation

    pkt = job["packet"]
    if pkt["case"] != "C01" or pkt["severity"] == "critical" or job["language"] not in ("en", "tr"):
        raise ValueError("Unexpected inference packet")
    stats = []
    start = time.monotonic()
    with httpx.Client(base_url=MODEL, trust_env=False, timeout=45) as local:

        def invoke(messages, tools=None):
            body = {
                "model": ALIAS,
                "messages": messages,
                "temperature": 0,
                "max_tokens": 256,
                "chat_template_kwargs": {"enable_thinking": False},
            }
            if tools:
                body["tools"] = tools
                response = local.post("/v1/chat/completions", json=body)
                response.raise_for_status()
                obj = response.json()
                stats.append(obj.get("timings", {}))
                timing["tool_ms"] = elapsed_ms(start)
                return obj["choices"][0]["message"]
            # The answer starts after the scoped evidence tool call. Measure the
            # first non-empty answer delta, independently from prompt evaluation.
            parts = []
            native = {}
            with local.stream("POST", "/v1/chat/completions", json={
                **body, "stream": True, "stream_options": {"include_usage": True}
            }) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line.startswith("data: {"):
                        continue
                    chunk = json.loads(line[6:])
                    native = chunk.get("timings") or native
                    for choice in chunk.get("choices", []):
                        piece = choice.get("delta", {}).get("content")
                        if piece:
                            if not parts and piece.strip():
                                timing["first_output_ms"] = elapsed_ms(start)
                                if report:
                                    report("first_output")
                            if piece.strip() or parts:
                                parts.append(piece)
            stats.append(native)
            return {"role": "assistant", "content": "".join(parts)}

        def read_packet():
            if report:
                report("evidence_read")
            return pkt

        queue, ids = model_recommendation(pkt["case_ref"], job["language"], invoke, read_packet)
        timing["model_ms"] = elapsed_ms(start)
        for src, dst in (("prompt_ms", "prompt_ms"), ("predicted_ms", "decode_ms"), ("predicted_n", "output_tokens")):
            if all(src in item for item in stats):
                timing[dst] = sum(item[src] for item in stats)
        return {"asof": pkt["asof"], "sources": ids, "queue": queue}


def command(args, out, cancelled, limit):
    env = dict(
        os.environ,
        PYTHONPATH=str(ROOT / "server"),
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_DATASETS_OFFLINE="1",
        OMP_NUM_THREADS="2",
    )
    with (out / "execution.log").open("ab") as log:
        proc = subprocess.Popen(
            list(map(str, args)),
            cwd=out,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + limit
            while proc.poll() is None:
                if cancelled.wait(0.5) or time.monotonic() > deadline:
                    raise TimeoutError("Lease ended or job exceeded time budget")
            if proc.returncode:
                raise RuntimeError("Fixed job failed")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()


def execute(lane, job, out, cancelled, timing, report=None):
    kind = job["kind"]
    if lane == "training-gpu" and kind == "train":
        command(
            [
                TRAIN_PYTHON,
                SCRIPTS / "train.py",
                LAB / "models/qwen35",
                LAB / "pilot/train.jsonl",
                out / "adapter",
                "--steps",
                "20",
            ],
            out,
            cancelled,
            3600,
        )
        result = json.loads((out / "adapter/run.json").read_bytes())
        if "seconds" in result:
            timing["train_ms"] = round(result["seconds"] * 1000, 2)
        return {k: result[k] for k in ("steps", "changed_tensors", "data_sha256", "adapter_sha256")}
    if lane != "inference-mac":
        raise ValueError("Unexpected job for worker")
    if kind in ("trial", "alarm"):
        return triage(job, timing, report)
    if kind == "benchmark":
        path = out / "benchmark.json"
        command([sys.executable, SCRIPTS / "handoff_replay.py", MANIFEST, path], out, cancelled, 1800)
        report = json.loads(path.read_bytes())
        return {k: report[k] for k in ("episodes", "tasks", "totals", "protocol_sha256")}
    if kind == "detector":
        start = time.monotonic()
        command([sys.executable, SCRIPTS / "design.py", ALIAS, out, "--url", MODEL], out, cancelled, 90)
        timing["design_ms"] = elapsed_ms(start)
        start = time.monotonic()
        path = out / "metrics.json"
        command(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                "(version 1)(allow default)(deny network*)",
                ANALYTICS,
                SCRIPTS / "replay.py",
                PRIVATE / "synthetic",
                BIN,
                path,
                "--recipe",
                out / "recipe.json",
            ],
            out,
            cancelled,
            300,
        )
        timing["replay_ms"] = elapsed_ms(start)
        result = json.loads(path.read_bytes())
        return {
            "recipe": result["recipe"],
            "metrics": {
                k: result[k]
                for k in ("kmeans_regime_ARI", "kmeans_seed_stability_ARI", "rolling_median_MAD", "yont_io_PCA")
            },
        }
    raise ValueError("Unexpected job")


def handle(client, prefix, lane, job):
    ident = str(UUID(job["id"]))
    url = prefix + "/" + ident
    lease = {"lease": job["lease"]}
    cancelled = threading.Event()

    def renew():
        last = time.monotonic()
        while not cancelled.wait(15):
            try:
                r = client.post(url + "/renew", json=lease)
                if r.status_code in (401, 403, 409):
                    break
                r.raise_for_status()
                last = time.monotonic()
            except httpx.HTTPError:
                if time.monotonic() - last < 55:
                    continue
                break
        cancelled.set()

    watcher = threading.Thread(target=renew, daemon=True)
    watcher.start()
    out = PRIVATE / "runs" / ident
    start = time.monotonic()
    timing = {}
    def send_progress(phase):
        try:
            client.post(url + "/progress", json={**lease, "phase": phase}, timeout=2).raise_for_status()
        except httpx.HTTPError:
            # Missing receipts stay missing. Reporting a milestone cannot prevent inference.
            pass

    try:
        try:
            out.mkdir(mode=0o700, parents=True, exist_ok=False)
            with ThreadPoolExecutor(max_workers=1) as events:
                def report(phase):
                    events.submit(send_progress, phase)
                response = {"result": execute(lane, job, out, cancelled, timing,
                                               report if job.get("journey_version") == 1 else None)}
        except (httpx.TransportError, httpx.HTTPStatusError):
            response = {"error": "model_unavailable"}
        except (KeyError, ValueError, IndexError, TypeError):
            response = {"error": "invalid_response"}
        except (OSError, RuntimeError, subprocess.SubprocessError):
            response = {"error": "execution_failed"}
        timing["host_ms"] = elapsed_ms(start)
        response["timing"] = timing
        if out.is_dir():
            (out / "result.json").write_text(json.dumps(response, ensure_ascii=False) + "\n")
        while not cancelled.is_set():
            try:
                payload = {**lease, **response}
                if not job.get("timing_version"):
                    payload.pop("timing", None)
                r = client.post(url + "/finish", json=payload)
                if r.status_code in (401, 403, 409, 422):
                    break
                r.raise_for_status()
                print(ident, job["kind"], r.json()["state"], flush=True)
                break
            except httpx.HTTPError:
                cancelled.wait(3)
    finally:
        cancelled.set()
        watcher.join()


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
    inputs(args.lane)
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
        paths = [AUTHORITY, HES] if args.lane == "inference-mac" and not args.staging_port else [AUTHORITY]
        with httpx.Client(
            base_url=origin, headers=headers, timeout=10, follow_redirects=False, trust_env=False
        ) as client, monitor(client, AUTHORITY + "/telemetry", args.lane):
            next_health = 0.0
            while True:
                if args.lane == "inference-mac" and time.monotonic() >= next_health:
                    with httpx.Client(base_url=MODEL, trust_env=False, timeout=5) as local:
                        local.get("/health").raise_for_status()
                    next_health = time.monotonic() + 30
                for prefix in paths:
                    try:
                        response = client.post(prefix + "/lease")
                        response.raise_for_status()
                        if job := response.json():
                            if job["kind"] == "decision" and prefix == AUTHORITY:
                                handle_decision(client, args.lane, job)
                            else:
                                handle(client, prefix, args.lane, job)
                    except httpx.HTTPError as error:
                        print(
                            prefix,
                            type(error).__name__,
                            getattr(getattr(error, "response", None), "status_code", ""),
                            flush=True,
                        )
                        time.sleep(10)
                time.sleep(2)


if __name__ == "__main__":
    main()

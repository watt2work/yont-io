"""Benchmark a single Metal model in an outbound-network-denied process, with live service probes."""

import argparse
import fcntl
import hashlib
import json
import math
import os
import socket
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen

from benchmark import http, run

PROFILE = "(version 1)(allow default)(deny network-outbound)"
SERVER = "/opt/homebrew/bin/llama-server"


def stamp():
    swap = subprocess.check_output(["sysctl", "-n", "vm.swapusage"], text=True).strip()
    pressure = subprocess.check_output(["/usr/bin/memory_pressure", "-Q"], text=True).strip().splitlines()[-1]
    return {"swap": swap, "memory_pressure": pressure}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def probe():
    start = time.monotonic()
    try:
        ready = http("http://127.0.0.1:18460/health/ready", timeout=3)
        yont_io = ready.get("status") == "ready"
    except OSError:
        yont_io = False
    latency = time.monotonic() - start
    services = subprocess.check_output(["launchctl", "list"], text=True)
    meet = any(
        line.split()[-1:] == ["com.watt2work.meet"] and line.split()[0].isdigit()
        for line in services.splitlines()
    )
    return {"yont_io_ready": yont_io, "yont_io_s": latency, "meet_process": meet}


def token_ids(url, text):
    return http(url + "/tokenize", {"content": text, "add_special": False, "parse_special": True})["tokens"]


def measure(url, task, ordinal):
    packet = task["packet"]
    messages = task["messages"] + [
        {"role": "assistant", "content": "Read snapshot."},
        {"role": "user", "content": json.dumps(packet) + "\nReturn the queue and cite evidence."},
    ]
    rendered = http(
        url + "/apply-template", {"messages": messages, "chat_template_kwargs": {"enable_thinking": False}}
    )
    prompt = token_ids(url, rendered["prompt"])
    prefix = token_ids(url, f"Historical synthetic context sample {ordinal}. ")
    history = token_ids(url, json.dumps(packet, ensure_ascii=False) + "\n")
    extra = 2048 - len(prompt) - len(prefix)
    if extra < 0:
        raise ValueError("Fixture exceeds 2048 tokens")
    tokens = prefix + (history * (extra // len(history) + 1))[:extra] + prompt
    req = Request(
        url + "/completion",
        data=json.dumps(
            {
                "prompt": tokens,
                "n_predict": 128,
                "stream": True,
                "temperature": 0,
                "cache_prompt": False,
                "seed": 3407,
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    t = time.monotonic()
    first = None
    predicted = None
    with urlopen(req, timeout=90) as resp:
        for line in resp:
            if not line.startswith(b"data:"):
                continue
            payload = line[5:].strip()
            if payload == b"[DONE]":
                break
            obj = json.loads(payload)
            content = obj.get("content", "").strip()
            if first is None and content and content not in ("<think>", "</think>"):
                first = time.monotonic() - t
            if obj.get("stop"):
                predicted = obj.get("tokens_predicted", obj.get("timings", {}).get("predicted_n"))
    return {
        "prompt_tokens": len(tokens),
        "output_tokens": predicted,
        "first_visible_s": first,
        "total_s": time.monotonic() - t,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("arm")
    p.add_argument("model", type=Path)
    p.add_argument("data", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--adapter", type=Path)
    p.add_argument("--server", default=SERVER)
    p.add_argument(
        "--qwen4-ssd", action="store_true", help="Use the Qwen4-compatible Metal build with an mmap engram"
    )
    p.add_argument(
        "--field-catalog", type=Path, help="Exercise the native public-reference tool on the pilot model"
    )
    p.add_argument("--requests", type=int, default=0)
    p.add_argument("--split", action="append", choices=["dev", "blind"], default=[])
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    # Serialize our pilot processes without disturbing an existing team service.
    lock = open(Path(tempfile.gettempdir()) / "watt2work-santralpilot-c01.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    args = [
        "/usr/bin/sandbox-exec",
        "-p",
        PROFILE,
        a.server,
        "--model",
        str(a.model.resolve()),
        "--alias",
        a.arm,
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--ctx-size",
        "4096",
        "--parallel",
        "1",
        "--offline",
        "--no-webui",
        "--jinja",
        "--reasoning-budget",
        "0",
    ]
    if a.qwen4_ssd:
        args += [
            "--load-mode",
            "mmap",
            "--lazy-mode",
            "on",
            "--gpu-layers",
            "16",
            "-ot",
            "per_layer_token_embd=CPU",
        ]
    else:
        args += ["--gpu-layers", "99"]
    if a.adapter:
        args += ["--lora", str(a.adapter.resolve())]
    info = {
        "arm": a.arm,
        "model_sha256": sha(a.model),
        "adapter_sha256": sha(a.adapter) if a.adapter else None,
        "server_version": subprocess.check_output(
            [a.server, "--version"], stderr=subprocess.STDOUT, text=True
        ).strip(),
        "outbound_network": "denied by sandbox-exec",
        "memory_before": stamp(),
        "before": probe(),
        "warm": [],
    }
    tasks = [json.loads(s) for s in (a.data / "dev.jsonl").read_text().splitlines()]
    if not info["before"]["yont_io_ready"] or not info["before"]["meet_process"]:
        raise RuntimeError("Required team service not ready")
    # Check the sandbox restriction against a known healthy loopback server; loading weights uses only local files.
    netcheck = subprocess.run(
        [
            "/usr/bin/sandbox-exec",
            "-p",
            PROFILE,
            "/usr/bin/curl",
            "--noproxy",
            "*",
            "-fsS",
            "--connect-timeout",
            "2",
            "http://127.0.0.1:18460/health/ready",
        ],
        capture_output=True,
    )
    if not netcheck.returncode:
        raise RuntimeError("Network-denial probe did not fail")
    info["sandbox_probe_exit"] = netcheck.returncode
    log = (a.out / "server.log").open("w")
    start = time.monotonic()
    process = subprocess.Popen(args, stdout=log, stderr=log, env={**os.environ, "HF_HUB_OFFLINE": "1"})
    try:
        while time.monotonic() - start < 150:
            if process.poll() is not None:
                raise RuntimeError("Server exited during load, see server.log")
            try:
                if http(url + "/health", timeout=2).get("status") == "ok":
                    break
            except OSError:
                pass
            time.sleep(0.35)
        else:
            raise TimeoutError("model load timeout")
        info["load_s"] = time.monotonic() - start
        if a.requests:
            info["cold"] = measure(url, tasks[0], 0)
            for i in range(a.requests):
                row = measure(url, tasks[i % len(tasks)], i + 1)
                row.update(probe())
                row["rss_kib"] = int(
                    subprocess.check_output(["ps", "-o", "rss=", "-p", str(process.pid)], text=True)
                )
                info["warm"].append(row)
                (a.out / "latency.json").write_text(json.dumps(info, indent=2) + "\n")

            def p95(key):
                vals = [r[key] for r in info["warm"]]
                if any(v is None for v in vals):
                    return None
                return sorted(vals)[math.ceil(0.95 * len(vals)) - 1]

            info["p95_first_s"], info["p95_total_s"] = p95("first_visible_s"), p95("total_s")
            info["p95_yont_io_s"] = p95("yont_io_s")
            info["median_output_tokens"] = statistics.median(x["output_tokens"] for x in info["warm"])
            info["timing_gate"] = bool(
                a.requests >= 50
                and info["p95_first_s"] is not None
                and info["p95_first_s"] <= 10
                and info["p95_total_s"] <= 30
                and all(x["yont_io_ready"] and x["meet_process"] for x in info["warm"])
            )
        pkt = tasks[0]["packet"]
        native = http(
            url + "/v1/chat/completions",
            {
                "model": a.arm,
                "messages": tasks[0]["messages"],
                "tools": tasks[0]["tools"],
                "temperature": 0,
                "max_tokens": 128,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )["choices"][0]["message"]
        info["native_tool_calls"] = native.get("tool_calls", [])
        calls = info["native_tool_calls"]
        try:
            info["native_tool_ok"] = bool(
                len(calls) == 1
                and calls[0]["function"]["name"] == "read_c01_evidence"
                and json.loads(calls[0]["function"]["arguments"]) == {"case_ref": pkt["case_ref"]}
            )
        except (ValueError, KeyError, TypeError):
            info["native_tool_ok"] = False
        (a.out / "native.json").write_text(
            json.dumps({"native_tool_ok": info["native_tool_ok"], "calls": calls}) + "\n"
        )
        if a.field_catalog:
            from field_probe import probe_reference

            info["field_reference"] = probe_reference(url, a.arm, a.field_catalog)
        from design import design

        info["valid_design"] = design(a.arm, a.out, url)
        for split in a.split:
            run(a.arm, split, a.data, a.out / split, url)
    finally:
        info["memory_after"] = stamp()
        info["after"] = probe()
        process.terminate()
        try:
            process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        log.close()
        (a.out / "runtime.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    main()

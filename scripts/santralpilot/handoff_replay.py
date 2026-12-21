"""Compare two routing rules on one native model answer per language and frozen synthetic case."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fixtures import ROOT, episode
from yont_io.c01_pilot import compact, measurement_checks, model_recommendation, routed_recommendation

SCENARIOS = ROOT / "tests/fixtures/handoff-scenarios.json"


def packet_for(case):
    packet, _, _ = episode(case["family"], case["rep"])
    readings = [r for r in packet["readings"] if r["id"] not in case.get("omit", [])]
    for reading in readings:
        reading["calibration_revision"] = None if reading["id"] in case.get("no_certificate", []) else 1
        if reading["id"] in case.get("bad_quality", []):
            reading["quality"] = "unverified"
    packet["readings"] = readings
    packet["calibration_status"] = (
        "verified" if readings and all(r["calibration_revision"] for r in readings) else "unverified"
    )
    return packet


def legacy_queue(raw, packet):
    # Version 1 receipt at baseline_protocol. An invalid native answer was handled by the caller.
    if raw != "shift_lead" and (
        packet["calibration_status"] != "verified" or any(r["quality"] != "good" for r in packet["readings"])
    ):
        return "instrumentation"
    return raw


def replay(client, alias, case, language):
    packet = packet_for(case)
    checks = measurement_checks(packet)
    raw, sources, error, calls = None, [], None, 0

    def invoke(messages, tools=None):
        nonlocal calls
        calls += 1
        body = {
            "model": alias,
            "temperature": 0,
            "max_tokens": 256,
            "messages": messages,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if tools:
            body["tools"] = tools
        response = client.post("/v1/chat/completions", json=body)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]

    bypass = packet["severity"] == "critical" or not packet["readings"]
    if bypass:
        old = new = "shift_lead"
    else:
        try:
            raw, sources = model_recommendation(packet["case_ref"], language, invoke, lambda: packet)
            old = legacy_queue(raw, packet)
            new, _ = routed_recommendation(raw, checks)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            error = type(exc).__name__
            old = new = "shift_lead"
    return {
        "scenario": case["name"],
        "language": language,
        "packet_sha256": hashlib.sha256(compact(packet).encode()).hexdigest(),
        "model_queue": raw,
        "model_http_calls": calls,
        "cited": sources,
        "error": error,
        "expected_queue": case["queue"],
        "v1_queue": old,
        "v2_queue": new,
        "checks": checks,
        "v1_queue_pass": error is None and old == case["queue"],
        "v2_queue_pass": error is None and new == case["queue"],
        "checks_pass": checks == case["checks"],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--url", default="http://127.0.0.1:18917")
    args = p.parse_args()
    url = urlsplit(args.url)
    if (
        url.scheme != "http"
        or url.hostname not in {"127.0.0.1", "localhost", "::1"}
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in ("", "/")
    ):
        p.error("Use the loopback URL of the verified C01 service.")
    if args.output.exists():
        p.error("Use a new output file for first-attempt receipts.")
    bundle = json.loads(args.bundle.read_text())
    protocol = json.loads(SCENARIOS.read_bytes())
    with httpx.Client(base_url=args.url, timeout=90, trust_env=False) as client:
        models = client.get("/v1/models")
        models.raise_for_status()
        if bundle["alias"] not in {m["id"] for m in models.json()["data"]}:
            p.error("The expected C01 model is unavailable.")
        rows = [replay(client, bundle["alias"], c, lang) for c in protocol["cases"] for lang in ("en", "tr")]
    totals = {k: sum(row[k] for row in rows) for k in ("v1_queue_pass", "v2_queue_pass", "checks_pass")}
    report = {
        "scope": protocol["scope"],
        "protocol_sha256": hashlib.sha256(SCENARIOS.read_bytes()).hexdigest(),
        "baseline_protocol": protocol["baseline_protocol"],
        "base_sha256": bundle["base"]["sha256"],
        "adapter_sha256": bundle["adapter"]["sha256"],
        "episodes": len(protocol["cases"]),
        "tasks": len(rows),
        "totals": totals,
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        path = Path(tmp) / "report.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        # Linking an already complete file also makes concurrent first-attempt receipts immutable.
        args.output.hardlink_to(path)
    print(json.dumps(totals))


if __name__ == "__main__":
    main()

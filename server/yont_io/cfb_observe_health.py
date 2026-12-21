"""Readiness for the synthetic CFB Events pipeline via its provisioned dashboard."""

import hashlib
import os
import time
from functools import cache
from threading import Lock

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from .config import settings

router = APIRouter()
GRAFANA = "http://cfb-grafana:3000/cfb-observe"
UID = "yont-io-cfb-ml"
SCOPE = 'site_id="demo-termik",equipment_id="cfb-sim-1"'
PREFIX = "yont_io_cfb_monitor_"
_lock = Lock()
_next_probe = 0.0
_last = None


@cache
def releases():
    from .cfb_models import CASES, reference_model

    return {case: reference_model(case) for case in CASES}


def query(client, expression):
    response = client.get(f"{GRAFANA}/api/datasources/proxy/uid/cfb-prom/api/v1/query", params={"query": expression})
    body = response.raise_for_status().json()
    if body["status"] != "success" or body["data"]["resultType"] != "vector":
        raise ValueError("Missing Prometheus response")
    return body["data"]["result"]


def probe(client, now):
    from .cfb_coverage import signal_groups
    from .cfb_models import channel_inventory

    board = client.get(f"{GRAFANA}/api/dashboards/uid/{UID}").raise_for_status().json()["dashboard"]
    plots = [t["expr"] for panel in board["panels"] for t in panel.get("targets", [])
             if t.get("datasource", {}).get("uid") == "cfb-prom"]
    if board["uid"] != UID or any(not any(PREFIX + measure in expr for expr in plots)
                                  for measure in ("score", "valid", "anomaly", "model_info", "measurement", "regime", "test_f1", "channel_info")):
        raise ValueError("Incomplete CFB dashboard")
    series = query(client, f"{PREFIX}sample_timestamp_seconds{{{SCOPE}}} * on(site_id,equipment_id,case_id) "
                   f"group_left(version,kind) ({PREFIX}model_info{{{SCOPE}}} == 1)")
    packages = releases()
    samples = {r["metric"]["case_id"]: (r["metric"]["version"], float(r["value"][1])) for r in series}
    if len(series) != len(packages) or packages.keys() != samples.keys() or any(
        ver != packages[case]["version"] or not -5 <= now - ts <= 120 for case, (ver, ts) in samples.items()
    ):
        raise ValueError("Missing, stale or mismatched Events release")
    # Stopped equipment or a replay boundary can legitimately suspend individual cases.
    decisions = query(client, f"max_over_time({PREFIX}valid{{{SCOPE}}}[5m]) == 1")
    recent_cases = {row["metric"]["case_id"] for row in decisions} & packages.keys()
    if not recent_cases:
        raise ValueError("No recently scored advisory")
    catalog = channel_inventory()
    expected = {(ch["tag"], ch["unit"]) for ch in catalog}
    conditional = {(ch["tag"], ch["unit"]) for ch in catalog if ch.get("intermittent")}

    def recent_channels(metric):
        rows = query(client, f"max by(tag,unit) (present_over_time({PREFIX}{metric}{{{SCOPE}}}[5m]))")
        return {(row["metric"]["tag"], row["metric"]["unit"]) for row in rows}

    # An event clock may have a real, quality-marked historian receipt with no event time.
    if not expected.issubset(recent_channels("channel_info")):
        raise ValueError("Missing historian channel receipt or unit")
    if not (expected - conditional).issubset(recent_channels("measurement")):
        raise ValueError("Missing recent numeric measurement or unit")
    fingerprint = hashlib.sha256("\n".join(f"{c}={p['version']}" for c, p in sorted(packages.items())).encode())
    rules = sum(p["kind"] == "archive_check" for p in packages.values())
    return {"status": "ready", "source": "synthetic/cfb", "cases": len(packages),
            "clustered_models": len(packages) - rules, "rule_checks": rules, "channels": len(expected),
            "recently_scored_cases": len(recent_cases), "intermittent_channels": len(conditional),
            "source_signal_groups": sum(len(signal_groups(case_id)) for case_id in packages),
            "release_sha256": fingerprint.hexdigest(), "source_time": int(min(ts for _, ts in samples.values()))}


@router.get("/health/cfb-monitor", include_in_schema=False)
def health():
    global _next_probe, _last
    if not settings.fleet_progress_file or os.getenv("YONT_IO_CFB_OBSERVE") != "1":
        raise HTTPException(404)
    with _lock:
        if time.monotonic() >= _next_probe:
            try:
                with httpx.Client(timeout=3, trust_env=False) as client:
                    _last = probe(client, time.time())
            except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
                _last = None
            _next_probe = time.monotonic() + 10
        return JSONResponse(_last or {"status": "unavailable"}, status_code=200 if _last else 503,
                            headers={"Cache-Control": "no-store"})

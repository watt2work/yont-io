"""Hosted readiness from a provisioned Grafana dashboard and its scraped model observations."""

import os
import time
from functools import cache
from threading import Lock

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from .config import settings
from .hydro_stream_model_catalog import channel_inventory
from .hydro_stream_models import reference_model

router = APIRouter()
GRAFANA = "http://hydro-grafana:3000/hydro-observe"
DASHBOARD = "yont-io-hydro-ml"
CASES = {f"C{number:02d}" for number in range(1, 18)}
# An event-conditioned case may legitimately be waiting for the next valve movement or unit sequence.
SCOPE = 'site_id="demo-hes",equipment_id="generator-1"'
SOURCE_TIME = f"yont_io_hydro_monitor_sample_timestamp_seconds{{{SCOPE}}}"
_lock = Lock()
_next_probe = 0.0
_last = None


@cache
def first_out_release():
    package = reference_model("C16", cadence_seconds=15)
    return package["schema_version"], package["version"]


def query(client, expression):
    series = client.get(
        f"{GRAFANA}/api/datasources/proxy/uid/hydro-prom/api/v1/query", params={"query": expression},
    ).raise_for_status().json()
    if series["status"] != "success" or series["data"]["resultType"] != "vector":
        raise ValueError("Model series unavailable")
    return series["data"]["result"]


def probe(client, now):
    dashboard = client.get(f"{GRAFANA}/api/dashboards/uid/{DASHBOARD}").raise_for_status().json()
    board = dashboard["dashboard"]
    targets = [target["expr"] for panel in board.get("panels", []) for target in panel.get("targets", [])
               if target.get("datasource", {}).get("uid") == "hydro-prom" and isinstance(target.get("expr"), str)]
    first_out_metrics = ("decision", "trip_timestamp_seconds", "critical_group")
    if board["uid"] != DASHBOARD or any(
        not any(f"yont_io_hydro_monitor_first_out_{name}" in expr for expr in targets) for name in first_out_metrics
    ):
        raise ValueError("Dashboard provisioning is incomplete")
    schema, version = first_out_release()
    current_models = (
        f"{SOURCE_TIME} and on (site_id,equipment_id,case_id) "
        f'(yont_io_hydro_monitor_model_info{{{SCOPE},kind="cluster",case_id!~"C16|C17"}} == 1 or '
        f'yont_io_hydro_monitor_model_info{{{SCOPE},kind="rule",case_id="C17"}} == 1 or '
        f'yont_io_hydro_monitor_model_info{{{SCOPE},kind="rule",case_id="C16",version="{version}"}} == 1) '
        f'and on () (count(yont_io_hydro_monitor_regime{{{SCOPE}}} == 1) > 0)'
    )
    samples = {r["metric"]["case_id"]: float(r["value"][1]) for r in query(client, current_models)}
    if samples.keys() != CASES or any(not -5 <= now - ts <= 120 for ts in samples.values()):
        raise ValueError("Missing or stale model evidence")
    # A quality drill can mark a tag bad for a single window. Require every tag and unit in recent scrape history.
    tags = query(client, f"max by (tag, unit) (present_over_time(yont_io_hydro_monitor_measurement{{{SCOPE}}}[5m]))")
    observed = {(r["metric"].get("tag"), r["metric"].get("unit")) for r in tags}
    catalog = channel_inventory()
    if any((ch["tag"], ch["unit"]) not in observed for ch in catalog):
        raise ValueError("Missing tag evidence")
    return {"status": "ready", "source": "synthetic", "cases": len(samples), "clustered_models": len(samples) - 2,
            "channels": len(catalog), "extension_channels": sum(ch["source"] == "synthetic-hydro-extension" for ch in catalog),
            "first_out_schema": schema, "first_out_version": version, "source_time": int(min(samples.values()))}


@router.get("/health/hydro-monitor", include_in_schema=False)
def health():
    global _last, _next_probe
    if not settings.fleet_progress_file or os.getenv("YONT_IO_HYDRO_OBSERVE") != "1":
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

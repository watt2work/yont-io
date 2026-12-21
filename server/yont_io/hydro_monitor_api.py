"""Permissioned facility monitoring and private synthetic demo telemetry."""

import json
import math
import os
import secrets
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse

from . import hydro_monitor as monitor
from .admin_operations import module_connections_enabled
from .auth import require_asset, require_role
from .config import settings
from .db import connect
from .hydro_cases import MANAGERS, Equipment, User, local_site
from .hydro_stream_model_c16 import CRITICAL_GROUPS, REQUIRED_MASK

router = APIRouter()
SCOPE = (monitor.SITE, monitor.EQUIPMENT)
COLUMNS = "case_id,version,window_start,window_end,result,input_sha256,evaluated_at"
Limit = Annotated[int, Query(ge=1, le=200)]
VERIFY_LOCK = Lock()
GAUGES = {
    "score": "Last finite advisory score from the committed synthetic historian window.",
    "anomaly": "Whether the last scored synthetic window raised an advisory.",
    "sample_timestamp_seconds": "Historian epoch time of the last processed synthetic window.",
    "valid": "Whether the last processed synthetic window produced a score.",
    "regime": "Operating regime in the latest synthetic window when assigned.",
    "test_f1": "Held-out F1 from the active synthetic reference model.",
    "measurement": "Last good synthetic historian value for the tag.",
    "model_info": "Version of the active synthetic monitor artifact.",
    "first_out_trip_timestamp_seconds": "Source time of the last retained window with a confirmed synthetic trip marker.",
    "first_out_critical_group": "Record group complete in the last marked trip window (1 complete, 0 incomplete).",
    "first_out_decision": "Last marked trip decision: 0 unresolved, 1 A, 2 B, 3 insufficient evidence, 4 legacy unnamed candidate.",
}


def authorized_scope(db, p, site_id, equipment_id):
    site = local_site(p, site_id)
    require_asset(p, site, equipment_id)
    if not monitor.configured() or equipment_id != monitor.EQUIPMENT or not monitor.installed_equipment(db):
        raise HTTPException(404, "Synthetic hydro monitoring is unavailable for this equipment.")
    return site, equipment_id


def known_case(case_id):
    if case_id not in monitor.CASES:
        raise HTTPException(404, "Hydro case not found.")


@router.get("/hydro-monitor")
def availability(p: User, site_id: str | None = None):
    site = local_site(p, site_id)
    granted = p.equipment_ids is None or monitor.EQUIPMENT in p.equipment_ids
    equipment = None
    can_verify = False
    if monitor.configured() and granted:
        with connect() as db:
            equipment = monitor.installed_equipment(db)
            can_verify = bool(equipment and p.roles & MANAGERS and module_connections_enabled(db, site, {"artifacts"}))
    return {
        "site_id": site,
        "enabled": bool(equipment),
        "can_verify": can_verify,
        "equipment": [equipment] if equipment else [],
        "grafana_enabled": bool(equipment and os.getenv("YONT_IO_HYDRO_DASHBOARD_AVAILABLE") == "1"),
    }


@router.get("/hydro-monitor/access", status_code=204)
def access(equipment_id: Equipment, p: User, site_id: str | None = None):
    with connect() as db:
        authorized_scope(db, p, site_id, equipment_id)
    return Response(status_code=204)


def latest_signals(db, now):
    rows = monitor.window_readings(db, now - timedelta(seconds=monitor.REPLAY_SECONDS), now)
    latest = {}
    for row in rows:
        tag = row["tag"]
        if tag not in latest or row["timestamp"] > latest[tag]["timestamp"]:
            latest[tag] = row
    return latest


def read_signals(db, case_id):
    latest = latest_signals(db, datetime.now(UTC))
    signals = []
    for tag, channel in monitor.channels().items():
        if case_id not in channel["cases"]:
            continue
        row = latest.get(tag, {})
        source = monitor.EXTENSION_SOURCE if monitor.extension_channel(channel) else monitor.ORIGINAL_SOURCE
        good = row.get("quality") == "good" and row.get("unit") == channel["unit"]
        signals.append(
            {
                "tag": tag, "signal": tag, "sensor_id": channel["sensor_id"], "unit": channel["unit"],
                "source": row.get("source", source), "tr": channel.get("tr", tag), "en": channel.get("en", tag),
                "value": finite(row.get("value")) if good else None,
                "observed_at": row.get("timestamp"),
            }
        )
    return signals


def active_model(db, scope, case_id):
    return db.execute(
        """SELECT package,version,created_at FROM sw_hydro_monitor_model
           WHERE (site_id,equipment_id,case_id)=(%s,%s,%s) AND active""",
        (*scope, case_id),
    ).fetchone()


def last_trip_window(db, scope):
    # Older rules supplied an assessment only after observing a trip. A v2 null marker is unknown.
    return db.execute(
        "SELECT " + COLUMNS + """ FROM sw_hydro_monitor_score
           WHERE (site_id,equipment_id)=(%s,%s) AND case_id='C16'
             AND (result @> '{"trip_observed":true}'
                  OR (NOT (result ? 'trip_observed') AND result->>'status'='ok'
                      AND result->>'assessment' IN ('first_out_candidate','unresolved')))
           ORDER BY window_end DESC,evaluated_at DESC,version DESC LIMIT 1""",
        scope,
    ).fetchone()


@router.get("/hydro-monitor/cases/{case_id}")
def case_monitor(case_id: str, equipment_id: Equipment, p: User, site_id: str | None = None, limit: Limit = 50):
    from .hydro_stream_models import summary_indicators

    with connect() as db:
        scope = authorized_scope(db, p, site_id, equipment_id)
        known_case(case_id)
        current = active_model(db, scope, case_id)
        items = []
        if current:
            items = db.execute(
                "SELECT " + COLUMNS + """ FROM sw_hydro_monitor_score
                   WHERE (site_id,equipment_id,case_id,version)=(%s,%s,%s,%s) ORDER BY window_end DESC LIMIT %s""",
                (*scope, case_id, current["version"], limit),
            ).fetchall()
        signals = read_signals(db, case_id)
        trip = {"latest_trip": last_trip_window(db, scope)} if case_id == "C16" else {}
    return {
        "site_id": scope[0], "equipment_id": scope[1], "case_id": case_id, "source": monitor.PROVENANCE,
        "model": {**current["package"], "created_at": current["created_at"]} if current else None,
        "items": items, "latest": items[0] if items else None, **trip,
        "indicators": summary_indicators(case_id, [row["result"] for row in reversed(items)]),
        "signals": signals, "cadence_seconds": monitor.CADENCE_SECONDS, "window_seconds": monitor.WINDOW_SECONDS,
    }


@router.post("/hydro-monitor/cases/{case_id}/verify")
def verify_model(case_id: str, equipment_id: Equipment, p: User, site_id: str | None = None):
    from .hydro_stream_models import rebuild_model

    require_role(p, *MANAGERS)
    with connect() as db:
        scope = authorized_scope(db, p, site_id, equipment_id)
        known_case(case_id)
        if not module_connections_enabled(db, scope[0], {"artifacts"}):
            raise HTTPException(503, "The Artifacts connection is disabled.")
        installed = active_model(db, scope, case_id)
    if not installed:
        raise HTTPException(409, "The synthetic model has not been installed for this case.")
    if not VERIFY_LOCK.acquire(blocking=False):
        raise HTTPException(429, "Another hydro model verification is in progress.")
    try:
        cadence = installed["package"]["window"]["cadence_seconds"]
        rebuilt = rebuild_model(case_id, cadence_seconds=cadence)
    finally:
        VERIFY_LOCK.release()

    # Compare after fitting so a concurrently changed active version cannot produce a false match.
    with connect() as db:
        current = active_model(db, scope, case_id)
    if not current:
        raise HTTPException(409, "The active synthetic model changed during verification.")
    return {
        "version": current["version"],
        "matched": current["version"] == rebuilt["version"] and current["package"] == rebuilt,
        "verified_at": datetime.now(UTC),
        "metrics": rebuilt["metrics"],
        "splits": rebuilt["splits"],
    }


@router.get("/events/hydro-monitor")
def advisory_events(
    equipment_id: Equipment, p: User, site_id: str | None = None, case_id: str | None = None, limit: Limit = 50,
):
    with connect() as db:
        scope = authorized_scope(db, p, site_id, equipment_id)
        if case_id is not None:
            known_case(case_id)
        items = db.execute(
            "SELECT " + COLUMNS + """ FROM sw_hydro_monitor_score
               WHERE (site_id,equipment_id)=(%s,%s) AND (%s::text IS NULL OR case_id=%s)
                 AND result @> '{"anomaly":true,"status":"ok"}'
               ORDER BY window_end DESC,case_id,version LIMIT %s""",
            (*scope, case_id, case_id, limit),
        ).fetchall()
    return {"site_id": scope[0], "equipment_id": scope[1], "source": monitor.PROVENANCE, "items": items}


def finite(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def gauge(lines, name, value, **labels):
    numeric = finite(value)
    if numeric is None:
        return
    labels = {"site_id": monitor.SITE, "equipment_id": monitor.EQUIPMENT, **labels}
    formatted = ",".join(f"{key}={json.dumps(label, ensure_ascii=False)}" for key, label in labels.items())
    lines.append(f"yont_io_hydro_monitor_{name}{{{formatted}}} {numeric}")


@router.get("/worker/hydro-monitor/metrics", response_class=PlainTextResponse)
def metrics(request: Request):
    token = request.headers.get("X-YONT-IO-Proxy-Token", "")
    if not settings.proxy_token or not secrets.compare_digest(token.encode(), settings.proxy_token.encode()):
        raise HTTPException(401)
    if not monitor.configured():
        raise HTTPException(404)
    lines = []
    for name, help_text in GAUGES.items():
        lines.extend((f"# HELP yont_io_hydro_monitor_{name} {help_text}", f"# TYPE yont_io_hydro_monitor_{name} gauge"))
    with connect() as db:
        if not monitor.installed_equipment(db):
            raise HTTPException(404)
        current = db.execute(
            """SELECT m.case_id,m.version,m.package,last.window_end,last.result FROM sw_hydro_monitor_model m
               LEFT JOIN LATERAL (
                   SELECT window_end,result FROM sw_hydro_monitor_score s
                   WHERE (s.site_id,s.equipment_id,s.case_id,s.version)=(m.site_id,m.equipment_id,m.case_id,m.version)
                   ORDER BY window_end DESC LIMIT 1
               ) last ON true
               WHERE (m.site_id,m.equipment_id)=(%s,%s) AND m.active ORDER BY m.case_id""",
            SCOPE,
        ).fetchall()
        measurements = latest_signals(db, datetime.now(UTC)) if current else {}
        trip = last_trip_window(db, SCOPE) if current else None
    if trip:
        result = trip["result"]
        gauge(lines, "first_out_trip_timestamp_seconds", trip["window_end"].timestamp(), case_id="C16")
        decision = 0
        if result["status"] == "insufficient_data":
            decision = 3
        elif result.get("assessment") == "first_out_candidate":
            decision = {"A": 1, "B": 2}.get(result.get("candidate_source"), 4)
        gauge(lines, "first_out_decision", decision, case_id="C16")
        mask = result.get("critical_mask")
        if type(mask) is int and 0 <= mask <= REQUIRED_MASK:
            for bit, group, _ in CRITICAL_GROUPS:
                gauge(lines, "first_out_critical_group", int(bool(mask & bit)), case_id="C16", group=group)
    for row in current:
        case = row["case_id"]
        package = row["package"]
        kind = "cluster" if package["algorithm"] == "regime-kmeans-robust-distance" else "rule"
        gauge(lines, "model_info", 1, case_id=case, kind=kind, version=row["version"])
        metric = package.get("metrics", {})
        gauge(lines, "test_f1", metric.get("f1"), case_id=case)
        result = row["result"]
        if not result:
            continue
        valid = result["status"] == "ok"
        gauge(lines, "sample_timestamp_seconds", row["window_end"].timestamp(), case_id=case)
        gauge(lines, "valid", int(valid), case_id=case)
        gauge(lines, "anomaly", int(valid and bool(result.get("anomaly"))), case_id=case)
        if valid:
            gauge(lines, "score", result.get("score"), case_id=case)
            regime = result.get("regime")
            if regime in ("R1", "R2", "R3"):
                gauge(lines, "regime", 1, case_id=case, regime=regime)
    for tag, row in measurements.items():
        unit = monitor.channels()[tag]["unit"]
        if row["quality"] == "good" and row["unit"] == unit:
            gauge(lines, "measurement", row["value"], tag=tag, unit=unit)
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4; charset=utf-8")

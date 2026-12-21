"""Grant-scoped synthetic CFB scores, model checks, and operational metrics."""

import json
import math
import os
import secrets
from collections import Counter
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse

from . import cfb_monitor as monitor
from .admin_operations import module_connections_enabled
from .auth import require_asset, require_role
from .cfb_features import CONTINUITY, case_channels, case_display_channels
from .config import settings
from .db import connect
from .hydro_cases import MANAGERS, Equipment, User
from .workspace import at_site

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=200)]
State = Literal["normal", "alarm", "insufficient"]
VERIFY_LOCK = Lock()
COLUMNS = "case_id,version,window_start,window_end,state,result,input_sha256,evaluated_at"
GAUGES = {
    "score": "Last finite advisory score calculated from the synthetic CFB historian.",
    "anomaly": "Whether the last scored synthetic CFB window raised an advisory.",
    "sample_timestamp_seconds": "Historian epoch time of the last evaluated window.",
    "valid": "Whether the most recent window produced a score.",
    "test_f1": "Held-out F1 for the active synthetic model or archive check.",
    "measurement": "Most recent good synthetic historian value per tag.",
    "channel_info": "Most recent persisted synthetic historian channel and observation quality, including empty values.",
    "model_info": "Active synthetic CFB model or replay check by release version.",
    "regime": "The regime assigned to the latest eligible window, when available.",
}


def selected_site(p, requested):
    site = at_site(p, requested)
    if site != settings.site_id:
        raise HTTPException(403, "CFB monitoring is scoped to the current facility.")
    return site


def authorized_scope(db, p, requested, equipment):
    site = selected_site(p, requested)
    require_asset(p, site, equipment)
    if not monitor.configured() or equipment != monitor.EQUIPMENT or not monitor.installed_equipment(db):
        raise HTTPException(404, "Synthetic CFB monitoring is unavailable for this equipment.")
    return site, equipment


def known_case(case_id):
    if case_id not in monitor.CASES:
        raise HTTPException(404, "CFB case not found.")


@router.get("/cfb-monitor")
def availability(p: User, site_id: str | None = None):
    site = selected_site(p, site_id)
    granted = p.equipment_ids is None or monitor.EQUIPMENT in p.equipment_ids
    equipment, can_verify, events = None, False, False
    if monitor.configured() and granted:
        with connect() as db:
            equipment = monitor.installed_equipment(db)
            if equipment:
                can_verify = bool(p.roles & MANAGERS and module_connections_enabled(db, site, {"artifacts"}))
                events = module_connections_enabled(db, site, {"events"})
    return {
        "site_id": site, "enabled": bool(equipment), "equipment": [equipment] if equipment else [],
        "can_verify": can_verify, "source": monitor.PROVENANCE, "cadence_seconds": monitor.CADENCE_SECONDS,
        "grafana_enabled": events and os.getenv("YONT_IO_CFB_DASHBOARD_AVAILABLE") == "1",
    }


@router.get("/cfb-monitor/access", status_code=204)
def access(equipment_id: Equipment, p: User, site_id: str | None = None):
    with connect() as db:
        authorized_scope(db, p, site_id, equipment_id)
    return Response(status_code=204)


def active_model(db, scope, case_id):
    return db.execute(
        """SELECT package,version,created_at FROM sw_cfb_monitor_model
           WHERE (site_id,equipment_id,case_id)=(%s,%s,%s) AND active""",
        (*scope, case_id),
    ).fetchone()


def latest_signals(db, now, tags=None, *, epoch=None):
    latest = {}
    for row in monitor.window_readings(db, now - timedelta(seconds=monitor.REPLAY_SECONDS), now, tags, epoch=epoch):
        latest[row["tag"]] = row
    return latest


def finite(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def signal_display(db, case_id, *, epoch=None):
    tags = case_display_channels(case_id)
    scoring = set(case_channels(case_id))
    signals = latest_signals(db, datetime.now(UTC), tags, epoch=epoch)
    continuity = signals.get(CONTINUITY, {})
    result = []
    for tag in tags:
        channel = monitor.channels()[tag]
        row = signals.get(tag, {})
        good = row.get("quality") == "good" and row["unit"] == channel["unit"]
        absence = None
        if row and row["value"] is None and row["timestamp"] == continuity.get("timestamp"):
            if continuity.get("quality") == "good" and continuity.get("value") == 1:
                absence = channel.get("absence")
        result.append({
            "tag": tag, "signal": tag, "sensor_id": channel["sensor_id"], "unit": channel["unit"],
            "source": monitor.SOURCE, "tr": channel["tr"], "en": channel["en"], "quality": row.get("quality"),
            "role": "scoring" if tag in scoring else "context",
            "observed_at": row.get("timestamp"), "value": finite(row.get("value")) if good else None,
            **({"codes": channel["codes"]} if "codes" in channel else {}),
            **({"absence": absence} if absence else {}),
        })
    return result


@router.get("/cfb-monitor/cases/{case_id}")
def case_monitor(case_id: str, equipment_id: Equipment, p: User, site_id: str | None = None, limit: Limit = 50):
    from .cfb_coverage import signal_groups

    with connect() as db:
        scope = authorized_scope(db, p, site_id, equipment_id)
        known_case(case_id)
        current = active_model(db, scope, case_id)
        items = []
        if current:
            items = db.execute(
                "SELECT " + COLUMNS + """ FROM sw_cfb_monitor_score
                   WHERE (site_id,equipment_id,case_id,version)=(%s,%s,%s,%s) ORDER BY window_end DESC LIMIT %s""",
                (*scope, case_id, current["version"], limit),
            ).fetchall()
        versions = db.execute(
            """SELECT version,active,created_at FROM sw_cfb_monitor_model
               WHERE (site_id,equipment_id,case_id)=(%s,%s,%s) ORDER BY created_at DESC,version LIMIT 25""",
            (*scope, case_id),
        ).fetchall()
        package = current["package"] if current else None
        signals = signal_display(db, case_id, epoch=monitor.model_epoch(package) if package else None)
    return {
        "site_id": scope[0], "equipment_id": scope[1], "case_id": case_id, "source": monitor.PROVENANCE,
        "model": {**package, "created_at": current["created_at"]} if current else None, "versions": versions,
        "items": items, "latest": items[0] if items else None, "signals": signals, "signal_groups": signal_groups(case_id),
        "cadence_seconds": monitor.CADENCE_SECONDS,
        "window_seconds": monitor.window_seconds(package) if package else monitor.WINDOW_SECONDS,
    }


@router.post("/cfb-monitor/cases/{case_id}/verify")
def verify_model(case_id: str, equipment_id: Equipment, p: User, site_id: str | None = None):
    require_role(p, *MANAGERS)
    with connect() as db:
        scope = authorized_scope(db, p, site_id, equipment_id)
        known_case(case_id)
        installed = active_model(db, scope, case_id)
    if not installed:
        raise HTTPException(409, "The synthetic CFB package has not been installed.")
    from .cfb_models import prepare_model

    if not VERIFY_LOCK.acquire(blocking=False):
        raise HTTPException(429, "Another synthetic CFB package verification is in progress.")
    try:
        rebuilt = prepare_model(case_id)
    finally:
        VERIFY_LOCK.release()
    with connect() as db:
        authorized_scope(db, p, site_id, equipment_id)
        if not module_connections_enabled(db, scope[0], {"artifacts"}):
            raise HTTPException(503, "The Artifacts connection is disabled.")
        current = active_model(db, scope, case_id)
    if not current or installed["version"] != current["version"]:
        raise HTTPException(409, "The active synthetic CFB package changed during verification.")
    return {
        "version": current["version"], "matched": current["version"] == rebuilt["version"] and current["package"] == rebuilt,
        "verified_at": datetime.now(UTC), "metrics": rebuilt["metrics"], "splits": rebuilt["split"],
    }


@router.get("/events/cfb-monitor")
def advisory_events(
    equipment_id: Equipment, p: User, site_id: str | None = None,
    case_id: str | None = None, state: State | None = None, limit: Limit = 50,
):
    with connect() as db:
        scope = authorized_scope(db, p, site_id, equipment_id)
        if case_id is not None:
            known_case(case_id)
        current = db.execute(
            "SELECT m.case_id,m.version,m.package->>'kind' AS kind, " + ", ".join(
                f"score.{column}" for column in COLUMNS.split(",") if column not in ("case_id", "version")
            ) + """
                FROM sw_cfb_monitor_model m LEFT JOIN LATERAL (
                    SELECT * FROM sw_cfb_monitor_score s
                    WHERE (s.site_id,s.equipment_id,s.case_id,s.version)=(m.site_id,m.equipment_id,m.case_id,m.version)
                    ORDER BY s.window_end DESC LIMIT 1
                ) score ON true
                WHERE (m.site_id,m.equipment_id)=(%s,%s) AND m.active AND (%s::text IS NULL OR m.case_id=%s)
                ORDER BY m.case_id""",
            (*scope, case_id, case_id),
        ).fetchall()
        models = [{key: row[key] for key in ("case_id", "version", "kind")} for row in current]
        latest = [{key: row[key] for key in COLUMNS.split(",")} for row in current if row["window_end"] is not None]
        items = db.execute(
            "SELECT " + COLUMNS + """ FROM sw_cfb_monitor_score
               WHERE (site_id,equipment_id)=(%s,%s) AND (%s::text IS NULL OR case_id=%s)
                 AND (%s::text IS NULL OR state=%s)
               ORDER BY window_end DESC,case_id,version LIMIT %s""",
            (*scope, case_id, case_id, state, state, limit),
        ).fetchall()
    counts = Counter(row["state"] for row in items)
    return {
        "site_id": scope[0], "equipment_id": scope[1], "source": monitor.PROVENANCE,
        "models": models, "latest": latest, "items": items, "counts": {status: counts[status] for status in ("normal","alarm","insufficient")},
    }


def gauge(lines, name, value, **labels):
    numeric = finite(value)
    if numeric is not None:
        labels = {"site_id": monitor.SITE, "equipment_id": monitor.EQUIPMENT, **labels}
        formatted = ",".join(f"{key}={json.dumps(label, ensure_ascii=False)}" for key, label in labels.items())
        lines.append(f"yont_io_cfb_monitor_{name}{{{formatted}}} {numeric}")


@router.get("/worker/cfb-monitor/metrics", response_class=PlainTextResponse)
def metrics(request: Request):
    token = request.headers.get("X-YONT-IO-Proxy-Token", "")
    if not settings.proxy_token or not secrets.compare_digest(token.encode(), settings.proxy_token.encode()):
        raise HTTPException(401)
    if not monitor.configured():
        raise HTTPException(404)
    lines = []
    for name, description in GAUGES.items():
        lines.extend((f"# HELP yont_io_cfb_monitor_{name} {description}", f"# TYPE yont_io_cfb_monitor_{name} gauge"))
    with connect() as db:
        if not monitor.installed_equipment(db):
            raise HTTPException(404)
        active = db.execute(
            """SELECT m.case_id,m.version,m.package,score.window_end,score.result
               FROM sw_cfb_monitor_model m LEFT JOIN LATERAL (
                   SELECT window_end,result FROM sw_cfb_monitor_score s
                   WHERE (s.site_id,s.equipment_id,s.case_id,s.version)=(m.site_id,m.equipment_id,m.case_id,m.version)
                   ORDER BY s.window_end DESC LIMIT 1
               ) score ON true WHERE (m.site_id,m.equipment_id)=(%s,%s) AND m.active ORDER BY m.case_id""",
            monitor.SCOPE,
        ).fetchall()
        signals = latest_signals(db, datetime.now(UTC)) if active else {}
    for row in active:
        identity = {"case_id": row["case_id"]}
        package = row["package"]
        kind = "rule" if package["kind"] == "archive_check" else "cluster"
        gauge(lines, "model_info", 1, **identity, kind=kind, version=row["version"])
        gauge(lines, "test_f1", package["metrics"].get("f1"), **identity)
        if row["window_end"] is not None:
            result = row["result"]
            valid = result["status"] == "ok" and finite(result.get("score")) is not None
            gauge(lines, "sample_timestamp_seconds", row["window_end"].timestamp(), **identity)
            gauge(lines, "valid", int(valid), **identity)
            if valid:
                gauge(lines, "score", result["score"], **identity)
                gauge(lines, "anomaly", int(result["anomaly"]), **identity)
                if result.get("regime") in ("R1","R2","R3"):
                    gauge(lines, "regime", 1, **identity, regime=result["regime"])
    for tag, row in signals.items():
        unit = monitor.channels()[tag]["unit"]
        if row["unit"] != unit:
            continue
        quality = row["quality"] if row["quality"] in ("good", "bad", "uncertain") else "unknown"
        gauge(lines, "channel_info", 1, tag=tag, unit=unit, quality=quality)
        if quality == "good":
            gauge(lines, "measurement", row["value"], tag=tag, unit=unit)
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")

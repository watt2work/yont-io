"""Permissioned C01 snapshots, expert labels and versioned, deidentified research export."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import ai, santralpilot
from .auth import Principal, get_principal, require_role
from .c01_pilot import (
    compact,
    evidence_packet,
    measurement_checks,
    model_recommendation,
    priority_queue,
    routed_recommendation,
    training_rows,
)
from .config import settings
from .db import connect
from .domain.dictionary import SENSOR_AT
from .event_console import target
from .extensions import active_model
from .hydro_cases import check_equipment, local_site
from .model_runtime import model
from .ratelimit import ai_quota

router = APIRouter(prefix="/hydro-cases/C01/alarms")


def site_case_user(request: Request):
    p = get_principal(request)
    if settings.identity_url or settings.fleet_demo:
        require_role(p, "admin")
    return p


User = Annotated[Principal, Depends(site_case_user)]
Queue = Literal["routine", "engineering", "instrumentation", "shift_lead"]
Lang = Literal["en", "tr"]
# Only canonical sensor names and units may leave the site through this export.
CHANNELS = {
    "hm_pad_a_temperature": ("pad_c", "°C"),
    "hm_pad_b_temperature": ("peer_c", "°C"),
    "hm_pad_c_temperature": ("peer_c", "°C"),
    "bearing_temperature": ("bearing_c", "°C"),
    "bearing_oil_temperature": ("oil_c", "°C"),
    "hm_bearing_coolant_flow": ("cooling_lps", "L/s"),
    "active_power": ("load_mw", "MW"),
}


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)


class Review(Revision):
    queue: Queue
    reason: str = Field(min_length=3, max_length=1200)
    outcome: str = Field(min_length=3, max_length=1200)
    outcome_status: Literal["unknown", "confirmed"] = "unknown"
    outcome_reference: str = Field(default="", max_length=240)
    hypothesis: str = Field(default="", max_length=800)

    @model_validator(mode="after")
    def confirmation_has_source(self):
        if self.outcome_status == "confirmed" and not self.outcome_reference.strip():
            raise ValueError("A confirmed outcome requires a maintenance record reference")
        return self


class Rights(Revision):
    common_use: bool
    cachyos_transfer: bool


class Lineage(Revision):
    export_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    adapter_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def scope(db, user, alarm_id):
    site = local_site(user, None)
    alarm = target(db, user, alarm_id)
    check_equipment(db, user, site, alarm["equipment_id"])
    if alarm["signal"] not in CHANNELS or alarm["signal"] == "active_power":
        raise HTTPException(422, "This alarm is outside the C01 bearing case.")
    return alarm


def current(db, user, alarm_id, *, revision=None):
    alarm = scope(db, user, alarm_id)
    row = db.execute(
        "SELECT * FROM sw_c01_review WHERE site_id=%s AND alarm_id=%s FOR UPDATE",
        (alarm["site_id"], alarm_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Open the case snapshot first.")
    if revision is not None and row["revision"] != revision:
        raise HTTPException(409, "Case revision changed.")
    return row


def summary(row):
    if row["packet"]["severity"] == "critical":
        queue, basis = "shift_lead", "critical"
    elif row["review"]:
        queue, basis = row["review"]["queue"], "expert"
    elif row["proposal"]:
        queue, basis = row["proposal"]["queue"], "shadow"
    else:
        queue, basis = None, "awaiting_review"
    result = {
        key: row[key]
        for key in (
            "ref",
            "revision",
            "decision_time",
            "packet",
            "proposal",
            "review",
            "common_use",
            "cachyos_transfer",
        )
    }
    result["handoff"] = {
        "queue": queue,
        "basis": basis,
        "measurement_checks": measurement_checks(row["packet"]),
    }
    return result


@router.post("/{alarm_id}")
def open_case(alarm_id: UUID, user: User):
    with connect() as db:
        alarm = scope(db, user, alarm_id)
        site, unit, end = alarm["site_id"], alarm["equipment_id"], alarm["opened_at"]
        existing = db.execute(
            "SELECT * FROM sw_c01_review WHERE site_id=%s AND alarm_id=%s", (site, alarm_id)
        ).fetchone()
        if existing:
            return summary(existing)
        received = db.execute(
            "SELECT min(changed_at) AS at FROM event_changes WHERE site_id=%s AND alarm_id=%s",
            (site, alarm_id),
        ).fetchone()["at"]
        cutoff = received if received is not None else end
        # Resolve the last revision known at the decision time before filtering withdrawal or source window.
        rows = db.execute(
            """
            WITH ids AS (
              SELECT DISTINCT site_id,source,epoch,record_id FROM all_measurements
              WHERE site_id=%s AND equipment_id=%s AND signal=ANY(%s) AND source_time BETWEEN %s AND %s
            ), latest AS (
              SELECT DISTINCT ON (m.site_id,m.source,m.epoch,m.record_id) m.*, s.received_at
              FROM ids JOIN all_measurements m USING(site_id,source,epoch,record_id)
              JOIN source_records s USING(site_id,source,epoch,record_id,revision)
              WHERE s.received_at<=%s ORDER BY m.site_id,m.source,m.epoch,m.record_id,m.revision DESC
            ), ranked AS (
              SELECT *,row_number() OVER(PARTITION BY signal ORDER BY source_time DESC,record_id) AS rank
              FROM latest WHERE NOT withdrawn AND equipment_id=%s AND source_time BETWEEN %s AND %s
            ) SELECT m.*,cal.revision AS calibration_revision,cal.document AS calibration_document,
                     cal.unit AS calibration_unit,cal.normalized_unit,cal.scale,cal.offset_value
              FROM ranked m LEFT JOIN LATERAL ("""
            + SENSOR_AT
            + """) cal ON true WHERE rank<=2
              ORDER BY m.source_time,m.signal,m.source,m.epoch,m.record_id
            """,
            (
                site,
                unit,
                list(CHANNELS),
                end - timedelta(minutes=5),
                end,
                cutoff,
                unit,
                end - timedelta(minutes=5),
                min(end, cutoff),
                cutoff,
            ),
        ).fetchall()
        ref = uuid4()
        readings, provenance = [], {}
        for m in rows:
            canonical = CHANNELS.get(m["signal"])
            calibrated = (
                bool(
                    m["calibration_document"]
                    and m["calibration_unit"] == m["unit"]
                    and m["normalized_unit"] == canonical[1]
                )
                if canonical
                else False
            )
            if not canonical or (not calibrated and m["unit"] != canonical[1]) or m["value"] is None:
                continue
            key = f"r{len(readings) + 1}"
            value = m["value"] * m["scale"] + m["offset_value"] if calibrated else m["value"]
            readings.append(
                {
                    "id": key,
                    "signal": canonical[0],
                    "value": value,
                    "unit": canonical[1],
                    "calibration_revision": m["calibration_revision"] if calibrated else None,
                    "quality": "good" if m["quality"] == "good" else "unverified",
                    "revision": m["revision"],
                    "time": int((m["source_time"] - cutoff).total_seconds()),
                    "available": int((m["received_at"] - cutoff).total_seconds()),
                }
            )
            provenance[key] = {k: m[k] for k in ("source", "epoch", "record_id", "revision", "signal")}
            provenance[key]["calibration_document"] = m["calibration_document"]
        packet = evidence_packet(str(ref), 0, readings, alarm["severity"])
        packet["calibration_status"] = (
            "verified" if readings and all(r["calibration_revision"] for r in readings) else "unverified"
        )
        db.execute(
            """INSERT INTO sw_c01_review(site_id,equipment_id,alarm_id,ref,decision_time,packet,provenance)
                      VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(site_id,alarm_id) DO NOTHING""",
            (site, unit, alarm_id, ref, cutoff, Jsonb(packet), Jsonb(provenance)),
        )
        return summary(current(db, user, alarm_id))


def change(db, row, user, columns, values, audit):
    # columns is chosen by the three local call sites, never from a request.
    new = db.execute(
        "UPDATE sw_c01_review SET " + columns + ",revision=revision+1 WHERE ref=%s RETURNING *",
        (*values, row["ref"]),
    ).fetchone()
    db.execute(
        "INSERT INTO sw_c01_change(ref,revision,actor,change) VALUES(%s,%s,%s,%s)",
        (row["ref"], new["revision"], user.subject, Jsonb(audit)),
    )
    return new


@router.put("/{alarm_id}/review")
def review(alarm_id: UUID, body: Review, user: User):
    require_role(user, "maintenance", "admin")
    with connect() as db:
        row = current(db, user, alarm_id, revision=body.revision)
        if body.queue != priority_queue(row["packet"]["severity"], body.queue):
            raise HTTPException(422, "Critical alarms must go to the shift lead.")
        entry = {**body.model_dump(exclude={"revision"}), "reviewer": user.subject}
        return summary(change(db, row, user, "review=%s", [Jsonb(entry)], {"review": entry}))


@router.put("/{alarm_id}/rights")
def rights(alarm_id: UUID, body: Rights, user: User):
    require_role(user, "admin")
    with connect() as db:
        row = current(db, user, alarm_id, revision=body.revision)
        if (body.common_use, body.cachyos_transfer) != (row["common_use"], row["cachyos_transfer"]):
            row = change(
                db,
                row,
                user,
                "common_use=%s,cachyos_transfer=%s",
                [body.common_use, body.cachyos_transfer],
                {"rights": body.model_dump()},
            )
        links = db.execute(
            """SELECT x.revision,x.sha256,a.dataset_sha256,a.adapter_sha256 FROM sw_c01_export x
                           LEFT JOIN sw_c01_export_adapter a USING(ref,revision) WHERE x.ref=%s
                           ORDER BY x.revision,a.dataset_sha256,a.adapter_sha256""",
            (row["ref"],),
        ).fetchall()
        return {
            **summary(row),
            "exports": [{**x, "current": x["revision"] == row["revision"]} for x in links],
        }


@router.post("/{alarm_id}/export")
def export(alarm_id: UUID, body: Revision, user: User):
    require_role(user, "fde", "admin")
    with connect() as db:
        row = current(db, user, alarm_id, revision=body.revision)
        review = row["review"]
        if not (review and row["common_use"] and row["cachyos_transfer"]):
            raise HTTPException(403, "Reviewed case and both export permissions are required.")
        packet = row["packet"]
        language = [
            training_rows(packet, review["queue"], lang, approved=True, common=True, transfer=True)
            for lang in ("en", "tr")
        ]
        db.execute(
            "INSERT INTO sw_c01_site_group(site_id) VALUES(%s) ON CONFLICT DO NOTHING", (row["site_id"],)
        )
        family = db.execute(
            "SELECT family FROM sw_c01_site_group WHERE site_id=%s", (row["site_id"],)
        ).fetchone()
        payload = {
            "group": str(family["family"]),
            "episode": str(row["ref"]),
            "revision": row["revision"],
            "source_kind": "synthetic_installation"
            if settings.mode == "pilot" and (settings.seed or settings.fleet_demo)
            else "site_record",
            "destination": "training-gpu",
            "external_comparison": False,
            "messages": language,
            "series": packet["readings"],
            "label": review["queue"],
        }
        digest = hashlib.sha256(compact(payload).encode()).hexdigest()
        db.execute(
            "INSERT INTO sw_c01_export(ref,revision,sha256) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (row["ref"], row["revision"], digest),
        )
        return {"sha256": digest, "data": payload}


@router.put("/{alarm_id}/lineage")
def lineage(alarm_id: UUID, body: Lineage, user: User):
    require_role(user, "admin", "fde")
    with connect() as db:
        row = current(db, user, alarm_id, revision=body.revision)
        if not (row["common_use"] and row["cachyos_transfer"]):
            raise HTTPException(403)
        match = db.execute(
            "SELECT 1 FROM sw_c01_export WHERE ref=%s AND revision=%s AND sha256=%s",
            (row["ref"], row["revision"], body.export_sha256),
        ).fetchone()
        if not match:
            raise HTTPException(409, "Export or adapter does not match.")
        db.execute(
            """INSERT INTO sw_c01_export_adapter(ref,revision,dataset_sha256,adapter_sha256)
                   VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (row["ref"], row["revision"], body.dataset_sha256, body.adapter_sha256),
        )
        return body.model_dump()


@router.post("/{alarm_id}/advisory")
def advisory(alarm_id: UUID, user: User, request: Request, language: Lang = "en"):
    with connect() as db:
        row = current(db, user, alarm_id)
    local_url = settings.c01_model_url
    chosen = None
    packet = row["packet"]
    checks = measurement_checks(packet)

    def invoke(messages, tools=None):
        body = {
            "messages": messages,
            "temperature": 0,
            "max_tokens": 256,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if tools:
            body["tools"] = tools
        return ai.measured_invoke(
            user,
            row["site_id"],
            "santralpilot",
            "generate",
            "/v1/chat/completions",
            body,
            entry=chosen,
            loopback_url=local_url or None,
        )["choices"][0]["message"]

    def route():
        nonlocal chosen
        if packet["severity"] == "critical":
            return "shift_lead", "critical_escalation", [], None
        if not packet["readings"]:
            return "shift_lead", "insufficient_evidence", [], None
        ai_quota(user)
        if settings.fleet_demo and settings.identity_url:
            chosen = {"id": "santralpilot-c01", "revision": santralpilot.ADAPTER}
            return santralpilot.site_advice(user, row, language)
        address = urlsplit(local_url or ai.endpoint("generate") or "")
        if address.scheme not in {"http", "https"} or address.hostname not in {
            "127.0.0.1",
            "localhost",
            "::1",
        }:
            return "shift_lead", "human_review", [], None
        if local_url:
            spec = json.loads(Path(settings.c01_bundle).read_text())
            chosen = {"id": spec["alias"], "revision": spec["adapter"]["sha256"]}
        else:
            with connect() as db:
                chosen = active_model(db, row["site_id"], "generate") or model("generate")

        def read_packet():
            with connect() as db:
                return current(db, site_case_user(request), alarm_id, revision=row["revision"])["packet"]

        model_queue, sources = model_recommendation(packet["case_ref"], language, invoke, read_packet)
        queue, note = routed_recommendation(model_queue, checks)
        return queue, note, sources, model_queue

    try:
        queue, note, sources, model_queue = route()
    except HTTPException as exc:
        if exc.status_code not in (502, 503, 504):
            raise
        queue, note, sources, model_queue = "shift_lead", "human_review", [], None
    except (KeyError, IndexError, OSError, TypeError, ValueError):
        queue, note, sources, model_queue = "shift_lead", "human_review", [], None
    entry = {
        "queue": queue,
        "model_queue": model_queue,
        "routing_version": 2,
        "measurement_checks": checks,
        "mode": "shadow",
        "status": note,
        "model": chosen["id"] if chosen else None,
        "revision": chosen["revision"] if chosen else None,
        "sources": sources,
        "tool": "read_c01_evidence" if sources else None,
    }
    with connect() as db:
        latest = current(db, site_case_user(request), alarm_id, revision=row["revision"])
        db.execute(
            "INSERT INTO sw_c01_advisory(ref,case_revision,actor,proposal) VALUES(%s,%s,%s,%s)",
            (latest["ref"], latest["revision"], user.subject, Jsonb(entry)),
        )
        saved = db.execute(
            "UPDATE sw_c01_review SET proposal=%s WHERE ref=%s RETURNING *", (Jsonb(entry), latest["ref"])
        ).fetchone()
        return summary(saved)


@router.get("/{alarm_id}/references")
def references(alarm_id: UUID, user: User, fact_id: str | None = None, language: Lang = "en"):
    with connect() as db:
        scope(db, user, alarm_id)
    catalog = json.loads((Path(__file__).parent / "hydro_data/c01_field_sources.json").read_text())
    sources = {s["id"]: s for s in catalog["sources"]}
    facts = [
        {"id": f["id"], "fact": f[language], "source": sources[f["source"]]}
        for f in catalog["facts"]
        if fact_id is None or f["id"] == fact_id
    ]
    if not facts:
        raise HTTPException(404)
    return {"version": catalog["version"], "facts": facts}

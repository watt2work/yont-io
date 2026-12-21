"""Periodic, site-local Events exports delivered by the existing SMTP worker."""

from datetime import UTC, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .auth import Principal, current_subject, require_site
from .config import settings
from .db import connect
from .event_console import Filters, User, Window, activity, csv_lines, params_for
from .notifications import valid_mailbox
from .workspace import at_site

router = APIRouter(prefix="/events/console/reports")
FREQUENCIES = {"hourly": timedelta(hours=1), "daily": timedelta(days=1), "weekly": timedelta(weeks=1)}


class Schedule(BaseModel):
    id: UUID
    name: str = Field(min_length=1, max_length=120, pattern=r"^[^\r\n]+$")
    recipient: str = Field(min_length=3, max_length=240)
    frequency: Literal["hourly", "daily", "weekly"]
    lookback_hours: int = Field(ge=1, le=8760)
    filters: Filters


@router.get("")
def schedules(p: User):
    site = at_site(p, None)
    with connect() as db:
        items = db.execute(
            """SELECT s.id,s.name,s.recipient,s.frequency,s.lookback_hours,s.filters,s.enabled,s.next_at,
            latest.state AS delivery,latest.delivered_at FROM sw_event_report s
            LEFT JOIN LATERAL (SELECT d.state,d.delivered_at FROM sw_event_report_run r
              JOIN sw_mail_delivery d ON d.id=r.delivery_id WHERE r.report_id=s.id ORDER BY r.window_end DESC LIMIT 1) latest ON true
            WHERE s.site_id=%s AND s.owner=%s ORDER BY s.created_at DESC""",
            (site, p.subject),
        ).fetchall()
    return {"items": items}


@router.post("", status_code=201)
def create(q: Schedule, p: User):
    valid_mailbox(q.recipient)
    if not q.name.strip():
        raise HTTPException(422)
    params = params_for(p, q.filters)
    fields = (
        params["site"],
        p.subject,
        q.name.strip(),
        q.recipient,
        q.frequency,
        q.lookback_hours,
        Jsonb(q.filters.model_dump(mode="json")),
        params["grants"],
        bool(settings.identity_url),
    )
    with connect() as db:
        row = db.execute(
            """INSERT INTO sw_event_report(id,site_id,owner,name,recipient,frequency,lookback_hours,filters,grants,shared_identity,next_at)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now()+%s) ON CONFLICT DO NOTHING RETURNING id""",
            (q.id, *fields, FREQUENCIES[q.frequency]),
        ).fetchone()
        if row:
            activity(db, p, "report_created", q.name, unit=q.filters.equipment or None)
        else:
            old = db.execute(
                "SELECT * FROM sw_event_report WHERE id=%s AND site_id=%s AND owner=%s",
                (q.id, params["site"], p.subject),
            ).fetchone()
            if not old or (
                old["name"],
                old["recipient"],
                old["frequency"],
                old["lookback_hours"],
                old["filters"],
            ) != (
                q.name.strip(),
                q.recipient,
                q.frequency,
                q.lookback_hours,
                q.filters.model_dump(mode="json"),
            ):
                raise HTTPException(409)
    return {"id": q.id}


class Toggle(BaseModel):
    enabled: bool


@router.patch("/{report_id}")
def toggle(report_id: UUID, q: Toggle, p: User):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM sw_event_report WHERE id=%s AND site_id=%s AND owner=%s FOR UPDATE",
            (report_id, at_site(p, None), p.subject),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        if row["enabled"] != q.enabled:
            db.execute(
                "UPDATE sw_event_report SET enabled=%s,next_at=now()+%s WHERE id=%s",
                (q.enabled, FREQUENCIES[row["frequency"]], report_id),
            )
            activity(
                db,
                p,
                "report_resumed" if q.enabled else "report_paused",
                row["name"],
                unit=row["filters"].get("equipment") or None,
            )
    return {"enabled": q.enabled}


def report_owner(db, row):
    p = current_subject(db, row["owner"], row["shared_identity"] or bool(settings.identity_url))
    require_site(p, row["site_id"])
    grants = p.equipment_ids
    if row["grants"] is not None:
        initial = frozenset(row["grants"])
        grants = initial if grants is None else initial & grants
    return Principal(p.subject, p.display_name, p.roles, p.sites, grants)


def enqueue_due(db):
    row = db.execute(
        """SELECT * FROM sw_event_report WHERE site_id=%s AND enabled AND next_at<=now()
                       ORDER BY next_at LIMIT 1 FOR UPDATE SKIP LOCKED""",
        (settings.site_id,),
    ).fetchone()
    if not row:
        return
    end = row["next_at"]
    start = end - timedelta(hours=row["lookback_hours"])
    delivery = db.execute(
        """INSERT INTO sw_mail_delivery(site_id,equipment_id,recipient,subject,body)
        VALUES(%s,%s,%s,%s,'') RETURNING id""",
        (
            row["site_id"],
            row["filters"].get("equipment") or None,
            row["recipient"],
            "yont.io Events · " + row["name"],
        ),
    ).fetchone()["id"]
    db.execute("INSERT INTO sw_event_report_run VALUES (%s,%s,%s,%s)", (delivery, row["id"], start, end))
    delivery_activity(db, delivery, "queued")
    db.execute(
        "UPDATE sw_event_report SET next_at=%s WHERE id=%s", (end + FREQUENCIES[row["frequency"]], row["id"])
    )


def prepare_delivery(db, delivery):
    report = db.execute(
        """SELECT s.*,r.window_start,r.window_end FROM sw_event_report_run r
                           JOIN sw_event_report s ON s.id=r.report_id WHERE r.delivery_id=%s""",
        (delivery["id"],),
    ).fetchone()
    if report is None:
        return None
    if not report["enabled"]:
        raise HTTPException(409, "report_paused")
    valid_mailbox(report["recipient"])
    p = report_owner(db, report)
    filters = Window(**report["filters"], start=report["window_start"], end=report["window_end"])
    params = params_for(p, filters)
    introduction = (
        "yont.io Events · "
        + report["name"]
        + "\n"
        + filters.start.astimezone(UTC).isoformat()
        + " – "
        + filters.end.astimezone(UTC).isoformat()
    )
    return {
        "body": introduction,
        "csv": "".join(csv_lines(db, filters, params)),
        "filename": f"events-{report['site_id']}-{filters.end:%Y-%m-%d}.csv",
    }


def delivery_activity(db, delivery, state):
    db.execute(
        """INSERT INTO sw_event_activity(site_id,equipment_id,actor,action,detail)
        SELECT s.site_id,nullif(s.filters->>'equipment',''),s.owner,%s,s.name FROM sw_event_report_run r
        JOIN sw_event_report s ON s.id=r.report_id WHERE r.delivery_id=%s""",
        ("report_" + state, delivery),
    )

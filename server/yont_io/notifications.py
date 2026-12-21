"""Independent SMTP delivery and a site-scoped inbox backed by committed alarm transitions."""

import argparse
import logging
import re
import smtplib
import time
from email.message import EmailMessage

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import mailer
from .auth import Principal, get_principal, require_role
from .config import settings
from .db import connect
from .migrate import migrate
from .workspace import at_site, audit

router = APIRouter()


def install():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(700312497)")
        migrate(db, "notify")


@router.get("/notifications")
def inbox(site_id: str | None = None, p: Principal = Depends(get_principal)):
    site = at_site(p, site_id)
    with connect() as db:
        rows = db.execute(
            """SELECT transition_id,alarm_id,equipment_id,kind,revision,changed_at FROM event_changes
                    WHERE site_id=%s AND (%s OR equipment_id=ANY(%s)) ORDER BY changed_at DESC LIMIT 100""",
            (site, p.equipment_ids is None, list(p.equipment_ids or [])),
        ).fetchall()
        questions = db.execute(
            """SELECT DISTINCT ON (f.id) f.id,f.title,e.at,e.body FROM sw_feedback f
               JOIN sw_feedback_event e ON e.feedback_id=f.id AND e.kind='question'
               WHERE f.site_id=%s AND f.owner=%s AND (f.equipment_id IS NULL OR %s OR f.equipment_id=ANY(%s))
               AND NOT EXISTS (SELECT 1 FROM sw_feedback_event reply WHERE reply.feedback_id=f.id
                   AND reply.kind='reply' AND reply.id>e.id) ORDER BY f.id,e.id DESC""",
            (site, p.subject, p.equipment_ids is None, list(p.equipment_ids or [])),
        ).fetchall()
    return {"items": rows, "feedback": sorted(questions, key=lambda q: q["at"], reverse=True)}


class MailConfig(BaseModel):
    recipient: str = Field(min_length=3, max_length=240)
    subject_template: str = Field(min_length=1, max_length=200)
    enabled: bool
    revision: int = Field(ge=0)


def valid_mailbox(address):
    if not re.fullmatch(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+", address):
        raise HTTPException(422, "Geçersiz posta kutusu.")
    domain = address.split("@", 1)[1].lower()
    if settings.mode == "pilot" and not domain.endswith(".test"):
        raise HTTPException(422, "Pilot, yerel deneme posta kutusunu kullanır.")
    if domain not in settings.mail_domains:
        raise HTTPException(422, "Kurum alıcı listesinde bulunamadı.")


@router.get("/admin/portal/mail")
def config(p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    site = at_site(p, None)
    with connect() as db:
        row = db.execute("SELECT * FROM sw_mail_settings WHERE site_id=%s", (site,)).fetchone()
        counts = db.execute(
            "SELECT state,count(*) AS count FROM sw_mail_delivery WHERE site_id=%s GROUP BY state", (site,)
        ).fetchall()
    return {
        **(
            row
            or {
                "site_id": site,
                "recipient": "",
                "subject_template": "yont.io · {equipment} · {transition}",
                "enabled": False,
                "revision": 0,
            }
        ),
        "transport_configured": bool(settings.smtp_host),
        "deliveries": counts,
    }


@router.put("/admin/portal/mail")
def set_mail(body: MailConfig, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    site = at_site(p, None)
    valid_mailbox(body.recipient)
    if any(c in body.subject_template for c in "\r\n"):
        raise HTTPException(422)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(700312498)")
        current = db.execute(
            "SELECT revision FROM sw_mail_settings WHERE site_id=%s FOR UPDATE", (site,)
        ).fetchone()
        if (current["revision"] if current else 0) != body.revision:
            raise HTTPException(409)
        row = db.execute(
            """INSERT INTO sw_mail_settings(site_id,recipient,subject_template,enabled,revision)
                VALUES(%s,%s,%s,%s,1) ON CONFLICT(site_id) DO UPDATE SET recipient=EXCLUDED.recipient,
                subject_template=EXCLUDED.subject_template,enabled=EXCLUDED.enabled,revision=sw_mail_settings.revision+1 RETURNING *""",
            (site, body.recipient, body.subject_template, body.enabled),
        ).fetchone()
        audit(db, p, site, "portal", "mail_settings")
    return row


@router.post("/admin/portal/mail/test", status_code=202)
def test_mail(p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    site = at_site(p, None)
    with connect() as db:
        row = db.execute(
            """INSERT INTO sw_mail_delivery(site_id,recipient,subject,body)
             SELECT site_id,recipient,'yont.io posta denemesi','Kurum içi teslim denemesi' FROM sw_mail_settings
             WHERE site_id=%s AND enabled RETURNING id,state""",
            (site,),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Etkin posta ayarı gerekli.")
        audit(db, p, site, "portal", "mail_test")
    return row


def send_one():
    from .event_reports import delivery_activity, enqueue_due, prepare_delivery

    host = settings.smtp_host
    if not host:
        raise ValueError("YONT_IO_SMTP_HOST is not configured.")
    if settings.mode == "pilot" and host not in {"127.0.0.1", "localhost", "postfix"}:
        raise ValueError("Use the isolated local SMTP relay in the pilot.")
    with connect() as db:
        stalled = db.execute(
            """UPDATE sw_mail_delivery SET state='review',reason='ambiguous_prior_attempt'
                    WHERE site_id=%s AND state='sending' AND started_at<now()-interval '2 minutes' RETURNING id""",
            (settings.site_id,),
        ).fetchall()
        for item in stalled:
            delivery_activity(db, item["id"], "review")
        if db.execute("SELECT 1 FROM sw_mail_service WHERE site_id=%s AND NOT enabled FOR SHARE",(settings.site_id,)).fetchone():
            return None
        enqueue_due(db)
        row = db.execute(
            """SELECT * FROM sw_mail_delivery WHERE site_id=%s AND state='queued' AND next_at<=now()
                      ORDER BY next_at LIMIT 1 FOR UPDATE SKIP LOCKED""",
            (settings.site_id,),
        ).fetchone()
        if not row:
            return None
        try:
            content = prepare_delivery(db, row)
        except HTTPException:
            db.execute("UPDATE sw_mail_delivery SET state='review',reason=%s WHERE id=%s",
                       ("report_scope_or_schedule_changed", row["id"]))
            delivery_activity(db, row["id"], "review")
            return {"id": str(row["id"]), "state": "review"}
        if content is not None:
            row["body"] = content["body"]
        db.execute(
            "UPDATE sw_mail_delivery SET state='sending',attempts=attempts+1,started_at=now() WHERE id=%s",
            (row["id"],),
        )
    msg = EmailMessage()
    msg["Message-ID"] = f"<{row['id']}@yont-io.local>"
    msg["From"] = settings.mail_from
    msg["To"] = row["recipient"]
    msg["Subject"] = row["subject"]
    msg.set_content(row["body"])
    if content is not None:
        msg.add_attachment(content["csv"].encode("utf-8"), maintype="text", subtype="csv", filename=content["filename"])
    submitted = False
    state = "delivered"
    reason = None
    try:
        valid_mailbox(row["recipient"])
        with mailer.smtp_session() as smtp:
            code, _ = smtp.mail(msg["From"])
            if code // 100 != 2:
                raise smtplib.SMTPSenderRefused(code, "sender rejected", msg["From"])
            code, _ = smtp.rcpt(msg["To"])
            if code // 100 != 2:
                raise smtplib.SMTPRecipientsRefused({row["recipient"]: (code, "recipient rejected")})
            submitted = True
            code, _ = smtp.data(msg.as_bytes())
            if code // 100 != 2:
                submitted = False
                raise smtplib.SMTPDataError(code, "data rejected")
    except (OSError, smtplib.SMTPException, HTTPException) as exc:
        state = "review" if submitted or row["attempts"] >= 4 else "queued"
        reason = type(exc).__name__
    with connect() as db:
        db.execute(
            """UPDATE sw_mail_delivery SET state=%s,reason=%s,next_at=now()+interval '30 seconds',
           delivered_at=CASE WHEN %s='delivered' THEN now() ELSE NULL END WHERE id=%s""",
            (state, reason, state, row["id"]),
        )
        delivery_activity(db, row["id"], state)
    return {"id": str(row["id"]), "state": state}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--once", action="store_true")
    args = cli.parse_args()
    while True:
        try:
            result = send_one()
        except psycopg.OperationalError:
            if args.once:
                raise
            logging.getLogger(__name__).warning("Event mail database unavailable, retrying.")
            time.sleep(5)
            continue
        if result:
            print(result, flush=True)
        if args.once:
            break
        if not result:
            time.sleep(1)

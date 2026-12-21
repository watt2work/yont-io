"""Facility mail operations reuse the existing authorized SMTP queue and delivery worker."""

import hashlib
import json
import smtplib
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, field_validator

from . import mailer
from .admin_access import Name, full_admin
from .admin_development import User
from .config import settings
from .db import connect
from .notifications import valid_mailbox
from .workspace import audit

router = APIRouter(prefix="/admin/mail")


@router.get("")
def mailbox(p: User, page: Annotated[int, Query(ge=1)] = 1):
    site = full_admin(p)
    with connect() as db:
        enabled = db.execute("SELECT enabled FROM sw_mail_service WHERE site_id=%s", (site,)).fetchone()
        history = db.execute(
            """SELECT id,recipient,subject,state,attempts,queued_at,delivered_at,reason FROM sw_mail_delivery
            WHERE site_id=%s ORDER BY queued_at DESC,id DESC LIMIT 25 OFFSET %s""",
            (site, (page - 1) * 25),
        ).fetchall()
        n = db.execute("SELECT count(*) n FROM sw_mail_delivery WHERE site_id=%s", (site,)).fetchone()["n"]
        return {
            "enabled": enabled is None or enabled["enabled"],
            "configured": bool(settings.smtp_host),
            "history": history,
            "page": page,
            "pages": max(1, (n + 24) // 25),
            "templates": db.execute(
                "SELECT * FROM sw_mail_template WHERE site_id=%s ORDER BY name", (site,)
            ).fetchall(),
            "rules": db.execute(
                """SELECT r.*,t.name FROM sw_mail_rule r JOIN sw_mail_template t ON t.id=r.template_id
                WHERE r.site_id=%s ORDER BY r.event,r.recipient""",
                (site,),
            ).fetchall(),
        }


@router.get("/status")
def status(p: User):
    full_admin(p)
    state = "unconfigured"
    if settings.smtp_host:
        try:
            with mailer.smtp_session(timeout=3) as client:
                state = "reachable" if client.noop()[0] == 250 else "unreachable"
        except (OSError, smtplib.SMTPException, ValueError):
            state = "unreachable"
    return {"state": state, "at": datetime.now(UTC)}


class Service(BaseModel):
    enabled: bool


@router.put("/service")
def service(body: Service, p: User):
    site = full_admin(p)
    with connect() as db:
        db.execute(
            """INSERT INTO sw_mail_service VALUES(%s,%s) ON CONFLICT(site_id) DO UPDATE SET enabled=excluded.enabled""",
            (site, body.enabled),
        )
        audit(db, p, site, "mail", "service", body.model_dump())
    return body


class Content(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)

    @field_validator("subject")
    @classmethod
    def one_line(cls, v):
        if not v.strip() or any(c in v for c in "\r\n"):
            raise ValueError("Invalid subject")
        return v


class Template(Content):
    name: Name


class Rule(BaseModel):
    event: Literal["feedback.created", "alarm.opened", "alarm.returned_to_normal"]
    template_id: UUID
    recipient: str = Field(max_length=240)
    enabled: bool


class Send(Content):
    id: UUID
    recipients: list[str] = Field(min_length=1, max_length=500)


@router.post("/messages", status_code=202)
def send(body: Send, p: User):
    site = full_admin(p)
    recipients = sorted(set(a.strip() for a in body.recipients))
    for address in recipients:
        valid_mailbox(address)
    digest = hashlib.sha256(json.dumps([recipients, body.subject, body.body]).encode()).hexdigest()
    with connect() as db:
        created = db.execute(
            """INSERT INTO sw_mail_request VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            (site, body.id, digest, len(recipients)),
        ).fetchone()
        if not created:
            if (
                db.execute(
                    "SELECT digest FROM sw_mail_request WHERE site_id=%s AND id=%s", (site, body.id)
                ).fetchone()["digest"]
                != digest
            ):
                raise HTTPException(409)
            return {"queued": len(recipients)}
        if db.execute(
            "SELECT 1 FROM sw_mail_service WHERE site_id=%s AND NOT enabled FOR SHARE", (site,)
        ).fetchone():
            raise HTTPException(409)
        for address in recipients:
            db.execute(
                "INSERT INTO sw_mail_delivery(site_id,recipient,subject,body,request_key) VALUES(%s,%s,%s,%s,%s)",
                (site, address, body.subject, body.body, str(body.id) + "/" + address),
            )
        audit(db, p, site, "mail", "enqueue", {"id": str(body.id), "count": len(recipients)})
    return {"queued": len(recipients)}


@router.put("/templates/{ident}")
def template(ident: UUID, body: Template, p: User):
    site = full_admin(p)
    with connect() as db:
        try:
            row = db.execute(
                """INSERT INTO sw_mail_template VALUES(%s,%s,%s,%s,%s) ON CONFLICT(id)
                  DO UPDATE SET name=excluded.name,subject=excluded.subject,body=excluded.body
                  WHERE sw_mail_template.site_id=excluded.site_id RETURNING id""",
                (ident, site, body.name, body.subject, body.body),
            ).fetchone()
        except UniqueViolation as e:
            raise HTTPException(409) from e
        if not row:
            raise HTTPException(404)
        audit(db, p, site, "mail", "template", {"id": str(ident)})
        return row


@router.put("/rules/{ident}")
def rule(ident: UUID, body: Rule, p: User):
    site = full_admin(p)
    valid_mailbox(body.recipient)
    with connect() as db:
        if not db.execute(
            "SELECT 1 FROM sw_mail_template WHERE site_id=%s AND id=%s FOR SHARE", (site, body.template_id)
        ).fetchone():
            raise HTTPException(422)
        try:
            row = db.execute(
                """INSERT INTO sw_mail_rule VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET
                event=excluded.event,recipient=excluded.recipient,template_id=excluded.template_id,enabled=excluded.enabled
                WHERE sw_mail_rule.site_id=excluded.site_id RETURNING id""",
                (ident, site, body.event, body.recipient, body.template_id, body.enabled),
            ).fetchone()
        except UniqueViolation as e:
            raise HTTPException(409) from e
        if not row:
            raise HTTPException(404)
        audit(db, p, site, "mail", "rule", {"id": str(ident)})
        return row


@router.delete("/{kind}/{ident}", status_code=204)
def remove(kind: Literal["rules", "templates"], ident: UUID, p: User):
    site = full_admin(p)
    table = "sw_mail_rule" if kind == "rules" else "sw_mail_template"
    with connect() as db:
        if not db.execute(
            f"DELETE FROM {table} WHERE id=%s AND site_id=%s RETURNING id", (ident, site)
        ).fetchone():
            raise HTTPException(404)
        audit(db, p, site, "mail", "delete", {"id": str(ident), "type": kind})

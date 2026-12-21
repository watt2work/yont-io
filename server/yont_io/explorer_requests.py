"""Equipment-specific approval routes, email confirmation and assignments in Explorer."""

import secrets
from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .auth import ROLES, Principal, current_subject, fingerprint, get_principal, require_asset, require_role
from .config import settings
from .db import connect
from .explorer import SCOPE, Description, Name, check_tags, scope
from .notifications import valid_mailbox
from .ratelimit import write_limit
from .workspace import allowed_asset, at_site, audit

router = APIRouter(prefix="/explorer")


class Routing(BaseModel):
    equipment_id: str = Field(default="", max_length=160)
    approver: Name
    approver_email: str = Field(max_length=240)
    assignee: Name
    assignee_email: str = Field(max_length=240)
    requester_roles: list[str] = Field(min_length=1, max_length=len(ROLES))
    revision: int = Field(ge=0)


def responsible(db, site, subject, unit, editor=False):
    who = current_subject(db, subject, bool(settings.identity_url))
    if unit:
        require_asset(who, site, unit)
    else:
        at_site(who, site)
    if editor:
        require_role(who, "editor")


@router.get("/routing")
def routes(p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    params = scope(p)
    with connect() as db:
        rows = db.execute(
            f"SELECT * FROM explorer_routing WHERE {SCOPE} ORDER BY equipment_id",
            params,
        ).fetchall()
        people = db.execute(
            "SELECT subject,display_name,roles FROM sw_user WHERE active AND %s=ANY(sites) ORDER BY display_name",
            (params["site"],),
        ).fetchall()
    return {"routes": rows, "people": people}


@router.put("/routing")
def configure(body: Routing, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    site = at_site(p, None)
    valid_mailbox(body.approver_email)
    valid_mailbox(body.assignee_email)
    if not set(body.requester_roles) <= ROLES:
        raise HTTPException(422, "Geçersiz rol.")
    with connect() as db:
        if body.equipment_id:
            allowed_asset(db, p, site, body.equipment_id)
        elif p.equipment_ids is not None:
            raise HTTPException(403)
        responsible(db, site, body.approver, body.equipment_id)
        responsible(db, site, body.assignee, body.equipment_id, editor=True)
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (site + "/explorer-routing",))
        old = db.execute(
            "SELECT revision FROM explorer_routing WHERE site_id=%s AND equipment_id=%s",
            (site, body.equipment_id),
        ).fetchone()
        if (old["revision"] if old else 0) != body.revision:
            raise HTTPException(409)
        db.execute(
            """INSERT INTO explorer_routing(site_id,equipment_id,approver,approver_email,assignee,assignee_email,requester_roles)
               VALUES(%(site)s,%(equipment_id)s,%(approver)s,%(approver_email)s,%(assignee)s,%(assignee_email)s,%(requester_roles)s)
               ON CONFLICT(site_id,equipment_id) DO UPDATE SET approver=excluded.approver, approver_email=excluded.approver_email,
               assignee=excluded.assignee,assignee_email=excluded.assignee_email,requester_roles=excluded.requester_roles,
               revision=explorer_routing.revision+1""",
            {**body.model_dump(), "site": site},
        )
        audit(db, p, site, "explorer", "approval_route", {"equipment_id": body.equipment_id})
    return {"revision": body.revision + 1}


class NewRequest(BaseModel):
    id: UUID
    equipment_id: Name
    name: Name
    reason: Description = Field(min_length=1)
    tag_ids: list[UUID] = Field(min_length=1, max_length=256)


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    token: str = Field(min_length=16, max_length=128)


def request_change(db, row, actor, action, details):
    db.execute(
        """INSERT INTO explorer_changes(site_id,equipment_id,entity,record_id,name,action,actor,detail)
           VALUES(%s,%s,'request',%s,%s,%s,%s,%s)""",
        (row["site_id"], row["equipment_id"], row["id"], row["name"], action, actor, Jsonb(details)),
    )


def queue_mail(db, site, unit, address, subject, body):
    valid_mailbox(address)
    return db.execute(
        """INSERT INTO sw_mail_delivery(site_id,equipment_id,recipient,subject,body)
           VALUES(%s,%s,%s,%s,%s) RETURNING id""",
        (site, unit, address, subject, body),
    ).fetchone()["id"]


def request_link(site, request_id):
    return (
        settings.public_origin.rstrip("/")
        + "/explorer?"
        + urlencode({"site": site, "tab": "requests", "request": str(request_id)})
    )


@router.get("/requests")
def requests(p: Principal = Depends(get_principal)):
    params = {**scope(p), "subject": p.subject, "admin": "admin" in p.roles}
    with connect() as db:
        rows = db.execute(
            f"""SELECT r.id,r.equipment_id,r.name,r.reason,r.tag_ids,r.state,r.requester,r.approver,r.assignee,
                r.created_at,r.updated_at,r.rule_id,a.state AS approval_delivery,b.state AS assignment_delivery
                FROM (SELECT * FROM explorer_requests WHERE {SCOPE}
                AND (%(admin)s OR %(subject)s IN(requester,approver,assignee))) r
                LEFT JOIN sw_mail_delivery a ON a.id=r.approval_mail LEFT JOIN sw_mail_delivery b ON b.id=r.assignment_mail
                ORDER BY r.created_at DESC""",
            params,
        ).fetchall()
        allowed = db.execute(
            f"""SELECT id FROM (SELECT site_id,id AS equipment_id,id,kind FROM sw_asset) u
                JOIN LATERAL (SELECT requester_roles FROM explorer_routing h WHERE h.site_id=u.site_id
                AND h.equipment_id IN ('',u.id) ORDER BY (h.equipment_id=u.id) DESC LIMIT 1) h ON true
                WHERE {SCOPE} AND kind<>'site' AND requester_roles && %(roles)s""",
            {**params, "roles": list(p.roles)},
        ).fetchall()
    return {"items": rows, "requestable_units": [u["id"] for u in allowed]}


@router.post("/requests", status_code=201)
def create_request(body: NewRequest, p: Principal = Depends(get_principal)):
    site, unit = at_site(p, None), body.equipment_id
    write_limit(p)
    with connect() as db:
        allowed_asset(db, p, site, unit)
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (str(body.id),))
        old = db.execute("SELECT * FROM explorer_requests WHERE id=%s", (body.id,)).fetchone()
        if old:
            if (
                old["site_id"],
                old["equipment_id"],
                old["requester"],
                old["name"],
                old["reason"],
                old["tag_ids"],
            ) != (site, unit, p.subject, body.name, body.reason, body.tag_ids):
                raise HTTPException(409)
            return {"id": old["id"], "state": old["state"]}
        route = db.execute(
            """SELECT * FROM explorer_routing WHERE site_id=%s AND equipment_id IN ('',%s)
               ORDER BY (equipment_id=%s) DESC LIMIT 1 FOR SHARE""",
            (site, unit, unit),
        ).fetchone()
        if not route:
            raise HTTPException(409, "Önce yönetim panelinde onay sorumlularını tanımlayın.")
        require_role(p, *route["requester_roles"])
        responsible(db, site, route["approver"], unit)
        responsible(db, site, route["assignee"], unit, editor=True)
        check_tags(db, site, unit, body.tag_ids)
        token = secrets.token_urlsafe(32)
        link = request_link(site, body.id) + "#approval=" + token
        mail = queue_mail(
            db,
            site,
            unit,
            route["approver_email"],
            "yont.io · Alarm approval / Alarm onayı",
            f"{site} / {unit}\n{body.name}\n{p.subject}\n{body.reason}\n\n{link}",
        )
        row = db.execute(
            """INSERT INTO explorer_requests(id,site_id,equipment_id,name,reason,tag_ids,requester,approver,assignee,
               assignee_email,approval_digest,approval_mail) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                body.id,
                site,
                unit,
                body.name,
                body.reason,
                body.tag_ids,
                p.subject,
                route["approver"],
                route["assignee"],
                route["assignee_email"],
                fingerprint(token),
                mail,
            ),
        ).fetchone()
        request_change(db, row, p.subject, "requested", {"approver": row["approver"], "reason": body.reason})
    return {"id": body.id, "state": "pending"}


@router.post("/requests/{request_id}/decision")
def decide(request_id: UUID, body: Decision, p: Principal = Depends(get_principal)):
    site = at_site(p, None)
    with connect() as db:
        row = db.execute(
            "SELECT * FROM explorer_requests WHERE id=%s AND site_id=%s FOR UPDATE", (request_id, site)
        ).fetchone()
        if not row:
            raise HTTPException(404)
        require_asset(p, site, row["equipment_id"])
        if p.subject != row["approver"]:
            raise HTTPException(403)
        if row["state"] != "pending":
            raise HTTPException(409)
        if not secrets.compare_digest(row["approval_digest"], fingerprint(body.token)):
            raise HTTPException(403)
        state = "assigned" if body.decision == "approve" else "rejected"
        mail = None
        if state == "assigned":
            responsible(db, site, row["assignee"], row["equipment_id"], editor=True)
            mail = queue_mail(
                db,
                site,
                row["equipment_id"],
                row["assignee_email"],
                "yont.io · Alarm assignment / Alarm görevi",
                f"{row['name']}\n{row['reason']}\n{request_link(site, request_id)}",
            )
        db.execute(
            """UPDATE explorer_requests SET state=%s,approval_digest=NULL,assignment_mail=%s,updated_at=now()
                      WHERE id=%s""",
            (state, mail, request_id),
        )
        request_change(db, row, p.subject, state, {"assignee": row["assignee"] if mail else None})
    return {"state": state}

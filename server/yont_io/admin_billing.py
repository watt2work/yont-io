"""Effective-dated USD rate cards and facility subscription seat history."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, TypeAdapter, model_validator

from .admin_access import Name, directory, full_admin
from .admin_development import User, dev_scope
from .admin_price_sources import published_rates
from .config import settings
from .db import connect
from .workspace import audit

router = APIRouter(prefix="/admin")
Amount = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=6)]


class Price(BaseModel):
    kind: Literal["plan", "model"]
    name: Name
    effective: date
    verified: date
    source: str = Field(min_length=1, max_length=500)
    input_usd: Amount | None = None
    output_usd: Amount | None = None
    monthly_usd: Amount | None = None

    @model_validator(mode="after")
    def check_units(self):
        model = self.kind == "model"
        if (
            (self.input_usd is not None) != model
            or (self.output_usd is not None) != model
            or (self.monthly_usd is not None) == model
            or self.verified > datetime.now(UTC).date()
        ):
            raise ValueError("Use the rates for the selected price type and a past verification date")
        return self


def write_price(db, site, row):
    saved = db.execute(
        """INSERT INTO sw_ai_price(site_id,kind,name,effective,verified,source,input_usd,output_usd,monthly_usd)
       VALUES(%(site)s,%(kind)s,%(name)s,%(effective)s,%(verified)s,%(source)s,%(input_usd)s,%(output_usd)s,%(monthly_usd)s)
       ON CONFLICT(site_id,kind,name,effective) DO UPDATE SET verified=greatest(sw_ai_price.verified,excluded.verified),
       source=CASE WHEN excluded.verified>=sw_ai_price.verified THEN excluded.source ELSE sw_ai_price.source END
       WHERE (sw_ai_price.input_usd,sw_ai_price.output_usd,sw_ai_price.monthly_usd)
         IS NOT DISTINCT FROM (excluded.input_usd,excluded.output_usd,excluded.monthly_usd) RETURNING name""",
        {"site": site, **row.model_dump()},
    ).fetchone()
    if not saved:
        raise HTTPException(409, "Yeni tarife için ayrı bir geçerlilik tarihi seçin.")


def catalog_prices():
    return json.loads(Path(__file__).with_name("admin_prices.json").read_text())


def install_prices(db, site):
    for row in catalog_prices():
        # Installation defaults must never overwrite a site's reviewed price version.
        db.execute(
            """INSERT INTO sw_ai_price(site_id,kind,name,effective,input_usd,output_usd,monthly_usd,source,verified)
                      VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (
                site,
                row["kind"],
                row["name"],
                row["effective"],
                row.get("input_usd"),
                row.get("output_usd"),
                row.get("monthly_usd"),
                row["source"],
                row["verified"],
            ),
        )


def refresh_prices(db, site):
    name = settings.pricing_file
    if name:
        rows = TypeAdapter(list[Price]).validate_json(Path(name).read_bytes())
        for row in rows:
            write_price(db, site, row)
        return f"{len(rows)} · YONT_IO_PRICING_FILE"
    today = datetime.now(UTC).date()
    verified = 0
    for row in published_rates(catalog_prices()):
        current = db.execute(
            """SELECT * FROM sw_ai_price WHERE site_id=%s AND kind=%s AND name=%s AND effective<=%s
               ORDER BY effective DESC LIMIT 1""",
            (site, row["kind"], row["name"], today),
        ).fetchone()
        if current and current["source"] != row["source"]:
            continue
        same = current and all(
            current[key] == row.get(key) for key in ("input_usd", "output_usd", "monthly_usd")
        )
        write_price(db, site, Price(**row, effective=current["effective"] if same else today, verified=today))
        verified += 1
    return f"{verified} · OpenAI / Anthropic"


@router.get("/pricing")
def pricing(p: User):
    site = dev_scope(p)
    with connect() as db:
        return {
            "prices": db.execute(
                "SELECT * FROM sw_ai_price WHERE site_id=%s ORDER BY kind,name,effective DESC", (site,)
            ).fetchall(),
            "feed": bool(settings.pricing_file),
            "schedule": db.execute(
                "SELECT enabled,next_at FROM sw_cron WHERE site_id=%s AND job='pricing-import'", (site,)
            ).fetchone(),
            "models": db.execute(
                """SELECT DISTINCT model FROM (
                SELECT m.model FROM sw_ai_measure m JOIN sw_ai_session s ON m.session_id=s.id WHERE s.site_id=%s
                UNION SELECT r.model_id FROM sw_feedback_run r JOIN sw_ai_session s ON s.id=r.session_id WHERE s.site_id=%s
                UNION SELECT model FROM sw_model_call WHERE site_id=%s) x
                WHERE model IS NOT NULL ORDER BY model""",
                (site, site, site),
            ).fetchall(),
        }


@router.put("/pricing")
def change_price(body: Price, p: User):
    site = full_admin(p)
    with connect() as db:
        write_price(db, site, body)
        audit(db, p, site, "pricing", "rate", {"name": body.name, "effective": str(body.effective)})
    return body


def seat_list(db, site):
    return db.execute(
        """SELECT s.*, c.subject, c.id AS change_id, (SELECT p.monthly_usd FROM sw_ai_price p
        WHERE p.site_id=s.site_id AND p.kind='plan' AND p.name=s.plan AND p.effective<=current_date
        ORDER BY effective DESC LIMIT 1) list_usd FROM sw_subscription s LEFT JOIN LATERAL
        (SELECT subject,id FROM sw_seat_change WHERE seat_id=s.id ORDER BY at DESC,id DESC LIMIT 1) c ON true
        WHERE s.site_id=%s ORDER BY s.label,s.id""",
        (site,),
    ).fetchall()


def changes(db, site):
    return db.execute(
        """SELECT c.*,s.label,lead(c.at) OVER (PARTITION BY seat_id ORDER BY c.at,c.id) until
        FROM sw_seat_change c JOIN sw_subscription s ON s.id=c.seat_id WHERE s.site_id=%s ORDER BY c.at,c.id""",
        (site,),
    ).fetchall()


@router.get("/subscriptions")
def subscriptions(p: User):
    site = dev_scope(p)
    with connect() as db:
        return {
            "seats": seat_list(db, site),
            "changes": changes(db, site),
            "users": [u["subject"] for u in directory(db, site) if u["active"]],
            "plans": [
                r["name"]
                for r in db.execute(
                    """SELECT DISTINCT name FROM sw_ai_price WHERE site_id=%s
                     AND kind='plan' AND effective<=current_date ORDER BY name""",
                    (site,),
                )
            ],
        }


class Subscription(BaseModel):
    label: Name
    provider: Name
    plan: Name
    starts_on: date
    ends_on: date | None = None
    contract_usd: Amount | None = None


@router.put("/subscriptions/{ident}")
def new_seat(ident: UUID, body: Subscription, p: User):
    site = full_admin(p)
    if body.ends_on and body.ends_on < body.starts_on:
        raise HTTPException(422)
    with connect() as db:
        try:
            row = db.execute(
                """INSERT INTO sw_subscription(id,site_id,label,provider,plan,starts_on,ends_on,contract_usd)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET label=excluded.label,ends_on=excluded.ends_on
                WHERE sw_subscription.site_id=excluded.site_id AND
                (sw_subscription.provider,sw_subscription.plan,sw_subscription.starts_on,sw_subscription.contract_usd)
                IS NOT DISTINCT FROM (excluded.provider,excluded.plan,excluded.starts_on,excluded.contract_usd) RETURNING id""",
                (
                    ident,
                    site,
                    body.label,
                    body.provider,
                    body.plan,
                    body.starts_on,
                    body.ends_on,
                    body.contract_usd,
                ),
            ).fetchone()
        except UniqueViolation as exc:
            raise HTTPException(409) from exc
        if not row:
            raise HTTPException(409)
        audit(db, p, site, "subscriptions", "contract", {"id": str(ident)})
    return row


class Transfer(BaseModel):
    subject: Name | None
    last_change: int | None


@router.post("/subscriptions/{ident}/assign")
def transfer(ident: UUID, body: Transfer, p: User):
    site = full_admin(p)
    with connect() as db:
        seat = db.execute(
            "SELECT * FROM sw_subscription WHERE site_id=%s AND id=%s FOR UPDATE", (site, ident)
        ).fetchone()
        if not seat:
            raise HTTPException(404)
        today = datetime.now(UTC).date()
        if seat["starts_on"] > today or seat["ends_on"] and seat["ends_on"] < today:
            raise HTTPException(409)
        if body.subject and body.subject not in {u["subject"] for u in directory(db, site) if u["active"]}:
            raise HTTPException(422)
        prior = db.execute(
            "SELECT subject,id FROM sw_seat_change WHERE seat_id=%s ORDER BY at DESC,id DESC LIMIT 1",
            (ident,),
        ).fetchone()
        if (prior and prior["subject"]) == body.subject:
            return {"id": ident}
        if (prior and prior["id"]) != body.last_change:
            raise HTTPException(409)
        db.execute(
            "INSERT INTO sw_seat_change(seat_id,subject,actor) VALUES(%s,%s,%s)",
            (ident, body.subject, p.subject),
        )
        audit(db, p, site, "subscriptions", "assign", {"id": str(ident), "subject": body.subject})
    return {"id": ident}


def legacy_seat(db, site, body, p):
    label = body.provider + " / " + body.subject
    row = db.execute(
        """INSERT INTO sw_subscription(site_id,label,provider,plan,starts_on,ends_on,legacy_key)
           VALUES(%s,%s,%s,%s,least(current_date,%s::date),%s,%s) ON CONFLICT(site_id,legacy_key)
           DO UPDATE SET ends_on=excluded.ends_on RETURNING id""",
        (
            site,
            label,
            body.provider,
            body.provider,
            body.expires_on,
            body.expires_on,
            body.provider + "/" + body.subject,
        ),
    ).fetchone()
    prior = db.execute(
        "SELECT subject FROM sw_seat_change WHERE seat_id=%s ORDER BY at DESC,id DESC LIMIT 1", (row["id"],)
    ).fetchone()
    if not prior or prior["subject"] != body.subject:
        db.execute(
            "INSERT INTO sw_seat_change(seat_id,subject,actor) VALUES(%s,%s,%s)",
            (row["id"], body.subject, p.subject),
        )


class Classic(BaseModel):
    hours_per_pr: Amount
    hourly_usd: Amount
    review_hours_per_pr: Amount


@router.put("/costs/comparison")
def classic(body: Classic, p: User):
    site = full_admin(p)
    with connect() as db:
        db.execute(
            """INSERT INTO sw_classic_sdlc VALUES(%s,%s,%s,%s) ON CONFLICT(site_id) DO UPDATE SET
            hours_per_pr=excluded.hours_per_pr,hourly_usd=excluded.hourly_usd,review_hours_per_pr=excluded.review_hours_per_pr""",
            (site, body.hours_per_pr, body.hourly_usd, body.review_hours_per_pr),
        )
        audit(db, p, site, "costs", "classic_sdlc", body.model_dump(mode="json"))
    return body

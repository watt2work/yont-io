"""Presentation and personal reactions for the installation's plant card."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .auth import Principal, get_principal, require_role
from .config import settings
from .db import connect
from .landing import Color
from .workspace import at_site, audit

router = APIRouter(prefix="/plant-card")
User = Annotated[Principal, Depends(get_principal)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Subject = Annotated[str, StringConstraints(min_length=1, max_length=512)]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)


class CardEdit(Change):
    icon: Literal["auto", "factory", "hydro", "wind", "solar", "thermal", "storage", "bolt"]
    labels: list[Label] = Field(max_length=12)
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
    contributors: list[Subject] = Field(max_length=2)
    card_color: Color | None
    accent_color: Color | None

    @field_validator("labels", "contributors")
    @classmethod
    def unique(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("Entries must be unique")
        return values


class Visibility(Change):
    active: bool


class Reaction(BaseModel):
    selected: bool


def read_card(db, site, user):
    row = db.execute(
        """SELECT c.site_id, c.active, c.revision, c.icon, c.description, c.labels,
                  c.card_color, c.accent_color, c.created_at, c.updated_at,
                  ARRAY(SELECT jsonb_build_object('subject', u.subject, 'display_name', u.display_name)
                        FROM unnest(c.contributors) WITH ORDINALITY AS member(subject, position)
                        JOIN sw_user u USING(subject) ORDER BY member.position) AS contributors,
                  r.like_count, r.liked, r.favorite
           FROM sw_plant_card c CROSS JOIN LATERAL (
               SELECT count(*) FILTER (WHERE kind='like') AS like_count,
                      count(*) FILTER (WHERE kind='like' AND subject=%(user)s)>0 AS liked,
                      count(*) FILTER (WHERE kind='favorite' AND subject=%(user)s)>0 AS favorite
               FROM sw_plant_card_reaction WHERE site_id=c.site_id
           ) r WHERE c.site_id=%(site)s AND (c.active OR %(admin)s)""",
        {"site": site, "user": user.subject, "admin": "admin" in user.roles},
    ).fetchone()
    return {"card": row}


def site_members(db, site):
    people = db.execute(
        """SELECT subject,display_name FROM sw_user WHERE active AND %s=ANY(sites)
           ORDER BY display_name,subject""",
        (site,),
    ).fetchall()
    if settings.identity_url:
        with connect(settings.identity_url) as authority:
            active = authority.execute(
                "SELECT subject FROM sw_user WHERE active AND %s=ANY(sites)", (site,)
            ).fetchall()
        permitted = {row["subject"] for row in active}
        people = [person for person in people if person["subject"] in permitted]
    return people


def lock_card(db, site, revision):
    row = db.execute(
        "SELECT * FROM sw_plant_card WHERE site_id=%s AND revision=%s FOR UPDATE", (site, revision)
    ).fetchone()
    if not row:
        raise HTTPException(409)
    return row


@router.get("")
def card(site_id: str, p: User):
    site = at_site(p, site_id)
    with connect() as db:
        return read_card(db, site, p)


@router.get("/contributors")
def contributors(site_id: str, p: User):
    require_role(p, "admin")
    site = at_site(p, site_id)
    with connect() as db:
        return {"people": site_members(db, site)}


@router.put("")
def edit(site_id: str, body: CardEdit, p: User):
    require_role(p, "admin")
    site = at_site(p, site_id)
    with connect() as db:
        current = lock_card(db, site, body.revision)
        if not current["active"]:
            raise HTTPException(409)
        fields = body.model_dump(exclude={"revision"})
        if all(current[key] == value for key, value in fields.items()):
            return read_card(db, site, p)
        assigned = set(body.contributors) - set(current["contributors"])
        if assigned and not assigned <= {person["subject"] for person in site_members(db, site)}:
            raise HTTPException(422, "Katkıda bulunan kişiyi tesis üyelerinden seçin.")
        db.execute(
            """UPDATE sw_plant_card SET icon=%(icon)s, labels=%(labels)s, description=%(description)s,
                   contributors=%(contributors)s, card_color=%(card_color)s, accent_color=%(accent_color)s,
                   updated_at=statement_timestamp(), revision=revision+1 WHERE site_id=%(site)s""",
            {**fields, "site": site},
        )
        audit(db, p, site, "plants", "card_edit")
        return read_card(db, site, p)


@router.put("/visibility")
def visibility(site_id: str, body: Visibility, p: User):
    require_role(p, "admin")
    site = at_site(p, site_id)
    with connect() as db:
        current = lock_card(db, site, body.revision)
        if current["active"] == body.active:
            return read_card(db, site, p)
        db.execute(
            """UPDATE sw_plant_card SET active=%s, updated_at=statement_timestamp(), revision=revision+1
               WHERE site_id=%s""",
            (body.active, site),
        )
        audit(db, p, site, "plants", "card_activate" if body.active else "card_remove")
        return read_card(db, site, p)


@router.put("/reactions/{kind}")
def react(site_id: str, kind: Literal["like", "favorite"], body: Reaction, p: User):
    site = at_site(p, site_id)
    with connect() as db:
        if not db.execute("SELECT 1 FROM sw_plant_card WHERE site_id=%s AND active FOR SHARE", (site,)).fetchone():
            raise HTTPException(404)
        key = (site, kind, p.subject)
        if body.selected:
            db.execute(
                "INSERT INTO sw_plant_card_reaction(site_id,kind,subject) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                key,
            )
        else:
            db.execute("DELETE FROM sw_plant_card_reaction WHERE site_id=%s AND kind=%s AND subject=%s", key)
        return read_card(db, site, p)

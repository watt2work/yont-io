"""Feedback study gallery. Public card metadata and personal reactions share the facility ACL."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import StringConstraints

from .auth import require_role
from .db import connect
from .plant_cards import CardEdit, Reaction, User, Visibility, site_members
from .ratelimit import write_limit
from .study_preview import workspace
from .workspace import at_site, audit

router = APIRouter(prefix="/artifact-cards")


class StudyEdit(CardEdit):
    category: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]


FROM_CARD = """FROM sw_study_card c JOIN sw_study_scan s ON s.id=c.id
               JOIN sw_feedback_blob b ON b.id=c.id JOIN sw_feedback f ON b.feedback_id=f.id"""
VISIBLE = """f.site_id=%(site)s AND b.site_id=f.site_id AND f.kind='artifacts' AND s.state='clean'
             AND b.sha256=s.digest AND (c.active OR %(inactive)s)
             AND (f.equipment_id IS NULL OR %(full)s OR f.equipment_id=ANY(%(equipment)s))"""
FIELDS = """c.id,f.site_id,f.title,c.description,c.category,c.icon,c.labels,c.card_color,c.accent_color,
            c.active,c.revision,c.created_at,c.updated_at,b.filename,f.owner AS author,
            ARRAY(SELECT jsonb_build_object('subject',u.subject,'display_name',u.display_name)
                  FROM unnest(c.contributors) WITH ORDINALITY AS member(subject,position)
                  JOIN sw_user u USING(subject) ORDER BY member.position) AS contributors,
            r.like_count,r.liked,r.favorite"""
REACTIONS = """ CROSS JOIN LATERAL (
                SELECT count(*) FILTER(WHERE kind='like') AS like_count,
                       count(*) FILTER(WHERE kind='like' AND subject=%(user)s)>0 AS liked,
                       count(*) FILTER(WHERE kind='favorite' AND subject=%(user)s)>0 AS favorite
                FROM sw_study_reaction WHERE card_id=c.id) r """


def scope(p, site_id):
    return {"site": at_site(p, site_id), "user": p.subject, "inactive": "admin" in p.roles,
            "full": p.equipment_ids is None, "equipment": list(p.equipment_ids or [])}


def get_row(db, params, ident, fields, *, lock="", reactions=False):
    row = db.execute(f"SELECT {fields} {FROM_CARD} {REACTIONS if reactions else ''} WHERE {VISIBLE} AND c.id=%(id)s {lock}",
                     {**params, "id": ident}).fetchone()
    if not row:
        raise HTTPException(404)
    return row


def result(db, params, ident):
    return {"card": get_row(db, params, ident, FIELDS, reactions=True)}


@router.get("")
def listing(site_id: str, p: User):
    params = scope(p, site_id)
    with connect() as db:
        return {"cards": db.execute(f"SELECT {FIELDS} {FROM_CARD} {REACTIONS} WHERE {VISIBLE} ORDER BY c.created_at DESC,c.id",
                                    params).fetchall()}


@router.get("/{ident}")
def card(ident: UUID, site_id: str, p: User):
    with connect() as db:
        return result(db, scope(p, site_id), ident)


@router.get("/{ident}/workspace")
def open_study(ident: UUID, site_id: str, p: User, file: Annotated[str | None, Query(max_length=400)] = None):
    with connect() as db:
        row = get_row(db, {**scope(p, site_id), "inactive": False}, ident, "b.payload")
    return workspace(bytes(row["payload"]), file)


def current_card(db, params, ident, revision):
    row = get_row(db, params, ident, "c.*", lock="FOR UPDATE OF c")
    if row["revision"] != revision:
        raise HTTPException(409, "Kart başka bir oturumda değişti.")
    return row


@router.put("/{ident}")
def edit(ident: UUID, site_id: str, body: StudyEdit, p: User):
    require_role(p, "admin")
    params = scope(p, site_id)
    with connect() as db:
        current = current_card(db, params, ident, body.revision)
        if not current["active"]:
            raise HTTPException(409)
        fields = body.model_dump(exclude={"revision"})
        if any(current[key] != value for key, value in fields.items()):
            assigned = set(body.contributors) - set(current["contributors"])
            if assigned and not assigned <= {person["subject"] for person in site_members(db, site_id)}:
                raise HTTPException(422, "Katkıda bulunan kişiyi tesis üyelerinden seçin.")
            db.execute("""UPDATE sw_study_card SET category=%(category)s,icon=%(icon)s,description=%(description)s,
                       labels=%(labels)s,contributors=%(contributors)s,card_color=%(card_color)s,accent_color=%(accent_color)s,
                       revision=revision+1,updated_at=clock_timestamp() WHERE id=%(id)s""", {**fields, "id": ident})
            audit(db, p, site_id, "artifacts", "card_edit", {"id": str(ident)})
        return result(db, params, ident)


@router.put("/{ident}/visibility")
def visibility(ident: UUID, site_id: str, body: Visibility, p: User):
    require_role(p, "admin")
    params = scope(p, site_id)
    with connect() as db:
        current = current_card(db, params, ident, body.revision)
        if current["active"] != body.active:
            db.execute("UPDATE sw_study_card SET active=%s,revision=revision+1,updated_at=clock_timestamp() WHERE id=%s",
                       (body.active, ident))
            audit(db, p, site_id, "artifacts", "card_activate" if body.active else "card_remove", {"id": str(ident)})
        return result(db, params, ident)


@router.put("/{ident}/reactions/{kind}")
def react(ident: UUID, site_id: str, kind: Literal["like", "favorite"], body: Reaction, p: User):
    write_limit(p)
    params = {**scope(p, site_id), "inactive": False}
    with connect() as db:
        get_row(db, params, ident, "c.id", lock="FOR SHARE OF c")
        key = (ident, kind, p.subject)
        if body.selected:
            db.execute("INSERT INTO sw_study_reaction(card_id,kind,subject) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING", key)
        else:
            db.execute("DELETE FROM sw_study_reaction WHERE card_id=%s AND kind=%s AND subject=%s", key)
        return result(db, params, ident)

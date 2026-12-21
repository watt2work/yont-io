"""Site-local display library, designer documents and personal kiosk preferences."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from .auth import Principal, get_principal, require_role
from .db import connect
from .workspace import allowed_asset, at_site, audit

router = APIRouter(prefix="/vision")
User = Annotated[Principal, Depends(get_principal)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Period = Literal["15m", "1h", "24h"]
AUTHOR = {"author", "fde"}


class Folder(BaseModel):
    folder: str = Field(default="", max_length=240)

    @field_validator("folder")
    @classmethod
    def path(cls, value):
        if not value:
            return ""
        parts = [part.strip() for part in value.split("/")]
        if len(parts) > 8 or any(not p or len(p) > 60 or p in {".", ".."} for p in parts):
            raise ValueError("Invalid folder path")
        return "/".join(parts)


class Widget(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    id: str = Field(min_length=1, max_length=80)
    kind: Literal["trend", "value", "gauge", "quality", "note"] = "trend"
    title: Title
    equipment_id: str = Field(default="", max_length=100)
    signal: str = Field(default="", max_length=100)
    source: str | None = Field(default=None, max_length=100)
    text: str = Field(default="", max_length=2000)
    x: int = Field(ge=0, le=11)
    y: int = Field(ge=0, le=250)
    w: int = Field(ge=1, le=12)
    h: int = Field(ge=1, le=12)
    color: Literal["blue", "teal", "amber", "violet"] = "blue"
    minimum: float = 0
    maximum: float = 100

    @model_validator(mode="after")
    def bounds(self):
        if self.x + self.w > 12 or (self.kind == "gauge" and self.minimum >= self.maximum):
            raise ValueError("Invalid widget bounds")
        if self.kind != "note" and not (self.signal and self.equipment_id):
            raise ValueError("A measurement requires an equipment and signal")
        if self.kind == "note":
            self.signal, self.equipment_id, self.source = "", "", None
        return self


class Document(Folder):
    title: Title = "İşletme panom"
    cards: list[Widget] = Field(default_factory=list, max_length=48)
    labels: list[Label] = Field(default_factory=list, max_length=16)
    shared: bool = False
    time_range: Period = "1h"
    palette: Literal["slate", "ocean", "forest"] = "slate"
    refresh_seconds: Literal[15, 30, 60] = 30

    @field_validator("cards")
    @classmethod
    def unique_ids(cls, cards):
        if len({card.id for card in cards}) != len(cards):
            raise ValueError("Duplicate widget ID")
        return cards

    @field_validator("labels")
    @classmethod
    def distinct(cls, labels):
        return list(dict.fromkeys(labels))


class Change(Document):
    revision: int = Field(ge=0)


class Favourite(BaseModel):
    favourite: bool


class Start(BaseModel):
    display_id: UUID | None


def old_position(index):
    return {"x": index % 2 * 6, "y": index // 2 * 4, "w": 6, "h": 4}


def document(raw):
    cards = []
    for index, card in enumerate(raw["cards"]):
        upgraded = {**old_position(index), **card}
        if "kind" not in card:
            upgraded.setdefault("equipment_id", "generator-1")
            upgraded["title"] = card["title"].strip() or card["signal"]
        cards.append(upgraded)
    return Document.model_validate({**raw, "title": raw["title"].strip() or "İşletme panom", "cards": cards})


def init_board(db, site, subject):
    db.execute(
        """INSERT INTO sw_vision(site_id,owner,document,revision,legacy) VALUES(%s,%s,%s,1,true)
                  ON CONFLICT (site_id,owner) WHERE legacy DO NOTHING""",
        (site, subject, Jsonb(Document().model_dump())),
    )


def ensure_home(db, site, p):
    added = db.execute(
        """INSERT INTO sw_vision_home(site_id,subject) VALUES(%s,%s)
                          ON CONFLICT DO NOTHING RETURNING subject""",
        (site, p.subject),
    ).fetchone()
    if added:
        init_board(db, site, p.subject)


def permitted(card, p):
    return card.kind == "note" or p.equipment_ids is None or card.equipment_id in p.equipment_ids


def require_editor(row, p):
    require_role(p, "author", "fde")
    if row["owner"] != p.subject or not all(permitted(c, p) for c in document(row["document"]).cards):
        raise HTTPException(403)


def validate_bindings(db, site, p, doc):
    for equipment, signal in {(c.equipment_id, c.signal) for c in doc.cards if c.kind != "note"}:
        allowed_asset(db, p, site, equipment)
        if not db.execute(
            "SELECT 1 FROM sw_asset WHERE site_id=%s AND id=%s AND %s=ANY(signals)", (site, equipment, signal)
        ).fetchone():
            raise HTTPException(422, "Bu ekipmanda sinyal tanımlı değil.")


def display_view(row, p):
    doc = document(row["document"])
    visible = [c for c in doc.cards if permitted(c, p)]
    editable = bool(AUTHOR & p.roles and p.subject == row["owner"] and len(visible) == len(doc.cards))
    doc.cards = visible
    return {
        **doc.model_dump(),
        **{
            k: row[k]
            for k in (
                "id",
                "site_id",
                "owner",
                "owner_name",
                "revision",
                "updated_at",
                "legacy",
                "favourite",
                "last_opened",
            )
        },
        "editable": editable,
    }


DISPLAY_ROWS = """SELECT v.*,COALESCE(NULLIF(u.display_name,''),v.owner) AS owner_name,
                         COALESCE(a.favourite,false) AS favourite,a.last_opened
                  FROM sw_vision v LEFT JOIN sw_user u ON u.subject=v.owner
                  LEFT JOIN sw_vision_activity a ON a.display_id=v.id AND a.subject=%s
                  WHERE v.site_id=%s AND (v.owner=%s OR v.document->>'shared'='true')"""


def display_row(db, site, p, display_id, *, lock=False):
    query = DISPLAY_ROWS + " AND v.id=%s" + (" FOR UPDATE OF v" if lock else "")
    row = db.execute(query, (p.subject, site, p.subject, display_id)).fetchone()
    if not row:
        raise HTTPException(404)
    return row


@router.get("/displays")
def library(p: User, site_id: str | None = None):
    site = at_site(p, site_id)
    with connect() as db:
        ensure_home(db, site, p)
        rows = db.execute(
            DISPLAY_ROWS + " ORDER BY v.updated_at DESC,v.id", (p.subject, site, p.subject)
        ).fetchall()
        folders = db.execute(
            "SELECT path FROM sw_vision_folder WHERE site_id=%s AND owner=%s ORDER BY path", (site, p.subject)
        ).fetchall()
        start = db.execute(
            "SELECT start_id FROM sw_vision_home WHERE site_id=%s AND subject=%s", (site, p.subject)
        ).fetchone()["start_id"]
    return {
        "displays": [display_view(row, p) for row in rows],
        "folders": [f["path"] for f in folders],
        "start_id": start if any(row["id"] == start for row in rows) else None,
        "can_create": bool(AUTHOR & p.roles),
    }


@router.get("/displays/{display_id}")
def get_display(display_id: UUID, p: User, site_id: str | None = None):
    with connect() as db:
        return display_view(display_row(db, at_site(p, site_id), p, display_id), p)


@router.put("/displays/{display_id}")
def save_display(display_id: UUID, body: Change, p: User, site_id: str | None = None):
    require_role(p, "author", "fde")
    site = at_site(p, site_id)
    doc = body.model_dump(exclude={"revision"})
    with connect() as db:
        if body.revision:
            row = display_row(db, site, p, display_id, lock=True)
            require_editor(row, p)
            if row["revision"] != body.revision:
                raise HTTPException(409, "Pano başka bir oturumda güncellendi.")
        validate_bindings(db, site, p, body)
        if body.revision:
            db.execute(
                "UPDATE sw_vision SET document=%s,revision=revision+1,updated_at=now() WHERE id=%s",
                (Jsonb(doc), display_id),
            )
        else:
            added = db.execute(
                """INSERT INTO sw_vision(id,site_id,owner,document,revision) VALUES(%s,%s,%s,%s,1)
                                  ON CONFLICT(id) DO NOTHING RETURNING id""",
                (display_id, site, p.subject, Jsonb(doc)),
            ).fetchone()
            if not added:
                old = display_row(db, site, p, display_id)
                if old["owner"] == p.subject and old["revision"] == 1 and old["document"] == doc:
                    return display_view(old, p)
                raise HTTPException(409)
        if body.folder:
            remember_folder(db, site, p, body.folder)
        audit(db, p, site, "vision", "save", {"display": str(display_id)})
        return display_view(display_row(db, site, p, display_id), p)


@router.delete("/displays/{display_id}", status_code=204)
def delete_display(display_id: UUID, revision: int, p: User, site_id: str | None = None):
    site = at_site(p, site_id)
    with connect() as db:
        row = display_row(db, site, p, display_id, lock=True)
        require_editor(row, p)
        if revision != row["revision"]:
            raise HTTPException(409, "Pano başka bir oturumda güncellendi.")
        db.execute("DELETE FROM sw_vision WHERE id=%s", (display_id,))
        audit(db, p, site, "vision", "delete", {"display": str(display_id)})


@router.put("/displays/{display_id}/favourite", status_code=204)
def favourite(display_id: UUID, body: Favourite, p: User, site_id: str | None = None):
    with connect() as db:
        display_row(db, at_site(p, site_id), p, display_id, lock=True)
        db.execute(
            """INSERT INTO sw_vision_activity(display_id,subject,favourite) VALUES(%s,%s,%s)
                      ON CONFLICT(display_id,subject) DO UPDATE SET favourite=excluded.favourite""",
            (display_id, p.subject, body.favourite),
        )


@router.post("/displays/{display_id}/visit", status_code=204)
def visit(display_id: UUID, p: User, site_id: str | None = None):
    with connect() as db:
        display_row(db, at_site(p, site_id), p, display_id, lock=True)
        db.execute(
            """INSERT INTO sw_vision_activity(display_id,subject,last_opened) VALUES(%s,%s,now())
                      ON CONFLICT(display_id,subject) DO UPDATE SET last_opened=now()""",
            (display_id, p.subject),
        )


@router.put("/start", status_code=204)
def start_screen(body: Start, p: User, site_id: str | None = None):
    site = at_site(p, site_id)
    with connect() as db:
        if body.display_id:
            display_row(db, site, p, body.display_id, lock=True)
        db.execute(
            """INSERT INTO sw_vision_home(site_id,subject,start_id) VALUES(%s,%s,%s)
                      ON CONFLICT(site_id,subject) DO UPDATE SET start_id=excluded.start_id""",
            (site, p.subject, body.display_id),
        )


def remember_folder(db, site, p, path):
    db.execute(
        "INSERT INTO sw_vision_folder VALUES(%s,%s,%s) ON CONFLICT DO NOTHING", (site, p.subject, path)
    )


@router.post("/folders", status_code=204)
def add_folder(body: Folder, p: User, site_id: str | None = None):
    require_role(p, "author", "fde")
    site = at_site(p, site_id)
    if not body.folder:
        raise HTTPException(422)
    with connect() as db:
        remember_folder(db, site, p, body.folder)


# The original API projects the measurement cards of the personal display.
class Card(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    title: Title
    signal: str = Field(min_length=1, max_length=100)
    source: str | None = Field(default=None, max_length=100)
    equipment_id: str = Field(default="generator-1", max_length=100)


class Board(BaseModel):
    title: Title
    cards: list[Card] = Field(max_length=48)
    revision: int = Field(ge=1)
    time_range: Period = "1h"
    shared: bool = False


def as_board(row, p):
    data = display_view(row, p)
    return {
        **{k: data[k] for k in ("id", "title", "owner", "revision", "shared", "time_range")},
        "cards": [Card(**card).model_dump() for card in data["cards"] if card["kind"] != "note"],
    }


@router.get("")
def board(p: User, site_id: str | None = None, owner: str | None = None):
    site = at_site(p, site_id)
    with connect() as db:
        if not owner or owner == p.subject:
            owner = p.subject
            init_board(db, site, owner)
        row = db.execute(
            DISPLAY_ROWS + " AND v.legacy AND v.owner=%s", (p.subject, site, p.subject, owner)
        ).fetchone()
        if not row:
            raise HTTPException(404)
        return as_board(row, p)


@router.patch("")
def patch_board(body: Board, p: User, site_id: str | None = None):
    require_role(p, "author", "fde")
    site = at_site(p, site_id)
    with connect() as db:
        init_board(db, site, p.subject)
        row = db.execute(
            DISPLAY_ROWS + " AND v.legacy AND v.owner=%s FOR UPDATE OF v",
            (p.subject, site, p.subject, p.subject),
        ).fetchone()
        require_editor(row, p)
        if row["revision"] != body.revision:
            raise HTTPException(409, "Pano başka bir oturumda güncellendi.")
        doc = document(row["document"])
        old = {card.id: card for card in doc.cards if card.kind != "note"}
        notes = [card for card in doc.cards if card.kind == "note"]
        if (
            len({c.id for c in [*body.cards, *notes]}) != len(body.cards) + len(notes)
            or len(body.cards) + len(notes) > 48
        ):
            raise HTTPException(422, "Kart kimlikleri benzersiz olmalı.")
        doc.cards = [
            Widget(**{**(old[c.id].model_dump() if c.id in old else old_position(i)), **c.model_dump()})
            for i, c in enumerate(body.cards)
        ] + notes
        doc.title, doc.time_range, doc.shared = body.title, body.time_range, body.shared
        validate_bindings(db, site, p, doc)
        db.execute(
            "UPDATE sw_vision SET document=%s,revision=revision+1,updated_at=now() WHERE id=%s",
            (Jsonb(doc.model_dump()), row["id"]),
        )
        audit(db, p, site, "vision", "save")
        return as_board(display_row(db, site, p, row["id"]), p)

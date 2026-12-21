"""Installation-wide display settings served by the session owner."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints, field_validator

from .auth import Principal, get_principal, require_role
from .config import settings
from .db import connect
from .workspace import audit

router = APIRouter(prefix="/session")
ModuleId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,79}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]


class LocalizedLabel(BaseModel):
    en: Label
    tr: Label


class ModuleAppearance(BaseModel):
    icon: Literal["globe", "layers", "hard-hat", "network", "database", "chart", "activity", "window",
                  "box", "message", "package", "settings", "gauge", "factory", "bolt", "compass", "grid"]
    category: LocalizedLabel


class LandingLayout(BaseModel):
    title: LocalizedLabel
    overline: LocalizedLabel
    plants_label: LocalizedLabel
    browse_label: LocalizedLabel
    atlas_label: LocalizedLabel
    show_plants: bool
    animation: bool
    quick_links: list[ModuleId] = Field(max_length=128)
    quick_style: Literal["chips", "rows"]
    quick_align: Literal["start", "center"]
    modules: dict[ModuleId, ModuleAppearance] = Field(max_length=256)

    @field_validator("quick_links")
    @classmethod
    def unique_links(cls, links):
        if len(set(links)) != len(links):
            raise ValueError("Quick links must be unique")
        return links


class LandingUpdate(BaseModel):
    revision: int = Field(ge=1)
    layout: LandingLayout


Technology = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


class MapColorsUpdate(BaseModel):
    revision: int = Field(ge=1)
    colors: dict[Technology, Color] = Field(max_length=256)


@router.get("/portal")
def portal(p: Principal = Depends(get_principal)):
    with connect() as db:
        return db.execute(
            """SELECT current_database() AS database, landing AS layout, landing_revision AS revision,
                      map_colors, map_revision, fleet_columns, fleet_revision FROM sw_install"""
        ).fetchone()


@router.put("/portal")
def update_portal(body: LandingUpdate, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    with connect() as db:
        saved = db.execute(
            """UPDATE sw_install SET landing=%s, landing_revision=landing_revision+1
               WHERE landing_revision=%s RETURNING current_database() AS database,
               landing AS layout, landing_revision AS revision""",
            (Jsonb(body.layout.model_dump()), body.revision),
        ).fetchone()
        if not saved:
            raise HTTPException(409, "Ayarlar başka bir oturumda değişti.")
        audit(db, p, settings.site_id, "portal", "landing")
        return saved


@router.put("/map-colors")
def update_map_colors(body: MapColorsUpdate, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    with connect() as db:
        saved = db.execute(
            """UPDATE sw_install SET map_colors=%s, map_revision=map_revision+1
               WHERE map_revision=%s RETURNING map_colors, map_revision""",
            (Jsonb(body.colors), body.revision),
        ).fetchone()
        if not saved:
            raise HTTPException(409, "Ayarlar başka bir oturumda değişti.")
        audit(db, p, settings.site_id, "map", "colors")
        return saved

class FleetColumn(BaseModel):
    field: Annotated[str, StringConstraints(pattern=r"^(plant|category|commissioned|units|now|installed|atlas|twin|attr\.[a-zA-Z][a-zA-Z0-9_-]{0,47})$")]
    label: LocalizedLabel
    visible: bool = True
    format: Literal["text", "number", "date"] = "text"
    unit: str = Field(default="", max_length=24)


class FleetColumnsUpdate(BaseModel):
    revision: int = Field(ge=1)
    columns: list[FleetColumn] = Field(min_length=1, max_length=48)

    @field_validator("columns")
    @classmethod
    def usable_columns(cls, columns):
        if len({c.field for c in columns}) != len(columns) or not any(c.visible for c in columns):
            raise ValueError("Columns require unique fields and at least one visible column")
        return columns


@router.put("/fleet-columns")
def update_fleet_columns(body: FleetColumnsUpdate, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    with connect() as db:
        saved = db.execute(
            """UPDATE sw_install SET fleet_columns=%s, fleet_revision=fleet_revision+1
               WHERE fleet_revision=%s RETURNING fleet_columns, fleet_revision""",
            (Jsonb([c.model_dump() for c in body.columns]), body.revision),
        ).fetchone()
        if not saved:
            raise HTTPException(409, "Ayarlar başka bir oturumda değişti.")
        audit(db, p, settings.site_id, "plants", "fleet-columns")
        return saved


OverviewColumn = Literal["technology", "plant", "vendor", "capacity", "units", "unit", "alarms", "tags"]
Caption = Annotated[str, StringConstraints(strip_whitespace=True, max_length=48)]


class ExplorerCaption(BaseModel):
    tr: Caption = ""
    en: Caption = ""


class ExplorerColumns(BaseModel):
    columns: list[OverviewColumn] = Field(min_length=1, max_length=8)
    captions: dict[OverviewColumn, ExplorerCaption] | None = None
    revision: int = Field(ge=1)


@router.get("/explorer-columns")
def explorer_columns(p: Principal = Depends(get_principal)):
    with connect() as db:
        return db.execute(
            "SELECT explorer_columns AS columns, explorer_captions AS captions, explorer_revision AS revision FROM sw_install"
        ).fetchone()


@router.put("/explorer-columns")
def save_explorer_columns(body: ExplorerColumns, p: Principal = Depends(get_principal)):
    require_role(p, "admin")
    if len(set(body.columns)) != len(body.columns):
        raise HTTPException(422)
    captions = None if body.captions is None else Jsonb({
        key: caption.model_dump() for key, caption in body.captions.items() if caption.tr or caption.en
    })
    with connect() as db:
        row = db.execute(
            """UPDATE sw_install SET explorer_columns=%s, explorer_captions=coalesce(%s,explorer_captions),
               explorer_revision=explorer_revision+1 WHERE explorer_revision=%s
               RETURNING explorer_columns AS columns, explorer_captions AS captions, explorer_revision AS revision""",
            (body.columns, captions, body.revision),
        ).fetchone()
        if not row:
            raise HTTPException(409)
        audit(db, p, settings.site_id, "explorer", "overview_columns")
        return row

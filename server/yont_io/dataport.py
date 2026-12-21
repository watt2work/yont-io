"""Facility historian queries and account-scoped Dataport search preferences."""

from datetime import UTC, timedelta
from math import ceil
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from .auth import Principal, get_principal, session_body
from .config import settings
from .db import connect
from .domain.dataport import CALIBRATED, RAW, resample
from .workspace import at_site

router = APIRouter(prefix="/dataport")
account = APIRouter(prefix="/session/dataport")
User = Annotated[Principal, Depends(get_principal)]
DateFormat = Literal["locale", "YYYY-MM-DD", "DD.MM.YYYY", "DD/MM/YYYY", "MM/DD/YYYY"]
SearchField = Literal[
    "name", "descriptor", "instrument_tag", "equipment", "source", "unit", "comment", "condition"
]
OUTPUT_LIMIT = 100_000
LIMIT_MESSAGE = (
    "Sonuç 100.000 satırı aşıyor. Zaman aralığını daraltın veya daha büyük bir örnekleme aralığı seçin."
)


class Match(BaseModel):
    text: str = Field(max_length=240)
    mode: Literal["contains", "exact", "starts", "ends"] = "contains"

    def pattern(self):
        # Only * and ? are user wildcards. Underscores in tag names are literal.
        value = "".join({"*": "%", "?": "_", "%": "!%", "_": "!_", "!": "!!"}.get(c, c) for c in self.text)
        return (
            ("%" if self.mode in ("contains", "ends") else "")
            + value
            + ("%" if self.mode in ("contains", "starts") else "")
        )


class Criteria(BaseModel):
    filters: dict[SearchField, Match] = Field(default_factory=dict)


class TagPosition(BaseModel):
    name: str
    equipment_id: str
    source: str
    id: UUID


class TagSearch(Criteria):
    ids: list[UUID] | None = Field(default=None, max_length=64)
    after: TagPosition | None = None
    limit: int = Field(default=50, ge=1, le=200)


def scope(user):
    return {
        "site": at_site(user, None),
        "grants": sorted(user.equipment_ids) if user.equipment_ids is not None else None,
    }


GRANT = "t.site_id=%(site)s AND (%(grants)s::text[] IS NULL OR t.equipment_id=ANY(%(grants)s))"
# Page the metadata index before looking up readings whenever the search permits it.
CATALOG = (
    """SELECT t.*,coalesce(a.name,t.equipment_id) AS equipment_name FROM explorer_tags t
    LEFT JOIN sw_asset a ON (a.site_id,a.id)=(t.site_id,t.equipment_id) WHERE """
    + GRANT
)
DETAILS = """SELECT t.id,t.name,t.source,t.equipment_id,t.equipment_name,t.descriptor,t.comment,t.condition,t.active,
    coalesce(nullif(t.instrument_tag,''),d.sensor_id,'') AS instrument_tag,
    coalesce(nullif(t.eng_units,''),m.unit,d.unit,'') AS unit FROM candidates t
    LEFT JOIN LATERAL (SELECT v.unit FROM all_measurements v WHERE t.eng_units=''
    AND (v.site_id,v.equipment_id,v.source,v.signal)=(t.site_id,t.equipment_id,t.source,t.name)
    AND NOT v.withdrawn AND NOT EXISTS (SELECT 1 FROM source_records n WHERE
    (n.site_id,n.source,n.epoch,n.record_id)=(v.site_id,v.source,v.epoch,v.record_id) AND n.revision>v.revision)
    ORDER BY v.source_time DESC,v.revision DESC,v.epoch DESC,v.record_id DESC LIMIT 1) m ON true
    LEFT JOIN LATERAL (SELECT sensor_id,unit FROM (SELECT DISTINCT ON(assignment_id) * FROM sensor_versions s
    WHERE (s.site_id,s.equipment_id,s.source,s.signal)=(t.site_id,t.equipment_id,t.source,t.name)
    AND s.recorded_at<=now() ORDER BY assignment_id,revision DESC) latest WHERE valid_from<=now()
    AND (valid_until IS NULL OR valid_until>now()) LIMIT 1) d ON true"""
TAG_ORDER = " ORDER BY name,equipment_id,source,id"
PAGE = " LIMIT %(limit)s"


@router.post("/tags")
def tags(q: TagSearch, user: User):
    params = {**scope(user), "limit": q.limit + 1}
    metadata, derived = [], []
    if q.ids is not None:
        params["ids"] = q.ids
        metadata.append("id=ANY(%(ids)s::uuid[])")
    if q.after:
        params.update({"after_" + k: v for k, v in q.after.model_dump().items()})
        metadata.append(
            "(name,equipment_id,source,id)>(%(after_name)s,%(after_equipment_id)s,%(after_source)s,%(after_id)s)"
        )
    for key, match in q.filters.items():
        if not match.text:
            continue
        params[key] = match.pattern()
        columns = ("equipment_id", "equipment_name") if key == "equipment" else (key,)
        predicates = derived if key in {"unit", "instrument_tag"} else metadata
        predicates.append("(" + " OR ".join(f"{name} ILIKE %({key})s ESCAPE '!'" for name in columns) + ")")
    candidates = "SELECT * FROM (" + CATALOG + ") permitted"
    if metadata:
        candidates += " WHERE " + " AND ".join(metadata)
    if not derived:
        candidates += TAG_ORDER + PAGE
    query = "WITH candidates AS (" + candidates + ") SELECT * FROM (" + DETAILS + ") tags"
    if derived:
        query += " WHERE " + " AND ".join(derived)
    query += TAG_ORDER + (PAGE if derived else "")
    with connect() as db:
        database = db.execute("SELECT current_database() AS name").fetchone()["name"]
        rows = db.execute(query, params).fetchall()
    return {"database": database, "tags": rows[: q.limit], "more": len(rows) > q.limit}


class Fetch(BaseModel):
    tags: list[UUID] = Field(min_length=1, max_length=64)
    start: AwareDatetime
    end: AwareDatetime
    mode: Literal["interpolated", "time_weighted", "raw"]
    interval: str = Field(default="1m", pattern=r"^[1-9][0-9]{0,7}[smhd]$")


@router.post("/query")
def fetch(q: Fetch, user: User):
    params = scope(user)
    start, end = q.start.astimezone(UTC), q.end.astimezone(UTC)
    if start >= end or len(q.tags) != len(set(q.tags)):
        raise HTTPException(422, "Geçerli bir zaman aralığı ve benzersiz tagler seçin.")
    seconds = int(q.interval[:-1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[q.interval[-1]]
    if q.mode != "raw" and ceil((end - start) / timedelta(seconds=seconds)) * len(q.tags) > OUTPUT_LIMIT:
        raise HTTPException(422, LIMIT_MESSAGE)
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        selected = db.execute(
            "SELECT t.id,t.equipment_id,t.name,t.source,t.eng_units FROM explorer_tags t WHERE "
            + GRANT
            + " AND t.id=ANY(%(ids)s)",
            {**params, "ids": q.tags},
        ).fetchall()
        if len(selected) != len(q.tags):
            raise HTTPException(403, "Tag erişim izni gerekli.")
        result, remaining = [], OUTPUT_LIMIT
        for tag in selected:
            args = {
                **params,
                **tag,
                "equipment": tag["equipment_id"],
                "start": start,
                "end": end,
                "limit": remaining + 1,
            }
            with db.cursor(name="dataport_records") as cursor:
                cursor.execute(RAW if q.mode == "raw" else CALIBRATED, args)
                if q.mode == "raw":
                    rows = list(cursor)
                    if len(rows) > remaining:
                        raise HTTPException(422, LIMIT_MESSAGE)
                else:
                    rows = list(
                        resample(cursor, start, end, timedelta(seconds=seconds), q.mode, tag["eng_units"])
                    )
            result.append({"id": tag["id"], "rows": rows})
            remaining -= len(rows)
    return {"series": result}


class SavedSearch(Criteria):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    visibility: Literal["personal", "shared"]
    site: str | None = Field(default=None, max_length=200)


def visible_sites(request, user):
    if settings.platform_sites:
        return session_body(user, request.cookies.get(settings.cookie_name, ""))["sites"]
    return sorted(user.sites)


@account.get("")
def library(request: Request, user: User):
    sites = visible_sites(request, user)
    with connect() as db:
        fmt = db.execute(
            "SELECT dataport_date_format FROM sw_user WHERE subject=%s", (user.subject,)
        ).fetchone()
        items = db.execute(
            """SELECT id,name,visibility,site,filters,owner,owner=%s AS mine FROM sw_dataport_search
                           WHERE (owner=%s OR visibility='shared') AND (site IS NULL OR site=ANY(%s))
                           ORDER BY lower(name),owner,id""",
            (user.subject, user.subject, sites),
        ).fetchall()
    return {"date_format": fmt["dataport_date_format"], "searches": items}


@account.post("/searches", status_code=201)
def save_search(q: SavedSearch, request: Request, user: User):
    if q.site is not None and q.site not in visible_sites(request, user):
        raise HTTPException(403)
    with connect() as db:
        saved = db.execute(
            """INSERT INTO sw_dataport_search(owner,name,visibility,site,filters) VALUES(%s,%s,%s,%s,%s)
                           ON CONFLICT DO NOTHING RETURNING id""",
            (user.subject, q.name, q.visibility, q.site, Jsonb(q.model_dump()["filters"])),
        ).fetchone()
    if not saved:
        raise HTTPException(409, "Bu adla kayıtlı bir aramanız var.")
    return saved


@account.delete("/searches/{search_id}", status_code=204)
def delete_search(search_id: UUID, user: User):
    with connect() as db:
        if not db.execute(
            "DELETE FROM sw_dataport_search WHERE id=%s AND owner=%s RETURNING id", (search_id, user.subject)
        ).fetchone():
            raise HTTPException(404)


class Preference(BaseModel):
    date_format: DateFormat


@account.put("/preferences")
def preference(q: Preference, user: User):
    with connect() as db:
        db.execute(
            "UPDATE sw_user SET dataport_date_format=%s WHERE subject=%s", (q.date_format, user.subject)
        )
    return q

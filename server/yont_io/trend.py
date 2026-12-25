"""Equipment-scoped Trend work items in the facility database."""

from datetime import datetime
from math import isfinite
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StringConstraints,
    model_validator,
)

from .artifacts import checked
from .auth import Principal, get_principal
from .db import connect
from .ratelimit import write_limit
from .workspace import allowed_asset, at_site

router = APIRouter(prefix="/trend")
User = Annotated[Principal, Depends(get_principal)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Key = Annotated[str, StringConstraints(max_length=400)]
Keys = Annotated[list[Key], Field(max_length=100)]
Time = Annotated[int, Field(ge=-8640000000000000, le=8640000000000000)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Period(Fields):
    start: Time
    end: Time

    @model_validator(mode="after")
    def ordered(self):
        if self.start > self.end:
            raise ValueError("Invalid period")
        return self


class Selection(Fields):
    id: Key
    color: Color
    visible: bool = True
    min: FiniteFloat | None = None
    max: FiniteFloat | None = None


class Layer(Period):
    id: Key
    name: Name
    visible: bool = True


class Condition(Fields):
    tag: Key
    operator: Literal["gt", "lt", "inside", "outside"]
    low: FiniteFloat
    high: FiniteFloat


class Search(Fields):
    kind: Literal["search"] = "search"
    mode: Literal["value", "step", "area", "similarity", "context"]
    tag: Key = ""
    other: Key = ""
    operator: Literal["gt", "lt", "inside", "outside"] = "gt"
    low: FiniteFloat = 0
    high: FiniteFloat = 100
    yLow: FiniteFloat = 0
    yHigh: FiniteFloat = 100
    duration: FiniteFloat = Field(default=0, ge=0)
    score: FiniteFloat = Field(default=70, ge=0, le=100)
    shape: bool = True
    text: str = Field(default="", max_length=240)
    reference: Period | None = None
    conditions: Annotated[list[Condition], Field(max_length=8)] = []
    join: Literal["and", "or"] = "and"


class Filter(Fields):
    kind: Literal["filter"]
    action: Literal["include", "exclude"]
    period: Period | None = None
    search: Search | None = None

    @model_validator(mode="after")
    def one_source(self):
        if (self.period is None) == (self.search is None):
            raise ValueError("Select a period or a search")
        return self


class Tag(Fields):
    kind: Literal["tag"]
    mode: Literal["formula", "aggregation", "prediction", "import", "custom"]
    unit: str = Field(default="", max_length=50)
    inputs: Annotated[list[Key], Field(max_length=3)] = []
    formula: str = Field(default="", max_length=320)
    op: Literal["mean", "min", "max", "range", "delta", "integral"] = "mean"
    direction: Literal["backward", "center", "forward"] = "backward"
    seconds: FiniteFloat = Field(default=60, gt=0, le=86400)
    coefficients: Annotated[list[FiniteFloat], Field(max_length=4)] = []
    points: Annotated[list[tuple[Time, FiniteFloat]], Field(max_length=5000)] = []
    training: Period | None = None
    job: UUID | None = None


class Context(Period):
    kind: Literal["context"]
    tag: Key = ""
    category: Literal["observation", "maintenance", "operation"]
    note: str = Field(default="", max_length=2000)


class Fingerprint(Fields):
    kind: Literal["fingerprint"]
    tags: Annotated[list[Key], Field(min_length=1, max_length=100)]
    periods: Annotated[list[Period], Field(min_length=1, max_length=12)]
    tolerance: FiniteFloat = Field(ge=0, le=100)


class Prediction(Fields):
    enabled: bool
    tags: Keys
    shape: bool
    score: FiniteFloat = Field(ge=5, le=100)
    count: int = Field(ge=1, le=5)


class View(Fields):
    kind: Literal["view"]
    signals: Keys
    source: Key | None = None
    known: AwareDatetime | None = None
    history: bool = False
    tags: Annotated[list[Selection], Field(max_length=100)]
    context: Period | None
    focus: Period | None
    mode: Literal["trend", "stacked", "scatter"]
    grid: bool
    live: bool
    layers: Annotated[list[Layer], Field(max_length=10)]
    filters: Keys
    fingerprints: Keys
    markers: Annotated[list[Time], Field(max_length=8)]
    collapse: bool = False
    showEvents: bool
    prediction: Prediction


class WorkItem(Fields):
    name: Name
    shared: bool = False
    payload: Annotated[Tag | Context | Search | Filter | Fingerprint | View, Field(discriminator="kind")]


RETURN = "id,name,shared,payload,revision,owner,updated_at"
SCOPE = "site_id=%s AND equipment_id=%s"


def custom_points(db, user, site, equipment, owner, job_id):
    job = db.execute(
        """SELECT artifact_id,digest,result FROM sw_artifact_job WHERE id=%s AND site_id=%s
                        AND subject=%s AND state='succeeded' AND selector->>'equipment_id'=%s""",
        (job_id, site, owner, equipment),
    ).fetchone()
    if not job:
        raise HTTPException(404)
    artifact = checked(db, user, job["artifact_id"])
    if (
        artifact["status"] != "published"
        or job["digest"] != artifact["digest"]
        or equipment not in artifact["equipment_ids"]
    ):
        raise HTTPException(410)
    samples = (job["result"] or {}).get("samples")
    if not isinstance(samples, list) or not 1 <= len(samples) <= 5000:
        raise HTTPException(422, "Python sonucu zaman damgalı bir örnek dizisi içermelidir.")
    points = {}
    try:
        for sample in samples:
            stamp = datetime.fromisoformat(sample["source_time"])
            value = sample["value"]
            if stamp.tzinfo is None or type(value) not in (int, float) or not isfinite(value):
                raise ValueError
            time = round(stamp.timestamp() * 1000)
            if time in points:
                raise ValueError
            points[time] = value
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        raise HTTPException(
            422, "Python örnekleri benzersiz UTC zamanları ve sayısal değerler gerektirir."
        ) from None
    return sorted(points.items())


def saved_payload(db, item, site, equipment, user):
    data = item.payload.model_dump(mode="json")
    if data.get("mode") == "custom" and data["kind"] == "tag":
        if not data["job"]:
            raise HTTPException(422)
        custom_points(db, user, site, equipment, user.subject, data["job"])
        # Keep the reference. A withdrawn release or revoked grant must also affect existing views.
        data["points"] = []
    return data


def visible_item(db, row, site, equipment, user):
    data = row["payload"]
    if data["kind"] == "tag" and data.get("mode") == "custom":
        try:
            data["points"] = custom_points(db, user, site, equipment, row["owner"], data["job"])
        except HTTPException:
            return None
    return row


MAX_ITEMS = 200


@router.get("/items")
def items(site_id: str, equipment_id: str, user: User):
    with connect() as db:
        allowed_asset(db, user, at_site(user, site_id), equipment_id)
        rows = db.execute(
            f"SELECT {RETURN} FROM sw_trend_item WHERE {SCOPE} AND (owner=%s OR shared) ORDER BY updated_at DESC,id LIMIT 500",
            (site_id, equipment_id, user.subject),
        ).fetchall()
        return {
            "items": [item for row in rows if (item := visible_item(db, row, site_id, equipment_id, user))]
        }


@router.post("/items", status_code=201)
def create(item: WorkItem, site_id: str, equipment_id: str, user: User):
    write_limit(user)
    with connect() as db:
        allowed_asset(db, user, at_site(user, site_id), equipment_id)
        kept = db.execute(
            f"SELECT count(*) AS n FROM sw_trend_item WHERE {SCOPE} AND owner=%s",
            (site_id, equipment_id, user.subject),
        ).fetchone()["n"]
        if kept >= MAX_ITEMS:
            raise HTTPException(409, "Bu ekipmanda en fazla 200 kayıt saklayabilirsiniz.")
        row = db.execute(
            f"""INSERT INTO sw_trend_item(site_id,equipment_id,owner,name,shared,payload)
            VALUES(%s,%s,%s,%s,%s,%s) RETURNING {RETURN}""",
            (
                site_id,
                equipment_id,
                user.subject,
                item.name,
                item.shared,
                Jsonb(saved_payload(db, item, site_id, equipment_id, user)),
            ),
        ).fetchone()
        return visible_item(db, row, site_id, equipment_id, user)


def owned(db, user, site, equipment, item_id, revision):
    allowed_asset(db, user, at_site(user, site), equipment)
    row = db.execute(
        f"SELECT revision,payload->>'kind' AS kind FROM sw_trend_item WHERE {SCOPE} "
        "AND id=%s AND owner=%s FOR UPDATE",
        (site, equipment, item_id, user.subject),
    ).fetchone()
    if not row:
        raise HTTPException(404)
    if row["revision"] != revision:
        raise HTTPException(409)
    return row["kind"]


@router.put("/items/{item_id}")
def update(
    item_id: UUID, item: WorkItem, site_id: str, equipment_id: str, user: User, revision: int = Query(ge=1)
):
    with connect() as db:
        if owned(db, user, site_id, equipment_id, item_id, revision) != item.payload.kind:
            raise HTTPException(422)
        row = db.execute(
            f"""UPDATE sw_trend_item SET name=%s,shared=%s,payload=%s,
                          updated_at=now(),revision=revision+1 WHERE id=%s RETURNING {RETURN}""",
            (item.name, item.shared, Jsonb(saved_payload(db, item, site_id, equipment_id, user)), item_id),
        ).fetchone()
        return visible_item(db, row, site_id, equipment_id, user)


@router.delete("/items/{item_id}", status_code=204)
def remove(item_id: UUID, site_id: str, equipment_id: str, user: User, revision: int = Query(ge=1)):
    with connect() as db:
        owned(db, user, site_id, equipment_id, item_id, revision)
        db.execute("DELETE FROM sw_trend_item WHERE id=%s", (item_id,))

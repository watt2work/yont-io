"""Authorized alarm occurrences, per-rule history and operator activity."""

import csv
import io
import tempfile
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from .auth import Principal, get_principal, require_asset
from .db import connect
from .workspace import at_site

router = APIRouter(prefix="/events/console")
User = Annotated[Principal, Depends(get_principal)]
Category = Literal["all", "open", "closed", "critical", "attention", "acknowledged", "favorites", "watched"]
Dimension = Literal[
    "event",
    "template",
    "times_fired",
    "opened_at",
    "closed_at",
    "state",
    "duration",
    "severity",
    "plant",
    "unit",
    "acknowledged_by",
    "ack_after",
    "commented_by",
    "comment_after",
    "annotation",
]
CATEGORIES = {
    "all": "true",
    "open": "state='open'",
    "closed": "state<>'open'",
    "critical": "severity='critical'",
    "attention": "severity='critical' AND state='open' AND NOT acknowledged",
    "acknowledged": "acknowledged",
    "favorites": "favorite",
    "watched": "watched",
}
FIELDS = (
    "event",
    "times_fired",
    "opened_at",
    "closed_at",
    "state",
    "duration",
    "severity",
    "plant",
    "unit",
    "acknowledged_by",
    "ack_after",
    "commented_by",
    "comment_after",
    "annotation",
)
HEADERS = (
    "Event",
    "Times fired",
    "Start (UTC)",
    "End (UTC)",
    "Status",
    "Duration (s)",
    "Severity",
    "Plant",
    "Turbine/Unit",
    "Acknowledged by",
    "Ack after (s)",
    "Commented by",
    "Comment after (s)",
    "Annotation-Reason",
)
ORDER = " ORDER BY opened_at DESC,alarm_id DESC"


class Filters(BaseModel):
    equipment: str = Field(default="", max_length=200)
    search: str = Field(default="", max_length=240)
    category: Category = "all"
    covers: Literal["started", "overlap"] = "started"
    rules: list[UUID] | None = Field(default=None, max_length=500)


class Window(Filters):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.start >= self.end:
            raise ValueError("Start must be before end")
        return self


class Cursor(BaseModel):
    opened_at: AwareDatetime
    alarm_id: UUID
    site_id: str


class Page(Window):
    before: Cursor | None = None
    limit: int = Field(default=25, ge=1, le=200)


class Pivot(Window):
    row: Dimension = "event"
    column: Dimension | None = "severity"


def params_for(p, filters):
    site = at_site(p, None)
    if filters.equipment:
        require_asset(p, site, filters.equipment)
    return {
        **filters.model_dump(),
        "site": site,
        "subject": p.subject,
        "grants": None if p.equipment_ids is None else list(p.equipment_ids),
    }


SCOPE = """site_id=%(site)s AND (%(grants)s::text[] IS NULL OR equipment_id=ANY(%(grants)s))
           AND (%(equipment)s='' OR equipment_id=%(equipment)s)"""
SOURCE = f"""WITH scoped AS (
    SELECT r.*, EXISTS(SELECT 1 FROM sw_event_mark m WHERE m.site_id=r.site_id AND m.subject=%(subject)s
            AND m.kind='favorite' AND m.target=r.alarm_id) AS favorite,
            EXISTS(SELECT 1 FROM sw_event_mark m WHERE m.site_id=r.site_id AND m.subject=%(subject)s
            AND m.kind='watch' AND m.target=r.rule_id) AS watched
    FROM sw_event_records r WHERE {SCOPE}), matched AS (
    SELECT * FROM scoped WHERE opened_at<%(end)s AND
    (opened_at>=%(start)s OR (%(covers)s='overlap' AND (closed_at IS NULL OR closed_at>%(start)s)))
    AND (%(rules)s::uuid[] IS NULL OR rule_id=ANY(%(rules)s))
    AND (%(search)s='' OR strpos(lower(concat_ws(' ',event,template,signal,plant,site_id)),lower(%(search)s))>0))"""


def selection(filters):
    return " FROM matched WHERE " + CATEGORIES[filters.category]


def activity(db, p, action, detail="", alarm=None, unit=None):
    db.execute(
        """INSERT INTO sw_event_activity(site_id,equipment_id,alarm_id,actor,action,detail)
                  VALUES(%s,%s,%s,%s,%s,%s)""",
        (at_site(p, None), unit, alarm, p.subject, action, detail),
    )


@router.post("/list")
def listing(q: Page, p: User):
    params = params_for(p, q)
    tail = selection(q)
    if q.before:
        params.update(stamp=q.before.opened_at, aid=q.before.alarm_id, cursor_site=q.before.site_id)
        tail += " AND (opened_at,alarm_id,site_id)<(%(stamp)s,%(aid)s,%(cursor_site)s)"
    columns = ",".join(
        [
            "alarm_id",
            "site_id",
            "equipment_id",
            "rule_id",
            "signal",
            "acknowledged",
            "template",
            "favorite",
            "watched",
            *FIELDS,
        ]
    )
    counts = ",".join(
        f"count(*) FILTER (WHERE {sql}) AS {key}" for key, sql in CATEGORIES.items() if key != "all"
    )
    with connect(lane="history") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        rows = db.execute(
            SOURCE + " SELECT " + columns + tail + ORDER + " LIMIT %(fetch_limit)s",
            {**params, "fetch_limit": q.limit + 1},
        ).fetchall()
        totals = db.execute(SOURCE + f' SELECT count(*) AS "all",{counts} FROM matched', params).fetchone()
        attention = db.execute(
            "SELECT count(*) AS n FROM sw_event_records WHERE " + SCOPE + " AND " + CATEGORIES["attention"],
            params,
        ).fetchone()["n"]
    return {"items": rows[:q.limit], "more": len(rows) > q.limit, "counts": totals, "attention": attention}


@router.post("/summary")
def summary(q: Pivot, p: User):
    params = params_for(p, q)
    # Both dimensions are validated enum values, never user SQL.
    col = q.column or "NULL"
    with connect(lane="history") as db:
        groups = db.execute(
            SOURCE
            + f" SELECT {q.row}::text AS row,{col}::text AS col,count(*) AS count"
            + selection(q)
            + " GROUP BY 1,2 ORDER BY 1,2",
            params,
        ).fetchall()
    return {"groups": groups}


def target(db, p, alarm_id):
    record = db.execute(
        "SELECT * FROM sw_event_records WHERE site_id=%s AND alarm_id=%s", (at_site(p, None), alarm_id)
    ).fetchone()
    if not record:
        raise HTTPException(404)
    require_asset(p, record["site_id"], record["equipment_id"])
    return record


class Mark(BaseModel):
    kind: Literal["favorite", "watch"]
    enabled: bool


@router.put("/{alarm_id}/mark")
def mark(alarm_id: UUID, q: Mark, p: User):
    with connect() as db:
        a = target(db, p, alarm_id)
        key = (a["site_id"], p.subject, q.kind, a["rule_id"] if q.kind == "watch" else alarm_id)
        sql = (
            "INSERT INTO sw_event_mark VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING"
            if q.enabled
            else "DELETE FROM sw_event_mark WHERE (site_id,subject,kind,target)=(%s,%s,%s,%s)"
        )
        if db.execute(sql, key).rowcount:
            activity(
                db, p, q.kind + ("_on" if q.enabled else "_off"), a["event"], alarm_id, a["equipment_id"]
            )
    return {"enabled": q.enabled}


@router.get("/{alarm_id}/analysis")
def analysis(alarm_id: UUID, p: User):
    with connect(lane="history") as db:
        a = target(db, p, alarm_id)
        previous = db.execute(
            """SELECT count(*) AS count,max(opened_at) AS last FROM explorer_events
            WHERE rule_id=%s AND (opened_at,alarm_id)<(%s,%s)""",
            (a["rule_id"], a["opened_at"], alarm_id),
        ).fetchone()
        linked_ids = a["evidence"].get("input_tag_ids")
        if linked_ids is None and a["evidence"].get("explorer_rule_id"):
            revision = db.execute(
                """SELECT detail#>'{after,tag_ids}' AS ids FROM explorer_changes
                WHERE record_id=%s AND entity='alarm' AND detail#>>'{after,revision}'=%s
                ORDER BY seq DESC LIMIT 1""",
                (a["rule_id"], str(a["evidence"].get("rule_revision"))),
            ).fetchone()
            linked_ids = revision["ids"] if revision else None
        tags = db.execute(
            """SELECT t.id,t.name,t.source,t.equipment_id,t.eng_units AS unit,t.descriptor,t.active
            FROM explorer_rules r JOIN explorer_tags t USING(site_id,equipment_id) WHERE r.id=%s AND
            (t.id::text=%s OR t.id=ANY(coalesce(%s::uuid[],r.tag_ids)) OR (r.managed AND t.name=ANY(r.input_signals)))
            ORDER BY (t.id::text=%s) DESC NULLS LAST,(t.source=%s) DESC NULLS LAST,t.active DESC,t.name,t.source,t.id""",
            (
                a["rule_id"],
                a["evidence"].get("tag_id"),
                linked_ids,
                a["evidence"].get("tag_id"),
                a["evidence"].get("source"),
            ),
        ).fetchall()
        activity(db, p, "analysis", a["event"], alarm_id, a["equipment_id"])
    return {"event": a, "previous": previous, "tags": tags}


PERIODS = {"all": None, "24h": 1, "7d": 7, "30d": 30}
HistoryPeriod = Literal["all", "24h", "7d", "30d", "open"]


@router.get("/{alarm_id}/history")
def history(alarm_id: UUID, p: User):
    now = datetime.now(UTC)
    with connect(lane="history") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        a = target(db, p, alarm_id)
        totals = db.execute(
            """SELECT min(opened_at) AS first,max(opened_at) AS last FROM explorer_events
                            WHERE rule_id=%s AND opened_at<=%s""",
            (a["rule_id"], now),
        ).fetchone()
        periods = {}
        for name in [*PERIODS, "open"]:
            clause, params = history_filter(name, now)
            periods[name] = db.execute(
                """SELECT count(*) AS count,coalesce(sum(greatest(0,extract(epoch FROM
                least(coalesce(closed_at,%s),%s)-opened_at))::bigint),0)::bigint AS duration FROM explorer_events
                WHERE rule_id=%s AND opened_at<=%s"""
                + clause,
                (now, now, a["rule_id"], now, *params),
            ).fetchone()
        activity(db, p, "history", a["event"], alarm_id, a["equipment_id"])
    return {**totals, "as_of": now, "periods": periods, "event": a["event"]}


def history_filter(name, now):
    if name == "open":
        return " AND (closed_at IS NULL OR closed_at>%s)", [now]
    return (" AND opened_at>=%s", [now - timedelta(days=PERIODS[name])]) if PERIODS[name] else ("", [])


@router.get("/{alarm_id}/intervals")
def intervals(
    alarm_id: UUID, period: HistoryPeriod, as_of: AwareDatetime, p: User, offset: int = Query(0, ge=0)
):
    now = min(as_of, datetime.now(UTC))
    clause, params = history_filter(period, now)
    with connect(lane="history") as db:
        a = target(db, p, alarm_id)
        activity(db, p, "history_period", period, alarm_id, a["equipment_id"])
        rows = db.execute(
            """SELECT alarm_id,opened_at,CASE WHEN closed_at<=%s THEN closed_at END AS closed_at,
            greatest(0,extract(epoch FROM least(coalesce(closed_at,%s),%s)-opened_at))::bigint AS duration
            FROM explorer_events WHERE rule_id=%s AND opened_at<=%s"""
            + clause
            + ORDER
            + " LIMIT 51 OFFSET %s",
            (now, now, now, a["rule_id"], now, *params, offset),
        ).fetchall()
    return {"items": rows[:50], "more": len(rows) > 50}


class Stream(BaseModel):
    generation: UUID
    seq: int = Field(ge=0)


class Pulse(BaseModel):
    equipment: str = Field(default="", max_length=200)
    checkpoints: dict[str, Stream] | None = None


@router.post("/pulse")
def pulse(q: Pulse, p: User):
    params = params_for(p, Filters(equipment=q.equipment))
    with connect(lane="history") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        streams = db.execute(
            "SELECT equipment_id,generation,seq FROM streams WHERE " + SCOPE, params
        ).fetchall()
        checkpoints = {s["equipment_id"]: {"generation": s["generation"], "seq": s["seq"]} for s in streams}
        arrivals = []
        for s in streams if q.checkpoints is not None else []:
            old = q.checkpoints.get(s["equipment_id"])
            if old and (old.generation != s["generation"] or old.seq >= s["seq"]):
                continue
            arrivals.extend(
                db.execute(
                    """SELECT e.alarm_id,e.rule_id,e.opened_at,e.severity,
                EXISTS(SELECT 1 FROM sw_event_mark WHERE site_id=e.site_id AND subject=%s AND kind='watch' AND target=e.rule_id) AS watched,
                extract(epoch FROM e.opened_at - (SELECT max(coalesce(h.closed_at,e.opened_at))
                    FROM explorer_events h WHERE h.rule_id=e.rule_id AND h.opened_at<e.opened_at)) AS absence
                FROM event_changes c JOIN event_outbox o USING(transition_id) JOIN sw_event_records e ON e.alarm_id=c.alarm_id
                WHERE c.site_id=%s AND c.equipment_id=%s AND c.generation=%s AND c.seq>%s AND c.seq<=%s AND c.kind='opened'
                ORDER BY c.seq""",
                    (
                        p.subject,
                        params["site"],
                        s["equipment_id"],
                        s["generation"],
                        old.seq if old else 0,
                        s["seq"],
                    ),
                ).fetchall()
            )
    return {"checkpoints": checkpoints, "arrivals": arrivals}


def write_csv_line(writer, buffer, values):
    def cell(item):
        if isinstance(item, datetime):
            return item.astimezone(UTC).isoformat()
        if isinstance(item, str) and item.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + item
        return item

    writer.writerow([cell(item) for item in values])
    line = buffer.getvalue()
    buffer.seek(0)
    buffer.truncate()
    return line


def csv_lines(db, filters, params):
    buf = io.StringIO()
    writer = csv.writer(buf)
    yield write_csv_line(writer, buf, HEADERS)
    with db.cursor(name="event_export") as cur:
        cur.execute(SOURCE + " SELECT " + ",".join(FIELDS) + selection(filters) + ORDER, params)
        for row in cur:
            yield write_csv_line(writer, buf, [row[key] for key in FIELDS])


EXPORT_ROWS = 50_000


@router.post("/export")
def export(q: Window, p: User):
    params = params_for(p, q)
    with connect() as db:
        activity(db, p, "export", q.model_dump_json(exclude_none=True), unit=q.equipment or None)

    # The connection goes back before a slow client starts to read.
    body = tempfile.SpooledTemporaryFile(1024 * 1024, "w+", encoding="utf-8", newline="")
    with connect(lane="history") as db:
        for count, line in enumerate(csv_lines(db, q, params)):
            if count > EXPORT_ROWS:
                raise HTTPException(422, "Dışa aktarma 50.000 satırı aşıyor. Daha kısa bir aralık seçin.")
            body.write(line)
    body.seek(0)
    return StreamingResponse(
        iter(lambda: body.read(65536), ""), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="events.csv"'}
    )


class Interaction(BaseModel):
    action: Literal[
        "open_trend",
        "open_dataport",
        "open_explorer",
        "filters",
        "columns",
        "group",
        "sound",
        "live",
        "categories",
        "tab",
        "page",
        "details",
    ]
    alarm_id: UUID | None = None
    detail: str = Field(default="", max_length=2000)
    equipment: str = Field(default="", max_length=200)


@router.post("/activity", status_code=204)
def log_interaction(q: Interaction, p: User):
    with connect() as db:
        unit = target(db, p, q.alarm_id)["equipment_id"] if q.alarm_id else q.equipment or None
        if unit:
            require_asset(p, at_site(p, None), unit)
        activity(db, p, q.action, q.detail, q.alarm_id, unit)


@router.get("/log")
def watch_log(
    start: AwareDatetime, end: AwareDatetime, p: User, equipment: str = "", offset: int = Query(0, ge=0)
):
    if start >= end:
        raise HTTPException(422)
    params = {**params_for(p, Filters(equipment=equipment)), "start": start, "end": end, "offset": offset}
    with connect() as db:
        rows = db.execute(
            """WITH entries AS (
            SELECT transition_id AS id,site_id,equipment_id,alarm_id,coalesce(payload->>'actor','system') AS actor,
                   kind AS action,coalesce(payload#>>'{details,note}',payload#>>'{details,outcome}',payload->>'rule','') AS detail,changed_at
            FROM event_changes
            UNION ALL SELECT id,site_id,equipment_id,alarm_id,actor,action,detail,changed_at FROM sw_event_activity
            UNION ALL SELECT action_id,body->>'site_id',body->>'equipment_id',(body->>'alarm_id')::uuid,body->>'actor',
                'pending_'||(body->>'action'),coalesce(body#>>'{details,note}',''),(body->>'requested_at')::timestamptz
                FROM human_actions WHERE status='pending')
            SELECT * FROM entries WHERE site_id=%(site)s AND changed_at>=%(start)s AND changed_at<%(end)s
            AND (%(equipment)s='' OR equipment_id=%(equipment)s) AND (%(grants)s::text[] IS NULL OR
            equipment_id=ANY(%(grants)s) OR (equipment_id IS NULL AND actor=%(subject)s))
            ORDER BY changed_at DESC,id DESC LIMIT 101 OFFSET %(offset)s""",
            params,
        ).fetchall()
    return {"items": rows[:100], "more": len(rows) > 100}

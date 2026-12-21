"""Site-scoped Explorer catalogue, audit history and atomic metadata exchange."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, FiniteFloat, StringConstraints

from .auth import Principal, get_principal, require_role
from .config import settings
from .db import connect
from .domain.store import lock_stream, transition
from .workspace import allowed_asset, assets_for, at_site

router = APIRouter(prefix="/explorer")
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Description = Annotated[str, StringConstraints(max_length=2000)]


def scope(p):
    return {
        "site": at_site(p, None),
        "equipment": None if p.equipment_ids is None else sorted(p.equipment_ids),
    }


SCOPE = "site_id=%(site)s AND (%(equipment)s::text[] IS NULL OR equipment_id=ANY(%(equipment)s))"


def counts(db, params):
    return db.execute(
        f"""WITH boundary AS (
          SELECT date_trunc('day',now(),coalesce(preferences->>'timezone','Europe/Istanbul')) AS day_start
          FROM sw_install), changes AS (
          SELECT entity,sum(delta) AS net FROM explorer_changes,boundary WHERE {SCOPE}
          AND changed_at>=day_start GROUP BY entity)
          SELECT (SELECT count(*) FROM explorer_tags WHERE active AND {SCOPE}) AS tags,
                 (SELECT count(*) FROM explorer_rules WHERE active AND {SCOPE}) AS alarms,
                 coalesce((SELECT net FROM changes WHERE entity='tag'),0) AS tag_delta,
                 coalesce((SELECT net FROM changes WHERE entity='alarm'),0) AS alarm_delta,
                 now() AS checked_at, (SELECT day_start FROM boundary) AS day_start""",
        params,
    ).fetchone()


@router.get("/counts")
def inventory_counts(p: Principal = Depends(get_principal)):
    with connect() as db:
        return counts(db, scope(p))


@router.get("/catalog")
def catalog(p: Principal = Depends(get_principal)):
    params = scope(p)
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        assets = assets_for(db, p, params["site"])
        summary = counts(db, params)
        tags = db.execute(
            f"""SELECT t.*, m.value AS current_value,m.quality,m.source_time,m.unit AS sample_unit,
                m.record_id,m.epoch,m.revision AS sample_revision,receipt.received_at,
                d.sensor_id,d.document,d.scale,d.offset_value,d.normalized_unit,
                d.revision AS calibration_revision,d.valid_from,d.valid_until,d.unit AS sensor_unit,
                d.assignment_id,d.recorded_at AS calibration_recorded_at,d.author AS calibration_author,
                coalesce(nullif(t.instrument_tag,''),d.sensor_id,'') AS instrument_tag,
                coalesce(nullif(t.eng_units,''),m.unit,d.unit,'') AS eng_units,
                life.action AS last_change, life.changed_at,
                CASE WHEN m.source_time IS NULL THEN 'missing'
                     WHEN m.quality<>'good' THEN m.quality WHEN m.value IS NULL THEN 'missing'
                     WHEN m.source_time<now()-interval '5 minutes' THEN 'stale' ELSE 'good' END AS health
                FROM (SELECT * FROM explorer_tags WHERE {SCOPE}) t
                LEFT JOIN LATERAL (
                  SELECT v.* FROM all_measurements v WHERE (v.site_id,v.equipment_id,v.source,v.signal)=
                  (t.site_id,t.equipment_id,t.source,t.name) AND NOT v.withdrawn AND NOT EXISTS(
                    SELECT 1 FROM source_records n WHERE (n.site_id,n.source,n.epoch,n.record_id)=
                    (v.site_id,v.source,v.epoch,v.record_id) AND n.revision>v.revision)
                  ORDER BY v.source_time DESC,v.revision DESC,v.epoch DESC,v.record_id DESC LIMIT 1
                ) m ON true LEFT JOIN source_records receipt ON
                  (receipt.site_id,receipt.source,receipt.epoch,receipt.record_id,receipt.revision)=
                  (m.site_id,m.source,m.epoch,m.record_id,m.revision)
                LEFT JOIN LATERAL (
                  SELECT * FROM (SELECT DISTINCT ON(assignment_id) * FROM sensor_versions s WHERE
                  (s.site_id,s.equipment_id,s.source,s.signal)=(t.site_id,t.equipment_id,t.source,t.name)
                  AND s.recorded_at<=now() ORDER BY assignment_id,revision DESC) latest
                  WHERE valid_from<=now() AND (valid_until IS NULL OR valid_until>now()) LIMIT 1
                ) d ON true LEFT JOIN LATERAL (
                  SELECT action,changed_at FROM explorer_changes WHERE record_id=t.id AND entity='tag' AND delta<>0
                  ORDER BY changed_at DESC,seq DESC LIMIT 1
                ) life ON true ORDER BY t.equipment_id,t.name,t.source""",
            params,
        ).fetchall()
        rules = db.execute(
            f"""SELECT r.*, ev.event_count,ev.open_count,ev.last_event FROM
              (SELECT * FROM explorer_rules WHERE {SCOPE}) r LEFT JOIN LATERAL (
                SELECT count(*) AS event_count,count(*) FILTER(WHERE e.state='open') AS open_count,
                       max(coalesce(e.closed_at,e.opened_at)) AS last_event FROM explorer_events e WHERE e.rule_id=r.id
              ) ev ON true ORDER BY r.equipment_id,r.name""",
            params,
        ).fetchall()
        tags_by_unit = {}
        for tag in tags:
            tags_by_unit.setdefault(tag["equipment_id"], []).append(tag)
        for rule in rules:
            if rule["managed"]:
                rule["tag_ids"] = [
                    t["id"]
                    for t in tags_by_unit.get(rule["equipment_id"], [])
                    if t["name"] in rule["input_signals"] and t["active"]
                ]
        database = db.execute("SELECT current_database() AS name").fetchone()["name"]
        sources = db.execute(
            """SELECT source_id,equipment_ids,active FROM sw_source WHERE site_id=%(site)s AND
               (%(equipment)s::text[] IS NULL OR equipment_ids && %(equipment)s)""",
            params,
        ).fetchall()
        for source in sources:
            if params["equipment"] is not None:
                source["equipment_ids"] = sorted(
                    set(source["equipment_ids"] or []) & set(params["equipment"])
                )
    return {
        "site_id": params["site"],
        "plant": settings.enterprise,
        "database": database,
        "assets": assets,
        "tags": tags,
        "alarms": rules,
        "counts": summary,
        "sources": sources,
        "roles": sorted(p.roles),
    }


@router.get("/history")
def history(
    entity: Literal["alarm", "tag", "request"] = "alarm",
    record: UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    p: Principal = Depends(get_principal),
):
    params = {**scope(p), "entity": entity, "record": record, "limit": limit + 1, "offset": offset}
    request_access = ""
    if entity == "request" and "admin" not in p.roles:
        params["subject"] = p.subject
        request_access = """AND EXISTS (SELECT 1 FROM explorer_requests q WHERE q.id=record_id
                            AND %(subject)s IN(q.requester,q.approver,q.assignee))"""
    events = (
        ""
        if entity != "alarm"
        else f"""UNION ALL SELECT c.transition_id::text,e.rule_id,e.equipment_id,
        r.name,c.kind,coalesce(c.payload->>'actor','historian'),c.changed_at,c.payload
        FROM (SELECT * FROM event_changes WHERE {SCOPE}) c JOIN explorer_events e USING(alarm_id)
        JOIN explorer_rules r ON r.id=e.rule_id WHERE (%(record)s::uuid IS NULL OR e.rule_id=%(record)s)"""
    )
    with connect() as db:
        rows = db.execute(
            f"""SELECT * FROM (SELECT seq::text AS id,record_id,equipment_id,name,action,actor,changed_at,detail
             FROM explorer_changes WHERE {SCOPE} AND entity=%(entity)s {request_access}
             AND (%(record)s::uuid IS NULL OR record_id=%(record)s) {events}) history
             ORDER BY changed_at DESC,id DESC LIMIT %(limit)s OFFSET %(offset)s""",
            params,
        ).fetchall()
    return {"items": rows[:limit], "more": len(rows) > limit}


@router.get("/events")
def selected_events(rule: Annotated[list[UUID], Query()], p: Principal = Depends(get_principal)):
    with connect() as db:
        rows = db.execute(
            f"""SELECT e.*,r.name AS rule_name FROM (SELECT * FROM explorer_events WHERE {SCOPE}
               AND rule_id=ANY(%(rules)s)) e JOIN explorer_rules r ON r.id=e.rule_id ORDER BY opened_at DESC""",
            {**scope(p), "rules": rule},
        ).fetchall()
    return {"events": rows}


class TagInput(BaseModel):
    equipment_id: Name
    name: Name
    source: Name
    descriptor: Description = ""
    condition: Description = ""
    eng_units: str = Field(default="", max_length=100)
    comment: Description = ""
    instrument_tag: str = Field(default="", max_length=256)
    active: bool = True
    revision: int | None = Field(default=None, ge=0)


class AlarmInput(BaseModel):
    equipment_id: Name
    name: Name
    descriptor: Description = ""
    severity: Literal["critical", "warning", "info", "unclassified"] = "unclassified"
    tag_ids: list[UUID] = Field(min_length=1, max_length=256)
    operator: Literal["gt", "lt", "bad"]
    threshold: FiniteFloat | None = None
    active: bool = True
    revision: int | None = Field(default=None, ge=0)
    request_id: UUID | None = None


class TagImport(BaseModel):
    rows: list[TagInput] = Field(min_length=1, max_length=10000)


class AlarmImport(BaseModel):
    rows: list[AlarmInput] = Field(min_length=1, max_length=10000)


def check_tags(db, site, unit, ids):
    if len(set(ids)) != len(ids) or db.execute(
        """SELECT count(*) AS n FROM explorer_tags WHERE id=ANY(%s) AND site_id=%s AND equipment_id=%s AND active""",
        (ids, site, unit),
    ).fetchone()["n"] != len(ids):
        raise HTTPException(422, "Seçilen tagler aynı ünitede ve etkin olmalı.")


def retire_incidents(db, site, unit, field, ids):
    rows = db.execute(
        f"""SELECT a.* FROM explorer_rule_state s JOIN alarms a ON a.alarm_id=s.alarm_id
            WHERE a.site_id=%s AND a.equipment_id=%s AND s.{field}=ANY(%s) AND a.state='open'""",
        (site, unit, ids),
    ).fetchall()
    for row in rows:
        alarm = db.execute(
            "UPDATE alarms SET state='retired',closed_at=now(),revision=revision+1 WHERE alarm_id=%s RETURNING *",
            (row["alarm_id"],),
        ).fetchone()
        transition(db, alarm, "definition_changed", {"rule": row["evidence"]["rule"]})
    db.execute(f"DELETE FROM explorer_rule_state WHERE {field}=ANY(%s)", (ids,))


def write_row(db, p, site, item):
    rule = isinstance(item, AlarmInput)
    keys = ("site_id", "equipment_id", "name") if rule else ("site_id", "equipment_id", "source", "name")
    data = {"site_id": site, **item.model_dump(exclude={"revision", "request_id"})}
    table = "explorer_rules" if rule else "explorer_tags"
    condition = " AND ".join(f"{k}=%({k})s" for k in keys) + (" AND NOT managed" if rule else "")
    current = db.execute(f"SELECT * FROM {table} WHERE {condition} FOR UPDATE", data).fetchone()
    if item.revision is not None and item.revision != (current["revision"] if current else 0):
        raise HTTPException(409, "Kayıt başka bir oturumda değişti.")
    if not current and not item.active:
        raise HTTPException(422, "Kaldırılacak kayıt bulunamadı.")
    if rule:
        if item.active:
            check_tags(db, site, item.equipment_id, item.tag_ids)
        if item.operator != "bad" and item.threshold is None:
            raise HTTPException(422, "Sayısal eşik gerekli.")
        if item.operator == "bad":
            data["threshold"] = None
    elif (
        not current
        and not db.execute(
            """SELECT 1 FROM sw_source WHERE site_id=%s AND source_id=%s AND active AND %s=ANY(equipment_ids)""",
            (site, item.source, item.equipment_id),
        ).fetchone()
    ):
        raise HTTPException(422, "Üniteye kayıtlı bir veri kaynağı seçin.")
    if rule and item.request_id:
        req = db.execute(
            "SELECT * FROM explorer_requests WHERE id=%s AND site_id=%s FOR UPDATE", (item.request_id, site)
        ).fetchone()
        if not req or req["equipment_id"] != item.equipment_id or req["assignee"] != p.subject:
            raise HTTPException(403)
        if (
            req["state"] != "assigned"
            or current
            or not item.active
            or not set(req["tag_ids"]) <= set(item.tag_ids)
        ):
            raise HTTPException(409, "Atanan talep ve alarm tanımı uyuşmuyor.")
    if current:
        supplied = item.model_fields_set | ({"threshold"} if rule and item.operator == "bad" else set())
        fields = [k for k in data if k not in keys and k in supplied and data[k] != current[k]]
        if not fields:
            return
        if rule and set(fields) & {"active", "operator", "threshold", "tag_ids"}:
            retire_incidents(db, site, item.equipment_id, "rule_id", [current["id"]])
        elif not rule and "active" in fields and not item.active:
            retire_incidents(db, site, item.equipment_id, "tag_id", [current["id"]])
        assignments = ",".join(f"{k}=%({k})s" for k in fields)
        db.execute(f"UPDATE {table} SET {assignments}, revision=revision+1 WHERE {condition}", data)
    else:
        cols = ",".join(data)
        values = ",".join(f"%({k})s" for k in data)
        created = db.execute(f"INSERT INTO {table}({cols}) VALUES({values}) RETURNING id", data).fetchone()
        if rule and item.request_id:
            from .explorer_requests import request_change

            db.execute(
                "UPDATE explorer_requests SET state='completed',rule_id=%s,updated_at=now() WHERE id=%s",
                (created["id"], item.request_id),
            )
            request_change(db, req, p.subject, "completed", {"rule_id": str(created["id"])})


def import_rows(p, rows):
    site = at_site(p, None)
    with connect() as db:
        db.execute("SELECT set_config('yont_io.explorer_actor',%s,true)", (p.subject,))
        for unit in sorted({r.equipment_id for r in rows}):
            allowed_asset(db, p, site, unit)
            lock_stream(db, site, unit)
        for item in rows:
            write_row(db, p, site, item)
    return {"processed": len(rows)}


@router.post("/tags/import")
def import_tags(body: TagImport, p: Principal = Depends(get_principal)):
    require_role(p, "author", "editor", "admin")
    return import_rows(p, body.rows)


@router.post("/alarms/import")
def import_alarms(body: AlarmImport, p: Principal = Depends(get_principal)):
    require_role(p, "editor")
    return import_rows(p, body.rows)

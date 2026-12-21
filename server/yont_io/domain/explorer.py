"""Historian discovery and independently evaluated, editor-authored alarm definitions."""

from .store import Jsonb, identifier, normal, transition


def backfill(db, site):
    if not db.execute(
        "INSERT INTO domain_seeds VALUES (%s,'explorer-v1') ON CONFLICT DO NOTHING RETURNING version", (site,)
    ).fetchone():
        return
    # Dataport installations already own stable tag IDs. Preserve their discovery times and seed
    # the history and managed definitions that would otherwise be created by insert triggers.
    db.execute(
        """INSERT INTO explorer_changes(site_id,equipment_id,entity,record_id,name,action,actor,delta,changed_at,detail)
           SELECT t.site_id,t.equipment_id,'tag',t.id,t.name,
                  CASE WHEN t.active THEN 'added' ELSE 'updated' END,'historian',t.active::int,t.created_at,
                  jsonb_build_object('before',NULL,'after',to_jsonb(t))
           FROM explorer_tags t WHERE t.site_id=%s AND NOT EXISTS (
             SELECT 1 FROM explorer_changes c WHERE c.site_id=t.site_id AND c.entity='tag' AND c.record_id=t.id
           )""",
        (site,),
    )
    db.execute(
        """SELECT explorer_register_bearing(site_id,equipment_id,min(created_at)) FROM explorer_tags
           WHERE site_id=%s AND name='bearing_temperature' GROUP BY site_id,equipment_id""",
        (site,),
    )
    db.execute(
        """INSERT INTO explorer_rules(site_id,equipment_id,name,managed,input_signals,created_at)
           SELECT site_id,equipment_id,signal,true,
           CASE WHEN signal LIKE 'model-%%' THEN ARRAY['bearing_temperature','active_power','vibration_waveform']
                ELSE ARRAY[split_part(signal,'.',1)] END,min(opened_at)
           FROM alarms WHERE site_id=%s AND NOT evidence ? 'explorer_rule_id' GROUP BY 1,2,3
           ON CONFLICT DO NOTHING""",
        (site,),
    )


def evaluate_custom(db, row, historical, *, rule_id=None):
    """Each linked tag has its own ordered incident stream. Caller holds the equipment stream lock."""
    if row["withdrawn"]:
        return
    rules = db.execute(
        """SELECT r.*,t.id AS tag_id FROM explorer_tags t JOIN explorer_rules r ON
           r.site_id=t.site_id AND r.equipment_id=t.equipment_id AND r.tag_ids @> ARRAY[t.id]
           WHERE (t.site_id,t.equipment_id,t.source,t.name)=(%s,%s,%s,%s) AND t.active
           AND r.active AND NOT r.managed AND r.created_at<=%s AND (%s::uuid IS NULL OR r.id=%s)
           ORDER BY r.id""",
        (*[row[k] for k in ("site_id", "equipment_id", "source", "signal", "source_time")], rule_id, rule_id),
    ).fetchall()
    for rule in rules:
        state = db.execute(
            "SELECT * FROM explorer_rule_state WHERE rule_id=%s AND tag_id=%s", (rule["id"], rule["tag_id"])
        ).fetchone()
        at, key, rev = row["source_time"], [row["epoch"], row["record_id"]], row["revision"]
        if state and (at, key, rev) <= (state["sample_time"], state["record_key"], state["sample_revision"]):
            continue
        bad = row["quality"] != "good" or row["value"] is None
        op = rule["operator"]
        if op != "bad" and bad:
            continue
        triggered = (
            bad
            if op == "bad"
            else (row["value"] > rule["threshold"] if op == "gt" else row["value"] < rule["threshold"])
        )
        aid = state["alarm_id"] if state else None
        evidence = {
            k: row[k] for k in ("source", "epoch", "record_id", "revision", "quality", "value", "unit")
        }
        evidence.update(
            explorer_rule_id=str(rule["id"]),
            rule=rule["name"],
            rule_revision=rule["revision"],
            tag_id=str(rule["tag_id"]),
            input_tag_ids=[str(tag) for tag in rule["tag_ids"]],
            severity=rule["severity"],
            operator=op,
            threshold=rule["threshold"],
            source_time=at.isoformat(),
        )
        if triggered and not aid:
            aid = identifier("explorer", str(rule["id"]), str(rule["tag_id"]), *key, rev)
            alarm = db.execute(
                """INSERT INTO alarms(alarm_id,site_id,equipment_id,signal,state,opened_at,evidence)
                   VALUES(%s,%s,%s,%s,'open',%s,%s) RETURNING *""",
                (aid, row["site_id"], row["equipment_id"], row["signal"], at, Jsonb(evidence)),
            ).fetchone()
            transition(db, alarm, "opened", evidence, publish=not historical)
        elif not triggered and aid:
            normal(db, {"alarm_id": aid}, at, evidence, historical)
            aid = None
        db.execute(
            """INSERT INTO explorer_rule_state VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(rule_id,tag_id)
               DO UPDATE SET sample_time=excluded.sample_time, record_key=excluded.record_key,
               sample_revision=excluded.sample_revision,alarm_id=excluded.alarm_id""",
            (rule["id"], rule["tag_id"], at, key, rev, aid),
        )

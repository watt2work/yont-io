"""Install demonstration limits only in the loopback fleet's synthetic facilities."""

from datetime import UTC, datetime, timedelta

from psycopg.rows import dict_row
from yont_io.domain.explorer import evaluate_custom
from yont_io.domain.store import lock_stream


def install_demo_events(db, site, source, cycle_seconds):
    db.row_factory = dict_row
    site_id = site["id"]
    install = db.execute("SELECT site_id,instance_id FROM sw_install").fetchone()
    if not site_id.startswith("demo-") or install != {"site_id": site_id, "instance_id": site_id}:
        raise ValueError("Demo alarm thresholds require the matching synthetic fleet installation.")
    if not db.execute(
        "INSERT INTO domain_seeds VALUES(%s,'fleet-events-v1') ON CONFLICT DO NOTHING RETURNING version",
        (site_id,),
    ).fetchone():
        return
    since = datetime.now(UTC) - timedelta(seconds=cycle_seconds)
    db.execute("SELECT set_config('yont_io.explorer_actor','fleet-demo',true)")
    # These limits exercise recurring warnings and critical events over one synthetic production cycle.
    capacity_factor = {"hydro": 0.78, "wind": 0.68, "solar": 0.78, "gas": 0.84, "geothermal": 0.84}
    for unit in site["units"]:
        unit_id = unit["id"]
        # The storage plant's blocks carry the twin's operator-case limits instead (install_storage_events).
        if site["technology"] == "storage" or unit["kind"] == "transformer":
            continue
        if unit["kind"] == "battery":
            signal, name, operator, threshold, severity = (
                "state_of_charge",
                "Demo low state of charge",
                "lt",
                49.0,
                "warning",
            )
        else:
            signal, name, operator = "active_power", "Demo high generation", "gt"
            threshold = unit["capacity_mw"] * capacity_factor[site["technology"]]
            severity = "critical" if site["technology"] in {"wind", "gas"} else "warning"
        _install_rule(db, site_id, unit_id, source, signal, name, operator, threshold, severity, since)


def _blocks(site):
    """The storage plant's battery blocks: its case limits are theirs, not its block transformers'."""
    return [unit for unit in site["units"] if unit["kind"] == "battery"]


def install_storage_events(db, site, source, since):
    """The storage plant's SCADA limits, evaluated over the stored history so every case's alarm is already there.

    Call it after the history is sent: a rule judges only the samples stored when it is created, and the live ingest
    path then advances it monotonically, so older samples arriving later would be skipped. `since` is the start of
    the replayed window; daily rules reach back to commissioning instead."""
    if site["technology"] != "storage":
        return
    import storage

    db.row_factory = dict_row
    site_id = site["id"]
    install = db.execute("SELECT site_id,instance_id FROM sw_install").fetchone()
    if not site_id.startswith("demo-") or install != {"site_id": site_id, "instance_id": site_id}:
        raise ValueError("Demo alarm thresholds require the matching synthetic fleet installation.")
    db.execute("SELECT set_config('yont_io.explorer_actor','fleet-demo',true)")
    if db.execute(
        "INSERT INTO domain_seeds VALUES(%s,'storage-cases-v1') ON CONFLICT DO NOTHING RETURNING version",
        (site_id,),
    ).fetchone():
        # Daily records reach back to commissioning; their rules must too, to judge that history.
        commissioned = datetime.fromtimestamp(storage.DAILY_START, UTC)
        for unit in _blocks(site):
            for rule in storage.RULES:
                _install_rule(db, site_id, unit["id"], source, rule["signal"], rule["name"], rule["operator"],
                              rule["threshold"], rule["severity"], commissioned if rule.get("daily") else since)
    if db.execute(
        "INSERT INTO domain_seeds VALUES(%s,'storage-cases-v2') ON CONFLICT DO NOTHING RETURNING version",
        (site_id,),
    ).fetchone():
        _repair_storage_rules(db, site, source)
    if db.execute(
        "INSERT INTO domain_seeds VALUES(%s,'storage-cases-v3') ON CONFLICT DO NOTHING RETURNING version",
        (site_id,),
    ).fetchone():
        _name_batch_rules(db, site, source)


def _name_batch_rules(db, site, source):
    """One-time repair: the three batch rules once shared one name, so only the first (MB-01) was ever stored.

    The stored rule is renamed in place (its alarms and state stay), then the missing batch rules are installed and
    evaluated over the stored daily history. A fresh installation already has all three, so nothing is found."""
    import storage

    site_id = site["id"]
    commissioned = datetime.fromtimestamp(storage.DAILY_START, UTC)
    first = next(iter(storage.BATCH_SIGNALS.items()))
    for unit in _blocks(site):
        lock_stream(db, site_id, unit["id"])
        db.execute(
            """UPDATE explorer_rules r SET name=%s
               WHERE r.site_id=%s AND r.equipment_id=%s AND r.name=%s AND NOT r.managed
               AND EXISTS (SELECT 1 FROM explorer_tags t WHERE t.id=r.tag_ids[1] AND t.name=%s)""",
            (storage.batch_rule_name(first[0]), site_id, unit["id"], storage.LEGACY_BATCH_RULE, first[1]),
        )
        batch_signals = set(storage.BATCH_SIGNALS.values())
        for rule in storage.RULES:
            if rule["signal"] in batch_signals:
                _install_rule(db, site_id, unit["id"], source, rule["signal"], rule["name"], rule["operator"],
                              rule["threshold"], rule["severity"], commissioned)


def _repair_storage_rules(db, site, source):
    """One-time repair of installations whose rules were created before the replayed history was stored.

    The rules were skipped past the older samples by the live ingest, so a rule without any alarm is re-evaluated from
    its creation. A rule that has alarms is left alone: replaying it would recreate the same alarm ids."""
    import storage

    site_id = site["id"]
    # The generic battery limit predates the storage plant's own; the plant's alarms come from its case limits.
    db.execute(
        "UPDATE explorer_rules SET active=false WHERE site_id=%s AND name='Demo low state of charge' AND active",
        (site_id,),
    )
    for unit in _blocks(site):
        lock_stream(db, site_id, unit["id"])
        for spec in storage.RULES:
            rule = db.execute(
                """SELECT r.id,r.created_at FROM explorer_rules r
                   WHERE r.site_id=%s AND r.equipment_id=%s AND r.name=%s
                   AND NOT EXISTS (SELECT 1 FROM alarms a WHERE a.evidence->>'explorer_rule_id' = r.id::text)
                   AND NOT EXISTS (SELECT 1 FROM explorer_rule_state s WHERE s.rule_id=r.id AND s.alarm_id IS NOT NULL)""",
                (site_id, unit["id"], spec["name"]),
            ).fetchone()
            if rule:
                db.execute("DELETE FROM explorer_rule_state WHERE rule_id=%s", (rule["id"],))
                _evaluate_stored(db, (site_id, unit["id"], source, spec["signal"]), rule)


def _evaluate_stored(db, tag_key, rule):
    """Judge every stored sample of the rule's tag from the rule's creation, in order. Caller holds the stream lock."""
    samples = db.execute(
        """SELECT DISTINCT ON (source_time,epoch,record_id) * FROM measurements
           WHERE (site_id,equipment_id,source,signal)=(%s,%s,%s,%s) AND source_time >= %s
           ORDER BY source_time,epoch,record_id,revision DESC""",
        (*tag_key, rule["created_at"]),
    ).fetchall()
    for sample in samples:
        evaluate_custom(db, sample, historical=True, rule_id=rule["id"])


def _install_rule(db, site_id, unit_id, source, signal, name, operator, threshold, severity, since):
    lock_stream(db, site_id, unit_id)
    tag_key = (site_id, unit_id, source, signal)
    db.execute(
        """INSERT INTO explorer_tags(site_id,equipment_id,source,name,created_at) VALUES(%s,%s,%s,%s,%s)
           ON CONFLICT DO NOTHING""",
        (*tag_key, since),
    )
    tag = db.execute(
        "SELECT id FROM explorer_tags WHERE (site_id,equipment_id,source,name)=(%s,%s,%s,%s)",
        tag_key,
    ).fetchone()
    rule = db.execute(
        """INSERT INTO explorer_rules(site_id,equipment_id,name,operator,threshold,severity,tag_ids,created_at)
           VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
        (site_id, unit_id, name, operator, threshold, severity, [tag["id"]], since),
    ).fetchone()
    if rule:
        _evaluate_stored(db, tag_key, {"id": rule["id"], "created_at": since})

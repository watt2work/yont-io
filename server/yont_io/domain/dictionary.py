"""Bitemporal calibration assignments and versioned power/energy definitions."""


from .store import Jsonb


def save_sensor(db, site, equipment, signal, source, assignment, revision, spec, actor):
    """Serialize by signal role. Check overlaps against the effective versions of other assignments."""
    db.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
        (f"{site}\x1f{equipment}\x1f{signal}\x1f{source}",),
    )
    latest = db.execute(
        """SELECT max(revision) AS rev FROM sensor_versions
         WHERE (site_id,equipment_id,signal,source,assignment_id)=(%s,%s,%s,%s,%s)""",
        (site, equipment, signal, source, assignment),
    ).fetchone()["rev"]
    if revision != (latest or 0) + 1:
        raise ValueError("Expected next assignment revision")
    overlap = db.execute(
        """SELECT 1 FROM (SELECT DISTINCT ON(assignment_id) * FROM sensor_versions
        WHERE site_id=%s AND equipment_id=%s AND signal=%s AND source=%s AND assignment_id<>%s
        ORDER BY assignment_id,revision DESC) current WHERE tstzrange(valid_from,valid_until,'[)')
        && tstzrange(%s,%s,'[)')""",
        (site, equipment, signal, source, assignment, spec["valid_from"], spec["valid_until"]),
    ).fetchone()
    if overlap:
        raise ValueError("Assignment overlaps another sensor on the same source and point")
    return db.execute(
        """INSERT INTO sensor_versions(site_id,equipment_id,signal,source,assignment_id,revision,sensor_id,
       unit,normalized_unit,scale,offset_value,document,valid_from,valid_until,author)
       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (
            site,
            equipment,
            signal,
            source,
            assignment,
            revision,
            *(
                spec[k]
                for k in (
                    "sensor_id",
                    "unit",
                    "normalized_unit",
                    "scale",
                    "offset_value",
                    "document",
                    "valid_from",
                    "valid_until",
                )
            ),
            actor,
        ),
    ).fetchone()


SENSOR_AT = """SELECT * FROM (
    SELECT DISTINCT ON (assignment_id) * FROM sensor_versions d WHERE d.site_id=m.site_id AND d.equipment_id=m.equipment_id
    AND d.signal=m.signal AND d.source=m.source AND d.recorded_at<=coalesce(%s::timestamptz,statement_timestamp())
    ORDER BY assignment_id,revision DESC
) assignments WHERE valid_from<=m.source_time AND (valid_until IS NULL OR m.source_time<valid_until) LIMIT 1"""


SIGNAL_FIELDS = (
    "kind",
    "unit",
    "description_tr",
    "description_en",
    "normal_low",
    "normal_high",
    "derivation",
    "states",
    "document",
    "valid_from",
    "valid_until",
)


def save_signal(db, site, equipment, signal, revision, spec, actor):
    """Record the next revision of what a signal means. Revisions are append-only."""
    db.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"{site}\x1f{equipment}\x1f{signal}",)
    )
    latest = db.execute(
        "SELECT max(revision) AS rev FROM signal_versions WHERE (site_id,equipment_id,signal)=(%s,%s,%s)",
        (site, equipment, signal),
    ).fetchone()["rev"]
    if revision != (latest or 0) + 1:
        raise ValueError("Expected next signal revision")
    values = {**spec, "states": Jsonb(spec["states"]) if spec.get("states") is not None else None}
    return db.execute(
        f"""INSERT INTO signal_versions(site_id,equipment_id,signal,revision,{",".join(SIGNAL_FIELDS)},author)
        VALUES (%s,%s,%s,%s,{",".join(["%s"] * len(SIGNAL_FIELDS))},%s) RETURNING *""",
        (site, equipment, signal, revision, *(values.get(k) for k in SIGNAL_FIELDS), actor),
    ).fetchone()


def dictionary_at(db, site, equipment, at, known_at):
    common = (site, equipment, known_at, at, at)
    sensors = db.execute(
        """SELECT * FROM (SELECT DISTINCT ON(signal,source,assignment_id) * FROM sensor_versions
        WHERE site_id=%s AND equipment_id=%s AND recorded_at<=coalesce(%s::timestamptz,statement_timestamp())
        ORDER BY signal,source,assignment_id,revision DESC) current WHERE valid_from<=coalesce(%s::timestamptz,statement_timestamp())
        AND (valid_until IS NULL OR valid_until>coalesce(%s::timestamptz,statement_timestamp())) ORDER BY signal,source""",
        common,
    ).fetchall()
    kpis = db.execute(
        """SELECT DISTINCT ON(kpi_id) * FROM kpi_versions WHERE site_id=%s AND equipment_id=%s
        AND recorded_at<=coalesce(%s::timestamptz,statement_timestamp()) AND valid_from<=coalesce(%s::timestamptz,statement_timestamp())
        AND (valid_until IS NULL OR valid_until>coalesce(%s::timestamptz,statement_timestamp())) ORDER BY kpi_id,revision DESC""",
        common,
    ).fetchall()
    signals = db.execute(
        """SELECT DISTINCT ON(signal) * FROM signal_versions WHERE site_id=%s AND equipment_id=%s
        AND recorded_at<=coalesce(%s::timestamptz,statement_timestamp()) AND valid_from<=coalesce(%s::timestamptz,statement_timestamp())
        AND (valid_until IS NULL OR valid_until>coalesce(%s::timestamptz,statement_timestamp())) ORDER BY signal,revision DESC""",
        common,
    ).fetchall()
    return {"site_id": site, "equipment_id": equipment, "sensors": sensors, "kpis": kpis, "signals": signals}

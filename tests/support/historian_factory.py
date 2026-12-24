"""Generate temporary boundary conditions for isolated historian and authorization tests."""

from datetime import UTC, datetime, timedelta


def replay_package(site, enterprise):
    # Locally generated unit-test objects. No fleet coordinates, historic records or named plant.
    def item(name, kind, label, **kwargs):
        return {"id": name, "kind": kind, "name": label, "signals": [], **kwargs}

    return {
        "assets": [
            item(site, "site", enterprise, capacity_mw=60, technology="hydro"),
            item("generator-1", "generator", "Jeneratör 1", capacity_mw=60, technology="hydro",
                 signals=["active_power", "bearing_temperature"]),
            item("turbine-1", "turbine", "Türbin 1"),
            item("control-1", "panel", "Kumanda panosu"),
        ],
        "sources": ["pg-report", "opcua-report"],
    }


def seed_dictionary(db, site):
    from yont_io.domain.dictionary import save_sensor
    from yont_io.domain.store import Jsonb

    if not db.execute(
        "INSERT INTO domain_seeds VALUES (%s,'dictionary-v1') ON CONFLICT DO NOTHING RETURNING version",
        (site,),
    ).fetchone():
        return
    start = datetime(2020, 1, 1, tzinfo=UTC)
    change = datetime(2026, 11, 26, 10, tzinfo=UTC)
    for signal, source, sensor, unit, target, scale, begin, end in [
        ("active_power", "pg-report", "PG-P-01", "MW", "MW", 1, start, None),
        ("active_power", "opcua-report", "OPC-P-01", "kW", "MW", 0.001, start, None),
        ("bearing_temperature", "pg-report", "RTD-01", "°C", "°C", 1, start, change),
        ("bearing_temperature", "pg-report", "RTD-02", "°C", "°C", 1, change, None),
    ]:
        spec = {
            "sensor_id": sensor,
            "unit": unit,
            "normalized_unit": target,
            "scale": scale,
            "offset_value": 0.0,
            "document": f"unit-test/{sensor}",
            "valid_from": begin,
            "valid_until": end,
        }
        save_sensor(db, site, "generator-1", signal, source, sensor, 1, spec, "unit-test")
    for kpi, formula, unit, params in [
        (
            "capacity_ratio",
            "100 × active_power_mw / installed_capacity_mw",
            "%",
            {"installed_capacity_mw": 60},
        ),
        (
            "generated_energy",
            "sum(valid active_power_mw × sample_seconds / 3600)",
            "MWh",
            {"sample_seconds": 1},
        ),
    ]:
        db.execute(
            """INSERT INTO kpi_versions(site_id,equipment_id,kpi_id,revision,formula,unit,owner,
            missing_behavior,parameters,valid_from) VALUES (%s,'generator-1',%s,1,%s,%s,'energy-engineering',
            'Report valid coverage and exclude missing intervals',%s,%s)""",
            (site, kpi, formula, unit, Jsonb(params), start),
        )


def seed_demo(db, site):
    if not db.execute(
        "INSERT INTO domain_seeds VALUES (%s,'replay-v1') ON CONFLICT DO NOTHING RETURNING version", (site,)
    ).fetchone():
        return
    start = datetime(2026, 11, 26, 10, tzinfo=UTC)
    from yont_io.domain.store import ingest

    # Exercise unit conversion, a four-second gap, and alarm thresholds at one-second resolution.
    for tick in range(2 * 60):
        temperature = None if tick in range(28, 32) else 69 + max(tick - 45, 0) * 0.23
        for signal, source, unit, value in (
            ("active_power", "pg-report", "MW", 48),
            ("active_power", "opcua-report", "kW", 48 * 1000),
            ("bearing_temperature", "pg-report", "°C", temperature),
        ):
            point = dict(site_id=site, equipment_id="generator-1", signal=signal, source=source,
                         unit=unit, value=None if value is None else round(value, 2),
                         quality="bad" if value is None else "good", revision=1, epoch="unit-test",
                         source_time=start + timedelta(seconds=tick), record_id=f"{signal}-{tick}")
            ingest(db, point, historical=True)

"""Synthetic replay fixture, excluded from the site image."""

from datetime import UTC, datetime, timedelta

from .domain.dictionary import save_sensor
from .domain.store import Jsonb, ingest


def replay_package(site, enterprise):
    return {
        "assets": [
            {
                "id": site,
                "name": enterprise,
                "kind": "site",
                "technology": "hydro",
                "capacity_mw": 60,
                "longitude": 36.8530,
                "latitude": 40.6969,
                "signals": [],
            },
            {
                "id": "generator-1",
                "name": "Jeneratör 1",
                "kind": "generator",
                "technology": "hydro",
                "capacity_mw": 60,
                "longitude": 36.8531,
                "latitude": 40.6970,
                "signals": ["active_power", "bearing_temperature"],
            },
            {
                "id": "turbine-1",
                "name": "Türbin 1",
                "kind": "turbine",
                "longitude": 36.8528,
                "latitude": 40.6969,
                "signals": [],
            },
            {
                "id": "control-1",
                "name": "Kumanda panosu",
                "kind": "panel",
                "longitude": 36.8532,
                "latitude": 40.6971,
                "signals": [],
            },
        ],
        "sources": ["pg-report", "opcua-report"],
    }


def seed_dictionary(db, site):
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
            "document": "synthetic-calibration/" + sensor + "/1",
            "valid_from": begin,
            "valid_until": end,
        }
        save_sensor(db, site, "generator-1", signal, source, sensor, 1, spec, "synthetic-fixture")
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
    for second in range(120):
        for source, signal, value, unit in [
            ("pg-report", "active_power", 48.0, "MW"),
            ("opcua-report", "active_power", 48000.0, "kW"),
            ("pg-report", "bearing_temperature", round(69 + max(0, second - 45) * 0.23, 2), "°C"),
        ]:
            bad = signal == "bearing_temperature" and 28 <= second < 32
            ingest(
                db,
                {
                    "site_id": site,
                    "equipment_id": "generator-1",
                    "source": source,
                    "signal": signal,
                    "epoch": "synthetic-v1",
                    "record_id": f"{signal}-{second}",
                    "revision": 1,
                    "source_time": start + timedelta(seconds=second),
                    "value": None if bad else value,
                    "unit": unit,
                    "quality": "bad" if bad else "good",
                },
                historical=True,
            )

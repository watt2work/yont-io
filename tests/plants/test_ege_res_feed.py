"""The fleet demo's Ege RES channels come from the wind-farm model."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ops/demo"))

import ege_res  # noqa: E402
import pytest  # noqa: E402

REFERENCE = json.loads((ROOT / "web/src/plants/wind/reference.json").read_text())
TICK = int(datetime(2026, 3, 4, 12, 0, tzinfo=UTC).timestamp())


@pytest.fixture(scope="module")
def farm():
    return ege_res.LiveFarm()


def fleet_site():
    fleet = json.loads((ROOT / "ops/demo/fleet.json").read_text())
    sites = fleet if isinstance(fleet, list) else fleet["sites"]
    return next(site for site in sites if site["id"] == ege_res.SITE)


def test_fleet_entry_matches_the_model():
    site = fleet_site()
    assert [u["id"] for u in site["units"]] == [f"generator-{n}" for n in range(1, 13)]
    assert sum(u["capacity_mw"] for u in site["units"]) == 24


def test_every_unit_carries_the_wind_reference_channels(farm):
    for n in range(1, 13):
        names = [name for name, _, _ in farm.readings(TICK, f"generator-{n}")]
        assert set(REFERENCE["sensors"]) <= set(names)
        assert names == ege_res.signals(f"generator-{n}")
    assert "plant_meter_power" in ege_res.signals("generator-1")
    assert "plant_meter_power" not in ege_res.signals("generator-2")


def test_values_stay_physical_over_an_hour(farm):
    for tick in range(TICK, TICK + 3600, 60):
        for n in (1, 7, 12):
            v = {name: value for name, value, _ in farm.readings(tick, f"generator-{n}")}
            assert 0 <= v["active_power"] <= 2.05
            assert 0 <= v["rotor_speed"] <= 17.5
            assert -180 <= v["yaw_error"] <= 180
            assert abs(v["generator_speed"] - 112.8 * v["rotor_speed"]) < 1e-6
            assert 0.1 < v["bearing_vibration"] < 4
            assert -10 < v["main_bearing_temperature"] < 80


def test_a_restart_gives_the_same_values(farm):
    fresh = ege_res.LiveFarm()
    assert fresh.readings(TICK, "generator-3") == farm.readings(TICK, "generator-3")

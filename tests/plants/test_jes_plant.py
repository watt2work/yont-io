"""Geothermal plant (JES): the ORC levels, the wells, the plant meter and the output statistics
of the reference plant (EPİAŞ 2019-2023).

Calibration targets: plants/jes/calibration.py, PLANT_OUTPUT_TARGETS.
"""

import statistics
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import pytest

from plants.jes import JesPlant
from plants.jes import calibration as c
from plants.jes.cycle import Level, saturation_pressure, saturation_temperature
from plants.sites import PLANT_TYPES, demo_scenarios, make_plant

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def value(samples, equipment, signal):
    return next(s.value for s in samples if s.equipment_id == equipment and s.signal == signal)


@pytest.fixture(scope="module")
def two_years():
    """Two years at 30-minute steps, as hourly means like EPİAŞ publishes them.

    The calibration run uses 10-minute steps and the recorded weather of 2019-2023
    (see plants/jes/calibration.py); this one runs on the generated climate, and the
    tolerances below cover the difference.
    """
    plant = JesPlant.preset("jes", T0, seed=4)
    rows, hour = [], []
    for k in range(2 * 8760 * 2):
        at = T0 + timedelta(minutes=30 * k)
        s = plant.step(at, 1800)
        hour.append(s)
        if len(hour) == 2:
            rows.append(
                {
                    "at": at.replace(minute=0),
                    "net": statistics.fmean(value(h, "meter-1", "active_power") for h in hour),
                    "gross": statistics.fmean(value(h, "generator-1", "active_power") for h in hour),
                    "aux": statistics.fmean(value(h, "meter-1", "auxiliary_power") for h in hour),
                    "state": value(hour[-1], "generator-1", "unit_state"),
                    "samples": hour[-1],
                }
            )
            hour = []
    return plant, rows


def test_npentane_saturation_round_trips_and_matches_the_paper_state_points():
    for t in (30.0, 60.0, 101.9, 131.8):
        assert saturation_temperature(saturation_pressure(t)) == pytest.approx(t, abs=0.05)
    # Level I turbine inlet: 1141 kPa at 131.8 °C in the state table
    assert saturation_pressure(131.8) == pytest.approx(c.LEVELS["hp"]["inlet_pressure"], rel=0.03)


def test_a_level_gives_its_design_work_at_the_design_point():
    for name in ("hp", "lp"):
        level = Level(name, c.LEVELS[name], c.DESIGN_AIR)
        assert level.work(level.p_cd, 1.0) == pytest.approx(c.LEVELS[name]["work"], rel=0.01)
        # a higher condensing pressure costs work
        assert level.work(level.p_cd * 1.3, 1.0) < 0.9 * c.LEVELS[name]["work"]


def test_fans_slow_down_in_cold_air_and_run_flat_out_in_heat():
    cold, hot = Level("hp", c.LEVELS["hp"], c.DESIGN_AIR), Level("hp", c.LEVELS["hp"], c.DESIGN_AIR)
    for _ in range(200):  # long enough for the slew and the condenser lag
        a = cold.step(60.0, 0.0, 1.0, 0.0)
        b = hot.step(60.0, 38.0, 1.0, 0.0)
    assert a["fan_speed"] < 0.8 and a["condensing_pressure"] == pytest.approx(
        c.CONDENSING_PRESSURE_MIN, rel=0.03
    )
    assert b["fan_speed"] == pytest.approx(1.0) and b["condensing_pressure"] > 1.5 * c.CONDENSING_PRESSURE_MIN
    assert b["work_kw"] < 0.8 * a["work_kw"]
    assert b["fan_kw"] > 2 * a["fan_kw"]


def test_same_seed_gives_the_same_plant():
    a, b = JesPlant.preset("jes", T0, seed=7), JesPlant.preset("jes", T0, seed=7)
    for k in range(300):
        at = T0 + timedelta(minutes=10 * k)
        assert [s.value for s in a.step(at, 600)] == [s.value for s in b.step(at, 600)]


def test_a_well_upset_shows_at_that_well_first():
    plant = JesPlant.preset("jes", T0, seed=3)
    plant.operator.next_trip = T0 + timedelta(days=365)
    for w in plant.wells:
        w.next_upset = T0 + timedelta(days=365)
    before = after = None
    for k in range(6 * 12):  # twelve hours
        at = T0 + timedelta(minutes=10 * k)
        if k == 6 * 6:
            w = plant.wells[1]
            w.upset_until, w.upset_remaining = at + timedelta(hours=6), 0.3
        s = plant.step(at, 600)
        if k == 6 * 6 - 1:
            before = s
        after = s
    flow = {n: (value(before, f"well-{n}", "flow"), value(after, f"well-{n}", "flow")) for n in (1, 2, 3)}
    assert flow[2][1] < 0.5 * flow[2][0]
    assert all(flow[n][1] == pytest.approx(flow[n][0], rel=0.15) for n in (1, 3))
    # throttled at the separator: pressure builds at the wellhead, the fluid cools in the bore
    assert value(after, "well-2", "wellhead_pressure") > value(before, "well-2", "wellhead_pressure")
    assert (
        value(after, "well-2", "wellhead_temperature") < value(before, "well-2", "wellhead_temperature") - 1.0
    )
    # the plant sees it as less brine
    assert value(after, "brine-1", "supply_flow") < 0.85 * value(before, "brine-1", "supply_flow")
    assert value(after, "meter-1", "active_power") < value(before, "meter-1", "active_power")


def test_meter_is_gross_less_auxiliary_and_gross_stays_under_the_set(two_years):
    _, rows = two_years
    for r in rows:
        s = r["samples"]
        gross, aux = value(s, "generator-1", "active_power"), value(s, "meter-1", "auxiliary_power")
        # a stopped plant draws from the grid; the meter (like EPİAŞ) shows zero output then
        assert value(s, "meter-1", "active_power") == pytest.approx(max(0.0, gross - aux), abs=1e-6)
        assert r["gross"] <= c.GROSS_LIMIT_MW * 1.02
    running = [r["aux"] for r in rows if r["state"] == c.UNIT_STATE["running"]]
    # pumps and fans take about 1.4 MW (paper: gross 10.16 vs net ~8.8 at 33 °C)
    assert 0.8 <= statistics.median(running) <= 1.6


def test_output_reproduces_the_reference_plant(two_years):
    _, rows = two_years
    t = c.PLANT_OUTPUT_TARGETS
    by_month = defaultdict(list)
    for r in rows:
        by_month[r["at"].month].append(r["net"])
    for m in range(1, 13):
        assert statistics.fmean(by_month[m]) == pytest.approx(t["monthly_mean_mw"][m - 1], abs=0.8), m
    out = sorted(r["net"] for r in rows)
    assert out[int(0.999 * len(out))] == pytest.approx(t["p999_mw"], abs=0.4)
    year = statistics.fmean(out)
    assert min(t["yearly_mean_mw"]) - 0.5 <= year <= max(t["yearly_mean_mw"]) + 0.5
    stopped = sum(1 for r in rows if r["state"] == c.UNIT_STATE["stopped"]) / len(rows)
    assert stopped < 0.03
    dp = sorted(abs(b["net"] - a["net"]) for a, b in zip(rows, rows[1:], strict=False))
    assert dp[len(dp) // 2] == pytest.approx(t["abs_dp_mw"][0], abs=0.1)


def test_catalog_covers_every_signal_and_the_normal_run(two_years):
    plant, rows = two_years
    specs = {(s.equipment_id, s.signal): s for s in plant.catalog()}
    emitted = {(s.equipment_id, s.signal) for s in rows[0]["samples"]}
    assert emitted == set(specs)
    values = defaultdict(list)
    for r in rows:
        if r["state"] != c.UNIT_STATE["running"]:
            continue
        for s in r["samples"]:
            values[(s.equipment_id, s.signal)].append(s.value)
    for key, v in values.items():
        spec = specs[key]
        if spec.normal_low is None:
            continue
        v.sort()
        lo, hi = v[int(0.01 * len(v))], v[int(0.99 * len(v)) - 1]
        assert spec.normal_low <= lo and hi <= spec.normal_high, (key, lo, hi)


def test_jes_is_registered_with_its_package_and_demo_faults():
    assert PLANT_TYPES["jes"][1] == ["jes"]
    plant = make_plant("jes", T0)
    package = plant.package("sim")
    assets = {a["id"] for a in package["assets"]}
    emitted = {s.equipment_id for s in plant.step(T0, 600)}
    assert emitted <= assets
    assert {"well-1", "brine-1", "condenser-1", "turbine-1", "generator-1", "meter-1"} <= assets
    scenarios = demo_scenarios(T0, T0 + timedelta(days=7), site="jes")
    assert scenarios

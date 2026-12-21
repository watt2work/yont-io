"""Turbine-level behaviour of the wind farm: the machine model calibrated on the Kelmarsh
turbines (power curve, rotor and pitch, stops, temperatures, drivetrain) and the yont.io contract.

Tolerances are loose on purpose: right shape and size, not a copy of one farm.
Farm-level output against the reference farm's EPİAŞ record: test_res_plant.py.
Calibration source: plants/res/calibration.py.
"""

import json
import statistics
from datetime import UTC, datetime, timedelta

import pytest

from plants.cli import main
from plants.core import run
from plants.res import ResPlant
from plants.res import calibration as c
from plants.res.model import interp

RATED = c.TURBINE_RATED_MW
T0 = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture(scope="module")
def series():
    """Ninety days at ten-minute steps, as {(equipment, signal): [value]} in time order."""
    plant = ResPlant.preset("res-a", T0, seed=11)
    out = {}
    for s in run(plant, T0, T0 + timedelta(days=90), timedelta(minutes=10)):
        out.setdefault((s.equipment_id, s.signal), []).append(s.value)
    return out


def rows(series, n):
    eq = f"wtg-{n}"
    names = (
        "unit_state",
        "active_power",
        "wind_speed",
        "rotor_speed",
        "pitch_angle",
        "gearbox_oil_temperature",
    )
    return list(zip(*(series[(eq, name)] for name in names), strict=True))


def test_same_seed_same_data_and_different_seed_differs():
    def first(seed):
        plant = ResPlant.preset("res-a", T0, seed=seed)
        return [s.value for s in run(plant, T0, T0 + timedelta(hours=6), timedelta(minutes=10))]

    assert first(5) == first(5)
    assert first(5) != first(6)


def test_wind_resource_matches_reference(series):
    speeds = [v for n in range(1, 7) for v in series[(f"wtg-{n}", "wind_speed")]]
    winter = statistics.fmean(c.WIND_MONTHLY_MEAN[:3])  # the fixture covers January-March
    assert statistics.fmean(speeds) == pytest.approx(winter, rel=0.2)
    a, b = series[("wtg-1", "wind_speed")], series[("wtg-2", "wind_speed")]
    assert statistics.correlation(a, b) > 0.85  # one farm wind, measured 0.915
    steps = sorted(abs(y - x) for x, y in zip(a, a[1:], strict=False))
    assert steps[len(steps) // 2] < 0.8  # 10-minute change median, measured 0.38 m/s


def test_power_follows_the_measured_curve(series):
    for n in (1, 4):
        generating = [r for r in rows(series, n) if r[0] == c.UNIT_STATE["generating"]]
        for low, high in ((6.75, 7.25), (9.75, 10.25)):
            bin_ = [p / RATED for state, p, ws, *_ in generating if low <= ws < high]
            expected = interp(c.POWER_CURVE, (low + high) / 2)
            assert statistics.median(bin_) == pytest.approx(expected, rel=0.08)
        assert max(r[1] for r in generating) <= c.RATED_POWER_MAX * RATED


def test_no_power_unless_generating_and_states_are_known(series):
    for n in range(1, 7):
        for state, power, _ws, rotor, pitch, _ in rows(series, n):
            assert state in c.UNIT_STATE.values()
            if state != c.UNIT_STATE["generating"]:
                assert power == 0.0 and rotor < 2.0 and pitch > 40.0
            else:
                assert rotor > 7.0


def test_turbines_stop_about_as_often_as_the_reference(series):
    states = [s for n in range(1, 7) for s in series[(f"wtg-{n}", "unit_state")]]
    stopped = states.count(c.UNIT_STATE["stopped"]) / len(states)
    assert 0.002 < stopped < 0.08  # measured ~1.7 % of the year


def test_gearbox_oil_is_held_below_the_cooler_limit(series):
    oil = [v for n in range(1, 7) for v in series[(f"wtg-{n}", "gearbox_oil_temperature")]]
    assert max(oil) <= c.GEARBOX_OIL_MAX
    assert 50 < statistics.median(oil) < 58  # measured 54.0


def test_drivetrain_vibration_rises_with_power(series):
    pairs = [
        (p, a)
        for n in range(1, 7)
        for s, p, a in zip(
            series[(f"wtg-{n}", "unit_state")],
            series[(f"wtg-{n}", "active_power")],
            series[(f"wtg-{n}", "drivetrain_acceleration")],
            strict=True,
        )
        if s == c.UNIT_STATE["generating"]
    ]
    low = statistics.median(a for p, a in pairs if p < 0.2 * RATED)
    high = statistics.median(a for p, a in pairs if p > 0.9 * RATED)
    assert high > 2.5 * low  # measured 42 → 162 mm/s²


def test_grid_loss_stops_the_whole_farm_and_it_restarts():
    plant = ResPlant.preset("res-a", T0, seed=7)
    plant.next_grid_loss = T0 + timedelta(minutes=10)

    def states(minutes):
        at = T0 + timedelta(minutes=minutes)
        return [s.value for s in plant.step(at, 600) if s.signal == "unit_state"]

    states(0)
    assert set(states(10)) == {c.UNIT_STATE["stopped"]}
    plant.grid_down_until = T0 + timedelta(minutes=20)
    assert c.UNIT_STATE["stopped"] not in states(30)


def test_a_stopped_turbine_does_not_yaw():
    plant = ResPlant.preset("res-a", T0, seed=8)
    turbine = plant.turbines[2]
    turbine.next_stop = T0
    positions = []
    for i in range(12):
        samples = plant.step(T0 + timedelta(minutes=10 * i), 600)
        positions.append(
            next(s.value for s in samples if s.equipment_id == "wtg-3" and s.signal == "nacelle_position")
        )
        turbine.stop_until = T0 + timedelta(days=1)
    assert len(set(positions[1:])) == 1


def test_catalog_describes_every_emitted_signal():
    plant = ResPlant.preset("res-a", T0)
    specs = {(s.equipment_id, s.signal): s for s in plant.catalog()}
    emitted = {(s.equipment_id, s.signal) for s in plant.step(T0, 600)}
    assert emitted == set(specs)
    assert specs[("wtg-1", "unit_state")].states == {"stopped": 0, "ready": 1, "generating": 2}
    assert specs[("wtg-1", "wind_direction")].normal_low is None  # a direction has no normal range
    assert all(s.kind in {"measured", "state"} for s in specs.values())


def test_messages_pass_yont_io_ingest_model():
    from yont_io.domain.api import Measurement

    plant = ResPlant.preset("res-a", T0, seed=4)
    for sample in plant.step(T0, 600):
        Measurement.model_validate(sample.to_yont_io("sim", "sim-res-a-seed4"))


def test_package_registers_turbines_as_generating_units():
    package = ResPlant.preset("res-a", T0).package("sim")
    assets = {a["id"]: a for a in package["assets"]}
    assert assets["res-a"]["capacity_mw"] == pytest.approx(24.0)
    assert assets["wtg-12"]["kind"] == "generator" and assets["wtg-12"]["capacity_mw"] == 2.0
    assert assets["meter-1"]["kind"] == "meter" and assets["meter-1"]["capacity_mw"] is None
    sim = next(s for s in package["sources"] if isinstance(s, dict))
    assert sim["equipment_ids"] == sorted(["ambient-1", "meter-1", *(f"wtg-{n}" for n in range(1, 13))])


def test_cli_res_writes_scenarios_for_the_wind_farm(tmp_path):
    out = tmp_path / "telemetry" / "res.jsonl"
    labels = tmp_path / "answer-keys" / "labels.json"
    assert main(["res", "--days", "6", "--demo-scenarios", "--out", str(out), "--labels", str(labels)]) == 0
    first = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert first["site_id"] == "res-a"
    key = json.loads(labels.read_text(encoding="utf-8"))
    by_kind = {s["kind"]: s for s in key["scenarios"]}
    assert by_kind["equipment_degradation"]["equipment_id"] == "wtg-2"
    assert by_kind["sensor_stuck"]["signal"] == "wind_speed"
    assert labels.stat().st_mode & 0o077 == 0

"""The HES units must reproduce the relations measured on the ABB reference unit.

Tolerances are deliberately loose: the goal is behaviour of the right shape and size, not a
copy of one machine. Calibration source: plants/hes/calibration.py. Plant-level behaviour
(river, intake, forebay, operation) is tested in test_hes_plant.py.
"""

import json
import statistics
from datetime import UTC, datetime, timedelta

import pytest

from plants.cli import main
from plants.core import run
from plants.hes import HesPlant
from plants.hes import calibration as c
from plants.hes.model import vibration_mean, vibration_sd

T0 = datetime(2026, 1, 1, tzinfo=UTC)
SPRING = datetime(2026, 3, 1, tzinfo=UTC)  # covers low, part and full load


@pytest.fixture(scope="module")
def plant_and_series():
    """Ninety spring days at ten-minute steps, grouped as {(equipment, signal): [values]}."""
    plant = HesPlant.preset("hes-a", SPRING, seed=11)
    out = {}
    for s in run(plant, SPRING, SPRING + timedelta(days=90), timedelta(minutes=10)):
        out.setdefault((s.equipment_id, s.signal), []).append(s.value)
    return plant, out


@pytest.fixture(scope="module")
def series(plant_and_series):
    return plant_and_series[1]


def running_rows(series, unit=1):
    power = series[(f"generator-{unit}", "active_power")]
    gate = [g / 100 for g in series[(f"turbine-{unit}", "guide_vane_opening")]]
    head = series[(f"turbine-{unit}", "net_head")]
    rated = HesPlant.preset("hes-a", T0).spec.unit_rated_mw
    return [i for i, p in enumerate(power) if p >= 0.15 * rated], power, gate, head


def test_same_seed_same_data_and_different_seed_differs():
    def first(seed):
        plant = HesPlant.preset("hes-a", T0, seed=seed)
        return [s.value for s in run(plant, T0, T0 + timedelta(hours=6), timedelta(minutes=10))]

    assert first(5) == first(5)
    assert first(5) != first(6)


def test_power_follows_gate_and_head(plant_and_series):
    plant, series = plant_and_series
    rows, power, gate, head = running_rows(series)
    spec = plant.spec
    x = [gate[i] * (head[i] / spec.rated_net_head) ** c.POWER_HEAD_EXPONENT for i in rows]
    y = [power[i] / spec.unit_rated_mw for i in rows]
    assert statistics.linear_regression(x, y).slope == pytest.approx(c.POWER_K, rel=0.05)


def test_vibration_follows_the_measured_curve_and_scatter(series):
    rows, _, gate, _ = running_rows(series)
    vib = series[("generator-1", "bearing_vibration")]
    z = [(vib[i] - vibration_mean(gate[i])) / vibration_sd(gate[i]) for i in rows]
    assert statistics.fmean(z) == pytest.approx(0.0, abs=0.15)
    assert statistics.pstdev(z) == pytest.approx(1.0, rel=0.15)
    lagged = [k for k in range(1, len(rows)) if rows[k - 1] == rows[k] - 1]
    autocorrelation = statistics.correlation([z[k - 1] for k in lagged], [z[k] for k in lagged])
    assert autocorrelation == pytest.approx(c.VIBRATION_NOISE_PHI, abs=0.1)


def test_vibration_peaks_at_part_load_not_full_load(series):
    rows, _, gate, _ = running_rows(series)
    vib = series[("generator-1", "bearing_vibration")]
    part = [vib[i] for i in rows if 0.5 <= gate[i] < 0.75]
    full = [vib[i] for i in rows if gate[i] >= 0.85]
    low = [vib[i] for i in rows if gate[i] < 0.45]
    assert len(part) > 100 and len(full) > 100 and len(low) > 100
    assert statistics.fmean(part) > statistics.fmean(full) > statistics.fmean(low)
    # Reference p99 over running rows is 2.79 mm/s; the old straight line gave 3.39.
    assert statistics.quantiles([vib[i] for i in rows], n=100)[98] < 3.2


def test_bearing_temperature_tracks_air_slowly(series):
    rows, *_ = running_rows(series)
    bearing = series[("generator-1", "bearing_temperature")]
    running = set(rows)
    steps = [abs(bearing[i] - bearing[i - 1]) for i in rows if i - 1 in running]
    assert statistics.median(steps) < 0.3  # reference: ~0.13 °C per 10 min, never a jump


def test_bearing_time_constant_is_hours_not_seconds():
    """After a stop the bearing cools towards hall air on the calibrated ~16 h scale."""
    start = datetime(2026, 5, 1, tzinfo=UTC)  # both units loaded
    plant = HesPlant.preset("hes-a", start, seed=2)
    unit = plant.units[0]
    for k in range(6 * 48):  # two days of running brings the bearing near its running value
        plant.step(start + timedelta(minutes=10 * k), 600)
    unit.outage_until = start + timedelta(days=30)
    stop = start + timedelta(days=2)
    temps = []
    for k in range(6 * 24):
        plant.step(stop + timedelta(minutes=10 * k), 600)
        temps.append(unit.bearing)
    one_hour, sixteen_hours = temps[6], temps[96]
    assert abs(temps[0] - one_hour) < 0.2 * abs(temps[0] - sixteen_hours)


def test_flow_is_derived_and_consistent_with_power(series):
    rows, power, gate, head = running_rows(series)
    flow = series[("turbine-1", "flow")]
    implied = [power[i] * 1e6 / (1000 * 9.81 * flow[i] * head[i]) for i in rows[:500]]
    assert all(0.6 <= eta <= c.EFFICIENCY_PEAK + 0.02 for eta in implied)


def test_cli_writes_messages_catalog_and_private_answer_key(tmp_path):
    out = tmp_path / "telemetry" / "hes.jsonl"
    catalog = tmp_path / "telemetry" / "catalog.json"
    labels = tmp_path / "answer-keys" / "labels.json"
    args = ["hes", "--days", "6", "--demo-scenarios", "--out", str(out), "--catalog", str(catalog)]
    assert main([*args, "--labels", str(labels)]) == 0
    lines = out.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    assert first["site_id"] == "hes-a" and first["epoch"] == "sim-hes-a-seed1"
    assert len({json.loads(line)["record_id"] for line in lines}) == len(lines)
    key = json.loads(labels.read_text(encoding="utf-8"))
    assert key["audience"] == "evaluator-only"
    assert {s["kind"] for s in key["scenarios"]} == {"equipment_degradation", "sensor_stuck", "data_gap"}
    assert labels.stat().st_mode & 0o077 == 0  # owner-only
    signals = json.loads(catalog.read_text(encoding="utf-8"))["signals"]
    assert {(s["equipment_id"], s["signal"]) for s in signals} == {
        (json.loads(line)["equipment_id"], json.loads(line)["signal"]) for line in lines
    }


def test_cli_refuses_answer_key_next_to_telemetry(tmp_path):
    with pytest.raises(SystemExit):
        main(["hes", "--days", "1", "--out", str(tmp_path / "a.jsonl"), "--labels", str(tmp_path / "k.json")])


def test_messages_pass_yont_io_ingest_model():
    """The real ingest model forbids unknown fields; every simulated message must validate."""
    from yont_io.domain.api import Measurement

    plant = HesPlant.preset("hes-a", T0, seed=4)
    for sample in plant.step(T0, 600):
        Measurement.model_validate(sample.to_yont_io("sim", "sim-hes-a-seed4"))


def test_catalog_kinds_and_state_codes():
    plant = HesPlant.preset("hes-a", T0)
    specs = {(s.equipment_id, s.signal): s for s in plant.catalog()}
    derived = {
        ("turbine-1", "flow"),
        ("turbine-2", "flow"),
        ("intake-1", "river_flow"),
        ("intake-1", "spill_flow"),
        ("forebay-1", "spill_flow"),
    }
    assert {k for k, s in specs.items() if s.kind == "derived"} == derived
    assert specs[("generator-2", "unit_state")].states == {"stopped": 0, "starting": 1, "running": 2}
    assert specs[("intake-1", "rack_cleaner_state")].states == {"idle": 0, "cleaning": 1}
    emitted = {(s.equipment_id, s.signal) for s in plant.step(T0, 600)}
    assert emitted == set(specs)


def test_unit_state_goes_stopped_starting_running():
    start = datetime(2026, 5, 1, tzinfo=UTC)
    plant = HesPlant.preset("hes-a", start, seed=7)
    unit = plant.units[0]
    unit.outage_until = start + timedelta(minutes=40)
    plant.river.step = lambda at, dt: 30.0  # a melt-season river that needs both units

    def state_at(minutes):
        at = start + timedelta(minutes=minutes)
        return next(
            s.value
            for s in plant.step(at, 300)
            if s.signal == "unit_state" and s.equipment_id == "generator-1"
        )

    assert [state_at(m) for m in range(0, 40, 5)] == [0] * 8
    assert state_at(40) == 1  # back from the outage, within the start-up window
    assert state_at(45) == 1
    assert state_at(50) == 2

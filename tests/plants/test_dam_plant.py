"""Yeşilırmak HES (demo-hes): reservoir, spillway, dispatch and the yont.io hydro contract.

Constants: plants/hes/yesilirmak.py. The plant runs on generated weather here (no record in
the repository); the calibration targets are documented in plants/hes/yesilirmak.py.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from plants.hes.dam import YONT_IO_SIGNALS, DamPlant, Reservoir, Spillway, spec_of, tailwater
from plants.hes.yesilirmak import K

T0 = datetime(2026, 5, 1, tzinfo=UTC)
REFERENCE = json.loads(
    (Path(__file__).resolve().parents[2] / "web/src/plants/hydro/reference.json").read_text()
)


def value(samples, equipment, signal):
    return next(s.value for s in samples if s.equipment_id == equipment and s.signal == signal)


def test_design_matches_the_yont_io_reference():
    spec = spec_of()
    assert spec.units == 1 and spec.unit_rated_mw == REFERENCE["ratedMW"] == 60
    assert spec.rated_net_head == pytest.approx(REFERENCE["designHead"], abs=1.0)
    assert K.NORMAL_LEVEL == REFERENCE["headwater"]
    assert tailwater(K, 0.0) == REFERENCE["tailwater"]
    assert tailwater(K, spec.design_flow) == pytest.approx(
        REFERENCE["tailwater"] + REFERENCE["tailwaterRise"]
    )
    assert K.HEAD_LOSS_AT_DESIGN == REFERENCE["lossAtDesignFlow"]
    # 60 MW at the rated head and 0.90 efficiency
    assert spec.design_flow * 1000 * 9.81 * 90 * 0.90 / 1e6 == pytest.approx(60, rel=0.01)


def test_reservoir_curve_is_consistent():
    res = Reservoir(K, K.NORMAL_LEVEL)
    assert res.volume / 1e6 == pytest.approx(183.7, abs=0.1)
    for level in (390.0, 400.5, 411.2):
        res.volume = res.volume_at(level)
        assert res.level == pytest.approx(level, abs=1e-6)
    live = Reservoir(K, K.NORMAL_LEVEL).volume - Reservoir(K, K.MIN_OPERATING_LEVEL).volume
    assert 80e6 < live < 90e6  # three weeks of the mean river


def test_spillway_passes_the_flood_and_meters_a_partial_opening():
    sp = Spillway(K)
    full = sum(sp.bay_flow(K.FLOOD_LEVEL, K.SPILLWAY_GATE_HEIGHT) for _ in range(K.SPILLWAY_BAYS))
    assert full > 2500  # m³/s at the maximum flood level, all gates open
    targets = sp.targets(K.NORMAL_LEVEL + 0.1, 150.0)
    assert targets[1] > 0 and targets[0] == targets[2] == 0  # middle bay first
    sp.openings = targets
    assert sp.flow(K.NORMAL_LEVEL + 0.1) == pytest.approx(150.0, rel=0.01)


@pytest.fixture(scope="module")
def ten_days():
    plant = DamPlant("demo-hes", T0, seed=2)
    rows = []
    for k in range(10 * 24 * 12):
        at = T0 + timedelta(minutes=5 * k)
        rows.append((at, plant.step(at, 300.0)))
    return plant, rows


def test_water_balance_and_limits(ten_days):
    _, rows = ten_days
    for _at, s in rows:
        level = value(s, "reservoir-1", "water_level")
        assert K.MIN_OPERATING_LEVEL - 0.5 < level < K.FLOOD_LEVEL
        assert 0 <= value(s, "generator-1", "active_power") <= 1.06 * K.UNIT_RATED_MW
        assert 0 <= value(s, "turbine-1", "guide_vane_opening") <= 100
        assert 7.0 < value(s, "turbine-1", "inlet_pressure") < 10.5
        assert all(
            0 <= value(s, "spillway-1", f"gate_{i}_opening") <= K.SPILLWAY_GATE_HEIGHT for i in (1, 2, 3)
        )


def test_dispatch_prefers_the_evening_peak(ten_days):
    _, rows = ten_days
    by_hour = {h: [] for h in range(24)}
    for at, s in rows:
        by_hour[(at + timedelta(hours=3)).hour].append(value(s, "generator-1", "active_power"))
    mean = {h: sum(v) / len(v) for h, v in by_hour.items()}
    assert mean[19] >= mean[4]


def test_yont_io_contract_and_catalog(ten_days):
    plant, rows = ten_days
    _, s = rows[-1]
    yont_io = plant.yont_io_samples(s)
    assert {x.signal for x in yont_io} == set(REFERENCE["sensors"]) == set(YONT_IO_SIGNALS)
    assert {x.equipment_id for x in yont_io} == {"generator-1"}
    for x in yont_io:
        assert x.unit == REFERENCE["sensors"][x.signal]["unit"], x.signal
    emitted = {(x.equipment_id, x.signal) for x in s}
    catalog = {(c.equipment_id, c.signal) for c in plant.catalog()}
    assert emitted == catalog


def test_deterministic_for_a_seed():
    a, b = DamPlant("demo-hes", T0, seed=7), DamPlant("demo-hes", T0, seed=7)
    for k in range(50):
        at = T0 + timedelta(minutes=k)
        assert [x.value for x in a.step(at, 60.0)] == [x.value for x in b.step(at, 60.0)]

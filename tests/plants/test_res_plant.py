"""Farm-level behaviour of the wind farm: site wind, long repairs, the plant meter, and the
output statistics of the reference farm (EPİAŞ 2019-2024).

Calibration targets: plants/res/calibration.py, PLANT_OUTPUT_TARGETS.
"""

import random
import statistics
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import pytest

from plants.res import ResPlant
from plants.res import calibration as c
from plants.res.wind import SiteWind, day_factor

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def value(samples, equipment, signal):
    return next(s.value for s in samples if s.equipment_id == equipment and s.signal == signal)


@pytest.fixture(scope="module")
def two_years():
    """Two years at 30-minute steps, as hourly means like EPİAŞ publishes them.

    Twelve turbines make the farm slow to simulate, so the test uses a coarser step than the
    calibration run (10 minutes, six years, see plants/res/calibration.py); the
    noise processes rescale with the step, and the tolerances below cover the difference.
    """
    plant = ResPlant.preset("res-a", T0, seed=2)
    rows, hour = [], []
    for k in range(2 * 8760 * 2):
        at = T0 + timedelta(minutes=30 * k)
        s = plant.step(at, 1800)
        turbines = sum(value(s, f"wtg-{n}", "active_power") for n in range(1, 13))
        hour.append((value(s, "meter-1", "active_power"), turbines))
        if len(hour) == 2:
            rows.append(
                {
                    "at": at.replace(minute=0),
                    "meter": statistics.fmean(h[0] for h in hour),
                    "turbines": statistics.fmean(h[1] for h in hour),
                }
            )
            hour = []
    return plant, rows


def test_wind_is_deterministic_and_follows_the_months():
    a, b = SiteWind(random.Random(1)), SiteWind(random.Random(1))
    steps = [T0 + timedelta(hours=h) for h in range(3 * 365 * 24)]
    speeds = [a.step(t, 3600)[0] for t in steps]
    assert speeds[:500] == [b.step(t, 3600)[0] for t in steps[:500]]
    by_month = defaultdict(list)
    for t, v in zip(steps, speeds, strict=True):
        by_month[t.month].append(v)
    for m in range(1, 13):
        assert statistics.fmean(by_month[m]) == pytest.approx(c.WIND_MONTHLY_MEAN[m - 1], rel=0.25), m
    # The etesian July is steadier than the rest of the year.
    cv = {m: statistics.stdev(v) / statistics.fmean(v) for m, v in by_month.items()}
    assert cv[7] < statistics.fmean(cv[m] for m in (1, 4, 10))


def test_summer_wind_is_strongest_at_dawn_and_weakest_at_noon():
    dawn = datetime(2026, 7, 15, 3, 30, tzinfo=UTC)  # 06:30 local
    noon = datetime(2026, 7, 15, 9, 0, tzinfo=UTC)  # 12:00 local
    assert day_factor(dawn) > 1.05 > 0.9 > day_factor(noon)
    winter = [day_factor(datetime(2026, 1, 15, h, tzinfo=UTC)) for h in range(24)]
    assert max(winter) - min(winter) < 0.06


def test_a_long_repair_stops_one_turbine_for_days():
    plant = ResPlant.preset("res-a", T0, seed=9)
    plant.next_grid_loss = T0 + timedelta(days=365)
    for t in plant.turbines:
        t.next_stop = t.next_repair = T0 + timedelta(days=365)
    plant.turbines[4].next_repair = T0
    states = defaultdict(list)
    for k in range(6 * 24 * 3):  # three days
        for s in plant.step(T0 + timedelta(minutes=10 * k), 600):
            if s.signal == "unit_state":
                states[s.equipment_id].append(s.value)
    if plant.turbines[4].repair_until - T0 < timedelta(days=3):
        pytest.skip("drawn repair shorter than the window")
    assert set(states["wtg-5"]) == {c.UNIT_STATE["stopped"]}
    assert all(c.UNIT_STATE["stopped"] not in states[f"wtg-{n}"] for n in (1, 2, 3, 4, 6))


def test_meter_is_the_turbines_less_the_collection_loss(two_years):
    _, rows = two_years
    for r in rows[:2000]:
        assert r["meter"] == pytest.approx(r["turbines"] * (1 - c.ELECTRICAL_LOSS), rel=0.01, abs=0.01)


SEASONS = {"winter": (12, 1, 2), "spring": (3, 4, 5), "summer": (6, 7, 8), "autumn": (9, 10, 11)}


def test_output_reproduces_the_reference_farm(two_years):
    plant, rows = two_years
    t = c.PLANT_OUTPUT_TARGETS
    out = [r["meter"] for r in rows]
    by_month = defaultdict(list)
    for r in rows:
        by_month[r["at"].month].append(r["meter"])
    monthly = {m: statistics.fmean(by_month[m]) for m in range(1, 13)}
    target = dict(zip(range(1, 13), t["monthly_mean_mw"], strict=True))
    for name, months in SEASONS.items():
        sim = statistics.fmean(monthly[m] for m in months)
        ref = statistics.fmean(target[m] for m in months)
        assert sim == pytest.approx(ref, rel=0.25), name
    cf = statistics.fmean(out) / plant.capacity_mw
    lo, hi = t["capacity_factor"]
    assert lo - 0.05 <= cf <= hi + 0.05
    zero = sum(1 for v in out if v <= 0.05) / len(out)
    assert zero == pytest.approx(t["share_zero"], abs=0.06)
    low = sum(1 for v in out if v < 0.1 * plant.capacity_mw) / len(out)
    assert low == pytest.approx(t["histogram_pct"][0] / 100, abs=0.07)
    for lag in (1, 6, 24):
        ac = statistics.correlation(out[:-lag], out[lag:])
        assert ac == pytest.approx(t["autocorrelation"][lag], abs=0.07), lag
    assert max(out) <= 24.1


def test_capacity_matches_the_reference_size():
    plant = ResPlant.preset("res-a", T0)
    assert plant.capacity_mw == pytest.approx(24.0)
    assert len(plant.turbines) == c.TURBINES

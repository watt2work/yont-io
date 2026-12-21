"""Natural conditions at the HES: weather, catchment and river answer each other physically.

The plant-level output statistics are checked in test_hes_plant.py.
"""

import random
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from plants.core.weather import RecordedWeather, Weather, monthly
from plants.hes import HesPlant
from plants.hes import calibration as c
from plants.hes.hydrology import CLIMATE, River, recorded_weather

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def test_monthly_table_interpolates_between_mid_months():
    table = tuple(float(m) for m in range(12))
    assert monthly(15.5, table) == pytest.approx(0.0)
    assert monthly(15.5 + 30.44 * 6, table) == pytest.approx(6.0)
    assert 0.0 < monthly(5.0, table) < 11.0  # early January blends December and January


def test_precipitation_matches_the_climate_tables():
    weather = Weather(CLIMATE, random.Random(3))
    ts, totals, years = T0.timestamp(), defaultdict(float), 20
    for _ in range(int(years * 365.25 * 24)):
        ts += 3600
        _, rain = weather.step(ts, 3600)
        totals[time.gmtime(ts - 1).tm_mon] += rain
    expected = CLIMATE.monthly_precipitation()
    assert sum(totals.values()) / years == pytest.approx(sum(expected), rel=0.1)
    # Each season gets its share: the record has rain the year round, no dry summer.
    for months in ((12, 1, 2), (3, 4, 5), (6, 7, 8), (9, 10, 11)):
        got = sum(totals[m] for m in months) / years
        assert got == pytest.approx(sum(expected[m - 1] for m in months), rel=0.15), months


def test_nature_does_not_depend_on_the_plant_step():
    fine, coarse = River(random.Random(4)), River(random.Random(4))
    at = T0
    for k in range(6 * 24 * 20):  # twenty days
        at = T0 + timedelta(minutes=10 * k)
        for j in range(10):
            fine.step(at + timedelta(minutes=j), 60)
        coarse_flow = coarse.step(at + timedelta(minutes=9), 600)
        assert fine.conditions.river_flow == pytest.approx(coarse_flow)
        assert fine.conditions.air_temperature == pytest.approx(coarse.conditions.air_temperature)


def _pair(start: datetime, seed: int = 5) -> tuple[River, River]:
    a, b = River(random.Random(seed)), River(random.Random(seed))
    a.step(start, 0.0)
    b.step(start, 0.0)
    return a, b


def _run(river: River, start: datetime, hours: float) -> list[float]:
    return [river.step(start + timedelta(minutes=15 * k), 900) for k in range(1, int(4 * hours) + 1)]


def test_a_storm_raises_the_river_within_hours_and_it_recedes():
    start = datetime(2026, 10, 10, tzinfo=UTC)
    calm, stormy = _pair(start)
    ts = start.timestamp()
    stormy.weather.storms.append([ts + 12 * 3600, 6.0, ts])  # 12 h at 6 mm/h on the catchment
    base, flood = _run(calm, start, 96), _run(stormy, start, 96)
    rise = [f - b for f, b in zip(flood, base, strict=True)]
    peak = max(range(len(rise)), key=rise.__getitem__)
    assert rise[peak] > 10.0  # m³/s
    assert 8 <= peak / 4 <= 30  # peaks after the rain, within a day
    assert rise[-1] < 0.5 * rise[peak]  # receding after three days


def test_a_spring_warm_spell_melts_snow_and_raises_the_river():
    start = datetime(2026, 4, 5, tzinfo=UTC)
    cool, warm = _pair(start, seed=6)
    assert cool.conditions.snow > 50.0  # mm of snow left on the catchment in early April
    warm.weather.anomaly.value += 6.0  # a warm air mass arrives; it fades over days
    base, melt = _run(cool, start, 72), _run(warm, start, 72)
    assert statistics.fmean(melt[-96:]) > 1.15 * statistics.fmean(base[-96:])
    assert warm.conditions.snow < cool.conditions.snow


def test_plant_reports_natural_conditions_consistently():
    plant = HesPlant.preset("hes-a", T0, seed=2)
    rows = defaultdict(lambda: defaultdict(list))
    for k in range(365 * 24):
        at = T0 + timedelta(hours=k)
        for s in plant.step(at, 3600):
            if s.equipment_id in ("ambient-1", "intake-1"):
                rows[at.month][s.signal].append(s.value)

    def mean(month, signal):
        return statistics.fmean(rows[month][signal])

    # Snow-fed river: colder in the melt season than in late summer, never frozen solid.
    assert mean(5, "water_temperature") + 3.0 < mean(8, "water_temperature")
    assert min(min(rows[m]["water_temperature"]) for m in rows) >= 0.0
    # Outdoor air follows the record's climate at the powerhouse (13.6 °C a year at the weir,
    # about 1 °C warmer 170 m lower); one year swings a month by a few degrees, not the year.
    outdoor = [v for m in rows for v in rows[m]["outdoor_air_temperature"]]
    assert statistics.fmean(outdoor) == pytest.approx(13.6 + 1.0, abs=1.5)
    assert mean(7, "outdoor_air_temperature") > mean(1, "outdoor_air_temperature") + 12.0
    # The hall stays inside the range the machine models were fitted on, and warmer than outside.
    hall = [v for m in rows for v in rows[m]["air_temperature"]]
    assert c.HALL_HEATING_SETPOINT - 1.5 < min(hall) and max(hall) < 34.0
    assert mean(1, "air_temperature") > mean(1, "outdoor_air_temperature") + 3.0
    # It rains on some hours, not most.
    rain = [v for m in rows for v in rows[m]["precipitation"]]
    assert 0.05 < sum(1 for v in rain if v > 0.1) / len(rain) < 0.4


def _record(path, hours: int, rain_every: int = 50):
    lines = ["time,weir_t,basin_p"]
    for k in range(hours):
        at = datetime(2020, 1, 1, tzinfo=UTC) + timedelta(hours=k)
        lines.append(f"{at:%Y-%m-%dT%H:%M},{(k % 24) / 2:.2f},{2.0 if k % rain_every == 0 else 0.0}")
    path.write_text("\n".join(lines) + "\n")
    return path


def test_recorded_weather_replays_the_record_on_any_step(tmp_path):
    w = RecordedWeather(_record(tmp_path / "w.csv", 365 * 24 + 30))
    t0 = datetime(2020, 1, 1, tzinfo=UTC).timestamp()
    assert w.step(t0 + 5 * 3600 + 1800, 900)[0] == pytest.approx(2.75)  # between 2.5 and 3.0
    # Precipitation is conserved whatever the step: the year's total equals the record's.
    for dt in (60.0, 900.0, 3600.0):
        ts, total = t0, 0.0
        while ts < t0 + 365 * 86400:
            ts += dt
            total += w.step(ts, dt)[1] * dt / 3600
        assert total == pytest.approx(2.0 * 175)  # stamps 1..8760 that are multiples of 50
    # Outside the record it loops by whole years.
    assert w.step(t0 - 365 * 86400 + 7 * 3600, 900) == w.step(t0 + 7 * 3600, 900)


def test_plant_runs_on_recorded_weather(tmp_path):
    record = recorded_weather(_record(tmp_path / "w.csv", 365 * 24 + 30, rain_every=7))
    plant = HesPlant.preset("hes-a", datetime(2020, 6, 1, tzinfo=UTC), seed=1, weather=record)
    for k in range(48):
        plant.step(datetime(2020, 6, 1, tzinfo=UTC) + timedelta(hours=k + 1), 3600)
    # Hour 3696 of the record (1 June + 48 h) is a rain hour at midnight.
    conditions = plant.river.conditions
    assert conditions.precipitation == pytest.approx(2.0 * c.RECORD_PRECIPITATION_SCALE)
    assert conditions.air_temperature == pytest.approx(0.0)
    assert conditions.river_flow > 0


RECORD = Path(__file__).resolve().parents[2] / ".local" / "plants" / "weather" / "hes-a.csv"


@pytest.mark.skipif(
    not RECORD.exists(), reason="real weather record not downloaded (hes_weather_download.py)"
)
def test_real_weather_gives_the_reference_plant_month_by_month():
    """Open-Meteo 2018-2025 on the catchment: the river turned into output (1.40 MW per m³/s above
    the environmental flow, as the plant does) matches the EPİAŞ monthly means of the same years."""
    river = River(random.Random(1), weather=recorded_weather(RECORD))
    by_month = defaultdict(list)
    at = datetime(2019, 1, 1, tzinfo=UTC)
    for _ in range(7 * 8760):
        at += timedelta(hours=1)
        q = river.step(at, 3600)
        by_month[(at + timedelta(hours=2)).month].append(min(26.2, max(0.0, (q - 2.8) * 1.40)))
    for m, target in enumerate(c.PLANT_OUTPUT_TARGETS["monthly_mean_mw"], start=1):
        assert statistics.fmean(by_month[m]) == pytest.approx(target, abs=2.0), m

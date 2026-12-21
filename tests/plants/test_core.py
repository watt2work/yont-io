import random
import statistics
from datetime import UTC, datetime, timedelta

import pytest

from plants.core import AR1, Ambient, DataGap, Degradation, Sample, SensorDrift, StuckSensor, run
from plants.core.samples import utc

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def test_ar1_keeps_its_standard_deviation_and_memory():
    noise = AR1(random.Random(3), sigma=0.3, phi_ref=0.83)
    values = [noise.step(600) for _ in range(40_000)]
    assert statistics.pstdev(values) == pytest.approx(0.3, rel=0.05)
    lag1 = statistics.correlation(values[:-1], values[1:])
    assert lag1 == pytest.approx(0.83, abs=0.02)


def test_ar1_memory_scales_with_step():
    """Ten one-minute steps must forget as much as one ten-minute step."""
    noise = AR1(random.Random(4), sigma=1.0, phi_ref=0.5)
    values = [noise.step(60) for _ in range(60_000)][::10]
    lag1 = statistics.correlation(values[:-1], values[1:])
    assert lag1 == pytest.approx(0.5, abs=0.03)


def test_ambient_reproduces_reference_monthly_means():
    ambient = Ambient(random.Random(0))
    reference = {4: 18.1, 7: 28.2, 10: 16.4, 11: 12.7}
    for month, expected in reference.items():
        hours = [
            ambient.expected(datetime(2026, month, 1, tzinfo=UTC) + timedelta(hours=h))
            for h in range(24 * 28)
        ]
        assert statistics.fmean(hours) == pytest.approx(expected, abs=3.0), month


def test_utc_requires_zone():
    with pytest.raises(ValueError):
        utc("2026-01-01T00:00:00")
    assert utc("2026-01-01T03:00:00+03:00") == T0


class Flat:
    """A plant that reports a constant 10.0 on two channels."""

    site_id = "test"

    def step(self, at, dt):
        return [Sample("test", "eq-1", "x", at, 10.0, "u"), Sample("test", "eq-2", "x", at, 10.0, "u")]


def collect(scenarios, hours=10):
    return list(run(Flat(), T0, T0 + timedelta(hours=hours), timedelta(minutes=10), scenarios))


def in_window(sample, start, end):
    return start <= sample.source_time < end


def test_data_gap_drops_samples_but_only_inside_its_window():
    gap = DataGap(T0 + timedelta(hours=2), timedelta(hours=1), equipment_id="eq-1")
    samples = collect([gap])
    inside = [s for s in samples if in_window(s, gap.start, gap.end)]
    assert {s.equipment_id for s in inside} == {"eq-2"}
    assert len(samples) == 2 * 60 - 6


def test_stuck_sensor_holds_first_value():
    noisy_start = T0 + timedelta(hours=1)
    drift = SensorDrift("eq-1", "x", T0, timedelta(hours=10), rate_per_day=24.0)  # +1 per hour
    stuck = StuckSensor("eq-1", "x", noisy_start, timedelta(hours=2))
    samples = [s for s in collect([drift, stuck]) if s.equipment_id == "eq-1"]
    held = {s.value for s in samples if in_window(s, stuck.start, stuck.end)}
    assert len(held) == 1 and held.pop() == pytest.approx(11.0)
    after = next(s for s in samples if s.source_time == stuck.end)
    assert after.value == pytest.approx(13.0)


def test_degradation_ramps_then_holds_and_labels_true_onset():
    fault = Degradation(
        "eq-1", T0 + timedelta(hours=2), ramp=timedelta(hours=4), effects={"x": 3.0}, hold=timedelta(hours=2)
    )
    samples = {s.source_time: s.value for s in collect([fault]) if s.equipment_id == "eq-1"}
    assert samples[T0 + timedelta(hours=1)] == 10.0
    assert samples[T0 + timedelta(hours=4)] == pytest.approx(11.5)
    assert samples[T0 + timedelta(hours=7)] == pytest.approx(13.0)
    assert samples[T0 + timedelta(hours=9)] == 10.0
    label = fault.label()
    assert label["kind"] == "equipment_degradation"
    assert label["start"] == (T0 + timedelta(hours=2)).isoformat()
    assert label["end"] == (T0 + timedelta(hours=8)).isoformat()


def test_yont_io_message_matches_fixture_shape():
    message = Sample("hes-a", "generator-1", "bearing_temperature", T0, 61.23456, "°C").to_yont_io(
        "sim", "sim-hes-a-seed1"
    )
    assert set(message) == {
        "site_id",
        "source",
        "equipment_id",
        "signal",
        "epoch",
        "record_id",
        "revision",
        "source_time",
        "value",
        "unit",
        "quality",
    }
    assert message["source_time"] == "2026-01-01T00:00:00+00:00"
    assert message["value"] == 61.2346
    assert message["quality"] == "good"

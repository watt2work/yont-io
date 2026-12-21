"""Fault and data-quality scenarios with ground-truth labels.

A scenario edits or drops simulated samples inside its time window and reports a label that
says exactly what was injected and when. Labels are the answer key for evaluating rules,
models and agents; they never travel with the telemetry.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from .samples import Sample


class Scenario:
    kind = "scenario"
    start: datetime
    duration: timedelta

    @property
    def end(self) -> datetime:
        return self.start + self.duration

    def active(self, at: datetime) -> bool:
        return self.start <= at < self.end

    def apply(self, sample: Sample) -> Sample | None:
        raise NotImplementedError

    def label(self) -> dict:
        return {"kind": self.kind, "start": self.start.isoformat(), "end": self.end.isoformat()}


@dataclass
class SensorDrift(Scenario):
    """A sensor reading drifts linearly away from the true value; the process is unchanged."""

    equipment_id: str
    signal: str
    start: datetime
    duration: timedelta
    rate_per_day: float
    kind = "sensor_drift"

    def apply(self, sample):
        if (
            sample.equipment_id != self.equipment_id
            or sample.signal != self.signal
            or not self.active(sample.source_time)
        ):
            return sample
        if sample.value is None:
            return sample
        days = (sample.source_time - self.start).total_seconds() / 86400
        return replace(sample, value=sample.value + self.rate_per_day * days)

    def label(self):
        return super().label() | {
            "equipment_id": self.equipment_id,
            "signal": self.signal,
            "rate_per_day": self.rate_per_day,
        }


@dataclass
class StuckSensor(Scenario):
    """A channel repeats its last value with advancing timestamps and still reports good quality.

    This is the frozen-vibration behaviour seen in the ABB reference data (67 freezes of an hour
    or more, median 3.5 h, longest 50.7 h in 2015).
    """

    equipment_id: str
    signal: str
    start: datetime
    duration: timedelta
    kind = "sensor_stuck"
    _held: float | None = field(default=None, init=False, repr=False)

    def apply(self, sample):
        if (
            sample.equipment_id != self.equipment_id
            or sample.signal != self.signal
            or not self.active(sample.source_time)
        ):
            return sample
        if self._held is None:
            self._held = sample.value
        return replace(sample, value=self._held)

    def label(self):
        return super().label() | {"equipment_id": self.equipment_id, "signal": self.signal}


@dataclass
class DataGap(Scenario):
    """No samples arrive, for one equipment or (equipment_id=None) the whole site."""

    start: datetime
    duration: timedelta
    equipment_id: str | None = None
    kind = "data_gap"

    def apply(self, sample):
        if self.active(sample.source_time) and self.equipment_id in (None, sample.equipment_id):
            return None
        return sample

    def label(self):
        return super().label() | {"equipment_id": self.equipment_id}


@dataclass
class Degradation(Scenario):
    """A developing equipment fault: offsets grow linearly over `ramp`, then hold until `end`.

    `effects` maps signal name to its full offset, e.g. {"bearing_temperature": 3.0,
    "bearing_vibration": 0.6}. Offsets of one to three times the normal residual (1.5 °C and
    0.3 mm/s for the reference unit) make a realistic, non-trivial detection task. The label's
    `start` is the true onset: an early warning is any alert after it and before `end`.
    """

    equipment_id: str
    start: datetime
    ramp: timedelta
    effects: dict[str, float]
    hold: timedelta = timedelta(0)
    kind = "equipment_degradation"

    @property
    def duration(self) -> timedelta:  # type: ignore[override]
        return self.ramp + self.hold

    def apply(self, sample):
        if (
            sample.equipment_id != self.equipment_id
            or sample.signal not in self.effects
            or not self.active(sample.source_time)
        ):
            return sample
        if sample.value is None:
            return sample
        progress = min(1.0, (sample.source_time - self.start) / self.ramp) if self.ramp else 1.0
        return replace(sample, value=sample.value + progress * self.effects[sample.signal])

    def label(self):
        return super().label() | {
            "equipment_id": self.equipment_id,
            "effects": dict(self.effects),
            "ramp_hours": self.ramp.total_seconds() / 3600,
        }

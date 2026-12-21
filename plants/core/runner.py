"""The simulation loop shared by every plant type."""

from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta
from typing import Protocol

from .samples import Sample
from .scenarios import Scenario


class Plant(Protocol):
    site_id: str

    def step(self, at: datetime, dt: float) -> list[Sample]:
        """Advance the physical state by `dt` seconds and return the true readings at `at`."""


def run(
    plant: Plant,
    start: datetime,
    end: datetime,
    step: timedelta,
    scenarios: Iterable[Scenario] = (),
) -> Iterator[Sample]:
    """Yield observed samples from `start` (inclusive) to `end` (exclusive).

    The plant advances every step even while a scenario drops its samples, so physics stays
    continuous across data gaps, exactly as a real unit keeps running when its link is down.
    """
    if step.total_seconds() <= 0 or end <= start:
        raise ValueError("step must be positive and end after start")
    scenarios = list(scenarios)
    dt = step.total_seconds()
    at = start
    while at < end:
        for sample in plant.step(at, dt):
            for scenario in scenarios:
                sample = scenario.apply(sample)
                if sample is None:
                    break
            if sample is not None:
                yield sample
        at += step

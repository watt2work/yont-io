"""Every reading the battery plant reports carries a unit the ingest API accepts (1 to 64 characters)."""

from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "ops/demo"
CYCLE = 1800


@pytest.fixture
def storage(monkeypatch):
    monkeypatch.syspath_prepend(str(DEMO))
    import storage

    return storage


def test_every_reading_has_a_unit_the_ingest_accepts(storage):
    schedule_ticks = range(0, len(storage.SCHEDULE) * CYCLE, CYCLE // 6)
    daily_ticks = [storage.DAILY_START + day * storage.DAY for day in (0, 1, 30, 400, 1000)]
    readings = []
    for block in range(1, 5):
        for tick in [*schedule_ticks, *daily_ticks]:
            readings += storage.block_readings(block, tick) + storage.daily_readings(block, tick)
    assert {signal for signal, _, _ in readings} >= {"smoke", "max_module_location"}
    assert any(signal.startswith("failed_modules_") for signal, _, _ in readings)
    for signal, _, unit in readings:
        assert isinstance(unit, str) and 1 <= len(unit) <= 64, signal

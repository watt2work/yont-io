"""Yeşilırmak HES simulator behind the fleet demo's per-tick readings.

The fleet demo asks for readings tick by tick (5 s), backfilling up to half an hour after a
restart. The plant model (plants/hes/dam.py) carries state (catchment, reservoir, machine
temperatures), so it is anchored at the start of the previous UTC day and stepped at 5 s up to
the tick asked for: the same tick gives the same values after a restart on the same day.

Readings on generator-1: the nine yont.io hydro reference channels from the plant physics, and the
plant's other signals under EXTRA names. Weather: generated from the Kelkit climate; a real
record can be replayed, shifted by whole 52-week blocks, with YONT_IO_YESILIRMAK_WEATHER=path.csv.
"""

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from plants.hes.dam import YONT_IO_SIGNALS, DamPlant  # noqa: E402
from plants.hes.yesilirmak import K  # noqa: E402

SITE = "demo-hes"
PERIOD = 5
SEED = 1
# Further plant signals on generator-1: name -> (equipment, signal) in the plant model.
EXTRA = {
    "unit_state": ("generator-1", "unit_state"),
    "stator_temperature": ("generator-1", "stator_temperature"),
    "bearing_vibration": ("generator-1", "bearing_vibration"),
    "reservoir_inflow": ("reservoir-1", "inflow"),
    "reservoir_volume": ("reservoir-1", "volume"),
    "river_water_temperature": ("reservoir-1", "water_temperature"),
    "environmental_flow": ("outlet-1", "environmental_flow"),
    "spillway_gate_1_opening": ("spillway-1", "gate_1_opening"),
    "spillway_gate_2_opening": ("spillway-1", "gate_2_opening"),
    "spillway_gate_3_opening": ("spillway-1", "gate_3_opening"),
    "rack_differential": ("intake-1", "rack_differential"),
    "cooling_water_temperature": ("cooling-1", "water_temperature"),
    "powerhouse_air_temperature": ("ambient-1", "air_temperature"),
    "outdoor_air_temperature": ("ambient-1", "outdoor_air_temperature"),
    "precipitation": ("ambient-1", "precipitation"),
    "plant_meter_power": ("meter-1", "active_power"),
}
SIGNALS = {**YONT_IO_SIGNALS, **EXTRA}
WEEKS_52 = 52 * 7 * 86400


class ShiftedWeather:
    """A recorded weather replayed with its dates moved back by whole 52-week blocks."""

    def __init__(self, record, last: float):
        self.record = record
        self.last = last

    def step(self, ts: float, dt: float):
        while ts > self.last:
            ts -= WEEKS_52
        return self.record.step(ts, dt)


def _weather():
    path = os.environ.get("YONT_IO_YESILIRMAK_WEATHER")
    if not path or not Path(path).is_file():
        return None
    from plants.hes.hydrology import recorded_weather

    record = recorded_weather(path, K)
    with open(path) as fh:
        last_line = fh.readlines()[-1]
    last = datetime.fromisoformat(last_line.split(",")[0] + "+00:00").timestamp()
    return ShiftedWeather(record, last - 86400)


class LivePlant:
    def __init__(self):
        self.plant: DamPlant | None = None
        self.at: datetime | None = None
        self.frames: dict[int, dict] = {}

    def _start(self, tick: int):
        anchor = datetime.fromtimestamp(tick, UTC).replace(hour=0, minute=0, second=0) - timedelta(days=1)
        self.plant = DamPlant(SITE, anchor, seed=SEED, weather=_weather())
        self.at = anchor
        self.frames = {}

    def readings(self, tick: int) -> list[tuple[str, float, str]]:
        """(signal, value, unit) on generator-1 at UNIX second `tick` (a multiple of 5)."""
        if self.plant is None or tick < int(self.at.timestamp()) - 3600 and tick not in self.frames:
            self._start(tick)
        target = datetime.fromtimestamp(tick, UTC)
        while self.at < target:
            self.at += timedelta(seconds=PERIOD)
            samples = self.plant.step(self.at, PERIOD)
            by_key = {(s.equipment_id, s.signal): s for s in samples}
            frame = {name: (by_key[key].value, by_key[key].unit) for name, key in SIGNALS.items()}
            self.frames[int(self.at.timestamp())] = frame
            if len(self.frames) > 1200:  # keep ~100 minutes
                del self.frames[min(self.frames)]
        frame = self.frames.get(tick)
        if frame is None:  # older than the kept frames: start again from that day
            self._start(tick)
            return self.readings(tick)
        return [(name, value, unit) for name, (value, unit) in frame.items()]


LIVE = LivePlant()

"""Gediz JES simulator behind the fleet demo's per-tick readings.

The fleet demo asks for readings tick by tick (5 s), backfilling up to half an hour after a
restart. The plant model (plants/jes/model.py) carries state (wells, condenser lag, machine
temperatures), so it is anchored at the start of the previous UTC day and stepped at 5 s up to
the tick asked for: the same tick gives the same values after a restart on the same day.

yont.io has no geothermal signal contract, so every plant signal is published on generator-1 under
the names in SIGNALS: generator power and temperatures, the three production wells, the brine
loop, both ORC levels with their air-cooled condensers, and the plant meter. Wells, turbines and
condensers are not fleet units: the fleet runner rates every non-battery unit as a generator.
The weather is generated from the Alaşehir climate (plants/jes/calibration.py).
"""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from plants.sites import make_plant  # noqa: E402

SITE = "demo-jes"
MODEL_SITE = "jes"  # the plant preset in plants/sites.py
PERIOD = 5
SEED = 1
KEEP = 1200  # frames, ~100 minutes at 5 s
# Signal on generator-1 -> (equipment, signal) in the plant model.
SIGNALS = {
    "active_power": ("generator-1", "active_power"),
    "unit_state": ("generator-1", "unit_state"),
    "stator_temperature": ("generator-1", "stator_temperature"),
    "bearing_temperature": ("generator-1", "bearing_temperature"),
    "plant_meter_power": ("meter-1", "active_power"),
    "auxiliary_power": ("meter-1", "auxiliary_power"),
    "outdoor_air_temperature": ("ambient-1", "air_temperature"),
    **{
        f"well_{n}_{name}": (f"well-{n}", signal)
        for n in (1, 2, 3)
        for name, signal in (
            ("state", "unit_state"),
            ("flow", "flow"),
            ("wellhead_pressure", "wellhead_pressure"),
            ("wellhead_temperature", "wellhead_temperature"),
            ("inhibitor_dosing", "inhibitor_dosing"),
        )
    },
    "brine_supply_flow": ("brine-1", "supply_flow"),
    "brine_supply_temperature": ("brine-1", "supply_temperature"),
    "brine_supply_pressure": ("brine-1", "supply_pressure"),
    "exchanger_differential_pressure": ("brine-1", "exchanger_differential_pressure"),
    "reinjection_temperature": ("brine-1", "reinjection_temperature"),
    **{
        f"turbine_{n}_{signal}": (f"turbine-{n}", signal)
        for n in (1, 2)
        for signal in ("inlet_pressure", "inlet_temperature", "working_fluid_flow")
    },
    **{
        f"condenser_{n}_{signal}": (f"condenser-{n}", signal)
        for n in (1, 2)
        for signal in ("condensing_pressure", "condensate_temperature", "fan_speed", "fans_running")
    },
}


class LivePlant:
    def __init__(self):
        self.plant = None
        self.at: datetime | None = None
        self.frames: dict[int, dict] = {}

    def _start(self, tick: int):
        anchor = datetime.fromtimestamp(tick, UTC).replace(hour=0, minute=0, second=0) - timedelta(days=1)
        self.plant = make_plant(MODEL_SITE, anchor, seed=SEED)
        self.at = anchor
        self.frames = {}

    def readings(self, tick: int) -> list[tuple[str, float, str]]:
        """(signal, value, unit) on generator-1 at UNIX second `tick` (a multiple of 5)."""
        if self.plant is None or (tick < int(self.at.timestamp()) - 3600 and tick not in self.frames):
            self._start(tick)
        target = datetime.fromtimestamp(tick, UTC)
        while self.at < target:
            self.at += timedelta(seconds=PERIOD)
            by_key = {(s.equipment_id, s.signal): s for s in self.plant.step(self.at, PERIOD)}
            self.frames[int(self.at.timestamp())] = {
                name: (by_key[key].value, by_key[key].unit)
                for name, key in SIGNALS.items()
                if key in by_key and by_key[key].value is not None
            }
            if len(self.frames) > KEEP:
                del self.frames[min(self.frames)]
        frame = self.frames.get(tick)
        if frame is None:  # older than the kept frames: start again from that day
            self._start(tick)
            return self.readings(tick)
        return [(name, value, unit) for name, (value, unit) in frame.items()]


LIVE = LivePlant()

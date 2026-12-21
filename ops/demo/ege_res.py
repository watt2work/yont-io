"""Ege RES simulator behind the fleet demo's per-tick readings.

The fleet demo asks for readings tick by tick (5 s), backfilling up to half an hour after a
restart. The wind-farm model (plants/res/model.py: twelve 2.0 MW turbines, EPİAŞ-calibrated
wind, Kelmarsh-calibrated machines) carries state, so it is anchored at the start of the previous
UTC day and stepped at 5 s up to the tick asked for: the same tick gives the same values after a
restart on the same day.

Fleet unit `generator-N` is turbine `wtg-N`. Each gets yont.io's eleven wind reference channels
(web/src/plants/wind/reference.json) and the model's other signals under EXTRA names;
generator-1 also carries the site's air temperature and plant meter.

Three reference channels are not in the calibrated model. They are derived here, ASSUMPTIONS:
- main_bearing_temperature: first-order lag (90 min) to yont.io's training line
  (idle + gain x load) plus the air temperature's offset from 15 °C;
- gearbox_oil_pressure: yont.io's training line, idle pressure when the rotor is below 6 rpm;
- bearing_vibration (mm/s): the drivetrain acceleration (mm/s²) as a velocity at 16 Hz.
"""

import json
import math
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from plants.res.model import ResPlant  # noqa: E402

SITE = "demo-res"
MODEL_SITE = "res-a"  # the preset's layout and calibration
PERIOD = 5
SEED = 1
GEAR_RATIO = 112.8  # V90-2.0 gearbox, plants/res/nacelle.py
VIBRATION_HZ = 16.0  # ASSUMPTION: see the module docstring
BEARING_TAU_S = 90 * 60
TRAINING = json.loads((ROOT / "web/src/plants/wind/reference.json").read_text())["training"]

REFERENCE_SIGNALS = (
    "active_power",
    "wind_speed",
    "rotor_speed",
    "blade_pitch",
    "yaw_error",
    "bearing_vibration",
    "main_bearing_temperature",
    "gearbox_oil_temperature",
    "gearbox_oil_pressure",
    "generator_temperature",
    "generator_speed",
)
# Further model signals on every turbine: name -> model signal.
EXTRA = {
    "unit_state": "unit_state",
    "wind_direction": "wind_direction",
    "nacelle_position": "nacelle_position",
    "generator_bearing_temperature": "generator_bearing_temperature",
    "drivetrain_acceleration": "drivetrain_acceleration",
}
# Site signals, on generator-1 only: name -> (model equipment, signal).
SITE_EXTRA = {
    "outdoor_air_temperature": ("ambient-1", "air_temperature"),
    "plant_meter_power": ("meter-1", "active_power"),
}
UNITS = {
    "active_power": "MW",
    "wind_speed": "m/s",
    "rotor_speed": "rpm",
    "blade_pitch": "°",
    "yaw_error": "°",
    "bearing_vibration": "mm/s",
    "main_bearing_temperature": "°C",
    "gearbox_oil_temperature": "°C",
    "gearbox_oil_pressure": "bar",
    "generator_temperature": "°C",
    "generator_speed": "rpm",
    "unit_state": "state",
    "wind_direction": "°",
    "nacelle_position": "°",
    "generator_bearing_temperature": "°C",
    "drivetrain_acceleration": "mm/s²",
    "outdoor_air_temperature": "°C",
    "plant_meter_power": "MW",
}


def signals(unit_id: str) -> list[str]:
    """Channels of one fleet unit, in a fixed order."""
    names = [*REFERENCE_SIGNALS, *EXTRA]
    return [*names, *SITE_EXTRA] if unit_id == "generator-1" else names


def _signed(angle: float) -> float:
    return (angle + 180.0) % 360.0 - 180.0


class LiveFarm:
    def __init__(self):
        self.plant: ResPlant | None = None
        self.at: datetime | None = None
        self.bearing: dict[str, float] = {}
        self.frames: dict[int, dict[str, list[tuple[str, float, str]]]] = {}

    def _start(self, tick: int):
        anchor = datetime.fromtimestamp(tick, UTC).replace(hour=0, minute=0, second=0) - timedelta(days=1)
        self.plant = ResPlant.preset(MODEL_SITE, anchor, seed=SEED)
        self.at = anchor
        self.bearing = {}
        self.frames = {}

    def _frame(self, samples) -> dict[str, list[tuple[str, float, str]]]:
        by_key = {(s.equipment_id, s.signal): s.value for s in samples}
        air = by_key[("ambient-1", "air_temperature")]
        frame = {}
        for turbine in self.plant.turbines:
            eq, unit = f"wtg-{turbine.number}", f"generator-{turbine.number}"
            v = {
                name: by_key[(eq, name)]
                for name in (
                    "active_power",
                    "wind_speed",
                    "rotor_speed",
                    "pitch_angle",
                    "wind_direction",
                    "nacelle_position",
                    "gearbox_oil_temperature",
                    "stator_temperature",
                    "generator_bearing_temperature",
                    "drivetrain_acceleration",
                    "unit_state",
                )
            }
            load = v["active_power"] / turbine.spec.rated_mw
            turning = v["rotor_speed"] > 6.0
            target = TRAINING["bearingTempIdle"] + TRAINING["bearingTempLoadGain"] * load + 0.3 * (air - 15.0)
            last = self.bearing.get(unit, target)
            self.bearing[unit] = last + (target - last) * (1.0 - math.exp(-PERIOD / BEARING_TAU_S))
            pressure = (
                TRAINING["oilPressureRunning"] + TRAINING["oilPressureLoadGain"] * load
                if turning
                else TRAINING["oilPressureIdle"]
            )
            values = {
                "active_power": v["active_power"],
                "wind_speed": v["wind_speed"],
                "rotor_speed": v["rotor_speed"],
                "blade_pitch": v["pitch_angle"],
                "yaw_error": _signed(v["wind_direction"] - v["nacelle_position"]),
                "bearing_vibration": v["drivetrain_acceleration"] / (2.0 * math.pi * VIBRATION_HZ),
                "main_bearing_temperature": self.bearing[unit],
                "gearbox_oil_temperature": v["gearbox_oil_temperature"],
                "gearbox_oil_pressure": pressure,
                "generator_temperature": v["stator_temperature"],
                "generator_speed": v["rotor_speed"] * GEAR_RATIO,
                **{name: v[source] for name, source in EXTRA.items()},
            }
            if unit == "generator-1":
                values.update({name: by_key[key] for name, key in SITE_EXTRA.items()})
            frame[unit] = [(name, values[name], UNITS[name]) for name in signals(unit)]
        return frame

    def readings(self, tick: int, unit_id: str) -> list[tuple[str, float, str]]:
        """(signal, value, unit) of fleet unit `unit_id` at UNIX second `tick` (a multiple of 5)."""
        if self.plant is None or tick < int(self.at.timestamp()) - 3600 and tick not in self.frames:
            self._start(tick)
        target = datetime.fromtimestamp(tick, UTC)
        while self.at < target:
            self.at += timedelta(seconds=PERIOD)
            self.frames[int(self.at.timestamp())] = self._frame(self.plant.step(self.at, PERIOD))
            if len(self.frames) > 1200:  # keep ~100 minutes
                del self.frames[min(self.frames)]
        frame = self.frames.get(tick)
        if frame is None:  # older than the kept frames: start again from that day
            self._start(tick)
            return self.readings(tick, unit_id)
        return frame[unit_id]


LIVE = LiveFarm()

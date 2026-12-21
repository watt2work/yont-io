"""Representative turbine channels accompanying the fleet's aggregate wind power meter."""
import json
import math
from pathlib import Path

REFERENCE = json.loads((Path(__file__).resolve().parents[2] / "web/src/plants/wind/reference.json").read_text())
SENSORS = REFERENCE["sensors"]
TRAINING = REFERENCE["training"]


def turbine_readings(load, phase):
    # Invert the reference curve so weather follows the existing, replay-stable MW series.
    cut_in, rated = REFERENCE["cutIn"], REFERENCE["ratedWind"]
    wind = (cut_in**3 + load * (rated**3 - cut_in**3)) ** (1 / 3) if load > 0 else 2.4 + .3 * math.sin(phase)
    speed = REFERENCE["minRPM"] + (REFERENCE["ratedRPM"] - REFERENCE["minRPM"]) * (wind - cut_in) / (rated - cut_in)
    rotor = speed if load > 0 else 0
    pressure = TRAINING["oilPressureRunning"] + TRAINING["oilPressureLoadGain"] * load if rotor else TRAINING["oilPressureIdle"]
    values = {
        "wind_speed": wind,
        "rotor_speed": rotor,
        "blade_pitch": 1.2 + .5 * math.sin(phase * 2) if load > 0 else 85,
        "yaw_error": 3.5 * math.sin(phase * 4 - .3),
        "bearing_vibration": .25 + 1.9 * load + .1 * math.sin(phase * 3) ** 2,
        "main_bearing_temperature": TRAINING["bearingTempIdle"] + TRAINING["bearingTempLoadGain"] * load + 1.2 * math.sin(phase - .55),
        "gearbox_oil_temperature": 41 + 19 * load + 2 * math.sin(phase - .4),
        "gearbox_oil_pressure": pressure,
        "generator_temperature": 46 + 29 * load + 2 * math.sin(phase - .6),
        "generator_speed": rotor * REFERENCE["gearboxRatio"],
    }
    return [(name, value, SENSORS[name]["unit"]) for name, value in values.items()]

"""Instrumentation for the demo combined-cycle unit, synchronised with its existing MW meter."""
import json
import math
from pathlib import Path

PROFILE = json.loads((Path(__file__).resolve().parents[2] / "web/src/plants/thermal/profile.json").read_text())


def process_readings(load, capacity, phase):
    air_delta = 4 * math.sin(phase - .6)
    weather = {
        "intake_air_temperature": air_delta,
        "compressor_discharge_temperature": 1.2 * air_delta,
        "cooling_water_inlet_temperature": .35 * air_delta,
        "cooling_water_outlet_temperature": .35 * air_delta,
        "condenser_pressure": .12 * air_delta,
    }
    for name, spec in PROFILE["sensors"].items():
        if name != "active_power":
            reference = (spec["offset"] + spec["gain"] * load) * (capacity if spec["perMW"] else 1)
            yield name, reference + weather.get(name, 0), spec["unit"]

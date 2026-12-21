"""Synthetic PV instrumentation sharing the Plants twin's signal and parameter catalogue."""
import json
import math
from pathlib import Path

REFERENCE = json.loads((Path(__file__).resolve().parents[2] / "web/src/plants/solar/reference.json").read_text())
INSTRUMENT = REFERENCE["inspection"]
BATTERY_SIGNALS = [s["signal"] for s in REFERENCE["sensors"].values() if s["equipment"] == "battery"]
PV_SIGNALS = ["active_power", *(s["signal"] for key, s in REFERENCE["sensors"].items()
                                if s["equipment"] == "pv" and key != "pv")]


def solar_readings(ac_mw, capacity_mw, phase):
    # Infer plane-of-array irradiance from the replay-stable AC meter and the
    # steady-state temperature/power model. This also gives zero irradiance at night.
    ambient = 21 + 7 * math.sin(phase - .65)
    dc = ac_mw / REFERENCE["inverterEfficiency"]
    coefficient = REFERENCE["temperatureCoefficient"]
    rise = REFERENCE["temperatureRise"]
    b = 1 + coefficient * (ambient - 25)
    c = 1000 * dc / (capacity_mw * REFERENCE["dcAcRatio"])
    poa = 2 * c / (b + math.sqrt(b * b + 4 * coefficient * rise * c))
    module = ambient + rise * poa
    bus_v = INSTRUMENT["stringVoltageV"] * (1 + INSTRUMENT["voltageCoefficient"] * (module - 25)) if dc > 0 else 0
    ratio_b = 1 - .03 * math.sin(phase) ** 2
    mean_a = (INSTRUMENT["stringCurrentA"] * dc / (capacity_mw * REFERENCE["dcAcRatio"])
              * INSTRUMENT["stringVoltageV"] / bus_v) if bus_v else 0
    string_a = 2 * mean_a / (1 + ratio_b)
    load = ac_mw / capacity_mw
    values = {"poa": poa, "ambient": ambient, "module": module, "dc": dc,
              "busV": bus_v, "stringA": string_a, "stringB": string_a * ratio_b,
              "sink": ambient + INSTRUMENT["sinkRiseC"] * load,
              "oil": ambient + INSTRUMENT["oilRiseC"] * load ** 2,
              "mv": 1000 * ac_mw / (math.sqrt(3) * INSTRUMENT["mvLineKV"] * INSTRUMENT["powerFactor"])}
    sensors = REFERENCE["sensors"]
    return [(sensors[key]["signal"], value, sensors[key]["unit"]) for key, value in values.items()]


def rack_reading(power_mw, rating_mw, phase):
    ambient = 21 + 7 * math.sin(phase - .65)
    rack = 21 + .18 * (ambient - 21) + INSTRUMENT["rackRiseC"] * (power_mw / rating_mw) ** 2
    sensor = REFERENCE["sensors"]["rack"]
    return sensor["signal"], rack, sensor["unit"]

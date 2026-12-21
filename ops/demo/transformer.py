"""Transformers replayed from the transformer twin's traces: Konya GES's inverter-station transformers and İç Anadolu
BESS's block transformers.

The twin (github.com/akyuzirem/transformer-twin, scripts/yont_io_export.py) simulates each transformer with the load
and weather of this fleet's day (the solar plant's power; a battery block's charge and discharge), healthy and with
each case (cooling degrading, the top-oil sensor drifting, the sensor freezing), and records the measurements with its
own results: hot spot and its interval, ageing, the cooling and sensor parameters it tracks, the evidence and its
verdict. One trace step is one fleet step (15 s here, 12 min in the simulation). This module only plays the traces,
each transformer shifted by whole days, so the history always holds every case. Regenerate the trace files with the
twin's script (`--saha ges` / `--saha bess`); do not edit them by hand.
"""
import json
from pathlib import Path

SITES = {
    "demo-ges": json.loads(Path(__file__).with_name("transformer_traces.json").read_text(encoding="utf-8")),
    "demo-bess": json.loads(Path(__file__).with_name("bess_transformer_traces.json").read_text(encoding="utf-8")),
}
TRACES = SITES["demo-ges"]
STEP = TRACES["stepS"]
LENGTH = len(TRACES["transformers"][0]["traces"][0])
SIGNALS = [(signal["name"], signal["unit"]) for signal in TRACES["signals"]]
# Every site's traces carry the same channels on the same step, so one transformer view reads them all.
assert all(t["stepS"] == STEP and [(s["name"], s["unit"]) for s in t["signals"]] == SIGNALS for t in SITES.values())
_UNITS = {(site, unit["id"]): (unit["traces"], offset, len(unit["traces"][0]))
          for site, traces in SITES.items()
          for unit, offset in zip(traces["transformers"], traces["offsets"], strict=True)}


def _value(trace, index, share, unit, length):
    here, after = trace[index], trace[(index + 1) % length]
    if here is None or after is None or unit == "state" or not share:
        return here
    return here + (after - here) * share


def readings(unit_id, tick, site_id="demo-ges"):
    """What transformer `unit_id` of `site_id` reports at `tick`, s since the epoch: [(signal, value, unit)]. A twin
    value the trace leaves out (no estimate while the oil sensor is frozen) is not sent."""
    traces, offset, length = _UNITS[site_id, unit_id]
    position = tick / STEP
    index = (int(position) + offset) % length
    share = position - int(position)
    rows = [(name, _value(trace, index, share, unit, length), unit)
            for (name, unit), trace in zip(SIGNALS, traces, strict=True)]
    return [row for row in rows if row[1] is not None]

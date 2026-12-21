"""Battery storage plant instrumentation replayed from the BESS twin's traces.

The twin (github.com/akyuzirem/bess-twin, scripts/yont-io-export.ts) runs its representative plant on this fleet's
half-hour synthetic day, healthy and with each operator case's fault, and records what each block's BMS, PCS, HVAC
and fire panel report every 15 s. This module only plays those traces on a fixed schedule, so the plant's history
always holds every case with its alarm. Regenerate storage_traces.json with the twin's script; do not edit it by hand.
"""
import json
from bisect import bisect_right
from datetime import UTC, datetime
from pathlib import Path

TRACES = json.loads(Path(__file__).with_name("storage_traces.json").read_text(encoding="utf-8"))
CYCLE = TRACES["cycleS"]
STEP = TRACES["stepS"]
# The twin leaves these unitless; the ingest API wants a unit on every measurement.
UNITS = {"max_module_location": "location", "min_cell_location": "location", "smoke": "state", "suppression_released": "state"}
SIGNALS = [(signal["name"], signal["unit"] or UNITS.get(signal["name"], "")) for signal in TRACES["signals"]]
# Signals that name a place (rack × 100 + module) are never interpolated.
PLACES = {"max_module_location", "min_cell_location"}


def _schedule():
    # Each case once, a healthy day after each, so that every case recurs within the schedule (about 8.5 h).
    order = ["B01", "B02", "B03", "B05", "B06", "B08"]
    slots = []
    for case in order:
        slots.extend((case, part) for part in range(TRACES["scenarios"][case]["cycles"]))
        slots.append(("healthy", 0))
    return slots


SCHEDULE = _schedule()

# The cases read over months (B04 capacity fade, B07 a flawed module batch) go in one record per block a day, from
# commissioning: the BMS's state of health, the energy a day's cycling delivered, and the failed modules per batch.
DAILY = TRACES["daily"]
DAY = 86400
DAILY_START = int(datetime.fromisoformat(DAILY["start"]).replace(tzinfo=UTC).timestamp())
DAYS_A_MONTH = 365.25 / 12
BATCH_SIGNALS = {batch: "failed_modules_" + batch.lower().replace("-", "") for batch in DAILY["batches"]}
DAILY_SIGNALS = ["state_of_health", "daily_discharge_energy", *BATCH_SIGNALS.values()]
LEGACY_BATCH_RULE = "Aynı partiden modül arızası"


def batch_rule_name(batch):
    return f"{LEGACY_BATCH_RULE} ({batch})"


_FAILED = {}
for _block, _batch, _day in DAILY["failures"]:
    _FAILED.setdefault((_block, _batch), []).append(_day)

# Alarm limits the plant's SCADA would carry, one per signal. The fouled cooling unit (B08) has none on purpose: it
# holds its setpoint and is found only by comparing the blocks' cooling energy.
RULES = [
    {"signal": "max_module_temperature", "name": "Modül sıcaklığı yüksek", "operator": "gt", "threshold": 33.0, "severity": "warning"},
    {"signal": "rack_temperature", "name": "Raf sıcaklığı yüksek", "operator": "gt", "threshold": 40.0, "severity": "warning"},
    {"signal": "min_cell_voltage", "name": "Hücre gerilimi düşük", "operator": "lt", "threshold": 2.9, "severity": "warning"},
    {"signal": "pcs_heatsink_temperature", "name": "PCS soğutucu sıcaklığı yüksek", "operator": "gt", "threshold": 75.0, "severity": "warning"},
    {"signal": "hydrogen", "name": "Hidrojen algılandı", "operator": "gt", "threshold": 100.0, "severity": "critical"},
    {"signal": "suppression_released", "name": "Söndürme sistemi boşaldı", "operator": "gt", "threshold": 0.5, "severity": "critical"},
    # B04: the health the case finds below the warranty curve, in the month it first does.
    {"signal": "state_of_health", "name": "Sağlık durumu (SOH) beklenenin altında", "operator": "lt",
     "threshold": DAILY["sohAlarm"], "severity": "warning", "daily": True},
    # B07: three failed modules of one batch in a block. One rule per batch: no batch is singled out in advance.
    # A rule's name is unique per block, so each batch's rule carries its batch label.
    *({"signal": signal, "name": batch_rule_name(batch), "operator": "gt", "threshold": 2.5,
       "severity": "warning", "daily": True} for batch, signal in BATCH_SIGNALS.items()),
]


def _value(trace, position, name):
    if not isinstance(trace, list):
        return trace
    index = min(int(position), len(trace) - 1)
    if name in PLACES or index + 1 >= len(trace):
        return trace[index]
    share = position - int(position)
    return trace[index] + (trace[index + 1] - trace[index]) * share


def block_readings(block, tick):
    """What block `block` (1-based) reports at `tick`, s since the epoch: [(signal, value, unit)]."""
    slot = tick // CYCLE
    name, part = SCHEDULE[slot % len(SCHEDULE)]
    scenario = TRACES["scenarios"][name]
    position = (part * CYCLE + tick % CYCLE) / STEP
    traces = scenario["blocks"][block - 1]
    longest = max((len(trace) for trace in traces if isinstance(trace, list)), default=1)
    if position > longest - 1:
        # The case's trace ended (the block was isolated and repaired): back to the healthy day.
        traces = TRACES["scenarios"]["healthy"]["blocks"][block - 1]
        position = (tick % CYCLE) / STEP
    return [(signal, _value(trace, position, signal), unit) for (signal, unit), trace in zip(SIGNALS, traces)]


def _monthly(values, month):
    month = min(max(month, 0), len(values) - 1)
    low = int(month)
    if low + 1 >= len(values):
        return values[low]
    return values[low] + (values[low + 1] - values[low]) * (month - low)


def daily_readings(block, tick):
    """Block `block`'s record for the day starting at `tick` (a UTC midnight); none before commissioning."""
    if tick < DAILY_START or tick % DAY:
        return []
    day = (tick - DAILY_START) // DAY
    month = day / DAYS_A_MONTH
    rows = [
        ("state_of_health", round(_monthly(DAILY["soh"][block - 1], month), 2), "%"),
        ("daily_discharge_energy", round(_monthly(DAILY["energy"][block - 1], month), 3), "MWh"),
    ]
    for batch, signal in BATCH_SIGNALS.items():
        rows.append((signal, bisect_right(sorted(_FAILED.get((block, batch), [])), day), "count"))
    return rows

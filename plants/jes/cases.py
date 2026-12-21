"""Production-well flow drop, the first JES case: which field record shows the cause first?

A well's flow meter reads low and the low-flow alarm opens. This module injects one of four
causes into the simulator, opens the alarm the way a SCADA rule would and keeps what an
operator could read at that moment. The cause is the answer key; it never travels with the
readings.

What each cause looks like when the alarm opens:

| Cause          | Its wellhead pressure | Other wells | Plant brine flow vs meters | Inhibitor dosing |
| -------------- | --------------------- | ----------- | -------------------------- | ---------------- |
| `choke`        | rises                 | steady      | falls with them            | normal           |
| `bore_scaling` | falls, over days      | steady      | falls with them            | stopped earlier  |
| `field`        | falls                 | fall too    | falls with them            | normal           |
| `flowmeter`    | stays                 | steady      | stays: the meters disagree | normal           |

`choke` is the separator or wellhead valve holding the fluid back (the model's well upset),
`bore_scaling` calcite narrowing the bore after the inhibitor pump stopped, `field` a
field-wide change such as interference from a new well, and `flowmeter` a meter that reads low
while the brine keeps flowing.

The first record is the well's own wellhead pressure, read against its flow: at a fixed choke
the pressure follows the flow squared, so a real loss in the bore or the field takes the
pressure down with it, a throttle downstream pushes it up, and a meter fault leaves it where
it was. The second record depends on the first: the plant's brine flow against the sum of the
well meters if the pressure did not follow (a real drop or a measurement?), the inhibitor
dosing and the other wells if it did (this bore or the field?). `first_look` follows that
order.

    uv run --locked python -m plants.jes.cases --episodes 40 --out .local/cases/jes-well-flow-drop
"""

import argparse
import csv
import json
import random
import statistics
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..core.scenarios import Degradation
from . import calibration as c
from .model import JesPlant

CASE = "jes-well-flow-drop"
CAUSES = ("choke", "bore_scaling", "field", "flowmeter")
WELLS = tuple(range(1, c.WELLS + 1))
STEP = timedelta(minutes=10)
# The low-flow rule: the last hour's mean flow 15 % below the well's reference, the median of
# its hourly means over the week before. ASSUMPTION: the site's limit is not published; a
# fixed reference keeps a slow loss (scaling) from dragging the limit down with it.
ALARM_DROP = 0.15
REFERENCE = timedelta(days=7)
HORIZON = timedelta(days=12)  # longest wait for the alarm after the cause starts
# Episodes start across one year, so the season (air, output) varies.
YEAR_START = datetime(2026, 1, 1, tzinfo=UTC)
# Signals the case keeps, per step.
WELL_SIGNALS = ("flow", "wellhead_pressure", "wellhead_temperature", "inhibitor_dosing")
PLANT_SIGNALS = (("brine-1", "supply_flow"), ("meter-1", "active_power"))
# Bands of `first_look`. At a fixed choke the wellhead pressure goes with the flow squared: a
# real 15 % loss upstream takes it down by ~2.2 bar (8 bar x (1 - 0.85^2)). The well's own
# wander moves pressure and flow together by ±0.5 bar, so the pressure is read against the
# pressure its flow implies, not against its old value: a throttle downstream or a meter that
# reads low leaves it 2 bar or more above that.
PRESSURE_ABOVE_FLOW = 1.0  # bar above the choke-law pressure of the measured flow
OTHERS_DOWN = -0.08  # mean relative flow change of the other wells
INHIBITOR_STOPPED = -0.5  # relative change of the dosing flow
METER_GAP = 0.05  # plant flow minus the well meters, relative to the well's reference flow


@dataclass(frozen=True)
class Episode:
    """One drawn case: the cause, where and when it starts, how strong it is."""

    number: int
    cause: str
    well: int | None  # the faulted well; None for a field-wide cause
    start: datetime
    seed: int  # simulator seed
    severity: dict = field(default_factory=dict)
    lead_hours: float = 0.0  # from the end of the reference week to the start of the cause

    @property
    def reference_end(self) -> datetime:
        return self.start - timedelta(hours=self.lead_hours)


def draw(number: int, seed: int = 0) -> Episode:
    """Episode `number` of a balanced set: causes rotate, the rest is random but repeatable."""
    rng = random.Random(f"{CASE}:{seed}:{number}")
    cause = CAUSES[number % len(CAUSES)]
    minutes = int(rng.uniform(0, 365 * 24 * 60) // 10 * 10)
    start = YEAR_START + timedelta(minutes=minutes)
    well = rng.choice(WELLS)
    if cause == "choke":
        severity = {"remaining": rng.uniform(0.3, 0.75), "hours": 24.0}
    elif cause == "bore_scaling":
        severity = {"scaling_per_day": rng.uniform(0.02, 0.06)}
    elif cause == "field":
        severity = {"loss": rng.uniform(0.2, 0.35), "ramp_hours": rng.uniform(6.0, 48.0)}
        well = None
    else:
        severity = {"reads_low": rng.uniform(0.2, 0.5), "ramp_hours": rng.uniform(1.0, 24.0)}
    # The cause starts up to three days after the reference week, so the packet's reference
    # time does not give the onset away.
    lead = round(rng.uniform(0.0, 72.0) * 6) / 6
    return Episode(number, cause, well, start, rng.randrange(1_000_000), severity, lead)


@dataclass
class Run:
    """The kept series of one episode and the alarm, if it opened."""

    episode: Episode
    times: list[datetime]
    series: dict[tuple[str, str], list[float]]
    reference: dict[tuple[str, str], float]
    alarm_index: int | None = None
    alarm_well: int | None = None

    @property
    def alarm_at(self) -> datetime | None:
        return None if self.alarm_index is None else self.times[self.alarm_index]

    def last_hour(self, key: tuple[str, str]) -> float:
        per_hour = int(timedelta(hours=1) / STEP)
        values = self.series[key][self.alarm_index - per_hour + 1 : self.alarm_index + 1]
        return statistics.fmean(values)


def _keys() -> list[tuple[str, str]]:
    return [(f"well-{k}", s) for k in WELLS for s in WELL_SIGNALS] + list(PLANT_SIGNALS)


def _hourly_median(values: list[float]) -> float:
    per_hour = int(timedelta(hours=1) / STEP)
    means = [
        statistics.fmean(values[i : i + per_hour]) for i in range(0, len(values) - per_hour + 1, per_hour)
    ]
    return statistics.median(means)


def simulate(episode: Episode) -> Run:
    """Run the reference week, start the cause and step until the low-flow alarm opens."""
    t0 = episode.reference_end - REFERENCE
    plant = JesPlant.preset("jes", t0, seed=episode.seed)
    for w in plant.wells:  # no random upsets: they are the `choke` cause, injected on purpose
        w.next_upset = t0 + timedelta(days=3650)
    meter = None
    if episode.cause == "flowmeter":
        meter = episode.severity  # offset set once the reference is known
    keys = _keys()
    run = Run(episode, [], {k: [] for k in keys}, {})
    per_hour = int(timedelta(hours=1) / STEP)
    recent = {k: deque(maxlen=per_hour) for k in WELLS}
    limit: dict[int, float] = {}
    sensor_fault: Degradation | None = None
    caused = False
    at, dt = t0, STEP.total_seconds()
    end = episode.start + HORIZON
    while at < end:
        watching = at >= episode.reference_end
        if watching and not run.reference:
            run.reference = {k: _hourly_median(v) for k, v in run.series.items()}
            limit = {k: (1.0 - ALARM_DROP) * run.reference[(f"well-{k}", "flow")] for k in WELLS}
        started = at >= episode.start
        if started and not caused:
            caused = True
            _start_cause(plant, episode, at)
            if meter is not None:
                offset = meter["reads_low"] * run.reference[(f"well-{episode.well}", "flow")]
                sensor_fault = Degradation(
                    f"well-{episode.well}",
                    at,
                    ramp=timedelta(hours=meter["ramp_hours"]),
                    effects={"flow": -offset},
                    hold=HORIZON,
                )
        if started and episode.cause == "field":
            ramp = (at - episode.start) / timedelta(hours=episode.severity["ramp_hours"])
            plant.interference = episode.severity["loss"] * min(1.0, ramp)
        observed = {}
        for sample in plant.step(at, dt):
            if sensor_fault is not None:
                sample = sensor_fault.apply(sample)
            observed[(sample.equipment_id, sample.signal)] = sample.value
        run.times.append(at)
        for k in keys:
            run.series[k].append(observed[k])
        for k in WELLS:
            recent[k].append(observed[(f"well-{k}", "flow")])
        if watching and run.alarm_index is None:
            low = [k for k in WELLS if len(recent[k]) == per_hour and statistics.fmean(recent[k]) < limit[k]]
            if low:
                run.alarm_index = len(run.times) - 1
                run.alarm_well = min(low, key=lambda k: statistics.fmean(recent[k]) / limit[k])
                break
        at += STEP
    return run


def _start_cause(plant: JesPlant, episode: Episode, at: datetime) -> None:
    if episode.cause == "choke":
        w = plant.wells[episode.well - 1]
        w.upset_until = at + timedelta(hours=episode.severity["hours"])
        w.upset_remaining = episode.severity["remaining"]
    elif episode.cause == "bore_scaling":
        w = plant.wells[episode.well - 1]
        w.inhibitor = 0.0
        w.scaling_rate = episode.severity["scaling_per_day"]


@dataclass(frozen=True)
class Features:
    """What the records say when the alarm opens, each against the well's reference week."""

    flow_change: float  # the alarm well's flow, relative
    pressure_change: float  # its wellhead pressure, bar
    pressure_above_flow: float  # its pressure less reference x (flow / reference flow)^2, bar
    temperature_change: float  # its wellhead temperature, K
    others_flow_change: float  # mean relative flow change of the other wells
    plant_flow_change: float  # brine flow at the plant, relative
    meter_gap_change: float  # (plant flow - sum of well meters) change / the well's reference flow
    inhibitor_change: float  # the alarm well's inhibitor dosing, relative


def features(run: Run) -> Features:
    w = f"well-{run.alarm_well}"
    now, ref = run.last_hour, run.reference

    def rel(key):
        return now(key) / ref[key] - 1.0

    others = [f"well-{k}" for k in WELLS if k != run.alarm_well]
    meters_now = sum(now((f"well-{k}", "flow")) for k in WELLS)
    meters_ref = sum(ref[(f"well-{k}", "flow")] for k in WELLS)
    supply = ("brine-1", "supply_flow")
    gap = (now(supply) - meters_now) - (ref[supply] - meters_ref)
    pressure = now((w, "wellhead_pressure"))
    choke_law = ref[(w, "wellhead_pressure")] * (now((w, "flow")) / ref[(w, "flow")]) ** 2
    return Features(
        flow_change=rel((w, "flow")),
        pressure_change=pressure - ref[(w, "wellhead_pressure")],
        pressure_above_flow=pressure - choke_law,
        temperature_change=now((w, "wellhead_temperature")) - ref[(w, "wellhead_temperature")],
        others_flow_change=statistics.fmean(rel((o, "flow")) for o in others),
        plant_flow_change=rel(supply),
        meter_gap_change=gap / ref[(w, "flow")],
        inhibitor_change=rel((w, "inhibitor_dosing")),
    )


def first_look(f: Features, well: str = "well-N") -> tuple[str, list[str]]:
    """The cause the records point to, and the records read on the way, in order.

    1. The well's wellhead pressure against its flow. If it fell with the flow, as the choke law
       says, less fluid reaches the wellhead: the loss is in the bore or the field. If it stayed
       well above that, either the fluid is held back downstream or the flow is not really low.
    2. Held back or not low: the plant's brine flow against the sum of the well meters. A gap
       that opens means the brine still arrives and the well's meter reads low; no gap means a
       real loss after the wellhead (separator, choke), where the pressure rises.
    3. Real loss upstream: the well's inhibitor dosing record, since calcite closes one bore
       once its inhibitor stops; then the other wells, which fall together in a field-wide
       change. A loss the records cannot place yet stays `unresolved`.
    """
    trail = [f"{well}/wellhead_pressure"]
    if f.pressure_above_flow >= PRESSURE_ABOVE_FLOW:
        trail.append("brine-1/supply_flow")
        return ("flowmeter" if f.meter_gap_change >= METER_GAP else "choke"), trail
    trail.append(f"{well}/inhibitor_dosing")
    if f.inhibitor_change <= INHIBITOR_STOPPED:
        return "bore_scaling", trail
    trail.append("other wells/flow")
    if f.others_flow_change <= OTHERS_DOWN:
        return "field", trail
    return "unresolved", trail


def packet(run: Run) -> dict:
    """The readings available when the alarm opened, shaped like yont.io's C01 trial packet: each
    reading has an id, a time in seconds relative to the alarm, and how it was aggregated. The
    cause is not in it."""
    order = [run.alarm_well, *[k for k in WELLS if k != run.alarm_well]]
    keys = [(f"well-{k}", s) for k in order for s in WELL_SIGNALS] + list(PLANT_SIGNALS)
    units = {
        "flow": "t/h",
        "wellhead_pressure": "bar",
        "wellhead_temperature": "°C",
        "inhibitor_dosing": "L/h",
    }
    units |= {"supply_flow": "t/h", "active_power": "MW"}
    since_reference = (run.alarm_at - run.episode.reference_end).total_seconds()
    readings = []
    for eq, signal in keys:
        for aggregate, time, value in (
            ("median_hourly_7d", -since_reference, run.reference[(eq, signal)]),
            ("mean_1h", 0, run.last_hour((eq, signal))),
        ):
            readings.append(
                {
                    "id": f"r{len(readings) + 1}",
                    "equipment_id": eq,
                    "signal": signal,
                    "time": int(time),
                    "aggregate": aggregate,
                    "value": round(value, 2),
                    "unit": units[signal],
                    "quality": "good",
                }
            )
    return {
        "case": CASE,
        "episode": run.episode.number,
        "asof": 0,
        "alarm": {
            "equipment_id": f"well-{run.alarm_well}",
            "signal": "flow",
            "rule": f"1-h mean below {1 - ALARM_DROP:.0%} of the reference-week median",
            "at": run.alarm_at.astimezone(UTC).isoformat(),
        },
        "readings": readings,
    }


def label(run: Run) -> dict:
    """The answer key of one episode."""
    e = run.episode
    out = asdict(e) | {"start": e.start.isoformat(), "case": CASE}
    out |= {
        "alarm_well": run.alarm_well,
        "alarm_at": None if run.alarm_at is None else run.alarm_at.isoformat(),
    }
    if run.alarm_at is not None:
        out["hours_to_alarm"] = round((run.alarm_at - e.start) / timedelta(hours=1), 2)
        cause, trail = first_look(features(run), f"well-{run.alarm_well}")
        out["first_record"] = trail[0]
        out["records_to_cause"] = trail if cause == e.cause else None
    return out


def build(count: int, seed: int = 0) -> list[Run]:
    return [simulate(draw(n, seed)) for n in range(count)]


def confusion(runs: list[Run]) -> dict[str, dict[str, int]]:
    table = {cause: {} for cause in CAUSES}
    for run in runs:
        if run.alarm_at is None:
            got = "no alarm"
        elif run.alarm_at < run.episode.start:
            got = "alarm before the cause"
        else:
            got = first_look(features(run))[0]
        row = table[run.episode.cause]
        row[got] = row.get(got, 0) + 1
    return table


def write(runs: list[Run], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    names = list(Features.__dataclass_fields__)
    with (out / "features.csv").open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["episode", "cause", "alarm_well", "hours_to_alarm", *names])
        for run in runs:
            if run.alarm_at is None:
                continue
            f = asdict(features(run))
            hours = (run.alarm_at - run.episode.start) / timedelta(hours=1)
            writer.writerow(
                [run.episode.number, run.episode.cause, run.alarm_well, f"{hours:.2f}"]
                + [f"{f[n]:.4f}" for n in names]
            )
    with (out / "labels.jsonl").open("w") as fh:
        for run in runs:
            fh.write(json.dumps(label(run), ensure_ascii=False) + "\n")
    with (out / "packets.jsonl").open("w") as fh:
        for run in runs:
            if run.alarm_at is not None:
                fh.write(json.dumps(packet(run), ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--episodes", type=int, default=40)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=Path(".local/cases") / CASE)
    args = parser.parse_args(argv)
    runs = build(args.episodes, args.seed)
    write(runs, args.out)
    for cause, row in confusion(runs).items():
        print(f"{cause:13s}", row)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()

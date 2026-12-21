"""Compare observed browser paints with emitted source ticks for one recovery run."""

import argparse
import json
import math
from datetime import datetime
from pathlib import Path


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def percentile(values, fraction):
    if not values:
        return None
    return sorted(values)[math.ceil(len(values) * fraction) - 1]


def compare(observer, ticks, after=None):
    finished = instant(observer["finished_at"])
    from_time = instant(after or observer["started_at"])
    expected = {instant(tick["source_time"]) for tick in ticks if from_time <= instant(tick["source_time"]) <= finished}
    observations = {
        instant(sample["source_time"]): sample for sample in observer["samples"]
        if from_time <= instant(sample["source_time"]) <= finished
    }
    visible = expected & observations.keys()
    latencies = [observations[stamp]["latency_ms"] for stamp in visible]
    unexpected = sorted(observations.keys() - expected)
    missing = sorted(expected - observations.keys())
    return {
        "start": from_time.isoformat(), "finish": finished.isoformat(),
        "acknowledged_source_ticks": len(expected), "rendered_source_ticks": len(visible),
        "missed_source_ticks": len(missing), "unexpected_browser_stamps": len(unexpected),
        "rendered_p95_ms": percentile(latencies, .95), "rendered_max_ms": max(latencies, default=None),
        "first_missed": missing[0].isoformat() if missing else None,
        "last_missed": missing[-1].isoformat() if missing else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observer", type=Path)
    parser.add_argument("ticks", type=Path)
    parser.add_argument("--stabilized-after")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    observer = json.loads(args.observer.read_text())
    ticks = [json.loads(line) for line in args.ticks.read_text().splitlines() if line]
    output = {
        "epoch": observer["requested_epoch"],
        "clock_browser_minus_probe_ms": observer["clock_browser_minus_probe_ms"],
        "clock_sample_round_trip_ms": observer["clock_sample_round_trip_ms"],
        "page_errors": observer["page_errors"],
        "full_observation": compare(observer, ticks),
    }
    if args.stabilized_after:
        output["stabilized_subset"] = compare(observer, ticks, args.stabilized_after)
    result = json.dumps(output, indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    print(result, end="")


if __name__ == "__main__":
    main()

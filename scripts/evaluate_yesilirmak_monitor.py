"""Compare the hydro monitor's C01 and C02 models on the fleet demo's reference generator and the Yeşilırmak plant model.

The demo HES feeds nine reference channels; the hydro monitor adds its synthetic extension channels on top
(server/yont_io/hydro_monitor.py) and scores 8-sample windows at 15 s with the pinned reference packages. This runs
that path offline for both feeds over the same UTC day and counts, per case:

- false alarms in windows whose eight frames all sit in one fault-free synthetic group,
- context outliers in the same windows,
- detections in windows whose group carries that case's injected fault.

Usage: uv run --locked python scripts/evaluate_yesilirmak_monitor.py [--hours 24] [--summary]
"""

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "ops/demo"), str(ROOT)]

import yesilirmak  # noqa: E402
from hydro import hydro_readings  # noqa: E402
from yont_io.hydro_monitor import CADENCE_SECONDS  # noqa: E402
from yont_io.hydro_stream_model_synthetic import _CASES, EXISTING, synthetic_readings  # noqa: E402
from yont_io.hydro_stream_models import predict_case_window, reference_model  # noqa: E402

SITE = "demo-hes"
CAPACITY = 60  # MW, ops/demo/fleet.json
CYCLE = 1800  # s, ops/demo/serve.py
START = datetime(2026, 12, 9, 6, tzinfo=UTC)
CASES = ("C01", "C02")
WINDOW = 8


def reference_generator(tick):
    """The fleet demo's former demo-hes readings (ops/demo/serve.py readings(), hydro branch)."""
    phase = math.tau * (tick % CYCLE) / CYCLE
    factor = 0.67 + 0.15 * math.sin(phase + 0.65)
    return [("active_power", CAPACITY * factor, "MW"), *hydro_readings(CAPACITY, factor, phase)]


def injected_fault(tick):
    """The case synthetic_readings injects at this tick for this site, or None."""
    group = tick // CADENCE_SECONDS // 24
    seed = int.from_bytes(hashlib.sha256(SITE.encode()).digest()[:4], "big")
    return _CASES[(group // 2 + seed) % len(_CASES)] if group % 2 else None


def evaluate(feed, frames, models):
    counts = {case: Counter() for case in CASES}
    history = []
    for i in range(frames):
        at = START + timedelta(seconds=CADENCE_SECONDS * i)
        tick = int(at.timestamp())
        base = {}
        for signal, value, unit in feed(tick):
            if signal in EXISTING:
                if unit != EXISTING[signal][1]:
                    raise ValueError(f"{signal}: unit {unit}, monitor expects {EXISTING[signal][1]}")
                base[signal] = round(value, 3)
        history = [
            *history,
            synthetic_readings(at, site_key=SITE, cadence_seconds=CADENCE_SECONDS, existing=base),
        ][-WINDOW:]
        if tick // CADENCE_SECONDS % 24 < WINDOW - 1:  # the window still reaches into the previous group
            continue
        readings = [row for frame in history for row in frame]
        fault = injected_fault(tick)
        for case in CASES:
            result = predict_case_window(case, readings, models[case])
            if result["status"] != "ok":
                counts[case]["not_scored"] += 1
            elif fault is None:
                counts[case]["normal_windows"] += 1
                counts[case]["false_alarms"] += bool(result["anomaly"])
                counts[case]["context_outliers"] += bool(result.get("context_outlier"))
            elif fault == case:
                counts[case]["fault_windows"] += 1
                counts[case]["detected"] += bool(result["anomaly"])
    return {case: dict(sorted(c.items())) for case, c in counts.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--summary", action="store_true", help="print JSON only")
    args = parser.parse_args()
    frames = int(args.hours * 3600 / CADENCE_SECONDS)
    models = {case: reference_model(case, cadence_seconds=CADENCE_SECONDS) for case in CASES}
    result = {
        "start": START.isoformat(),
        "hours": args.hours,
        "cadence_seconds": CADENCE_SECONDS,
        "reference_generator": evaluate(reference_generator, frames, models),
        "plant_model": evaluate(yesilirmak.LivePlant().readings, frames, models),
    }
    if args.summary:
        print(json.dumps(result, indent=1))
        return
    for case in CASES:
        print(case)
        for feed in ("reference_generator", "plant_model"):
            c = result[feed][case]
            n = c.get("normal_windows", 0)
            print(
                f"  {feed:20} false alarms {c.get('false_alarms', 0)}/{n} ({100 * c.get('false_alarms', 0) / n:.1f}%)"
                f"  context outliers {c.get('context_outliers', 0)} ({100 * c.get('context_outliers', 0) / n:.0f}%)"
                f"  detected {c.get('detected', 0)}/{c.get('fault_windows', 0)}"
            )


if __name__ == "__main__":
    main()

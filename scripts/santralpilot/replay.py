"""Score bounded C01 detector recipes on disjoint synthetic event families; no code evaluation."""

import argparse
import csv
import json
import math
import statistics
import subprocess
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score


def load(data, split):
    cases = defaultdict(list)
    with (data / f"{split}-series.csv").open() as f:
        for row in csv.DictReader(f):
            cases[row["episode"]].append(
                {k: (v if k in ("episode", "family", "quality") else float(v)) for k, v in row.items()}
            )
    return cases


def vectors(cases, worker):
    # Generate the explicit synthetic vibration channel for yont.io's fixed five-feature schema.
    # The Rust worker derives the slopes, FFT band energy and RMS from causal five-minute windows.
    result = {}
    for key, rows in cases.items():
        windows = []
        for i, row in enumerate(rows):
            prior = [rows[max(0, i + n - 4)] for n in range(5)]
            samples = [
                {"second": s, "temperature": prior[s // 60]["pad_c"], "power": prior[s // 60]["load_mw"]}
                for s in range(300)
            ]
            amp = 0.3 + 0.015 * abs(row["pad_c"] - row["peer_c"])
            wave = [
                amp * math.sin(2 * math.pi * 16 * s / 128) + 0.09 * math.sin(2 * math.pi * 9 * s / 128)
                for s in range(128)
            ]
            windows.append(
                {
                    "samples": samples,
                    "wave": {
                        "samples": wave,
                        "rate_hz": 128,
                        "passband_hz": [2, 50],
                        "analysis_hz": [14, 20],
                    },
                }
            )
        features = invoke(worker, "features", windows)
        result[key] = [
            [
                r[k]
                for k in (
                    "temperature_mean_c",
                    "power_mean_mw",
                    "slope_c_per_min",
                    "vibration_rms",
                    "band_mean_square",
                )
            ]
            for r in features
        ]
    return result


def invoke(worker, command, payload):
    res = subprocess.run(
        [str(worker), command], input=json.dumps(payload), text=True, capture_output=True, check=True
    )
    return json.loads(res.stdout)


def events(cases, flags):
    actual = hit = false = 0
    seconds = 0
    delays = []
    for episode, rs in cases.items():
        onset = next((i for i, r in enumerate(rs) if r["anomaly"]), None)
        actual += int(onset is not None)
        state = False
        detected = False
        for i, (row, flag) in enumerate(zip(rs, flags[episode], strict=True)):
            seconds += 60
            if flag and not state and not row["anomaly"]:
                false += 1
            if flag and onset is not None and i >= onset and not detected:
                detected = True
                hit += 1
                delays.append((i - onset) * 60)
            state = flag
    return {
        "episodes": len(cases),
        "anomalous_episodes": actual,
        "detected": hit,
        "false_alarm_onsets": false,
        "equipment_days": seconds / 86400,
        "false_alarms_per_equipment_day": false / (seconds / 86400),
        "recall": hit / actual if actual else None,
        "median_delay_s": statistics.median(delays) if delays else None,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("worker", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--recipe", type=Path, help="Optional bounded JSON proposal with mad_multiplier and clusters"
    )
    a = p.parse_args()
    recipe = json.loads(a.recipe.read_text()) if a.recipe else {"clusters": 3, "mad_multiplier": 4.0}
    recipe.setdefault("window", 3)
    recipe.setdefault("feature", "pad_minus_peer")
    subtract = {"pad_minus_peer": "peer_c", "pad_minus_oil": "oil_c", "absolute_pad": None}
    if (
        set(recipe) != {"clusters", "mad_multiplier", "window", "feature"}
        or type(recipe["clusters"]) is not int
        or not 2 <= recipe["clusters"] <= 6
        or not 2 <= recipe["mad_multiplier"] <= 10
        or recipe["feature"] not in subtract
        or type(recipe["window"]) is not int
        or not 1 <= recipe["window"] <= 5
    ):
        raise ValueError("Unsupported detector recipe")
    train, test = load(a.data, "train"), load(a.data, "blind")
    train_keys = sorted(train)  # mix regimes while keeping each contiguous episode intact
    healthy = [r for key in train_keys for r in train[key] if not r["anomaly"] and r["quality"] == "good"]

    def data(rows):
        return np.array([[r["load_mw"]] for r in rows])

    models = [
        KMeans(n_clusters=recipe["clusters"], n_init=8, random_state=n).fit(data(healthy)) for n in (10, 21)
    ]
    test_rows = [r for rows in test.values() for r in rows]
    assignments = [m.predict(data(test_rows)) for m in models]

    def residual(r):
        other = subtract[recipe["feature"]]
        return r["pad_c"] - (r[other] if other else 0)

    residuals = [residual(r) for r in healthy]
    center = statistics.median(residuals)
    mad = max(0.05, 1.4826 * statistics.median(abs(x - center) for x in residuals))
    flags = {
        ep: [
            statistics.median([residual(r) for r in rows[max(0, i - recipe["window"] + 1) : i + 1]])
            > center + recipe["mad_multiplier"] * mad
            and row["quality"] == "good"
            for i, row in enumerate(rows)
        ]
        for ep, rows in test.items()
    }
    train_v, test_v = vectors(train, a.worker), vectors(test, a.worker)
    examples = []
    for key in train_keys:
        for row, vec in zip(train[key], train_v[key], strict=True):
            examples.append(
                {
                    "at": len(examples) * 60,
                    "x": vec,
                    "healthy": not row["anomaly"] and row["quality"] == "good",
                    "label": int(row["anomaly"]),
                }
            )
    fitted = invoke(a.worker, "train", {"method": "pca", "horizon_seconds": 0, "rows": examples})["model"]
    pca = {
        ep: [
            s["alarm"] and row["quality"] == "good"
            for s, row in zip(
                invoke(a.worker, "score", {"model": fitted, "vectors": v}), test[ep], strict=True
            )
        ]
        for ep, v in test_v.items()
    }
    report = {
        "source": "Watt2Work synthetic C01 only",
        "recipe": recipe,
        "wave_source": "synthetic 16 Hz and 9 Hz components",
        "step_s": 60,
        "kmeans_regime_ARI": adjusted_rand_score([r["regime"] for r in test_rows], assignments[0]),
        "kmeans_seed_stability_ARI": adjusted_rand_score(*assignments),
        "rolling_median_MAD": events(test, flags),
        "yont_io_PCA": events(test, pca),
        "field_validation": False,
    }
    a.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

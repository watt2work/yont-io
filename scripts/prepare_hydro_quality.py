#!/usr/bin/env python3
"""Rebuild the compact data-quality benchmark from the public Kaplan SCADA v1 files."""

import argparse
import csv
import hashlib
import io
import math
import statistics
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://api.researchdata.se/dataset/2025-35/1/file/data"
RAW_DIGESTS = (
    "56d8d9992eb2e9739a4778ccee82a95d3da02e89959eeaacba584b150bf4cd1b",
    "a614bb5f81eb82672a1ef304fadaebf802742507b0ecd1161a27819e15265fec",
)
FIELDS = (
    "window", "intervention", "unit_match", "mapping_match", "scale_log10_error",
    "expected_activity", "unchanged_ratio", "missing_ratio", "max_gap_ratio",
)
# Repeat untreated controls. Mild perturbations deliberately test the limits of the quality rules.
INTERVENTIONS = (
    "untouched", "untouched", "untouched", "untouched", "mapping", "unit", "scale",
    "small_scale", "freeze", "partial_freeze", "gap", "small_gap",
)
WINDOW = 60
STRIDE = 2880


def obtain(directory: Path, turbine: int) -> Path:
    path = directory / f"turbine{turbine}.csv"
    if not path.exists():
        with urlopen(f"{BASE_URL}/Turbine_{turbine}.csv", timeout=120) as src, path.open("wb") as dest:
            while block := src.read(1024 * 1024):
                dest.write(block)
    with path.open("rb") as download:
        digest = hashlib.file_digest(download, "sha256").hexdigest()
    if digest != RAW_DIGESTS[turbine - 1]:
        raise ValueError(f"Unexpected source digest for public turbine {turbine}")
    return path


def measure(points: list[tuple[float, float]], intervention: str) -> dict:
    baseline = [value for _, value in points[:WINDOW]]
    sample = points[WINDOW:]
    if intervention in {"scale", "small_scale"}:
        factor = 10.0 if intervention == "scale" else 1.4
        sample = [(t, v * factor) for t, v in sample]
    elif intervention in {"freeze", "partial_freeze"}:
        start = 0 if intervention == "freeze" else WINDOW // 3
        sample = sample[:start] + [(t, sample[start][1]) for t, _ in sample[start:]]
    elif intervention in {"gap", "small_gap"}:
        count = WINDOW // 3 if intervention == "gap" else 1
        sample = sample[:15] + sample[15 + count:]
    reference = statistics.median(baseline)
    if reference <= 0:
        raise ValueError("Pressure magnitude outside the benchmark domain")
    central = statistics.median(value for _, value in sample)
    if central <= 0:
        raise ValueError("Pressure magnitude outside the benchmark domain")
    neighbours = list(pairwise(sample))
    return {
        "intervention": intervention,
        # The source omits physical units. These two metadata checks are deliberate fixture edits.
        "unit_match": int(intervention != "unit"),
        "mapping_match": int(intervention != "mapping"),
        "scale_log10_error": round(math.log10(central / reference), 6),
        "expected_activity": int(max(baseline) - min(baseline) > 0.02 * reference),
        "unchanged_ratio": round(sum(a[1] == b[1] for a, b in neighbours) / len(neighbours), 6),
        "missing_ratio": round(1 - len(sample) / WINDOW, 6),
        "max_gap_ratio": round(max((b[0] - a[0]) * 1440 for a, b in neighbours), 5),
    }


def windows(path: Path, turbine: int) -> Iterator[dict]:
    # Select disjoint pairs of adjacent hours. The first hour provides context, the second is evaluated.
    points = []
    with path.open(newline="") as src:
        for index, row in enumerate(csv.DictReader(src)):
            offset = index % STRIDE
            if offset >= 2 * WINDOW:
                continue
            if offset == 0:
                points = []
            points.append((float(row["Time"]), float(row["p_closeAvg"])))
            if len(points) != 2 * WINDOW:
                continue
            if not all(0.99 <= (b[0] - a[0]) * 1440 <= 1.01 for a, b in pairwise(points)):
                continue
            start = index - 2 * WINDOW + 1
            key = f"T{turbine}:{start}"
            token = int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "big")
            yield {"window": key, **measure(points, INTERVENTIONS[token % len(INTERVENTIONS)])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, help="Cache of verified v1 turbine1.csv and turbine2.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "server/yont_io/hydro_data/kaplan_quality.csv")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        directory = args.source_dir or Path(temp)
        directory.mkdir(parents=True, exist_ok=True)
        result = io.StringIO(newline="")
        writer = csv.DictWriter(result, FIELDS, lineterminator="\n")
        writer.writeheader()
        for turbine in (1, 2):
            writer.writerows(windows(obtain(directory, turbine), turbine))
        args.output.write_bytes(result.getvalue().encode("utf-8"))
        print(hashlib.sha256(args.output.read_bytes()).hexdigest(), args.output.name)


if __name__ == "__main__":
    main()

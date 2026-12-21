"""Held-out quality test windows derived from the public Kaplan friction-monitoring dataset."""

import csv
import hashlib
import io
from pathlib import Path

FILE = Path(__file__).parent / "hydro_data" / "kaplan_quality.csv"
DERIVED_DIGEST = "6e299558e29432460b1d3164c4de64e458781ba28b0f14c551c8bc5a11d00d44"


def load_quality_test():
    data = FILE.read_bytes()
    if hashlib.sha256(data).hexdigest() != DERIVED_DIGEST:
        raise ValueError("Kaplan quality benchmark failed its integrity check")
    windows = []
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        key = row.pop("window")
        positive = row.pop("intervention") != "untouched"
        windows.append((key, {name: float(value) for name, value in row.items()}, positive))
    metadata = {
        "kind": "public-plant-injected",
        "name": "Hydropower Turbine Friction Monitoring Dataset v1 · quality replay",
        "source": "https://doi.org/10.5878/4q73-hp36",
        "attribution": "Lars-Johan Sandström, Kim Berglund, Pär Marklund and Gregory F. Simmons (2025), "
        "Luleå University of Technology.",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "derived_sha256": DERIVED_DIGEST,
        "rows": len(windows),
        "adaptation": "Disjoint one-hour closing-side pressure windows from two public Kaplan units, each with "
        "a separate preceding hour for context. Nominal cadence is one minute. Controls are unmodified. "
        "Positive labels record deliberate schema, scale, freeze or dropout injections. "
        "Preparation and the original file digests are in scripts/prepare_hydro_quality.py.",
        "label": "Injected quality defect versus unmodified source window",
        "limitations": "The original physical units are withheld. Unit and channel checks use simulated metadata. "
        "Controls can contain natural variation. Labels describe injected data defects, not confirmed faults "
        "in either turbine or the target facility.",
    }
    return metadata, windows

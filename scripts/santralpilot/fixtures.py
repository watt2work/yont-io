"""Build bilingual, grouped synthetic fixtures from the pinned yont.io C01 catalog entry."""

import argparse
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))
from yont_io.c01_pilot import TOOL, compact, conversation, evidence_packet, initial_messages  # noqa: E402

# Distinct mechanisms in each partition. Every repeat and translation of one family stays together.
FAMILIES = {
    "train": (
        "steady_base",
        "summer_base",
        "single_pad_drift",
        "cooler_loss",
        "stale_pad",
        "unverified_flow",
        "trip_direct",
        "trip_with_missing",
    ),
    "dev": ("winter_base", "neighbour_pad_drift", "unverified_peer", "trip_after_reload"),
    "blind": ("settled_after_ramp", "group_pad_drift", "bad_calibration", "trip_during_recovery"),
}


def episode(family, rep):
    digest = hashlib.sha256(f"yont.io:C01:v1:{family}:{rep}".encode()).hexdigest()
    rng = random.Random(int(digest[:16], 16))
    asof = rng.randrange(300, 6000)
    load = rng.choice((30, 55, 80)) + rng.uniform(-3, 3)
    normal = 32 + load * 0.22 + rng.uniform(-0.8, 0.8)
    if family.startswith("trip"):
        queue = "shift_lead"
    elif any(w in family for w in ("stale", "unverified", "calibration")):
        queue = "instrumentation"
    elif "drift" in family or "loss" in family:
        queue = "engineering"
    else:
        queue = "routine"
    severity = "critical" if queue == "shift_lead" else "attention"
    onset = rng.randrange(4, 7)
    series = []
    for step in range(12):
        change = step >= onset and queue in ("shift_lead", "engineering")
        drift = (7 + (step - onset) * 0.55 if change else 0) + rng.uniform(-0.6, 0.6)
        series.append(
            {
                "step": step,
                "load_mw": round(load + rng.uniform(-0.25, 0.25), 2),
                "pad_c": round(normal + drift, 2),
                "peer_c": round(normal + rng.uniform(-0.4, 0.4), 2),
                "oil_c": round(normal - 3 + rng.uniform(-0.3, 0.3), 2),
                "cooling_lps": round(
                    19 - (3 if change and "loss" in family else 0) + rng.uniform(-0.3, 0.3), 2
                ),
                "quality": "unverified"
                if queue == "instrumentation" or family == "trip_with_missing"
                else "good",
                "anomaly": int(change),
                "regime": round(load / 25) * 25,
            }
        )
    reads = []
    for idx, (step, key, unit) in enumerate(
        [
            (7, "pad_c", "°C"),
            (11, "pad_c", "°C"),
            (11, "peer_c", "°C"),
            (11, "oil_c", "°C"),
            (11, "cooling_lps", "L/s"),
            (11, "load_mw", "MW"),
        ]
    ):
        row = series[step]
        reads.append(
            {
                "id": f"r{idx + 1}",
                "signal": key,
                "value": row[key],
                "unit": unit,
                "quality": row["quality"],
                "time": asof - (11 - step) * 60 - 1,
                "available": asof - (11 - step) * 60,
                "revision": 1,
            }
        )
    packet = evidence_packet(digest[:12], asof, reads, severity)
    return packet, queue, series


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    catalog = ROOT / "server/yont_io/hydro_data/cases.json"
    case = next(v for v in json.loads(catalog.read_text()) if v["id"] == "C01")
    manifest = {
        "source": "Watt2Work synthetic training fixtures",
        "case": case["id"],
        "titles": case["title"],
        "catalog_sha256": hashlib.sha256(catalog.read_bytes()).hexdigest(),
        "human_reviews": 0,
        "license": "Apache-2.0 (repository fixtures)",
        "external_comparison": "synthetic only",
        "files": {},
    }
    for split, families in FAMILIES.items():
        count = {"train": 12, "dev": 4, "blind": 4}[split]
        with (
            (out / f"{split}.jsonl").open("w") as data,
            (out / f"{split}-gold.jsonl").open("w") as gold,
            (out / f"{split}-series.csv").open("w", newline="") as numeric,
        ):
            writer = None
            for family in families:
                for n in range(count):
                    packet, queue, series = episode(family, n)
                    for item in series:
                        row = {"episode": packet["case_ref"], "family": family, **item}
                        if writer is None:
                            writer = csv.DictWriter(numeric, fieldnames=row)
                            writer.writeheader()
                        writer.writerow(row)
                    for lang in ["en", "tr"]:
                        key = f"{packet['case_ref']}-{lang}"
                        task = (
                            conversation(packet, queue, lang)
                            if split == "train"
                            else {
                                "messages": initial_messages(packet["case_ref"], lang),
                                "tools": [TOOL],
                                "packet": packet,
                            }
                        )
                        data.write(compact({"id": key, "family": family, "language": lang, **task}) + "\n")
                        gold.write(
                            compact(
                                {
                                    "id": key,
                                    "family": family,
                                    "episode": packet["case_ref"],
                                    "queue": queue,
                                    "asof": packet["asof"],
                                    "sources": [r["id"] for r in packet["readings"]],
                                }
                            )
                            + "\n"
                        )
    for path in sorted(out.glob("*")):
        if path.name != "dataset.json" and path.is_file():
            manifest["files"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (out / "dataset.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)

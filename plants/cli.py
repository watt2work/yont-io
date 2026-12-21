"""Generate simulated plant telemetry as yont.io messages.

    uv run --locked python -m plants.cli hes --site hes-a --days 7 --demo-scenarios \
        --out .local/plants/telemetry/hes-a.jsonl \
        --catalog .local/plants/telemetry/hes-a.catalog.json \
        --labels .local/plants/answer-keys/hes-a.labels.json

The wind farm is `res --site res-a` and the geothermal plant `jes --site jes`, with the same
options.

Each telemetry line is one message for `yont-io/v1/{site}/in/{source}/telemetry`. The catalog
describes every signal once (meaning, unit, measured/derived/state, normal range) for yont.io's
dictionary. The labels file is the answer key of the injected scenarios: it is written
owner-only and must live in a separate directory that no agent tool can read.
"""

import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

from .core import run
from .core.samples import utc
from .sites import PLANT_TYPES, demo_scenarios, make_plant

__all__ = ["demo_scenarios", "main", "write_json"]


def write_json(path: Path, data, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if private:
        path.parent.chmod(0o700)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        path.write_text(text, encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="plant", required=True)
    helps = {"hes": "hydroelectric plant", "res": "wind farm", "jes": "geothermal plant (binary ORC)"}
    for kind, (_, sites) in PLANT_TYPES.items():
        p = sub.add_parser(kind, help=helps[kind])
        p.add_argument("--site", choices=sites, default=sites[0])
        p.add_argument("--start", default="2026-01-01T00:00:00+00:00")
        p.add_argument("--days", type=float, default=7.0)
        p.add_argument("--step-seconds", type=float, default=600.0)
        p.add_argument("--seed", type=int, default=1)
        p.add_argument("--source", default="sim")
        p.add_argument("--demo-scenarios", action="store_true")
        p.add_argument("--out", type=Path, help="telemetry JSONL file; stdout when omitted")
        p.add_argument("--catalog", type=Path, help="signal catalog (JSON)")
        p.add_argument("--labels", type=Path, help="scenario answer key (JSON), evaluator-only")
    args = parser.parse_args(argv)

    if args.labels:
        shared = [p.parent.resolve() for p in (args.out, args.catalog) if p]
        if args.labels.parent.resolve() in shared:
            parser.error("--labels must be in a separate directory from --out and --catalog")

    start = utc(args.start)
    end = start + timedelta(days=args.days)
    plant = make_plant(args.site, start, args.seed)
    scenarios = demo_scenarios(start, end, args.site) if args.demo_scenarios else []
    epoch = f"sim-{args.site}-seed{args.seed}"

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
    out = args.out.open("w", encoding="utf-8") if args.out else sys.stdout
    count = 0
    try:
        for sample in run(plant, start, end, timedelta(seconds=args.step_seconds), scenarios):
            out.write(json.dumps(sample.to_yont_io(args.source, epoch), ensure_ascii=False) + "\n")
            count += 1
    finally:
        if args.out:
            out.close()
    if args.catalog:
        write_json(
            args.catalog,
            {"site_id": args.site, "source": args.source, "signals": [s.to_dict() for s in plant.catalog()]},
        )
    if args.labels:
        labels = {
            "audience": "evaluator-only",
            "site_id": args.site,
            "epoch": epoch,
            "seed": args.seed,
            "scenarios": [s.label() for s in scenarios],
        }
        write_json(args.labels, labels, private=True)
    print(f"{count} samples, {len(scenarios)} scenarios", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

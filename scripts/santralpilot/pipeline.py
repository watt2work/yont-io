"""Prepare a versioned C01 dataset with Codex, or train a matching local Unsloth adapter."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from fixtures import build
from reviewed_fixture import build as add_review
from scorecard import freeze
from site_dataset import join_training, train_partition

HERE = Path(__file__).resolve().parent


def invoke(name, *args):
    subprocess.run([sys.executable, str(HERE / name), *map(str, args)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(dest="stage", required=True)
    prepare = stages.add_parser("prepare")
    prepare.add_argument("run", type=Path)
    prepare.add_argument("--review", type=Path, help="An explicitly approved synthetic expert opinion")
    prepare.add_argument("--site", type=Path, help="Verified site_dataset.py export")
    prepare.add_argument("--replay-of", help="Synthetic training episode duplicated through the yont.io UI")
    train = stages.add_parser("train")
    train.add_argument("base", type=Path)
    train.add_argument("dataset", type=Path)
    train.add_argument("output", type=Path)
    train.add_argument("--smoke", action="store_true")
    train.add_argument("--four-bit", action="store_true")
    a = parser.parse_args()
    if a.stage == "prepare":
        a.run.mkdir(mode=0o700, parents=True, exist_ok=True)
        source = a.run / "synthetic"
        build(source)
        freeze(source, a.run / "benchmark-protocol.json")
        invoke("codex_data.py", source, a.run / "codex")
        parent = a.run / "codex"
        if a.review:
            reviewed = a.run / "reviewed"
            if not reviewed.exists():
                add_review(parent, a.review, reviewed)
            else:
                m = json.loads((reviewed / "dataset.json").read_text())
                if (
                    m["review_sha256"] != hashlib.sha256(a.review.read_bytes()).hexdigest()
                    or m["parent_train_sha256"]
                    != hashlib.sha256((parent / "train.jsonl").read_bytes()).hexdigest()
                ):
                    raise ValueError("Changed review or parent: start a new run directory")
            parent = reviewed
        invoke("field_cards.py", parent, a.run / "public-references")
        parent = a.run / "public-references"
        if a.site:
            joined = a.run / "site-training"
            if joined.exists():
                m = json.loads((joined / "dataset.json").read_text())
                site_manifest = json.loads((a.site / "dataset.json").read_text())
                if (
                    m["site_train_sha256"]
                    != hashlib.sha256(train_partition(a.site, site_manifest)).hexdigest()
                    or m["parent_train_sha256"]
                    != hashlib.sha256((parent / "train.jsonl").read_bytes()).hexdigest()
                    or m["review_replay_of"] != a.replay_of
                ):
                    raise ValueError("Changed site export: start a new run directory")
            else:
                join_training(parent, a.site, joined, a.replay_of)
            parent = joined
        print(parent / "train.jsonl")
    else:
        data = a.dataset / "train.jsonl"
        n = sum(1 for _ in data.open())
        steps = 20 if a.smoke else 2 * n
        invoke("train.py", a.base, data, a.output, "--steps", steps, *(["--four-bit"] if a.four_bit else []))


if __name__ == "__main__":
    main()

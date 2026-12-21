"""Add a bilingual human-reviewed training task to a frozen synthetic Codex dataset."""

import argparse
import copy
import hashlib
import json
from pathlib import Path

from fixtures import FAMILIES, compact


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(previous, review_file, out):
    parent = json.loads((previous / "dataset.json").read_text())
    review = json.loads(review_file.read_text())
    if (
        digest(previous / "train.jsonl") != parent["files"]["train.jsonl"]
        or review.get("source") != "synthetic training fixture"
    ):
        raise ValueError("Verified synthetic train parent required")
    if review.get("approved") is not True or review.get("verified_maintenance_outcome") is not None:
        raise ValueError("Expected an explicitly approved hypothesis with unknown maintenance outcome")
    rows = [json.loads(s) for s in (previous / "train.jsonl").read_text().splitlines()]
    added = []
    prompts = {
        "en": "Please include the expert's possible mechanical cause and the status of the maintenance outcome.",
        "tr": "Uzmanın olası mekanik nedenini ve bakım sonucunun durumunu da belirt.",
    }
    for row in rows:
        lang = row["language"]
        if row["id"] != review["case_ref"] + "-" + lang:
            continue
        if row["family"] not in FAMILIES["train"]:
            raise ValueError("Review is outside the training partition")
        variant = copy.deepcopy(row)
        result = json.loads(variant["messages"][-1]["content"])
        if result["queue"] != review["queue"]:
            raise ValueError("This augmentation requires the reviewer to confirm the synthetic queue")
        variant["id"] += "-reviewed"
        variant["messages"][1]["content"] += " " + prompts[lang]
        # The opinion is part of the evidence for this task. The model must not infer a mechanical cause without it.
        packet = json.loads(variant["messages"][3]["content"])
        packet["expert_hypothesis"] = review["possible_cause"][lang]
        variant["messages"][3]["content"] = compact(packet)
        result.update(possible_cause=review["possible_cause"][lang], verified_maintenance_outcome=None)
        variant["messages"][-1]["content"] = compact(result)
        added.append(variant)
    if {v["language"] for v in added} != {"en", "tr"}:
        raise ValueError("Both training translations must be present")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out / "train.jsonl").write_text("".join(compact(r) + "\n" for r in rows + added))
    manifest = {
        "source": "yont.io C01 synthetic + Codex questions + one approved synthetic expert opinion",
        "external_comparison": False,
        "human_reviews": 1,
        "parent_train_sha256": parent["files"]["train.jsonl"],
        "codex_prompts": parent["accepted"],
        "review_sha256": digest(review_file),
        "reviewed_case": review["case_ref"],
        "files": {"train.jsonl": digest(out / "train.jsonl")},
    }
    (out / "dataset.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "review_file", "out"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    build(args.previous, args.review_file, args.out)

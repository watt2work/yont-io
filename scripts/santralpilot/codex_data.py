"""Generate training-only C01 questions, verify proposed labels against the synthetic oracle."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from fixtures import FAMILIES, ROOT, episode
from providers import ask, parse_json

sys.path.insert(0, str(ROOT / "server"))
from yont_io.c01_pilot import QUEUES, compact  # noqa: E402

FIELDS = {
    "id": {"type": "string"},
    "question": {"type": "string"},
    "queue": {"type": "string", "enum": list(QUEUES)},
    "sources": {"type": "array", "items": {"type": "string"}},
}
SCHEMA = {
    "type": "object",
    "properties": {
        "examples": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": FIELDS,
                "required": list(FIELDS),
                "additionalProperties": False,
            },
        }
    },
    "required": ["examples"],
    "additionalProperties": False,
}
BRIEF = (
    "Create operator training examples for the Watt2Work synthetic HES C01 bearing-pad task. "
    "For every supplied id produce one natural question in its specified language. Include the exact case_ref. "
    "Request checking relevant evidence, uncertainty and routing. Do not reveal a queue or invent numbers, identities "
    "or readings in the question. Propose a queue and cite all reading IDs in the separate fields. "
    "Critical overrides all to shift_lead; unverified evidence goes to instrumentation; a sustained abnormal pad "
    "temperature at comparable load goes to engineering; ordinary conditions go to routine. No physical controls. "
    "Return only the schema. Inputs are Watt2Work-owned synthetic TRAIN fixtures."
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((a.dataset / "dataset.json").read_text())
    frozen = sha(a.dataset / "train.jsonl")
    if frozen != manifest["files"]["train.jsonl"]:
        raise ValueError("Training partition checksum mismatch")
    rows = [json.loads(s) for s in (a.dataset / "train.jsonl").read_text().splitlines()]
    lookup = {r["id"]: r for r in rows}
    audits = []
    for family in FAMILIES["train"]:
        # Construct requests directly from owned synthetic generator; never send arbitrary file content.
        batch = []
        for rep in range(2):
            pkt, oracle, _ = episode(family, rep)
            for lang in ("en", "tr"):
                batch.append(
                    (
                        {
                            "id": pkt["case_ref"] + "-" + lang,
                            "language": lang,
                            "case_ref": pkt["case_ref"],
                            "evidence": pkt,
                        },
                        oracle,
                    )
                )
        prompt = BRIEF + "\n" + compact([item for item, _ in batch])
        prompt_sha = hashlib.sha256(prompt.encode()).hexdigest()
        receipt = a.out / (family + ".json")
        if receipt.exists():
            rec = json.loads(receipt.read_text())
            if rec["prompt_sha256"] != prompt_sha:
                raise ValueError("Teacher receipt belongs to a different prompt")
        else:
            raw, usage = ask("codex", prompt, SCHEMA, timeout=180)
            rec = {"prompt_sha256": prompt_sha, "raw": raw, "usage": usage}
            receipt.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n")
        proposals = parse_json(rec["raw"])["examples"]
        for item, oracle in batch:
            ident = item["id"]
            out = [v for v in proposals if v["id"] == ident]
            reasons = []
            if len(out) != 1:
                reasons.append("missing_or_duplicate")
            else:
                ex = out[0]
                question = ex["question"]
                if ex["queue"] != oracle:
                    reasons.append("wrong_queue")
                if sorted(ex["sources"]) != sorted(v["id"] for v in item["evidence"]["readings"]):
                    reasons.append("wrong_evidence")
                if (
                    not 18 <= len(question) <= 560
                    or item["case_ref"] not in question
                    or any(q in question for q in QUEUES)
                ):
                    reasons.append("invalid_question")
            if not reasons:
                lookup[ident]["messages"][1]["content"] = ex["question"]
            audits.append(
                {
                    "id": ident,
                    "family": family,
                    "source": "Codex",
                    "prompt_sha256": prompt_sha,
                    "accepted": not reasons,
                    "reasons": reasons,
                }
            )
        print(family, "accepted", sum(a["accepted"] for a in audits if a["family"] == family), flush=True)
    accepted = sum(r["accepted"] for r in audits)
    if not accepted:
        raise RuntimeError("No validated Codex training examples")
    (a.out / "train.jsonl").write_text("".join(compact(r) + "\n" for r in rows))
    (a.out / "teacher-audit.json").write_text(json.dumps(audits, indent=2) + "\n")
    (a.out / "dataset.json").write_text(
        json.dumps(
            {
                "source": "yont.io C01 synthetic with Codex training prompts",
                "human_reviews": 0,
                "teacher": "gpt-6.2-astra",
                "accepted": accepted,
                "proposed": len(audits),
                "parent_train_sha256": frozen,
                "files": {
                    "train.jsonl": sha(a.out / "train.jsonl"),
                    "teacher-audit.json": sha(a.out / "teacher-audit.json"),
                },
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()

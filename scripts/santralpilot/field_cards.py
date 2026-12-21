"""Collect bilingual Codex questions grounded in fixed public HES source cards and add them to TRAIN only."""

import argparse
import hashlib
import json
from pathlib import Path

from fixtures import ROOT, compact
from providers import ask, parse_json

CATALOG = ROOT / "server/yont_io/hydro_data/c01_field_sources.json"
SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {k: {"type": "string"} for k in ("id", "source", "en", "tr")},
                "required": ["id", "source", "en", "tr"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("parent", "out"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    if digest(CATALOG) != "84d39a2d3c3bb27dd8a4e9cd23dd883fec5dfccd3d6f60061f26aa86c115aad0":
        raise ValueError("Review the public source revision before submitting new material to Codex")
    catalog = json.loads(CATALOG.read_text())
    parent = json.loads((a.parent / "dataset.json").read_text())
    if digest(a.parent / "train.jsonl") != parent["files"]["train.jsonl"]:
        raise ValueError("Parent dataset checksum mismatch")
    a.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    brief = (
        "Author one realistic hydro-maintenance operator question in both Turkish and English for EACH supplied fact. "
        "Keep id and source exactly. Ask about only that fact, evidence needed or applicability. Never give a command "
        "to control a machine. Do not embed the answer, introduce new numbers, invent incidents or thresholds. "
        "All records below are our public, attributed factual summaries. Return schema only.\n"
    )
    prompt = brief + compact(catalog["facts"])
    receipt = a.out / "field-teacher.json"
    if not receipt.exists():
        raw, meta = ask("codex", prompt, SCHEMA, timeout=180)
        receipt.write_text(
            json.dumps(
                {"source_sha256": digest(CATALOG), "raw": raw, "provider": meta}, ensure_ascii=False, indent=2
            )
            + "\n"
        )
    rec = json.loads(receipt.read_text())
    if rec["source_sha256"] != digest(CATALOG):
        raise ValueError("Source changed; start a new version")
    proposals = parse_json(rec["raw"])["items"]
    by_id = {v["id"]: v for v in proposals}
    if len(proposals) != len(catalog["facts"]) or len(by_id) != len(proposals):
        raise ValueError("Coverage mismatch")
    added = []
    tool = {
        "type": "function",
        "function": {
            "name": "read_c01_reference",
            "description": "Read an attributed C01 field reference.",
            "parameters": {
                "type": "object",
                "properties": {"fact_id": {"type": "string"}},
                "required": ["fact_id"],
                "additionalProperties": False,
            },
        },
    }
    for fact in catalog["facts"]:
        item = by_id[fact["id"]]
        if item["source"] != fact["source"]:
            raise ValueError("Source attribution mismatch")
        source = next(s for s in catalog["sources"] if s["id"] == fact["source"])
        for lang in ("en", "tr"):
            question = item[lang]
            if not 15 <= len(question) <= 450 or "?" not in question:
                raise ValueError("Incomplete operator question")
            system = (
                "Answer using the supplied cited field reference. Keep equipment, source and limitations explicit."
                if lang == "en"
                else "Yanıtı verilen saha kaynağına dayandır. Ekipmanı, kaynağı ve sınırlarını açıkça belirt."
            )
            data = {
                "fact": fact[lang],
                "source": source["id"],
                "locator": source["locator"],
                "url": source["url"],
            }
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": question + " (fact_id=" + fact["id"] + ")"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "type": "function",
                            "function": {"name": "read_c01_reference", "arguments": {"fact_id": fact["id"]}},
                        }
                    ],
                },
                {"role": "tool", "name": "read_c01_reference", "content": compact(data)},
                {
                    "role": "assistant",
                    "content": compact({"answer": fact[lang], "source": source["id"], "url": source["url"]}),
                },
            ]
            added.append(
                {
                    "id": "public-" + fact["id"] + "-" + lang,
                    "family": source["id"],
                    "language": lang,
                    "tools": [tool],
                    "messages": messages,
                }
            )
    (a.out / "references.jsonl").write_text("".join(compact(r) + "\n" for r in added))
    (a.out / "train.jsonl").write_bytes(
        (a.parent / "train.jsonl").read_bytes() + (a.out / "references.jsonl").read_bytes()
    )
    manifest = {
        "source": "C01 synthetic triage, approved opinion and cited public engineering references",
        "parent_train_sha256": parent["files"]["train.jsonl"],
        "human_reviews": parent["human_reviews"],
        "references": len(added),
        "files": {f: digest(a.out / f) for f in ("train.jsonl", "references.jsonl", "field-teacher.json")},
        "catalog_sha256": digest(CATALOG),
        "external_comparison": False,
    }
    (a.out / "dataset.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()

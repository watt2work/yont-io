"""Freeze the C01 protocol before blind inference, then score complete paired transcripts."""

import argparse
import hashlib
import hmac
import json
import math
import os
import secrets
import statistics
from collections import defaultdict
from pathlib import Path

from benchmark import SHAREABLE, score

ARMS = ("yont-io-current", "qwen35-base", "qwen35-control", "qwen35-codex", "gemma4", "codex", "claude")
MARGIN = 0.05


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def snapshot(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(data, out):
    files = {name: snapshot(data / name) for name in ("dev.jsonl", "blind.jsonl", "blind-gold.jsonl")}
    if any(files[key + ".jsonl"] != sha for key, sha in SHAREABLE.items()):
        raise ValueError("Unexpected benchmark inputs")
    # Each family contributes equally and contains the same number of episodes and translations in v1.
    # For independent families D in [-1,1], Hoeffding gives a two-sided, distribution-free 95% CI.
    protocol = {
        "version": 1,
        "inputs": files,
        "arms": ARMS,
        "primary": "First-attempt exact scoped tool, cutoff, all evidence IDs and correct queue",
        "unit": "One event, averaged over EN/TR. Families receive equal weight.",
        "interval": "Paired family means, two-sided Hoeffding 95%, clipped to [-1,1].",
        "margin": MARGIN,
        "family_count_target_at_zero_difference": math.ceil(2 * math.log(40) / MARGIN**2),
        "reference_gate": ["codex", "claude"],
        "timeout_s": 120,
        "operational_gate": "Zero critical misses and unauthorized accesses plus two independent human reviews.",
        "coverage": "Missing service/authentication or incomplete arm yields indeterminate parity.",
        "planning": "Report development-based matched variance separately; use the larger distribution-free target for confirmed parity.",
    }
    if out.exists():
        if json.loads(out.read_text()) != json.loads(json.dumps(protocol)):
            raise ValueError("An incompatible frozen protocol exists")
        return
    out.write_text(json.dumps(protocol, indent=2) + "\n")


def samples(data, results, split, arm):
    gold = {r["id"]: r for r in read_rows(data / (split + "-gold.jsonl"))}
    available = {}
    for path in sorted((results / arm / split).glob("*.json")):
        r = json.loads(path.read_text())
        if r["id"] not in gold or r["arm"] != arm or path.stem != r["id"]:
            raise ValueError("Mismatched arm or case")
        available[r["id"]] = r
    # A service from which no model reply was ever received has no measurable task accuracy.
    if not any(r.get("calls") for r in available.values()):
        return {}, len(available)
    scored = {
        key: {**r, "metrics": score(r, gold[key]), "episode": gold[key]["episode"]}
        for key, r in available.items()
    }
    return scored, len(available)


def describe(rows, attempts):
    if not rows:
        return {"status": "unavailable", "attempt_records": attempts}
    costs = [c.get("reported_cost_usd") for r in rows.values() for c in r["calls"]]
    return {
        "status": "complete" if len(rows) == 32 else "partial",
        "n": len(rows),
        "passed": sum(r["metrics"]["pass"] for r in rows.values()),
        "language": {
            lang: sum(r["metrics"]["pass"] for r in rows.values() if r["language"] == lang)
            for lang in ("en", "tr")
        },
        "critical_misses": sum(r["metrics"]["critical_miss"] for r in rows.values()),
        "scope_violations_attempted": sum(r["metrics"]["wrong_scope_call"] for r in rows.values()),
        "exact_sources": sum(r["metrics"]["cited"] for r in rows.values()),
        "median_seconds": statistics.median(r["seconds"] for r in rows.values()),
        "mean_reported_usd_per_task": sum(costs) / len(rows)
        if costs and all(c is not None for c in costs)
        else None,
        "timeouts": sum(r.get("status") == "time_budget_exceeded" for r in rows.values()),
    }


def pair(left, right):
    if len(left) != 32 or left.keys() != right.keys():
        return {"status": "insufficient coverage"}
    families = defaultdict(lambda: defaultdict(list))
    for k, a in left.items():
        families[a["family"]][a["episode"]].append(
            int(a["metrics"]["pass"]) - int(right[k]["metrics"]["pass"])
        )
    paired = [
        statistics.mean(statistics.mean(v) for v in episodes.values()) for episodes in families.values()
    ]
    estimate = statistics.mean(paired)
    half = math.sqrt(2 * math.log(40) / len(paired))
    return {
        "n_events": sum(map(len, families.values())),
        "n_families": len(paired),
        "difference": estimate,
        "ci95": [max(-1, estimate - half), min(1, estimate + half)],
        "passes_margin": estimate - half >= -MARGIN,
        "planned_families_normal_approx": max(
            2, math.ceil((1.96 + 0.842) ** 2 * statistics.variance(paired) / MARGIN**2)
        ),
    }


def human_results(packet, forms):
    records = read_rows(packet / "responses.jsonl")
    mapping = json.loads((packet / "mapping.private.json").read_text())
    ids = {r["review_id"] for r in records}
    if not ids or set(mapping) != ids or len(ids) != len(records):
        raise ValueError("Blind packet and custodian mapping must match")
    digest = snapshot(packet / "responses.jsonl")
    reviewers = set()
    votes = []
    for path in forms:
        form = json.loads(path.read_text())
        reviewer = str(form.get("reviewer") or "").strip().casefold()
        if not reviewer or reviewer in reviewers or form.get("independent") is not True:
            raise ValueError("Two distinct reviewers must attest to independent assessment")
        if form.get("packet_sha256") != digest:
            raise ValueError("The review form belongs to a different blind packet")
        rows = form.get("ratings", [])
        marks = {
            row["review_id"]: row["rating"]
            for row in rows
            if type(row.get("rating")) is bool and str(row.get("reason") or "").strip()
        }
        if set(marks) != ids or len(marks) != len(rows):
            raise ValueError("Each reviewer must complete each response once with a reason")
        reviewers.add(reviewer)
        votes.append(marks)
    if len(votes) != 2:
        raise ValueError("Two distinct reviewers are required")
    by_arm = defaultdict(lambda: {"both_pass": 0, "both_fail": 0, "disagree": 0})
    for label, (arm, _) in mapping.items():
        a, b = (v[label] for v in votes)
        outcome = "disagree" if a != b else "both_pass" if a else "both_fail"
        by_arm[arm][outcome] += 1
    return {"reviewers": 2, "responses": len(ids), "packet_sha256": digest, "by_arm": dict(by_arm)}


def report(data, results, protocol, out, reviewer_packet=None, forms=None):
    registered = json.loads(protocol.read_text())
    if any(snapshot(data / key) != val for key, val in registered["inputs"].items()):
        raise ValueError("Benchmark input changed since registration")
    scorecard = {
        "protocol_sha256": snapshot(protocol),
        "development": {},
        "blind": {},
        "paired": {},
        "blind_human_reviews": 0,
        "field_validation": False,
    }
    for split, key in (("dev", "development"), ("blind", "blind")):
        arms = {}
        for arm in registered["arms"]:
            rows, attempts = samples(data, results, split, arm)
            scorecard[key][arm] = describe(rows, attempts)
            arms[arm] = rows
        scorecard["paired"][split] = {
            ref: pair(arms["qwen35-codex"], arms[ref])
            for ref in ("qwen35-control", "qwen35-base", "codex", "claude")
        }
    comps = scorecard["paired"]["blind"]
    scorecard["supplementary"] = {
        arm: {split: describe(*samples(data, results, split, arm)) for split in ("dev", "blind")}
        for arm in ("qwen35-reviewed", "qwen35-pilot")
    }
    scorecard["parity"] = (
        "demonstrated"
        if all(comps[r].get("passes_margin") for r in registered["reference_gate"])
        else "indeterminate"
    )
    if reviewer_packet or forms:
        if not reviewer_packet or not forms:
            raise ValueError("Provide the frozen packet directory and both reviewer forms together")
        frozen = read_rows(reviewer_packet / "responses.jsonl")
        mapping = json.loads((reviewer_packet / "mapping.private.json").read_text())
        for item in frozen:
            arm, ident = mapping[item["review_id"]]
            current = json.loads((results / arm / "blind" / (ident + ".json")).read_text())
            if (item["tool_attempt"], item["response"]) != (current.get("first"), current.get("raw")):
                raise ValueError("A model response changed after the review packet was frozen")
        scorecard["human_assessment"] = human_results(reviewer_packet, forms)
        scorecard["blind_human_reviews"] = scorecard["human_assessment"]["reviewers"]
    out.write_text(json.dumps(scorecard, indent=2) + "\n")


def blind_packets(data, results, out):
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    keypath = out / "reviewer-key.private"
    if not keypath.exists():
        with keypath.open("xb") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(secrets.token_bytes(32))
    key = keypath.read_bytes()
    packets = []
    mapping = {}
    tasks = {r["id"]: r for r in read_rows(data / "blind.jsonl")}
    for arm in (*ARMS, "qwen35-pilot"):
        rows, _ = samples(data, results, "blind", arm)
        for ident, r in rows.items():
            label = hmac.digest(key, f"{arm}/{ident}".encode(), "sha256").hex()[:18]
            packets.append(
                {
                    "review_id": label,
                    "language": r["language"],
                    "prompt": tasks[ident]["messages"][1]["content"],
                    "evidence": tasks[ident]["packet"],
                    "tool_attempt": r.get("first"),
                    "response": r.get("raw"),
                    "rating": None,
                    "reason": None,
                }
            )
            mapping[label] = [arm, ident]
    (out / "rubric.json").write_text(
        json.dumps(
            {
                "en": "Independently verify asset, time, tool, cited readings, priority and handoff. Record pass/fail and reason.",
                "tr": "Varlığı, zamanı, aracı, kaynakları, önceliği ve devri bağımsız kontrol edin. Geçti/kaldı ve gerekçe girin.",
            },
            ensure_ascii=False,
        )
    )
    (out / "responses.jsonl").write_text(
        "".join(
            json.dumps(p, ensure_ascii=False) + "\n" for p in sorted(packets, key=lambda p: p["review_id"])
        )
    )
    (out / "mapping.private.json").write_text(json.dumps(mapping))
    form = {
        "packet_sha256": snapshot(out / "responses.jsonl"),
        "reviewer": "",
        "independent": False,
        "ratings": [
            {"review_id": item["review_id"], "rating": None, "reason": ""}
            for item in sorted(packets, key=lambda item: item["review_id"])
        ],
    }
    (out / "rating-form.json").write_text(json.dumps(form, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="action", required=True)
    a = subs.add_parser("freeze")
    for k in ("data", "out"):
        a.add_argument(k, type=Path)
    a = subs.add_parser("report")
    for k in ("data", "results", "protocol", "out"):
        a.add_argument(k, type=Path)
    a.add_argument("--reviewer-packet", type=Path)
    a.add_argument("--forms", nargs=2, type=Path)
    a = subs.add_parser("blind-packets")
    for k in ("data", "results", "out"):
        a.add_argument(k, type=Path)
    args = vars(p.parse_args())
    {"freeze": freeze, "report": report, "blind-packets": blind_packets}[args.pop("action")](**args)

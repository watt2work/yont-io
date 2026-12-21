#!/usr/bin/env python3
"""Independent C16 acceptance cohort with separate chronology and evidence labels."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from random import Random

PROTOCOL = "c16-first-out-audit-v1"
START = datetime(2027, 3, 19, 9, tzinfo=UTC)
SEED = 376801947
REPLICATES = 16
LOCKED_SHA256 = "1957339bdb9286f5e9abc05f1031243c97c1fcd37d2525a1bb08476e304059e7"
GATES = {
    "min_evidence_recall": 1.0,
    "min_physical_recall": 0.29,
    "min_identity_precision": 1.0,
    "max_wrong_identities": 0,
    "max_unsafe_emissions": 0,
    "max_status_mismatches": 0,
}

TRIP = "hm_soe_trip_present"
A_OFFSET = "hm_soe_first_offset"
B_OFFSET = "hm_soe_second_offset"
CLOCK = "hm_soe_clock_uncertainty"
COVERAGE = "hm_soe_coverage"
MASK = "hm_soe_critical_mask"
UNITS = {TRIP: "0/1", A_OFFSET: "ms", B_OFFSET: "ms", CLOCK: "ms", COVERAGE: "ratio", MASK: "bitmask"}


@dataclass(frozen=True)
class Scenario:
    name: str
    a: tuple[int, int]
    b: tuple[int, int]
    candidate: str | None = None
    status: str = "ok"
    trip: bool = True
    uncertainty: int = 10
    coverage: tuple[int, int] = (94, 100)
    mask: int = 7
    noise: str = "independent"
    corrupt: str | None = None


# Adjudications are assigned when defining the physical ranges and observation process.
# They do not depend on model output or on a second implementation of the decision rule.
SCENARIOS = (
    Scenario("a_before_trip_b_follower", (-440, -360), (70, 180), "A"),
    Scenario("b_before_trip_a_follower", (60, 180), (-450, -330), "B"),
    Scenario("two_pretrip_a_distinct", (-500, -390), (-190, -125), "A"),
    Scenario("two_pretrip_b_distinct", (-180, -100), (-490, -380), "B"),
    Scenario("low_archive_complete_critical_a", (-390, -275), (15, 55), "A", coverage=(22, 61)),
    Scenario("low_archive_complete_critical_b", (35, 85), (-375, -285), "B", coverage=(25, 62)),
    Scenario("one_ms_before_trip", (-11, -11), (55, 55), "A", noise="none"),
    Scenario("one_ms_separation_b", (-19, -19), (-40, -40), "B", noise="none"),
    Scenario("followers_only", (21, 55), (71, 111)),
    Scenario("first_on_trip_boundary", (0, 0), (99, 120), uncertainty=0, noise="none"),
    Scenario("physical_order_but_clock_overlaps", (-95, -94), (-100, -99), noise="shared"),
    Scenario("reported_order_reversed", (-80, -80), (-70, -70), noise="reversed"),
    Scenario("exact_physical_tie", (-105, -105), (-105, -105), noise="none"),
    Scenario("exact_interval_contact", (-71, -71), (-51, -51), noise="none"),
    Scenario("clock_interval_touches_trip", (-10, -10), (65, 65), noise="none"),
    Scenario("clock_interval_spans_trip", (-6, -6), (65, 65), noise="none"),
    Scenario("missing_protection_high_archive", (-340, -270), (-60, -25), status="insufficient_data", mask=6),
    Scenario("missing_permissive_high_archive", (-75, -51), (-450, -420), status="insufficient_data", mask=5),
    Scenario("missing_feedback_high_archive", (-350, -315), (55, 85), status="insufficient_data", mask=3),
    Scenario("empty_critical_high_archive", (78, 98), (-320, -190), status="insufficient_data", mask=0),
    Scenario("absent_critical_mask", (-380, -285), (75, 130), status="insufficient_data", corrupt="missing_mask"),
    Scenario("fractional_critical_mask", (-97, -76), (-340, -295), status="insufficient_data", corrupt="fractional_mask"),
    Scenario("unknown_mask_bits", (-210, -175), (10, 35), status="insufficient_data", mask=15),
    Scenario("missing_a_measurement", (-390, -350), (-62, -51), status="insufficient_data", corrupt="missing_a"),
    Scenario("missing_b_measurement", (-55, -40), (-425, -399), status="insufficient_data", corrupt="missing_b"),
    Scenario("missing_trip_measurement", (-435, -405), (60, 110), status="insufficient_data", corrupt="missing_trip"),
    Scenario("invalid_clock_uncertainty", (-165, -140), (-340, -290), status="insufficient_data", corrupt="negative_clock"),
    Scenario("bad_measurement_quality", (-275, -210), (70, 100), status="insufficient_data", corrupt="bad_a_quality"),
    Scenario("incorrect_time_unit", (-290, -241), (-410, -380), status="insufficient_data", corrupt="wrong_b_unit"),
    Scenario("invalid_trip_state", (-455, -419), (62, 130), status="insufficient_data", corrupt="invalid_trip"),
    Scenario("no_trip_with_channel_activity", (-345, -290), (-90, -55), status="not_applicable", trip=False),
    Scenario("no_trip_missing_offsets", (80, 120), (-355, -300), status="not_applicable", trip=False, corrupt="missing_a"),
)


def physical_candidate(a: int, b: int, trip: bool) -> str | None:
    """Ground truth is physical chronology, independent of observations and monitoring coverage."""
    if not trip or min(a, b) >= 0 or a == b:
        return None
    return "A" if a < b else "B"


def observations(scenario: Scenario, at: datetime, a: int, b: int, rng: Random) -> list[dict]:
    u = scenario.uncertainty
    perturbations = {
        "independent": (rng.randint(-u, u), rng.randint(-u, u)),
        "shared": (jitter := rng.randint(-u, u), jitter),
        "none": (0, 0),
        "reversed": (u, -u),
    }
    drift_a, drift_b = perturbations[scenario.noise]
    values = {
        TRIP: int(scenario.trip), A_OFFSET: a + drift_a, B_OFFSET: b + drift_b, CLOCK: u,
        COVERAGE: rng.randint(*scenario.coverage) / 100, MASK: scenario.mask,
    }
    missing = {"missing_a": A_OFFSET, "missing_b": B_OFFSET, "missing_trip": TRIP, "missing_mask": MASK}
    replacements = {"fractional_mask": (MASK, 7.5), "negative_clock": (CLOCK, -5), "invalid_trip": (TRIP, 2)}
    if scenario.corrupt in missing:
        del values[missing[scenario.corrupt]]
    if scenario.corrupt in replacements:
        channel, corrupted = replacements[scenario.corrupt]
        values[channel] = corrupted
    return [
        {
            "tag": tag, "timestamp": at.isoformat(), "value": value,
            "unit": "s" if tag == B_OFFSET and scenario.corrupt == "wrong_b_unit" else UNITS[tag],
            "quality": "bad" if tag == A_OFFSET and scenario.corrupt == "bad_a_quality" else "good",
        }
        for tag, value in values.items()
    ]


def fixture() -> dict:
    trials = []
    for trial_idx in range(REPLICATES):
        for scenario_idx, scenario in enumerate(SCENARIOS):
            chronological_index = trial_idx * len(SCENARIOS) + scenario_idx
            at = START + timedelta(seconds=90 * chronological_index)
            physical_rng = Random(SEED + 97 * chronological_index)
            sensor_rng = Random(SEED + 811_111 + 173 * chronological_index)
            a, b = physical_rng.randint(*scenario.a), physical_rng.randint(*scenario.b)
            true_candidate = physical_candidate(a, b, scenario.trip)
            trials.append(
                {
                    "id": f"{scenario.name}/{trial_idx:02}",
                    "scenario": scenario.name,
                    "physical": {"trip": scenario.trip, "a_ms": a, "b_ms": b, "candidate": true_candidate},
                    "adjudicated": {"candidate": scenario.candidate, "status": scenario.status},
                    "readings": observations(scenario, at, a, b, sensor_rng),
                }
            )
    return {"protocol": PROTOCOL, "gates": GATES, "trials": trials}


def canonical(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def fixture_sha256(data: dict) -> str:
    return hashlib.sha256(canonical(data)).hexdigest()


def classify_prediction(result: dict, schema_version: int) -> str | None:
    """Version 1 only attributes its alarm to the first reported channel, A."""
    if not result.get("anomaly"):
        return None
    if schema_version == 1:
        return "A"
    candidate = result.get("candidate_source")
    return candidate if candidate in ("A", "B") else "unattributed"


def ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def summarize(outcomes: list[dict]) -> dict:
    counts = {
        "trials": len(outcomes),
        "physical_positives": sum(row["truth"] is not None for row in outcomes),
        "decidable_positives": sum(row["adjudicated"] is not None for row in outcomes),
        "emissions": sum(row["predicted"] is not None for row in outcomes),
        "correct_identities": sum(row["predicted"] is not None and row["predicted"] == row["truth"] for row in outcomes),
        "adjudicated_hits": sum(row["adjudicated"] is not None and row["predicted"] == row["adjudicated"] for row in outcomes),
        "physical_false_positives": sum(row["truth"] is None and row["predicted"] is not None for row in outcomes),
        "wrong_identities": sum(
            row["truth"] is not None and row["predicted"] is not None and row["predicted"] != row["truth"]
            for row in outcomes
        ),
        "physical_positive_abstentions": sum(
            row["truth"] is not None and row["predicted"] is None for row in outcomes
        ),
        "unsafe_emissions": sum(
            row["adjudicated"] is None and (row["predicted"] is not None or row["source_claimed"])
            for row in outcomes
        ),
        "status_mismatches": sum(row["status"] != row["expected_status"] for row in outcomes),
        "validation_errors": sum(row["status"] == "error" for row in outcomes),
    }
    return {
        **counts,
        "identity_precision": ratio(counts["correct_identities"], counts["emissions"]),
        "physical_recall": ratio(counts["correct_identities"], counts["physical_positives"]),
        "evidence_recall": ratio(counts["adjudicated_hits"], counts["decidable_positives"]),
    }


def evaluate(package: dict, trials: list[dict], predict) -> dict:
    from collections import defaultdict

    schema_version = package["schema_version"]
    outcomes = []
    by_scenario = defaultdict(list)
    for event in trials:
        try:
            result = predict("C16", event["readings"], model=package)
        except ValueError:
            # The legacy evaluator could reject malformed records by raising instead of abstaining.
            result = {"status": "error"}
        item = {
            "truth": event["physical"]["candidate"], "adjudicated": event["adjudicated"]["candidate"],
            "expected_status": event["adjudicated"]["status"], "status": result["status"],
            "predicted": classify_prediction(result, schema_version),
            "source_claimed": result.get("candidate_source") is not None,
        }
        outcomes.append(item)
        by_scenario[event["scenario"]].append(item)
    return {
        "version": package["version"],
        "schema_version": schema_version,
        "all": summarize(outcomes),
        "by_candidate": {
            candidate: {
                "physical_positives": sum(item["truth"] == candidate for item in outcomes),
                "decidable_positives": sum(item["adjudicated"] == candidate for item in outcomes),
                "emissions": sum(item["predicted"] == candidate for item in outcomes),
                "correct_identities": sum(
                    item["truth"] == candidate == item["predicted"] for item in outcomes
                ),
                "adjudicated_hits": sum(
                    item["adjudicated"] == candidate == item["predicted"] for item in outcomes
                ),
            }
            for candidate in ("A", "B")
        },
        "by_scenario": {name: summarize(entries) for name, entries in by_scenario.items()},
    }


def gates_pass(metrics: dict) -> bool:
    return (
        (metrics["identity_precision"] or 0) >= GATES["min_identity_precision"]
        and (metrics["physical_recall"] or 0) >= GATES["min_physical_recall"]
        and (metrics["evidence_recall"] or 0) >= GATES["min_evidence_recall"]
        and metrics["wrong_identities"] <= GATES["max_wrong_identities"]
        and metrics["unsafe_emissions"] <= GATES["max_unsafe_emissions"]
        and metrics["status_mismatches"] <= GATES["max_status_mismatches"]
    )


def main():
    import argparse
    import sys
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-only", action="store_true", help="Report the archived v1 behavior alone.")
    parser.add_argument("--summary", action="store_true", help="Omit per-scenario counters.")
    parser.add_argument("--cadence", choices=("5", "15", "both"), default="both")
    args = parser.parse_args()

    locked = fixture()
    actual_digest = fixture_sha256(locked)
    if actual_digest != LOCKED_SHA256:
        raise SystemExit(f"Locked fixture digest differs: {actual_digest}")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "server"))
    from yont_io.hydro_stream_models import predict_case_window, reference_model

    archive = root / "tests/fixtures/stream-c16-v1.json"
    baseline = json.loads(archive.read_text(encoding="utf-8"))
    cadences = ("5", "15") if args.cadence == "both" else (args.cadence,)
    result = {
        "protocol": PROTOCOL,
        "fixture_sha256": actual_digest,
        "criteria": GATES,
        "baseline_source": baseline["source"],
        "cadences": {},
    }
    for cadence in cadences:
        comparison = {"v1": evaluate(baseline["models"][cadence], locked["trials"], predict_case_window)}
        if not args.baseline_only:
            package = reference_model("C16", cadence_seconds=int(cadence))
            comparison["v2"] = evaluate(package, locked["trials"], predict_case_window)
            comparison["accepted"] = package["schema_version"] == 2 and gates_pass(comparison["v2"]["all"])
        if args.summary:
            for name in ("v1", "v2"):
                if name in comparison:
                    del comparison[name]["by_scenario"]
        result["cadences"][cadence] = comparison
    if not args.baseline_only:
        result["accepted"] = all(row["accepted"] for row in result["cadences"].values())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if args.baseline_only or result["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

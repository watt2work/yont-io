"""Exercise the immutable independent C16 cohort through both actual predictor versions."""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/evaluate_hydro_first_out.py"
FIXTURE_SHA256 = "1957339bdb9286f5e9abc05f1031243c97c1fcd37d2525a1bb08476e304059e7"


def audit(*args):
    run = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=30)
    assert run.stdout, run.stderr
    return run, json.loads(run.stdout)


def test_archived_first_out_v1_baseline_matches_locked_cohort():
    run, report = audit("--summary", "--baseline-only")
    assert run.returncode == 0, run.stderr
    assert report["fixture_sha256"] == FIXTURE_SHA256
    for span in ("5", "15"):
        baseline = report["cadences"][span]["v1"]
        assert baseline["schema_version"] == 1
        summary = baseline["all"]
        assert summary["trials"] == 512
        assert summary["physical_positives"] == 432
        assert summary["decidable_positives"] == 128
        assert summary["emissions"] == 128
        assert summary["correct_identities"] == 128
        assert summary["adjudicated_hits"] == 48
        assert summary["unsafe_emissions"] == 80
        assert summary["validation_errors"] == 16
        assert baseline["by_candidate"]["A"]["correct_identities"] == 128
        assert baseline["by_candidate"]["B"]["emissions"] == 0


def test_c16_v2_passes_precommitted_independent_gates():
    run, report = audit("--summary")
    assert report["fixture_sha256"] == FIXTURE_SHA256
    assert run.returncode == 0, run.stdout
    assert report["accepted"]
    for span in ("5", "15"):
        upgraded = report["cadences"][span]["v2"]
        assert upgraded["schema_version"] == 2
        summary = upgraded["all"]
        assert summary["physical_positives"] == 432
        assert summary["correct_identities"] == 128
        assert summary["physical_positive_abstentions"] == 304
        assert summary["evidence_recall"] == 1
        assert summary["unsafe_emissions"] == 0
        assert summary["wrong_identities"] == 0
        assert summary["status_mismatches"] == 0
        assert upgraded["by_candidate"]["A"]["adjudicated_hits"] == 64
        assert upgraded["by_candidate"]["B"]["adjudicated_hits"] == 64

import csv
from collections import Counter
from pathlib import Path

from yont_io.hydro_quality import load_quality_test


def test_public_quality_windows_are_disjoint_and_injection_labels_are_independent():
    metadata, windows = load_quality_test()
    assert metadata["kind"] == "public-plant-injected"
    assert metadata["license"] == "CC BY 4.0"
    assert len(windows) >= 300
    assert len({key for key, _, _ in windows}) == len(windows)
    assert {key.split(":")[0] for key, _, _ in windows} == {"T1", "T2"}
    source = Path(__file__).resolve().parents[2] / "server/yont_io/hydro_data/kaplan_quality.csv"
    with source.open() as stream:
        records = list(csv.DictReader(stream))
    ends = {}
    labels = Counter()
    for record, (key, features, positive) in zip(records, windows, strict=True):
        turbine, start = key.split(":")
        assert int(start) >= ends.get(turbine, 0)
        ends[turbine] = int(start) + 120
        assert positive == (record["intervention"] != "untouched")
        assert 0 <= features["unchanged_ratio"] <= 1 and 0 <= features["missing_ratio"] <= 1
        labels[record["intervention"]] += 1
    assert all(labels[name] > 10 for name in ["untouched", "unit", "mapping", "freeze", "small_gap", "scale"])
    assert any(features["missing_ratio"] < 0.15 and record["intervention"] == "small_gap"
               for record, (_, features, _) in zip(records, windows, strict=True))

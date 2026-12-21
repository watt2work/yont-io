"""Grafana C16 panels must show confirmed-trip evidence without inventing missing data."""

import json
from pathlib import Path

from yont_io.hydro_monitor_api import GAUGES
from yont_io.hydro_stream_model_c16 import CRITICAL_GROUPS

DASHBOARD = (
    Path(__file__).resolve().parents[2] / "deploy/dokploy/hydro-monitor/panels/hydro.json"
)
SCOPE = 'site_id="demo-hes",equipment_id="generator-1",case_id="C16"'
NO_DATA = " or on() vector(-1)"


def test_confirmed_c16_trip_panels_are_scoped_and_keep_unknown_values_distinct():
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    panels = {panel["id"]: panel for panel in dashboard["panels"]}
    assert sorted(panels) == list(range(1, 12))
    assert dashboard["version"] > 1
    decision, age, groups = (panels[ident] for ident in (9, 10, 11))
    bottom = max(panel["gridPos"]["y"] + panel["gridPos"]["h"] for i, panel in panels.items() if i < 9)
    assert all(panel["gridPos"]["y"] >= bottom for panel in (decision, age, groups))
    assert all(panel["type"] == "stat" and "C16" in panel["title"] for panel in (decision, age, groups))

    targets = {
        "first_out_decision": decision["targets"],
        "first_out_trip_timestamp_seconds": age["targets"],
        "first_out_critical_group": groups["targets"],
    }
    assert GAUGES.keys() >= targets.keys()
    for metric, queries in targets.items():
        for query in queries:
            assert f"yont_io_hydro_monitor_{metric}{{{SCOPE}" in query["expr"]
            assert query["expr"].endswith(NO_DATA)
            assert query["instant"] is True and query["range"] is False

    decisions = decision["fieldConfig"]["defaults"]["mappings"][0]["options"]
    assert set(decisions) == {"-1", "0", "1", "2", "3", "4"}
    assert len({item["text"] for item in decisions.values()}) == 6
    assert age["fieldConfig"]["defaults"]["unit"] == "s"
    assert "time() -" in age["targets"][0]["expr"]
    # Elapsed time since a trip is informational, including long periods of normal operation.
    assert age["fieldConfig"]["defaults"]["color"]["mode"] == "fixed"

    for expected, query in zip(CRITICAL_GROUPS, groups["targets"], strict=True):
        assert f'group="{expected[1]}"' in query["expr"]
        assert " / " in query["legendFormat"]
    states = groups["fieldConfig"]["defaults"]["mappings"][0]["options"]
    assert set(states) == {"-1", "0", "1"}
    assert len({item["text"] for item in states.values()}) == 3

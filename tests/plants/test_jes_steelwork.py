"""The steelwork: the rack's bents and anchor bays, the canopy's crane clear of the machine,
the scene."""

from __future__ import annotations

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.jes import machine, steelwork  # noqa: E402
from plants.jes.layout import layout  # noqa: E402


def test_rack_bents_span_the_rack_and_anchor_bays_exist():
    lay = layout()
    a = steelwork.bents(lay.rack_span)
    assert a[0] == lay.rack_span[0] and a[-1] <= lay.rack_span[1]
    assert lay.rack_anchors and all(0 <= k < len(a) - 1 for k in lay.rack_anchors)


def test_tray_tier_is_below_the_pipes_and_above_head_height():
    lay = layout()
    tray = lay.rack_height - steelwork.TRAY_DROP
    assert 2.5 < tray < lay.rack_height - 1.0


def test_crane_clears_the_lines_below_and_the_rafters_above():
    lay = layout()
    rail = steelwork.RAIL + 0.02
    hook = rail + steelwork.HOOK - 0.45  # the parked hook's lowest point
    assert hook > lay.crossing_height + machine.INLET_R + 0.3  # the vapour lines into the turbines
    assert (
        steelwork.RUNWAY - steelwork.RUNWAY_D / 2 > lay.crossing_height + machine.INLET_R + 0.2
    )  # the girders
    assert rail + steelwork.CRAB_TOP < steelwork.EAVE - steelwork.RAFTER / 2  # under the rafters at the eaves


def test_scene_has_both_structures_and_their_parts():
    data = steelwork.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    assert set(doc["scenes"][0]["extras"]["names"]) == {"pipe-rack", "turbine-canopy"}
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in (
        "pipe-rack/bents",
        "pipe-rack/struts",
        "pipe-rack/trays",
        "pipe-rack/guides",
        "turbine-canopy/frames",
        "turbine-canopy/roof",
        "turbine-canopy/runway",
        "turbine-canopy/crane",
    ):
        assert key in ids, key
    for nd in doc["nodes"]:
        extras = nd.get("extras") or {}
        if extras.get("equipmentId"):
            assert extras.get("id") and extras.get("path"), nd.get("name")

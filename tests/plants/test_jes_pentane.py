"""The n-pentane store: its size against the published Ormat vessels, its nozzles, the scene."""

from __future__ import annotations

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import pentane  # noqa: E402


def _make(g):
    return lambda name: Kit(g, name, (0.0, 0.0), 0.0, -1.0e4)


def test_the_vessel_is_the_size_ormat_buys():
    # CD4 SEIR: "9,000 to 12,000 gallons (34 to 45 kl)"; Heber 2 and Puna: 10,000 gal.
    assert 34.0 <= pentane.volume() <= 46.0
    assert 2.5 <= pentane.DIAMETER <= 3.0
    assert pentane.length() < 11.0  # a 55 m3 Turkish-made tank is 11.0 m overall


def test_makeup_leaves_the_top_and_the_truck_fills_the_bottom():
    g = Gltf("t")
    _, ends = pentane.tank(_make(g), (0.0, 0.0, 0.0), "pentane-tank", False, "n-Pentan tankı")
    top = pentane.axis_height() + pentane.DIAMETER / 2
    bottom = pentane.CLEAR
    assert ends["makeup"][1] > top
    assert 0.3 < ends["fill"][1] < bottom
    assert abs(ends["fill"][0] - pentane.FILL_A) < 1e-9


def test_the_unloading_point_faces_the_truck_and_feeds_the_tank():
    g = Gltf("t")
    _, out = pentane.unloading(_make(g), (1.0, 0.0, -5.0), "fill-point", "Dolum noktası")
    assert out[0] == 1.0 and out[2] > -5.0 and 0.0 < out[1] < 1.0


def test_scene_has_the_parts_and_views():
    data = pentane.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "top", "inside", "unloading", "fire"} <= set(extras["viewpoints"])
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in (
        "slab",
        "saddles",
        "shell",
        "nozzles",
        "walkway",
        "deluge",
        "detection",
        "shell_cut",
        "liquid",
    ):
        assert f"pentane-tank/{key}" in ids, key
    assert "fill-point/station" in ids

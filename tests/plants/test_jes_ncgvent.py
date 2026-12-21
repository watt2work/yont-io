"""The gas vent on vaporizer II: its riser against Mis-1's CO2, its place, the scene."""

from __future__ import annotations

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import ncgvent  # noqa: E402


def _make(name):
    return Kit(Gltf("t"), name, (0.0, 0.0), 0.0, 0.0)


def test_the_riser_carries_the_start_up_co2_at_a_sane_speed():
    assert ncgvent.CO2_TH[0] > ncgvent.CO2_TH[1]  # Mis-1's gas fell from 2018 to 2019
    assert 10.0 < ncgvent.riser_velocity() < 60.0


def test_the_vent_stands_on_the_nozzle_and_opens_high():
    tip = (10.0, 4.0, -20.0)
    _, ends = ncgvent.vent(_make, tip, "ncg-vent", False, "Gaz tahliyesi")
    assert ends["in"] == (10.0, 4.0 + ncgvent.NECK, -20.0)
    out = ends["top"]
    assert out == (10.0 + ncgvent.RISER_A, 4.0 + ncgvent.RISER_TOP, -20.0)
    assert out[1] > 9.0  # well over the vaporizer's platform, CO2 is heavier than air


def test_scene_has_the_parts_and_views():
    data = ncgvent.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "vent", "inside", "top"} <= set(extras["viewpoints"])
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in ("pot", "instruments", "valves", "riser", "pot_cut"):
        assert f"ncg-vent/{key}" in ids, key

"""The condensate tanks: their low level against the feed pumps, their nozzles, the scene."""

from __future__ import annotations

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import feedpumps, receivers  # noqa: E402
from plants.jes.layout import layout  # noqa: E402


def _make(name):
    return Kit(Gltf("t"), name, (0.0, 0.0), 0.0, 0.0)


def test_low_level_is_inside_the_shell_and_sets_the_feed_pumps_suction():
    r = receivers.DIAMETER / 2
    assert receivers.AXIS - r < receivers.low_level() < receivers.AXIS
    assert receivers.low_level() == feedpumps.RECEIVER_LOW


def test_the_layout_tanks_are_the_modelled_ones():
    for tank in layout().receivers:
        assert (tank.diameter, tank.length) == (receivers.DIAMETER, receivers.LENGTH)


def test_nozzles_where_the_site_lines_end():
    _, ends = receivers.tank(_make, (10.0, 0.0, 5.0), "receiver-1", False, "Kondensat tankı I")
    r = receivers.DIAMETER / 2
    assert ends["in"] == (10.0 + receivers.IN_A, receivers.AXIS + r + receivers.NOZZLE, 5.0)
    assert ends["makeup"][0] == 10.0 + receivers.MAKEUP_A
    assert ends["out"] == (10.0, receivers.AXIS - r - receivers.OUT_DROP, 5.0)


def test_scene_has_the_parts_and_views():
    data = receivers.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "level", "inside", "top"} <= set(extras["viewpoints"])
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in ("saddles", "shell", "nozzles", "level"):
        assert f"receiver-1/{key}" in ids and f"receiver-2/{key}" in ids, key
    assert "receiver-2/shell_cut" in ids and "receiver-2/internals" in ids
    assert "receiver-1/internals" not in ids

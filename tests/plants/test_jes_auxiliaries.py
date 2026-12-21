"""The auxiliary systems: the fire water against the published Ormat plants, the yard inside the
fence and clear of the plant, the scene."""

from __future__ import annotations

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.jes import auxiliaries  # noqa: E402
from plants.jes.layout import layout  # noqa: E402


def test_fire_water_sits_between_dominica_and_casa_diablo():
    # Dominica (10 MW, Ormat-built): >500 m3; Casa Diablo IV (2 x 21 MW): ~1,290 m3.
    assert 500.0 < auxiliaries.tank_volume() < 1290.0


def test_the_yard_is_inside_the_fence_and_clear_of_the_control_building():
    lay = layout()
    a0, b0, a1, b1 = lay.fence
    ya, yb = lay.utility_yard
    for eq, (da, db) in auxiliaries.UNITS.items():
        fa, fb, _ = auxiliaries.FOOTPRINTS[eq]
        lo_a, hi_a = ya + da - fa / 2, ya + da + fa / 2
        lo_b, hi_b = yb + db - fb / 2, yb + db + fb / 2
        assert a0 + 2 < lo_a and hi_a < a1 - 2 and b0 + 2 < lo_b and hi_b < b1 - 2, eq
        assert hi_a < -60.0 or lo_a > -36.0 or hi_b < -54.0 or lo_b > -44.0, eq  # the control building
    for a, b in lay.hydrants:
        assert a0 < a < a1 and b0 < b < b1


def test_scene_has_every_unit_and_its_insides():
    data = auxiliaries.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert set(extras["names"]) == set(auxiliaries.UNITS) | {"fire-hydrants", "vapour-recovery"}
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in (
        "fire-water-tank/tank_cut",
        "fire-pump-house/pumps",
        "electrical-building/panels",
        "aux-transformer/transformer",
        "diesel-generator/genset",
        "air-compressors/compressors",
        "vapour-recovery/skid",
        "vapour-recovery/nitrogen",
        "fire-hydrants/hydrants",
    ):
        assert key in ids, key


def test_every_part_node_has_an_id_and_a_path():
    data = auxiliaries.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    for nd in doc["nodes"]:
        extras = nd.get("extras") or {}
        if extras.get("equipmentId"):
            assert extras.get("id") and extras.get("path"), nd.get("name")

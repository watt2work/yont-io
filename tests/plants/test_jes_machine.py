"""The JES turbine-generator scene (`plants.jes.machine`): parts, the turning shaft line, sizes."""

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.jes import machine as m  # noqa: E402


@pytest.fixture(scope="module")
def doc():
    glb = m.scene("jes")
    n = struct.unpack("<I", glb[12:16])[0]
    return json.loads(glb[20 : 20 + n])


def _parts(doc):
    return [node["extras"] for node in doc["nodes"] if "id" in node.get("extras", {})]


def test_every_part_names_its_asset_path_and_card(doc):
    parts = _parts(doc)
    assert len({p["id"] for p in parts}) >= 40
    for p in parts:
        assert p["equipmentId"] in {"generator-1", "turbine-1", "turbine-2"}
        assert p["part"] and p["info"] and p["path"][-1] == p["part"]
        assert len(p["explode"]) == 3


def test_each_turbine_has_its_casing_valves_seal_and_rotor(doc):
    ids = {p["id"] for p in _parts(doc)}
    for n in (1, 2):
        for key in (
            "vapour-chest",
            "casing",
            "exhaust-hood",
            "inlet-valves",
            "bypass",
            "seal-housing",
            "bearings",
        ):
            assert f"turbine-{n}/{key}" in ids
        assert f"turbine-{n}-rotor/rotor-{n}" in ids
    for key in ("frame", "stator", "cooler", "bearings", "terminal-box"):
        assert f"generator/{key}" in ids


def test_the_shaft_line_turns_with_the_unit_state_at_1500_rpm(doc):
    shafts = [n for n in doc["nodes"] if n["name"] == "Mil hattı" and "bind" in n.get("extras", {})]
    assert len(shafts) == 1
    bind = shafts[0]["extras"]["bind"]
    assert bind["signal"] == "unit_state" and bind["effect"] == "rotor"
    assert bind["ratio"] * 2 == m.RPM  # unit_state 2 = running
    assert shafts[0]["translation"][1] == m.SHAFT_Y
    # Everything that turns hangs under it: both turbine rotors, the couplings, the generator rotor.
    children = {
        doc["nodes"][k]["extras"]["id"]
        for k in shafts[0]["children"]
        if "id" in doc["nodes"][k].get("extras", {})
    }
    assert {"rotor/generator-rotor", "turbine-1-rotor/rotor-1", "turbine-2-rotor/rotor-2"} <= children


def test_the_turbines_follow_the_reference_design():
    t1, t2 = m.TURBINES
    assert (t1.stages, t2.stages) == (3, 2)  # 6.2 MW and 2.8 MW at 1500 rpm, 1.4 m mean diameter
    assert t1.exhaust_r > t2.exhaust_r  # level I carries more vapour volume
    # The blades lengthen along each turbine as the vapour expands.
    assert all(a < b for t in m.TURBINES for a, b in zip(t.blades, t.blades[1:], strict=False))
    # Blades fit inside the casing; stages stay inside it.
    assert all(m.MEAN_R + h / 2 < m.CASING_R - 0.05 for t in m.TURBINES for h in t.blades)
    assert t1.x(t1.duct_end) < -m.HOUSING[1] and t2.x(t2.duct_end) > m.HOUSING[1]
    # The set fits on the site's pedestal.
    assert max(t.duct_end for t in m.TURBINES) < m.PEDESTAL_SIZE[0] / 2

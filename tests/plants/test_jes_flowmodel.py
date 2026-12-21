"""The ORC cycle flow model for yont.io: the contract with the cycle tab (stations, flow meshes with
u along the flow in metres, fans, tags, viewpoints) and pipes clear of equipment and each other."""

from __future__ import annotations

import json
import struct

import pytest

np = pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.jes import flowmodel  # noqa: E402

CHANNELS = {
    "well_1_flow", "well_1_wellhead_temperature", "brine_supply_temperature", "brine_supply_flow",
    "exchanger_differential_pressure", "turbine_1_inlet_pressure", "turbine_1_inlet_temperature",
    "turbine_1_working_fluid_flow", "turbine_2_inlet_pressure", "turbine_2_inlet_temperature",
    "turbine_2_working_fluid_flow", "active_power", "condenser_1_condensing_pressure",
    "condenser_1_condensate_temperature", "condenser_1_fan_speed", "condenser_2_condensing_pressure",
    "condenser_2_condensate_temperature", "condenser_2_fan_speed", "outdoor_air_temperature",
    "reinjection_temperature", "auxiliary_power",
}  # fmt: skip


@pytest.fixture(scope="module")
def glb():
    data = flowmodel.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    return data, json.loads(data[20 : 20 + n]), 20 + n + 8


def _uv(data, doc, binoff, index):
    a = doc["accessors"][index]
    v = doc["bufferViews"][a["bufferView"]]
    start = binoff + v.get("byteOffset", 0) + a.get("byteOffset", 0)
    return np.ndarray((a["count"], 2), np.float32, data, start, (v.get("byteStride", 8), 4))


def test_pipes_clear_the_equipment_and_each_other():
    assert flowmodel.clashes() == []


def test_each_level_closes_its_loop_and_the_brine_runs_wells_to_reinjection():
    segs = flowmodel.segments()
    for loop in ("level1", "level2"):
        route = [(s.src, s.dst) for s in segs if s.loop == loop]
        assert all(a[1] == b[0] for a, b in zip(route, route[1:] + route[:1], strict=True)), route
    brine = [s for s in segs if s.loop == "brine"]
    assert brine[0].src == "wells" and brine[-1].dst == "reinjection"


def test_stations_carry_station_and_card_ids(glb):
    _, doc, _ = glb
    found = {nd["extras"]["station"]: nd["extras"]["equipmentId"] for nd in doc["nodes"]
             if "station" in (nd.get("extras") or {})}  # fmt: skip
    assert found == {sid: eq for sid, (eq, _) in flowmodel.STATIONS.items()}


def test_flow_meshes_run_u_along_the_flow_in_metres(glb):
    data, doc, binoff = glb
    flows = [nd for nd in doc["nodes"] if "flow" in (nd.get("extras") or {})]
    segs = flowmodel.segments()
    assert len(flows) == len(segs) == len({nd["mesh"] for nd in flows})
    for nd, sg in zip(flows, segs, strict=True):
        assert nd["extras"]["flow"] == {"loop": sg.loop, "medium": sg.medium}
        prim = doc["meshes"][nd["mesh"]]["primitives"][0]
        u = _uv(data, doc, binoff, prim["attributes"]["TEXCOORD_0"])[:, 0]
        assert u.min() == pytest.approx(0.0, abs=1e-4)
        assert u.max() == pytest.approx(sg.length(), rel=1e-3)
        assert doc["materials"][prim["material"]].get("alphaMode") != "BLEND"


def test_fans_turn_with_their_bank(glb):
    _, doc, _ = glb
    fans = [nd["extras"] for nd in doc["nodes"] if (nd.get("extras") or {}).get("bind")]
    assert len(fans) == 2 * flowmodel.FANS
    assert {f["equipmentId"] for f in fans} == {"condenser-1", "condenser-2"}
    assert all(f["bind"]["effect"] == "rotor" and f["bind"]["signal"] == "fan_speed" for f in fans)


def test_scene_extras_name_every_station_view_and_every_channel(glb):
    _, doc, _ = glb
    ex = doc["scenes"][0]["extras"]
    assert set(ex["viewpoints"]) == {"overview", *flowmodel.STATIONS} == set(ex["viewpointNames"])
    assert set(ex["tags"]) == CHANNELS
    assert {"minDistance", "maxDistance", "box"} <= set(ex["camera"])


def test_station_views_frame_their_tags_from_three_diameters_or_more():
    v = flowmodel.views()
    for sid, tags in flowmodel.STATION_TAGS.items():
        at, look = np.asarray(v[sid]["at"]), np.asarray(v[sid]["look"])
        axis = (look - at) / np.linalg.norm(look - at)
        for tag in tags:
            ray = np.asarray(flowmodel.TAGS[tag]) - at
            angle = np.degrees(np.arccos(ray @ axis / np.linalg.norm(ray)))
            assert angle < 21.0, (sid, tag, angle)
    for sid in flowmodel.STATIONS:
        assert np.linalg.norm(np.asarray(v[sid]["at"]) - np.asarray(v[sid]["look"])) >= 8.9


def test_casings_are_shells_with_enclosed_internals_in_every_vessel_station():
    import json
    import struct

    d = flowmodel.scene("jes")
    doc = json.loads(d[20 : 20 + struct.unpack_from("<I", d, 12)[0]])
    by = {}
    for nd in doc["nodes"]:
        e = nd.get("extras") or {}
        if "id" in e:
            assert e["id"].startswith(e["assembly"] + "/") and e["path"][0] == "ORC çevrimi"
            by.setdefault(e["assembly"], set()).update(k for k in ("shell", "enclosed") if e.get(k))
    for sid in ("vaporizer-1", "vaporizer-2", "preheaters", "recuperator-1", "recuperator-2", "receivers",
                "turbine-1", "turbine-2", "generator", "feedpumps", "reinjection"):  # fmt: skip
        assert by[sid] == {"shell", "enclosed"}, sid
    assert doc["scenes"][0]["extras"]["layout"]["cut_y"] == flowmodel.SHELL_Y

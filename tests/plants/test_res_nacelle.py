"""RES nacelle interior scene: inspectable parts, the camera room, the live binds."""

import pytest

np = pytest.importorskip("numpy")

from plants.core.gltf import read_glb  # noqa: E402
from plants.res import calibration as c  # noqa: E402
from plants.res import nacelle  # noqa: E402
from plants.res.layout import layout  # noqa: E402


@pytest.fixture(scope="module")
def doc():
    return read_glb(nacelle.scene("res-a", layout()))


@pytest.fixture(scope="module")
def extras(doc):
    return doc["scenes"][0]["extras"]


def _inside(point, box):
    return all(box[k] <= point[k] <= box[k + 3] for k in range(3))


def test_scene_is_an_indoor_room(extras):
    assert extras["scene"] == "nacelle"
    assert extras["title"] == "Nasel içi"
    camera = extras["camera"]
    assert camera["look"] == "around"
    assert camera["minDistance"] < 1.0 and camera["near"] < 0.1  # close work in a tight room
    assert extras["lighting"]["environment"] == "room"
    for lamp in extras["lighting"]["lamps"]["at"]:
        assert _inside(lamp, camera["box"])


def test_viewpoints_stand_in_the_room_and_have_names(extras):
    box = extras["camera"]["box"]
    assert set(extras["viewpointNames"]) == set(extras["viewpoints"])
    for name, view in extras["viewpoints"].items():
        assert _inside(view["at"], box), name
        assert np.linalg.norm(np.subtract(view["look"], view["at"])) > 0.5, name


def test_every_mesh_is_an_inspectable_part(doc):
    meshes = [n for n in doc["nodes"] if "mesh" in n]
    assert len(meshes) > 150
    for node in meshes:
        e = node.get("extras", {})
        assert e.get("equipmentId") == "wtg-1", node["name"]
        assert e.get("assembly", "").startswith("wtg-1-"), node["name"]
        assert e.get("path"), node["name"]
        if "id" in e:  # a named part: it explains itself and can be pulled apart
            assert len(e["info"]) > 20, node["name"]
            reach = max(map(abs, e["explode"]))
            assert len(e["explode"]) == 3 and reach <= 3.0, node["name"]  # stays in the room


def test_housings_open_onto_the_parts_inside(doc):
    flags = [n.get("extras", {}) for n in doc["nodes"]]
    shells = {e["id"].split("/")[-1] for e in flags if e.get("shell")}
    enclosed = {e["id"].split("/")[-1] for e in flags if e.get("enclosed")}
    assert {"gearbox-housing", "bearing-housing", "generator-frame", "hub-casting"} <= shells
    assert {"ring-gear", "planet-carrier", "stator", "generator-rotor"} <= enclosed


def test_rotor_and_fast_shaft_turn_with_the_gear_ratio(doc):
    binds = {
        n["name"]: n["extras"]["bind"]
        for n in doc["nodes"]
        if n.get("extras", {}).get("bind", {}).get("effect") == "rotor"
    }
    assert set(binds) == {"Rotor", "Hızlı mil"}
    slow, fast = binds["Rotor"], binds["Hızlı mil"]
    assert slow["signal"] == fast["signal"] == "rotor_speed"
    assert slow["direction"] == fast["direction"]
    assert fast["ratio"] == nacelle.GEAR_RATIO == pytest.approx(112.8)
    assert 0 < fast["visual"] < 1  # shown slowed down, or it is a blur


def test_heat_binds_follow_the_thermal_model(doc):
    heat = {}
    for node in doc["nodes"]:
        bind = node.get("extras", {}).get("bind", {})
        if bind.get("effect") == "heat":
            heat.setdefault(bind["signal"], set()).add((bind["low"], bind["high"]))
    assert set(heat) == set(c.THERMAL)
    for ranges in heat.values():
        assert len(ranges) == 1  # one colour scale per signal
        low, high = next(iter(ranges))
        assert low < high


def test_controller_screen_shows_turbine_signals(doc):
    display = next(
        n["extras"]["bind"]
        for n in doc["nodes"]
        if n.get("extras", {}).get("bind", {}).get("effect") == "display"
    )
    signals = {row[1] for row in display["rows"]}
    assert set(c.THERMAL) <= signals
    assert {"wind_speed", "rotor_speed", "pitch_angle"} <= signals
    assert display["state"] == ["wtg-1", "unit_state"]


def test_controller_screen_is_tall_enough_for_its_rows(doc):
    # display.js sizes its canvas from the face (512 px wide); six rows and a trend need ~0.9 tall.
    node = next(n for n in doc["nodes"] if n.get("extras", {}).get("bind", {}).get("effect") == "display")
    accessor = doc["accessors"][doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
    size = np.subtract(accessor["max"], accessor["min"])
    assert size[1] / max(size[0], size[2]) >= 0.9


# Glass, screens, lamps and see-through openings are the only plain materials; every other surface
# takes a texture from the structure library (3D quality standard: no flat-colour materials).
PLAIN = {"opening", "glass", "screen", "lamp", "lamp-green", "light"}


def test_every_solid_surface_is_textured(doc):
    for m in doc["materials"]:
        if m["name"] not in PLAIN:
            assert m.get("extras", {}).get("surface"), m["name"]

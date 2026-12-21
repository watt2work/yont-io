"""Machine hall scene of the HES plant (needs the `assets` dependency group)."""

from datetime import UTC, datetime

import pytest

pytest.importorskip("numpy")

from plants.core.gltf import read_glb  # noqa: E402
from plants.hes.layout import layout  # noqa: E402
from plants.hes.model import PRESETS, HesPlant  # noqa: E402
from plants.hes.scene import powerhouse_scene  # noqa: E402

LAY = layout(PRESETS["hes-a"])
VALVE_PARTS = {
    "Küresel giriş vanası (MIV)",
    "Vana bakım kapağı ve yatak kapakları",
    "Vana servomotoru ve ağırlıklı kol",
    "Bypass (dolum) hattı",
    "Vana hidrolik ünitesi",
}


@pytest.fixture(scope="module")
def doc():
    return read_glb(powerhouse_scene("hes-a", LAY))


def test_every_unit_has_its_equipment_and_live_binds(doc):
    nodes = [n.get("extras", {}) for n in doc["nodes"]]
    ids = {e.get("equipmentId") for e in nodes}
    binds = {
        (e.get("equipmentId"), e["bind"].get("signal"), e["bind"]["effect"]) for e in nodes if "bind" in e
    }
    for n in range(1, LAY.spec.units + 1):
        assert {f"generator-{n}", f"turbine-{n}"} <= ids
        assert (f"generator-{n}", "unit_state", "spin") in binds
        assert (f"generator-{n}", "unit_state", "opacity") in binds
        assert (f"generator-{n}", "stator_temperature", "heat") in binds
    spin = [n for n in doc["nodes"] if n.get("extras", {}).get("bind", {}).get("effect") == "spin"]
    assert all(n["extras"]["bind"]["rpm"] == LAY.unit.speed_rpm for n in spin)
    assert all(n["translation"][1] == 0.0 for n in spin)  # turned about the unit axis, placed by node


def test_board_screens_show_signals_the_simulator_sends(doc):
    start = datetime(2025, 5, 1, tzinfo=UTC)
    sent = {(x.equipment_id, x.signal) for x in HesPlant.preset("hes-a", start, 0).step(start, 10.0)}
    screens = [
        n["extras"]["bind"]
        for n in doc["nodes"]
        if n.get("extras", {}).get("bind", {}).get("effect") == "display"
    ]
    assert len(screens) == 3 * LAY.spec.units  # unit HMI, excitation and governor screens per unit
    for bind in screens:
        wanted = {(r[0], r[1]) for r in bind["rows"]}
        if "trend" in bind:
            wanted.add(tuple(bind["trend"][:2]))
        assert wanted and wanted <= sent


def test_every_unit_comes_apart_along_its_shaft(doc):
    nodes = [n.get("extras", {}) for n in doc["nodes"]]
    assert all("part" in e for e in nodes)  # everything is selectable
    for n in range(1, LAY.spec.units + 1):
        parts = {e["part"]: e for e in nodes if e.get("assembly") == f"unit-{n}"}
        for name in (
            "Rotor",
            "Stator çekirdeği ve sargıları",
            "Francis çarkı",
            "Ayar halkası",
            "Salyangoz ve sabit kanatlar",
        ):
            assert name in parts
        assert (
            parts["Rotor"]["explode"][1] > 0 > parts["Francis çarkı"]["explode"][1]
        )  # rotor up, runner down
        shaft = {
            k: e
            for k, e in parts.items()
            if k not in VALVE_PARTS and "explode" in e and "Distribütör" not in e.get("path", [])
        }
        assert all(e["explode"][0] == e["explode"][2] == 0 for e in shaft.values())
        assert VALVE_PARTS <= parts.keys()  # the inlet valve comes apart beside the unit
        assert any(parts[k]["explode"][0] or parts[k]["explode"][2] for k in VALVE_PARTS)


def test_viewpoints_and_camera_stay_inside_the_hall(doc):
    extras = doc["scenes"][0]["extras"]
    L, W, H = LAY.powerhouse_size
    x0, y0, z0, x1, y1, z1 = extras["camera"]["box"]
    assert -L / 2 < x0 < x1 < L / 2 and -W / 2 < z0 < z1 < W / 2 and 0 < y0 < y1 < H
    assert "overview" in extras["viewpoints"]
    for stop in extras["viewpoints"].values():
        x, y, z = stop["at"]
        assert -L / 2 < x < L / 2 and -W / 2 < z < W / 2 and 0 < y < H


def test_the_distributor_comes_apart_piece_by_piece(doc):
    """Every guide vane, lever and link is a part of its own under one path, so the inspection
    tree can open the distributor down to a single vane; ids are unique and stable."""
    nodes = [n.get("extras", {}) for n in doc["nodes"]]
    ids = {}
    for e in nodes:
        if "id" in e:
            assert ids.setdefault(e["id"], e["part"]) == e["part"]  # one id, one part
    for n in range(1, LAY.spec.units + 1):
        dist = {
            e["part"]: e
            for e in nodes
            if e.get("path", [])[:3] == [f"Ünite {n}", f"Türbin {n}", "Distribütör"]
        }
        for kind in ("Ayar kanadı", "Kanat kolu", "Bağlantı kolu"):
            assert sum(name.startswith(kind + " ") for name in dist) == 20
        assert {"Ayar halkası", "Alt halka"} <= dist.keys()
        for side in "AB":  # each servomotor opens down to its cylinder, rod, bracket, transmitter, lines
            servo = [e for e in dist.values() if e["path"][3:5] == ["Servomotorlar", f"Servomotor {side}"]]
            assert len(servo) == 5
        for name, e in dist.items():
            assert e["path"][-1] == name and e["id"].startswith(f"unit-{n}/")
            assert e["enclosed"]  # under the floor: drawn only while inspected
            if name.startswith("Ayar kanadı "):
                assert e["explode"][1] == 0 and (e["explode"][0] or e["explode"][2])  # out radially

"""The JES heat exchangers: sizes from the state table, ports for the piping, parts for the views."""

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import exchangers as ex  # noqa: E402

# State table, Case I (Şimşek & Güngör Çelik 2025): pentane flow and enthalpies (kJ/kg).
LEVEL_I, LEVEL_II = 98.69, 62.63


def test_duties_follow_the_state_table():
    assert ex.VAPORIZER_1.duty_kw == pytest.approx(LEVEL_I * (648.24 - 304.26), rel=0.002)
    assert ex.VAPORIZER_2.duty_kw == pytest.approx(LEVEL_II * (601.21 - 266.0), rel=0.002)
    assert ex.PREHEATER_1A.duty_kw + ex.PREHEATER_1B.duty_kw == pytest.approx(
        LEVEL_I * (304.26 - 220.66), rel=0.002
    )
    assert ex.PREHEATER_2.duty_kw == pytest.approx(LEVEL_II * (266.0 - 179.82), rel=0.002)


@pytest.mark.parametrize("shell", [s for train in ex.TRAINS for s in train], ids=lambda s: s.key)
def test_bundle_fits_its_shell_and_a_vaporizer_keeps_a_vapour_space(shell):
    inner = shell.rs - ex.WALL
    assert shell.bundle / 2 < inner
    assert shell.tubes * 3.1416 * ex.TUBE_OD * shell.tube_length == pytest.approx(shell.area, rel=0.01)
    if shell.vaporizer:
        assert inner - shell.bundle / 2 > 0.3  # room over the bundle for the liquid level and the vapour
        assert shell.rc < shell.rs and shell.cone > 0
    else:
        assert inner - shell.bundle / 2 < 0.1  # baffled: the bundle fills the shell


def _ports():
    g = Gltf("test")
    ex.materials(g)
    out = {}
    for start, shells in zip((-78.0, 18.0), ex.TRAINS, strict=True):
        _, ports, centres = ex.train(
            lambda name: Kit(g, name, (0.0, 0.0), 0.0, 0.0), start, 0.0, -16.0, shells, False
        )
        out.update(ports)
    return out, centres


def test_every_equipment_has_its_process_ports_brine_flowing_plus_a():
    ports, _ = _ports()
    assert set(ports) == {"vaporizer-1", "preheater-1", "vaporizer-2", "preheater-2"}
    for eq, p in ports.items():
        assert p["brine_in"][0] < p["brine_out"][0]
        assert p["brine_in"][2] == pytest.approx(-16.0)  # top nozzles on the train axis
        assert p["wf_in"][2] > -16.0  # pentane towards +b
        if eq.startswith("vaporizer"):
            assert p["vapour"][1] > p["brine_in"][1]
        else:
            assert p["wf_out"][0] < p["wf_in"][0]  # counterflow
    assert "vent" in ports["vaporizer-2"] and "vent" not in ports["vaporizer-1"]


def test_trains_keep_their_gaps():
    for shells in ex.TRAINS:
        assert ex.train_length(shells) == pytest.approx(
            sum(s.length for s in shells) + ex.GAP + (len(shells) - 2) * ex.PAIR_GAP
        )


@pytest.fixture(scope="module")
def doc():
    glb = ex.scene("jes")
    n = struct.unpack("<I", glb[12:16])[0]
    return json.loads(glb[20 : 20 + n])


def test_scene_parts_carry_their_card(doc):
    parts = {}
    for node in doc["nodes"]:
        e = node.get("extras", {})
        if "id" in e:
            parts.setdefault(e["id"], e)
    assert {"vaporizer-1/bundle", "vaporizer-1/platform", "vaporizer-1/level", "preheater-1a/bundle",
            "preheater-1b/cover-rear", "preheater-1/interconnect", "preheater-2/relief"} <= set(parts)  # fmt: skip
    for pid, e in parts.items():
        assert e["equipmentId"] in {"vaporizer-1", "vaporizer-2", "preheater-1", "preheater-2"}, pid
        assert e["info"] and e["path"][-1] == e["part"]
    assert all(parts[f"{k}/bundle"].get("enclosed") for k in ("vaporizer-1", "vaporizer-2", "preheater-2"))
    assert parts["vaporizer-1/shell"].get("shell")
    views = doc["scenes"][0]["extras"]["viewpoints"]
    assert {"overview", "vaporizer-1", "preheater-1a", "channel", "platform"} <= set(views)

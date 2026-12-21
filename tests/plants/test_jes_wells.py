"""The JES well pads: the wellhead stack, the separator's size for one well's flow, the ports, the scene."""

import json
import math
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import calibration as c  # noqa: E402
from plants.jes import wells  # noqa: E402


def make(name):
    return Kit(Gltf("t"), name, (0.0, 0.0), 0.0, 0.0)


def test_the_stack_starts_in_the_cellar_and_the_wing_is_in_reach():
    hs = wells.stack_heights(0.0)
    assert hs["conductor"][0] == pytest.approx(-wells.CELLAR[1])  # the casings end on the cellar floor
    assert hs["master"][0] < 1.0  # the master valve's handwheel is worked from the pad
    _, ends, yc = wells.tree(make, "well-1", "well-1", 0.0, True, False, "Kuyu")
    assert 1.2 < yc < 2.2
    assert ends["bore"][0] > 1.5  # past the wing valve and the choke
    assert ends["injection"][1] > yc  # the capillary enters through the tree cap


def test_the_reinjection_wing_meets_its_line():
    _, ends, yc = wells.tree(
        make, "brine-1", "reinjection", 0.0, False, False, "Reenjeksiyon", wing_h=wells.PIPE_AXIS
    )
    assert yc == pytest.approx(wells.PIPE_AXIS)
    assert ends["bore"][1] == pytest.approx(wells.PIPE_AXIS)


def test_the_separator_fits_one_wells_flow():
    brine = c.BRINE_FLOW_DESIGN / c.WELLS  # kg/s
    steam = 3.61 / c.WELLS  # kg/s, state table point 9 over the three wells
    area = math.pi * wells.SEP_R**2
    gas_velocity = steam / 4.2 / area  # saturated steam at ~8 bar is ~4.2 kg/m3
    assert gas_velocity < 0.5  # well under a Souders-Brown limit for a mist pad
    holdup = area * wells.SEP_SHELL / 2 / (brine / 905.0)  # s of brine in the lower half
    assert holdup > 60.0


def test_ports_sit_on_the_pad():
    _, ends = wells.separator(make, "well-1", "well-1", 0.0, False, "Kuyu")
    assert ends["in"][0] < wells.SEP_X - wells.SEP_R  # the inlet faces the well
    assert ends["brine"][1] - wells.PIPE_AXIS > 0.85  # room for the elbow down onto the line
    assert ends["steam"][1] > wells.SEP_BOTTOM + wells.SEP_SHELL


def test_scene_has_its_parts_and_views():
    data = wells.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "wellhead", "cellar", "casings", "separator", "inhibitor"} <= set(
        extras["viewpoints"]
    )
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in ("cellar", "casing_heads", "master", "gate", "cross", "top", "casings"):
        assert f"well-1/{key}" in ids
    for key in ("shell", "legs", "nozzles", "platform", "internals"):
        assert f"well-1-separator/{key}" in ids
    assert {"well-1-silencer/silencer", "well-1-inhibitor/skid", "well-1-rtu/rtu"} <= ids


def test_the_steam_rides_over_the_brine_line():
    from plants.jes.layout import Layout

    lay = Layout()
    assert wells.STEAM_RISE == lay.steam_rise
    assert wells.PIPE_AXIS == pytest.approx(lay.pipe_height + lay.insulated / 2)
    gap = wells.STEAM_RISE - lay.insulated / 2 - wells.STEAM_R
    assert gap > 0.4  # room for the portal's cross beam between the two lines

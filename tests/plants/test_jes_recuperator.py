"""The JES recuperator: duty from the state table, its surface and velocities, ports, the scene."""

import json
import math
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import calibration as c  # noqa: E402
from plants.jes import recuperator as rc  # noqa: E402

LEVEL_I = 98.69  # kg/s; h14 = 183.95 kJ/kg (saturated liquid), h16 = 220.66 (preheater I inlet)


def test_duty_is_the_feed_liquid_heating_of_the_state_table():
    h15 = 183.95 + c.LEVELS["hp"]["pump_kw"] / LEVEL_I
    assert rc.DUTY_KW == pytest.approx(LEVEL_I * (220.66 - h15), rel=0.002)
    assert rc.lmtd() == pytest.approx(15.1, abs=0.1)


def test_drawn_surface_carries_the_duty_and_the_velocities_are_sane():
    assert rc.area_needed() <= rc.area_drawn() < 1.1 * rc.area_needed()
    vapour = LEVEL_I / 4.6  # m3/s at 187 kPa, 85 °C
    assert 4.0 < vapour / (rc.FACE[0] * rc.FACE[1]) < 8.0  # m/s across the coil face
    tubes = rc.ROWS * rc.PER_ROW
    bore = math.pi / 4 * (0.0254 - 2 * 0.0021) ** 2
    assert 1.0 < LEVEL_I / 590.0 / (tubes * bore) < 2.5  # m/s of liquid in the tubes


def test_coils_and_headers_fit_inside_the_casing():
    w, h = rc.FACE[0] / 2 + rc.HEADER + 0.02, rc.FACE[1] / 2 + 0.04
    assert math.hypot(w, h) < rc.R - rc.WALL
    depth = (rc.ROWS - 1) * rc.ROW_PITCH + 2 * rc.FIN_R
    gaps = [b - a for a, b in zip(rc.COILS, rc.COILS[1:], strict=False)]
    assert min(gaps) > depth + 0.3  # room for the seal plates and the jumpers
    assert rc.COILS[-1] + depth / 2 < rc.HALF - rc.CONE  # all in the cylinder


def test_ports_join_the_ducts_at_the_axis_and_the_liquid_on_top():
    def make(name):
        return Kit(Gltf("t"), name, (0.0, 0.0), 0.0, 0.0)

    _, ends = rc.unit(make, (-24.0, 0.0, 6.0), 3.0, inside=False)
    assert ends["hot_in"] == pytest.approx((-24.0 + rc.HALF, 3.0, 6.0))
    assert ends["hot_out"] == pytest.approx((-24.0 - rc.HALF, 3.0, 6.0))
    assert ends["cold_in"][0] < ends["cold_out"][0]  # the liquid runs against the vapour
    assert min(ends["cold_in"][1], ends["cold_out"][1]) > 3.0 + rc.R


def test_scene_has_its_parts_and_views():
    data = rc.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "inlet", "coils", "manways", "saddles"} <= set(extras["viewpoints"])
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in ("casing", "coils", "headers", "seals", "nozzles", "manways", "instruments", "saddles"):
        assert f"recuperator-1/{key}" in ids

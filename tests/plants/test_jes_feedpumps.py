"""The JES feed pumps: duty from the state table, stages and NPSH depth, ports, the scene."""

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import calibration as c  # noqa: E402
from plants.jes import feedpumps as fp  # noqa: E402


@pytest.mark.parametrize(("lvl", "key"), [(1, "hp"), (2, "lp")])
def test_duty_follows_the_state_table(lvl, key):
    p, level = fp.PUMPS[lvl], c.LEVELS[key]
    assert p.flow == level["flow"]
    assert p.discharge_kpa == level["pump_discharge"]
    assert p.suction_kpa == level["condensing_pressure"]
    assert p.shaft_kw == level["pump_kw"]
    assert p.motor_kw >= p.shaft_kw  # the motor carries the table's shaft power
    assert p.hydraulic_kw < p.shaft_kw


@pytest.mark.parametrize("lvl", [1, 2])
def test_stages_and_can_are_sane(lvl):
    p = fp.PUMPS[lvl]
    u = 3.14159 * p.impeller_d * fp.RPM / 60.0
    psi = 2 * 9.81 * p.head / p.stages / u**2  # head coefficient per stage
    assert 0.4 < psi < 0.7
    assert p.bowl_d < p.can_od - 0.1  # the bowls hang free in the can
    can_area = 3.14159 / 4 * (p.can_od**2 - p.bowl_d**2)
    assert p.flow / fp.RHO / can_area < 2.5  # m/s down the can
    assert p.npsh_available > p.npsh_required  # the can buys the NPSH of saturated condensate
    assert p.first_stage < -2.5
    bowls = fp.BELL + p.stages * p.stage_h
    assert bowls < p.can_len - 1.0  # room for the column above the bowls


def test_ports_are_where_the_routes_expect_them():
    def make(name):
        return Kit(Gltf("t"), name, (0.0, 0.0), 0.0, 0.0)

    _, ends = fp.unit(make, (10.0, 2.0, 16.0), fp.PUMPS[1], "feed-pump-1a", inside=False)
    assert ends["suction"] == pytest.approx((10.0, 2.0 + fp.SUCTION_H, 16.0 + fp.OFFSET))
    assert ends["discharge"] == pytest.approx((10.0, 2.0 + fp.DISCHARGE_H, 16.0 - fp.OFFSET))


def test_scene_has_its_parts_and_views():
    data = fp.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "section", "bowls", "seal", "motor"} <= set(extras["viewpoints"])
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for eq in ("feed-pump-1a", "feed-pump-2a"):
        for key in (
            "can",
            "nozzles",
            "head",
            "seal",
            "stand",
            "guard",
            "coupling",
            "motor",
            "column",
            "bowls",
            "impellers",
        ):
            assert f"{eq}/{key}" in ids

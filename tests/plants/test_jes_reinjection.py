"""The JES reinjection pumps: duty, a single-stage pump that fits it, ports, the scene."""

import json
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.core.gltf import Gltf  # noqa: E402
from plants.core.kit import Kit  # noqa: E402
from plants.jes import calibration as c  # noqa: E402
from plants.jes import reinjection as rp  # noqa: E402
from plants.jes.layout import Layout  # noqa: E402


def test_two_pumps_carry_the_brine_at_the_suction_pressure():
    assert 2 * rp.FLOW == pytest.approx(c.BRINE_FLOW_DESIGN)
    assert rp.SUCTION_KPA == c.BRINE_PRESSURE_DESIGN - c.BRINE_EXCHANGER_DP_DESIGN  # 540 kPa
    assert len(Layout().reinjection_pumps) == 3  # two running, one standby


def test_one_stage_fits_the_head():
    assert 0.9 < rp.head_coefficient() < 1.2  # a single-stage impeller makes this head
    assert 10.0 < rp.specific_speed() < 40.0  # an overhung single-stage pump's range
    assert rp.shaft_kw() < rp.MOTOR_KW * 0.9  # the motor has margin


def test_the_shafts_sit_on_the_brine_lanes():
    lay = Layout()
    assert rp.AXIS == pytest.approx(lay.pipe_height + lay.insulated / 2)


def test_ports():
    def make(name):
        return Kit(Gltf("t"), name, (0.0, 0.0), 0.0, 0.0)

    _, ends = rp.unit(make, (70.0, 2.0, -30.5), "reinjection-pump-a", False, "Pompa A")
    assert ends["suction"] == pytest.approx((70.0 + rp.SUCTION_PORT, 2.0 + rp.AXIS, -30.5))
    assert ends["discharge"] == pytest.approx((70.0, 2.0 + rp.DISCHARGE_PORT, -30.5))
    assert rp.HEADER_H - rp.DISCHARGE_PORT > 0.5  # a straight riser into the header


def test_scene_has_its_parts_and_views():
    data = rp.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "pump", "impeller", "valves", "motor"} <= set(extras["viewpoints"])
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for eq in ("reinjection-pump-a", "reinjection-pump-b", "reinjection-pump-c"):
        for key in (
            "baseplate",
            "casing",
            "seal",
            "bearing_frame",
            "guard",
            "motor",
            "valves",
            "casing_cut",
            "impeller",
            "shaft",
        ):
            assert f"{eq}/{key}" in ids

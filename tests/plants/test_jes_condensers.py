"""The JES air-cooled condensers: fan count from the air flow, the tube slope, ports, the scene."""

import json
import math
import struct

import pytest

pytest.importorskip("numpy")  # the asset builders need the assets dependency group (uv sync --group assets)

from plants.jes import calibration as c  # noqa: E402
from plants.jes import condensers as cd  # noqa: E402
from plants.jes.layout import layout  # noqa: E402

# Ormat's measured fan (Don A. Campbell): 80-88 m3/s each; air at the fans after the bundles.
FAN_FLOW = (75.0, 90.0)


def _air_volume(level: dict) -> float:
    out = c.DESIGN_AIR + level["heat_rejected"] / (level["air_flow"] * c.CP_AIR)
    rho = 101.3 / (0.287 * (out + 273.15))
    return level["air_flow"] / rho


@pytest.mark.parametrize("key", ["hp", "lp"])
def test_fan_count_carries_the_state_table_air_flow(key):
    level = c.LEVELS[key]
    per_fan = _air_volume(level) / level["fans"]
    assert FAN_FLOW[0] <= per_fan <= FAN_FLOW[1]
    assert c.FAN_KW_TOTAL / sum(lv["fans"] for lv in c.LEVELS.values()) < 10.5  # kW, at most a measured fan


def test_banks_are_whole_bays_of_back_to_back_rows():
    for cond in layout().condensers:
        assert cond.bays * cond.fans_per_bay * cond.rows == cond.fans
        assert cond.width == pytest.approx(cond.rows * cond.tube)


def test_tubes_fall_from_the_inlet_to_the_outlet_and_the_deck_clears_them():
    cond = layout().condensers[0]
    drop = cd.tube_y(cond, 0.0) - cd.tube_y(cond, cond.tube)
    assert drop == pytest.approx(cond.tube * math.tan(math.radians(6.0)))
    assert cond.deck > cd.tube_y(cond, 0.0) + 0.5
    # The vapour headers (1.1 m out from the middle, at most the exhaust duct) pass under the bundles.
    from plants.jes import machine

    r = max(t.exhaust_r for t in machine.TURBINES) * 0.85
    assert cond.header_height + r < cd.tube_y(cond, 1.1) - 0.2


def test_bank_ports_sit_at_the_inlet_end_and_the_drain_edge():
    lay = layout()
    cond = lay.condensers[1]
    made = []

    def make(name):
        from plants.core.gltf import Gltf
        from plants.core.kit import Kit

        kit = Kit(Gltf("t"), name, (0.0, 0.0), 0.0, 0.0)
        made.append(kit)
        return kit

    _, ports, hubs = cd.bank(make, (0.0, 0.0, 0.0), cond, 2, inside=False, drain_bay=2)
    a, h, b = ports["inlet"]
    assert a < 0 and b == pytest.approx(cond.width / 2) and h == pytest.approx(cond.header_height)
    a, h, b = ports["drain"]
    assert 2 * cond.bay < a < 3 * cond.bay and b < 1.0 and h < cd.tube_y(cond, cond.tube)
    assert len(hubs) == cond.fans
    assert all(h_ > cond.deck for _, h_, _ in hubs)


def test_scene_has_its_parts_views_and_turning_fans():
    data = cd.scene("jes")
    n = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + n])
    extras = doc["scenes"][0]["extras"]
    assert {"overview", "deck", "under", "inlet", "headers"} <= set(extras["viewpoints"])
    ids = {(nd.get("extras") or {}).get("id") for nd in doc["nodes"]}
    for key in (
        "structure",
        "bundles",
        "tubes",
        "headers",
        "vapour",
        "condensate",
        "plenum",
        "deck",
        "drives",
    ):
        assert f"condenser-2/{key}" in ids
    binds = [nd["extras"]["bind"] for nd in doc["nodes"] if "bind" in (nd.get("extras") or {})]
    assert len(binds) == layout().condensers[1].fans
    assert {b["signal"] for b in binds} == {"fan_speed"}

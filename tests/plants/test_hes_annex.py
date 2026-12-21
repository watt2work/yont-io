"""Electrical room scene of the HES plant's control annex (needs the `assets` dependency group)."""

from datetime import UTC, datetime

import pytest

pytest.importorskip("numpy")

from plants.core.gltf import read_glb  # noqa: E402
from plants.hes import annex  # noqa: E402
from plants.hes.layout import layout  # noqa: E402
from plants.hes.model import PRESETS, HesPlant  # noqa: E402
from plants.hes.scene import annex_scene  # noqa: E402

LAY = layout(PRESETS["hes-a"])


@pytest.fixture(scope="module")
def doc():
    return read_glb(annex_scene("hes-a", LAY))


def _signals(bind) -> set:
    wanted = {(r[0], r[1]) for r in bind.get("rows", [])}
    for key in ("state", "bar", "trend"):
        if key in bind:
            wanted.add(tuple(bind[key][:2]))
    for node in bind.get("mimic", {}).get("nodes", []):
        for key in ("value", "state"):
            if key in node:
                wanted.add(tuple(node[key][:2]))
    return wanted


def test_screens_show_signals_the_simulator_sends(doc):
    d = doc
    start = datetime(2025, 5, 1, tzinfo=UTC)
    sent = {(x.equipment_id, x.signal) for x in HesPlant.preset("hes-a", start, 0).step(start, 10.0)}
    screens = [
        n["extras"]["bind"]
        for n in d["nodes"]
        if n.get("extras", {}).get("bind", {}).get("effect") == "display"
    ]
    # A meter on each generator feeder and on the station-service feeder.
    assert len(screens) == LAY.spec.units + 1
    for bind in screens:
        wanted = _signals(bind)
        assert wanted and wanted <= sent


def test_camera_and_viewpoints_stay_in_the_room(doc):
    extras = doc["scenes"][0]["extras"]
    assert extras["scene"] == "switchgear"
    assert extras["camera"]["look"] == "around"  # turns about itself: an orbit here hits the walls
    L = LAY.powerhouse_size[0]
    a0, a1, half = annex.bounds(L)
    floor, ceiling = 0.0, annex.SOFFIT
    x0, y0, z0, x1, y1, z1 = extras["camera"]["box"]
    assert a0 < x0 < x1 < a1 and -half < z0 < z1 < half and floor < y0 < y1 < ceiling
    assert "overview" in extras["viewpoints"]
    for stop in extras["viewpoints"].values():
        x, y, z = stop["at"]
        assert a0 < x < a1 and -half < z < half and floor < y < ceiling

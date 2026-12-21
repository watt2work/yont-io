"""JES 3D scene: equipment ids, the condenser fans and their binds, the plain's ground maps."""

import pytest

np = pytest.importorskip("numpy")

from plants.core.gltf import read_glb  # noqa: E402
from plants.jes import calibration as c  # noqa: E402
from plants.jes.layout import layout  # noqa: E402
from plants.jes.scene import plan, site_scene, to_scene  # noqa: E402
from plants.jes.terrain import GROUND, SOURCES, Ridge, _band  # noqa: E402


class Flat(Ridge):
    """A level plain at the datum's 150 m, so the scene builds without the elevation tiles."""

    def natural(self, x, z):
        return 147.0 + 0.0 * np.asarray(x, dtype=float) + 0.002 * np.asarray(z, dtype=float)


@pytest.fixture(scope="module")
def site():
    return site_scene("jes", layout(), Flat(road_width=5.0))


@pytest.fixture(scope="module")
def doc(site):
    return read_glb(site.glb)


def test_every_signal_equipment_is_in_the_scene(doc):
    ids = {n.get("extras", {}).get("equipmentId") for n in doc["nodes"]}
    expected = {"well-1", "well-2", "well-3", "brine-1", "turbine-1", "turbine-2", "condenser-1", "condenser-2",
                "generator-1", "meter-1"}  # fmt: skip
    assert expected <= ids


def test_condenser_fans_turn_with_fan_speed_about_a_vertical_axis(doc):
    binds = {}
    for node in doc["nodes"]:
        bind = node.get("extras", {}).get("bind")
        if bind:
            binds.setdefault(node["extras"]["equipmentId"], []).append(bind)
    assert len(binds["condenser-1"]) == c.LEVELS["hp"]["fans"]
    assert len(binds["condenser-2"]) == c.LEVELS["lp"]["fans"]
    fans = [b for eq, v in binds.items() if eq.startswith("condenser-") for b in v]
    assert all(b["signal"] == "fan_speed" and b["effect"] == "rotor" for b in fans)
    # The viewer turns a rotor node about its local x; the fan mount maps local x to world up.
    mount = next(n for n in doc["nodes"] if n["name"] == "condenser-1 fan 1")
    qx, qy, qz, qw = mount["rotation"]
    x_axis = (1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy + qz * qw), 2 * (qx * qz - qy * qw))
    assert x_axis == pytest.approx((0.0, 1.0, 0.0), abs=1e-5)


def test_scene_extras_name_the_views_and_label_every_well(site):
    extras = site.extras
    assert {"overview", "plant", "condenser", "turbine", "well"} <= set(extras["viewpoints"])
    texts = {label["text"] for label in extras["labels"]}
    assert {"Kuyu 1", "Kuyu 2", "Kuyu 3", "Kondenser 1", "Kondenser 2", "Jeneratör"} <= texts
    assert extras["terrain"]["ground"] == list(GROUND)
    assert extras["layout"]["condenser_fans"] == [48, 36]


def test_condenser_row_and_vessels_fit_inside_the_fence():
    lay = layout()
    a0, b0, a1, b1 = lay.fence
    assert lay.condenser_row < a1 - a0 - 20
    assert lay.condenser_b + lay.condensers[0].width < b1
    from plants.jes.exchangers import TRAINS, train_length

    for start, shells in zip(lay.vessel_starts, TRAINS, strict=True):
        assert start + train_length(shells) < lay.reinjection_pumps[0][0] - 4


def test_well_lines_tie_into_the_manifold_inside_the_fence():
    lay = layout()
    _, pipes, _ = plan(lay)
    ties = {to_scene(lay, lay.manifold_a, lay.header_b + k * lay.manifold_pitch) for k in (-1, 0, 1)}
    ends = {route[-1] for eq, route in pipes if eq.startswith("well")}
    assert ends == ties


def test_ground_maps_sum_to_full_weight_and_the_plain_is_mostly_vineyard():
    ground = Flat(road_width=5.0)
    splat = _band(ground, (-400.0, -400.0, 400.0, 400.0), (128, 128), 0, 128, "splat")
    assert (splat.sum(axis=-1) == 255).all()
    share = splat[..., GROUND.index("vineyard")].mean() / 255
    assert 0.4 < share < 0.85
    assert set(SOURCES) == set(GROUND)


def test_overhead_line_gets_a_tower_where_a_span_would_sag_too_low():
    import math

    from plants.jes.scene import LINE_CLEARANCE, line_towers, span_clearance

    def hill(x, z):
        return 60.0 * math.exp(-(((x - 320.0) / 120.0) ** 2))

    towers = line_towers([(0.0, 0.0), (640.0, 0.0)], hill, 154)
    assert len(towers) > 2
    for a, b in zip(towers, towers[1:], strict=False):
        assert span_clearance(a[:2], b[:2], hill, 154)[0] >= LINE_CLEARANCE
    # A span that already clears the ground keeps its mapped towers.
    assert len(line_towers([(0.0, 0.0), (300.0, 0.0)], lambda x, z: 0.0, 154)) == 2

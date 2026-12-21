"""RES 3D scene: turbine node trees and their binds, the ridge ground, the site frame."""

import math

import pytest

np = pytest.importorskip("numpy")

from plants.core.gltf import Gltf, read_glb  # noqa: E402
from plants.res import calibration as c  # noqa: E402
from plants.res import structures  # noqa: E402
from plants.res.layout import layout  # noqa: E402
from plants.res.scene import _line_exit, _materials, site_scene  # noqa: E402
from plants.res.site import _kv, row_frame  # noqa: E402
from plants.res.terrain import GROUND, SOURCES, Areas, Lines, Ridge, _band  # noqa: E402
from plants.res.turbine import MATERIALS, blade_sections, chord, twist_deg  # noqa: E402


@pytest.fixture(scope="module")
def site():
    return site_scene("res-a", layout())


@pytest.fixture(scope="module")
def doc(site):
    return read_glb(site.glb)


def _binds(doc):
    out = {}
    for node in doc["nodes"]:
        extras = node.get("extras", {})
        if "bind" in extras:
            out.setdefault(extras["equipmentId"], []).append((node["name"], extras["bind"]))
    return out


def test_every_turbine_has_yaw_rotor_and_three_pitch_binds(doc):
    binds = _binds(doc)
    assert sorted(binds, key=lambda k: int(k.split("-")[1])) == [f"wtg-{n}" for n in range(1, c.TURBINES + 1)]
    for items in binds.values():
        effects = sorted((b["signal"], b["effect"]) for _, b in items)
        assert effects == [("nacelle_position", "yaw"), ("pitch_angle", "pitch"), ("pitch_angle", "pitch"),
                           ("pitch_angle", "pitch"), ("rotor_speed", "rotor")]  # fmt: skip


def test_yaw_turns_the_rotor_to_the_compass_direction(doc):
    # Rotor faces local +x; yaw rotation.y = bearing - value must point it at `value`.
    yaw = next(n for n in doc["nodes"] if n.get("extras", {}).get("bind", {}).get("effect") == "yaw")
    bearing = yaw["extras"]["bind"]["bearing"]
    qy, qw = yaw["rotation"][1], yaw["rotation"][3]
    angle = 2 * math.atan2(qy, qw)  # rotation about y, +x towards -z
    facing = (bearing - math.degrees(angle)) % 360
    assert facing == pytest.approx(c.DIRECTION_MEAN_DEG, abs=0.01)


def test_rotor_reaches_the_rotor_radius():
    t = layout().turbine
    assert t.root_radius + t.blade_length == pytest.approx(t.rotor_diameter / 2, abs=0.01)
    assert t.blade_length == pytest.approx(44.0)  # the specification's blade
    assert t.tip_height == pytest.approx(c.HUB_HEIGHT_M + c.ROTOR_DIAMETER_M / 2)
    # Hub height counts from the ground: foundation top 0.2 m up, hub 1.7 m above the top flange.
    assert t.pedestal_height + t.tower_height + t.hub_above_flange == pytest.approx(t.hub_height)


def test_blade_planform_meets_the_specification():
    t = layout().turbine
    rings = blade_sections(t)
    span = rings[:, 0, 1]
    assert span.max() == pytest.approx(t.blade_length, abs=0.05)
    widths = [chord(t, s) for s in np.linspace(0.0, t.blade_length, 400)]
    assert max(widths) == pytest.approx(3.512, abs=0.01)
    assert chord(t, t.tip_chord_radius - t.root_radius) == pytest.approx(0.391, abs=0.005)
    assert chord(t, 0.0) == pytest.approx(t.blade_root_diameter)
    # The section's extent across the chord at the widest station matches the chord; the leading
    # edge points against the rotation (-z for the blade at the top, turning clockwise from upwind).
    k = int(np.argmin(np.abs(span - (t.max_chord_radius - t.root_radius))))
    tw = math.radians(twist_deg(t, float(span[k])))
    along = rings[k][:, 2] * math.cos(tw) - rings[k][:, 0] * math.sin(tw)
    assert along.max() - along.min() == pytest.approx(chord(t, float(span[k])), rel=0.01)
    lead = rings[k][int(np.argmin(along))]
    assert lead[2] < 0


def test_turbine_parts_are_shared_meshes(doc):
    # Every blade uses the same meshes (the shell, the bearing seam): one per material.
    blades = [n["mesh"] for n in doc["nodes"] if n["name"] == "Kanat" and "mesh" in n]
    assert sorted(blades.count(m) for m in set(blades)) == [3 * c.TURBINES] * len(set(blades))
    assert set(doc["scenes"][0]["extras"]["viewpoints"]) >= {"nacelle", "base"}


def test_scene_names_its_equipment_and_stops(site):
    extras = site.extras
    for n in range(1, c.TURBINES + 1):
        assert f"wtg-{n}" in extras["names"]
    assert "meter-1" in extras["names"]
    assert set(extras["viewpointNames"]) >= set(extras["viewpoints"])
    assert extras["terrain"]["ground"] == list(GROUND)
    assert extras["layout"]["installed_mw"] == pytest.approx(24.0)
    assert extras["stateNames"] == {"1": "Rüzgâr bekliyor"}


def test_turbines_stand_on_level_pads(site):
    ground = site.ground
    for x, z in [(float(x), float(ground.crest_z(x))) for x in np.linspace(-1500.0, 1500.0, c.TURBINES)]:
        level = ground.natural(x, z)
        for dx, dz in ((0, 0), (8, 0), (0, -8)):
            assert ground.height(x + dx, z + dz) == pytest.approx(level, abs=0.05)


def test_lines_nearest_and_areas_mask():
    lines = Lines([np.asarray([[0.0, 0.0], [100.0, 0.0]])])
    d, px, pz = lines.nearest(np.asarray([50.0, -10.0, 50.0]), np.asarray([3.0, 0.0, 500.0]))
    assert d[0] == pytest.approx(3.0) and px[0] == pytest.approx(50.0) and pz[0] == pytest.approx(0.0)
    assert d[1] == pytest.approx(10.0)
    assert d[2] == pytest.approx(1e5)  # beyond reach: just "far"
    areas = Areas({"forest": [np.asarray([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0], [0.0, 0.0]])]})
    assert areas.mask("forest", np.asarray([5.0, 15.0]), np.asarray([5.0, 5.0])).tolist() == [1.0, 0.0]


def test_ground_weights_cover_the_road_and_sum_to_one():
    ground = Ridge(roads=Lines([np.asarray([[-200.0, 0.0], [200.0, 0.0]])]))
    extent, size = (-100.0, -52.5, 100.0, 52.5), (40, 21)
    splat = _band(ground, extent, size, 0, size[1], "splat")
    assert splat.shape == (21, 40, 8)
    assert (splat.astype(int).sum(axis=-1) == 255).all()
    gravel = GROUND.index("gravel")
    assert splat[10, :, gravel].mean() > 200  # texel centres on the road axis (z = 0)
    assert splat[0, :, gravel].mean() < 30  # 50 m off the road


def test_row_frame_points_along_the_row():
    # A SE-NW row like the reference farm's: +x must run north-west.
    points = [(37.4452 + 0.0017 * k, 27.8054 - 0.0021 * k) for k in range(12)]
    frame = row_frame(points)
    assert 290 < frame.bearing < 340
    xs = [frame.to_local(*p)[0] for p in points]
    assert xs == sorted(xs)


def test_library_sources_cover_the_ground_set():
    assert set(SOURCES) == set(GROUND)


def test_osm_voltage_tags():
    assert _kv("154000") == 154
    assert _kv("380000;154000") == 380
    assert _kv("") == 0


def test_substation_gantry_and_line_exit():
    g = Gltf("test")
    _materials(g)
    tips = structures.substation(
        g, (100.0, -50.0), 0.3, 10.0, layout().substation_size, {"equipmentId": "meter-1"}
    )
    assert len(tips) == 3
    assert all(18.0 < p[1] < 24.0 for p in tips)  # strain strings under the gantry beam, ~12.6 m up
    # The yard turns so the line leaves towards -a: the gantry lies on the line's side of the centre.
    gantry = np.mean([(p[0], p[2]) for p in tips], axis=0) - (100.0, -50.0)
    assert gantry @ (-math.cos(0.3), -math.sin(0.3)) > 10.0
    line = np.asarray([[400.0, -50.0], [200.0, -50.0], [101.0, -50.0]])
    exit_ = _line_exit([line], (100.0, -50.0), 40.0)
    assert exit_ == pytest.approx((1.0, 0.0))


def test_line_towers_follow_the_line():
    pts = np.asarray([[0.0, 0.0], [300.0, 0.0], [600.0, 300.0]])
    headings = structures.tower_headings(pts)
    assert headings[0] == pytest.approx(0.0)
    assert headings[1] == pytest.approx(math.pi / 8)
    assert headings[2] == pytest.approx(math.pi / 4)
    g = Gltf("test")
    _materials(g)
    towers = [(float(x), float(z), 0.0, h) for (x, z), h in zip(pts, headings, strict=True)]
    structures.line(g, "ENH 380 kV", 380, towers)
    names = [n["name"] for n in g.doc["nodes"]]
    assert sum(n.startswith("ENH 380 kV iletken") for n in names) == 2  # one per span


def test_turbine_surfaces_are_textured(doc):
    by_name = {m["name"]: m for m in doc["materials"]}
    for name, (*_, surface) in MATERIALS.items():
        if name != "opening":  # the dark see-through holes stay plain
            assert by_name[name]["extras"]["surface"] == surface, name


@pytest.mark.parametrize("kv", [154, 380])
def test_tower_arms_start_on_the_legs(kv):
    spec = structures.TOWERS[kv]
    top0 = 0.72 * spec.height
    assert structures._body_width(spec, 0.0) == pytest.approx(spec.spread)
    assert structures._body_width(spec, top0) == pytest.approx(spec.waist)
    assert structures._body_width(spec, spec.height) == pytest.approx(0.3)
    g = Gltf("test")
    _materials(g)
    structures.line(g, "ENH", kv, [(0.0, 0.0, 0.0, 0.0)])
    tower = next(n for n in g.doc["nodes"] if n["name"] == "ENH")
    assert tower  # the arms are drawn by the RES code, rooted at the body width of their height
    for h, _ in spec.arms:
        assert spec.waist * 0.5 < structures._body_width(spec, h) < spec.spread

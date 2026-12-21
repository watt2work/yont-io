"""Terrain of the HES site scene (needs the `assets` dependency group)."""

import pytest

np = pytest.importorskip("numpy")

from plants.hes.layout import layout  # noqa: E402
from plants.hes.model import PRESETS  # noqa: E402
from plants.hes.terrain import GROUND, RiverPath, Valley, ground_maps, mesh_arrays  # noqa: E402

LAY = layout(PRESETS["hes-a"])


def test_vectorised_twins_match_the_layout():
    valley = Valley(LAY)
    for x in (-500.0, 0.0, 1234.5, LAY.river_length, LAY.river_length + 600):
        assert valley.river_z(x) == pytest.approx(LAY.river_z(x))
        assert valley.thalweg(min(max(x, 0.0), LAY.river_length + 200)) == pytest.approx(
            LAY.thalweg(min(max(x, 0.0), LAY.river_length + 200))
        )


def test_scalars_in_scalars_out_and_arrays_agree():
    valley = Valley(LAY)
    valley.cuts.append(("pad", (2000.0, 200.0, 20.0, 10.0, 600.0, 15.0)))
    xs, zs = np.array([0.0, 1500.0, 2000.0]), np.array([40.0, -300.0, 200.0])
    grid = valley.height(xs, zs)
    for x, z, h in zip(xs, zs, grid, strict=True):
        assert isinstance(valley.height(float(x), float(z)), float)
        assert valley.height(float(x), float(z)) == pytest.approx(h)
    assert valley.height(2000.0, 200.0) == pytest.approx(600.0)


def test_stream_bed_stays_below_the_banks():
    valley = Valley(LAY)
    for x in (200.0, 2000.0, 4000.0):
        bed = valley.height(x, LAY.river_z(x))
        assert bed <= LAY.thalweg(x) + 0.2
        assert valley.height(x, LAY.river_z(x) + 200) > bed + 30


def test_mesh_and_ground_maps_are_consistent():
    valley = Valley(LAY)
    positions, normals, indices = mesh_arrays(valley, [0.0, 10.0, 20.0], [-10.0, 0.0, 10.0, 20.0])
    assert positions.shape == (12, 3) and normals.shape == (12, 3) and indices.max() < 12
    assert np.allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-5)
    maps = ground_maps(valley, (-200.0, -300.0, 600.0, 300.0), (64, 48), (32, 24))
    assert maps.splat.shape == (24, 32, len(GROUND)) and maps.macro.shape == (48, 64, 4)
    assert (maps.splat.sum(axis=-1, dtype=np.int32) == 255).all()
    river = maps.splat[..., GROUND.index("river_bed")]
    assert river.max() > 200  # the stream crosses the patch


def test_river_path_by_chainage_follows_a_bend():
    # A U-bend: east 300 m, round a half circle of radius 100 m, back west 300 m.
    t = np.linspace(0, np.pi, 60)
    x = np.concatenate([np.linspace(-300, 0, 31), 100 * np.sin(t), np.linspace(0, -300, 31)])
    z = np.concatenate([np.zeros(31), 100 - 100 * np.cos(t), np.full(31, 200.0)])
    path = RiverPath.through(x, z, origin=(-100.0, 0.0), step=5.0)
    assert path.point(0.0) == pytest.approx((-100.0, 0.0), abs=0.5)
    assert path.heading(0.0) == pytest.approx(0.0, abs=1e-6)
    s, n = path.project(-100.0, 30.0)  # inside the bend, on the right of the eastward leg
    assert s == pytest.approx(0.0, abs=0.5) and n == pytest.approx(30.0, abs=0.5)
    s, n = path.project(-100.0, 230.0)  # beyond the westward leg: its left
    assert s == pytest.approx(100 + np.pi * 100 + 100, abs=1.5) and n == pytest.approx(-30.0, abs=0.5)
    field = path.field((-350.0, -150.0, 250.0, 350.0), step=5.0)
    xs, zs = np.array([-100.0, -100.0, 50.0]), np.array([30.0, 230.0, 100.0])
    d, fs = field.sample(xs, zs)
    exact_s, exact_n = path.project(xs, zs)
    assert np.allclose(d, np.abs(exact_n), atol=0.5) and np.allclose(fs, exact_s, atol=1.0)


def test_turned_pad_and_terrain_skirt():
    valley = Valley(LAY)
    valley.cuts.append(("pad", (2000.0, 200.0, 40.0, 4.0, 600.0, 5.0, np.pi / 2)))  # long side along z
    assert valley.height(2000.0, 235.0) == pytest.approx(600.0)
    assert valley.height(2035.0, 200.0) != pytest.approx(600.0)
    xs, zs = [0.0, 10.0, 20.0], [-10.0, 0.0, 10.0, 20.0]
    positions, normals, indices = mesh_arrays(valley, xs, zs, skirt=40.0)
    border = 2 * (len(xs) + len(zs)) - 4
    assert positions.shape == (12 + border + 1, 3) and indices.max() < len(positions)
    assert positions[12:, 1].max() < positions[:12, 1].min()

"""JES piping: every line on its ports, no clashes, the brine path and both ORC loops close."""

import pytest

np = pytest.importorskip("numpy")

from plants.jes.layout import layout  # noqa: E402
from plants.jes.piping import Frame, Piping  # noqa: E402
from plants.jes.scene import site_scene  # noqa: E402
from plants.jes.terrain import Ridge  # noqa: E402


class Flat(Ridge):
    def natural(self, x, z):
        return 147.0 + 0.0 * np.asarray(x, dtype=float) + 0.002 * np.asarray(z, dtype=float)


@pytest.fixture(scope="module")
def piping():
    return site_scene("jes", layout(), Flat(road_width=5.0)).piping


def test_no_port_is_left_open_and_no_line_ends_off_its_port(piping):
    assert piping.open_ends() == []
    assert len(piping.lines) > 50


def test_no_pipe_runs_through_another_pipe_or_through_equipment(piping):
    assert piping.clashes() == []


def test_every_well_reaches_reinjection_only_through_both_vaporizers(piping):
    for n in (1, 2, 3):
        assert "reinjection.bore" in piping.reaches(f"well-{n}.bore")
        for cut in ("vaporizer-1.brine_in", "vaporizer-2.brine_in"):
            assert "reinjection.bore" not in piping.reaches(f"well-{n}.bore", frozenset({cut}))
        # Both preheaters take brine; cutting one leaves the other.
        both = frozenset({"preheater-1.brine_in", "preheater-2.brine_in"})
        assert "reinjection.bore" not in piping.reaches(f"well-{n}.bore", both)
        assert f"well-{n}.silencer" in piping.reaches(f"well-{n}.bore")


@pytest.mark.parametrize("level", [1, 2])
def test_each_orc_level_is_a_closed_loop(piping, level):
    loop = [f"feed-pump-{level}a.discharge", f"preheater-{level}.wf_in", f"vaporizer-{level}.vapour",
            f"turbine-{level}.inlet", f"condenser-{level}.inlet", f"receiver-{level}.in"]  # fmt: skip
    if level == 1:
        loop[1:1] = ["recuperator-1.cold_in"]
        loop[5:5] = ["recuperator-1.hot_in"]
    reach = piping.reaches(loop[0])
    assert all(node in reach for node in loop)
    for pump in "ab":
        assert loop[0] in piping.reaches(f"feed-pump-{level}{pump}.suction")
    # The levels are separate loops: level I's fluid never reaches level II's turbine.
    other = 3 - level
    assert f"turbine-{other}.inlet" not in reach


def test_every_elevated_run_stands_on_posts_or_the_rack(piping):
    assert piping.unsupported == []
    assert len(piping.posts) > 60


# -- the checks themselves ---------------------------------------------------------------------
def _toy() -> Piping:
    pipes = Piping()
    fr = Frame((0.0, 0.0), 0.0)
    pipes.port("a.out", "a", fr, (0.0, 1.0, 0.0))
    pipes.port("b.in", "b", fr, (10.0, 1.0, 0.0))
    pipes.solid("box", "c", fr, (5.0, 1.0, 0.0), (1.0, 1.0, 1.0))
    return pipes, fr


def test_the_checks_catch_an_open_port_a_line_off_its_port_and_a_clash():
    pipes, fr = _toy()
    assert any("a.out" in p for p in pipes.open_ends())  # nothing drawn yet
    pipes.line(None, fr, "through the box", "brine", "a.out", "b.in", radius=0.2)
    assert pipes.open_ends() == []
    assert pipes.clashes() == ["through the box x box"]
    pipes, fr = _toy()
    pipes.line(None, fr, "round the box", "brine", "a.out", "b.in", [(0.0, 1.0, 2.0), (10.0, 1.0, 2.0)], 0.2)
    assert pipes.clashes() == []
    pipes.lines[0].path[-1] += np.array([0.0, 0.5, 0.0])  # moved off its port
    assert pipes.open_ends() == ["round the box: ends 0.50 m off b.in"]


def test_every_corner_has_room_for_an_elbow(piping):
    from plants.jes.piping import tight_corners

    tight = [(ln.name, *k) for ln in piping.lines for k in tight_corners(ln.local, ln.radius)]
    assert tight == []


def test_corners_are_drawn_as_circular_elbows():
    from plants.jes.piping import LONG_RADIUS, elbow_path

    r = 0.2
    path = elbow_path([(0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (5.0, 5.0, 0.0)], r)
    assert np.allclose(path[0], (0.0, 0.0, 0.0)) and np.allclose(path[-1], (5.0, 5.0, 0.0))
    bend = LONG_RADIUS * 2 * r
    centre = np.array([5.0 - bend, bend, 0.0])
    arc = path[1:-1]
    assert len(arc) >= 3
    assert np.allclose(np.linalg.norm(arc - centre, axis=1), bend)
    # A short run between two corners shares out its length: the elbows tighten but never cross.
    zig = elbow_path([(0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (5.0, 0.5, 0.0), (10.0, 0.5, 0.0)], r)
    assert np.all(np.diff(zig[:, 0]) >= -1e-9)


def test_separator_steam_reaches_vaporizer_ii_and_the_gas_vent(piping):
    for n in (1, 2, 3):
        reach = piping.reaches(f"well-{n}.bore")
        assert "vaporizer-2.steam_in" in reach
        assert "ncg-vent.in" in reach

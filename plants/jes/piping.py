"""Process piping of the JES scene: ports, lines, supports and the checks that keep them whole.

Every pipe of the scene is drawn through `Piping.line`, which starts and ends it on a named port
(an equipment nozzle, a pad outlet or a junction) and records it in scene coordinates. The
checks then hold the model to a plant's engineering standard:

- `open_ends`: every equipment port carries exactly one line, every junction at least two, and
  every line starts and ends on its ports (no pipe ends in the air);
- `clashes`: no pipe runs through another pipe or through a piece of equipment;
- `graph` / `reaches`: the process closes, wells -> separators -> exchangers -> reinjection, and
  each ORC level is a loop (pump -> preheater -> vaporizer -> turbine -> condenser -> pump).

Elevated runs get posts (`supports`) unless they lie on the pipe rack, so no line hangs free.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Frame:
    """A structure frame: `a` along the heading, `b` across it, heights in scene y."""

    origin: tuple[float, float]
    heading: float

    def scene(self, p) -> np.ndarray:
        a, h, b = (float(v) for v in p)
        c, s = math.cos(self.heading), math.sin(self.heading)
        return np.array([self.origin[0] + a * c - b * s, h, self.origin[1] + a * s + b * c])

    def local(self, p) -> np.ndarray:
        x, h, z = (float(v) for v in p)
        dx, dz = x - self.origin[0], z - self.origin[1]
        c, s = math.cos(self.heading), math.sin(self.heading)
        return np.array([dx * c + dz * s, h, -dx * s + dz * c])

    def local_all(self, points: np.ndarray) -> np.ndarray:
        d = np.asarray(points, float) - np.array([self.origin[0], 0.0, self.origin[1]])
        c, s = math.cos(self.heading), math.sin(self.heading)
        return np.stack([d[:, 0] * c + d[:, 2] * s, d[:, 1], -d[:, 0] * s + d[:, 2] * c], axis=1)


SCENE = Frame((0.0, 0.0), 0.0)


@dataclass
class Port:
    name: str
    equipment: str  # "" for a junction
    at: np.ndarray  # scene
    kind: str = "nozzle"  # nozzle | junction | source | sink


@dataclass
class Line:
    name: str
    fluid: str
    src: str
    dst: str
    path: np.ndarray  # scene, (n, 3)
    local: np.ndarray  # the frame's coordinates, as drawn
    radius: float
    frame: Frame
    supported: bool = True


@dataclass
class Solid:
    name: str
    equipment: str
    frame: Frame
    lo: np.ndarray  # local (a, h, b)
    hi: np.ndarray


def _segment_distance(points: np.ndarray, p0: np.ndarray, p1: np.ndarray) -> np.ndarray:
    """Distance of each point to the segment p0-p1."""
    d = p1 - p0
    length2 = float(d @ d)
    if length2 < 1e-12:
        return np.linalg.norm(points - p0, axis=1)
    t = np.clip((points - p0) @ d / length2, 0.0, 1.0)
    return np.linalg.norm(points - (p0 + t[:, None] * d), axis=1)


def _samples(path: np.ndarray, step: float = 0.25) -> np.ndarray:
    out = [path[:1]]
    for p0, p1 in zip(path, path[1:], strict=False):
        n = max(1, math.ceil(float(np.linalg.norm(p1 - p0)) / step))
        out.append(p0 + (p1 - p0) * (np.arange(1, n + 1)[:, None] / n))
    return np.vstack(out)


LONG_RADIUS = 1.5  # elbow centreline radius in pipe diameters (long-radius elbow, preferred)
SHORT_RADIUS = 1.0  # the tightest standard elbow (short radius); a corner needs room for it


def _turns(points: np.ndarray) -> list[float]:
    """Turning angle (radians) at every point of a polyline; 0 at its ends."""
    seg = np.diff(points, axis=0)
    unit = seg / np.linalg.norm(seg, axis=1, keepdims=True)
    cos = np.clip(np.einsum("ij,ij->i", unit[:-1], unit[1:]), -1.0, 1.0)
    return [0.0, *np.arccos(cos).tolist(), 0.0]


def tight_corners(points, radius: float) -> list[tuple[int, float, float]]:
    """Segments too short for short-radius elbows at both ends: (segment, length, needed)."""
    pts = np.asarray(points, float)
    turns = _turns(pts)
    tangent = [SHORT_RADIUS * 2 * radius * math.tan(min(t, math.radians(179)) / 2) for t in turns]
    out = []
    for k, length in enumerate(np.linalg.norm(np.diff(pts, axis=0), axis=1)):
        need = tangent[k] + tangent[k + 1]
        if need > length + 1e-6:
            out.append((k, float(length), need))
    return out


def elbow_path(points, radius: float, step: float = math.radians(12.0)) -> np.ndarray:
    """The polyline with every corner replaced by a circular elbow: long radius where the
    adjacent runs leave room, tighter where they do not (shared out between neighbouring
    corners). Ends stay where they are."""
    pts = np.asarray(points, float)
    if len(pts) < 3:
        return pts
    turns = _turns(pts)
    lengths = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    want = [LONG_RADIUS * 2 * radius * math.tan(min(t, math.radians(179)) / 2) for t in turns]
    tangent = list(want)
    for k, length in enumerate(lengths):  # share a short run between the corners at its ends
        total = want[k] + want[k + 1]
        if total > length:
            tangent[k] = min(tangent[k], length * want[k] / total)
            tangent[k + 1] = min(tangent[k + 1], length * want[k + 1] / total)
    out = [pts[0]]
    for k in range(1, len(pts) - 1):
        phi, t = turns[k], tangent[k]
        if phi < 1e-3 or t < 1e-4:
            out.append(pts[k])
            continue
        u_in = (pts[k] - pts[k - 1]) / lengths[k - 1]
        u_out = (pts[k + 1] - pts[k]) / lengths[k]
        n = u_out - (u_out @ u_in) * u_in
        n /= np.linalg.norm(n)
        r = t / math.tan(phi / 2)
        start = pts[k] - u_in * t
        centre = start + n * r
        steps = max(2, math.ceil(phi / step))
        out += [centre - n * r * math.cos(phi * s / steps) + u_in * r * math.sin(phi * s / steps)
                for s in range(steps + 1)]  # fmt: skip
    out.append(pts[-1])
    return np.asarray(out)


@dataclass
class Piping:
    ports: dict[str, Port] = field(default_factory=dict)
    lines: list[Line] = field(default_factory=list)
    solids: list[Solid] = field(default_factory=list)
    through: list[tuple[str, str]] = field(default_factory=list)  # flow inside equipment
    posts: list[tuple[Frame, np.ndarray, float]] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)  # stations where no post fits

    # -- registry ------------------------------------------------------------------------------
    def port(self, name: str, equipment: str, frame: Frame, at, kind: str = "nozzle") -> np.ndarray:
        if name in self.ports:
            raise ValueError(f"port {name} twice")
        self.ports[name] = Port(name, equipment, frame.scene(at), kind)
        return np.asarray(at, float)

    def junction(self, name: str, frame: Frame, at) -> np.ndarray:
        return self.port(name, "", frame, at, "junction")

    def flow(self, *ports: str) -> None:
        """Flow inside one piece of equipment, port to port in this order."""
        self.through += list(zip(ports, ports[1:], strict=False))

    def solid(self, name: str, equipment: str, frame: Frame, centre, size) -> None:
        c, s = np.asarray(centre, float), np.asarray(size, float) / 2
        self.solids.append(Solid(name, equipment, frame, c - s, c + s))

    def line(self, kit, frame: Frame, name: str, fluid: str, src: str, dst: str, via=(), radius: float = 0.2,
             style: dict | None = None, group: str = "", sides: int = 14, supported: bool = True) -> Line:  # fmt: skip
        """Draw a pipe from port `src` through the `via` points (frame coordinates) to port `dst`."""
        start, end = frame.local(self.ports[src].at), frame.local(self.ports[dst].at)
        local = np.vstack([start, *[np.asarray(p, float) for p in via], end])
        for p0, p1 in zip(local, local[1:], strict=False):
            if np.linalg.norm(p1 - p0) < 1e-6:
                raise ValueError(f"{name}: repeated point {p0}")
        if kit is not None:
            path = elbow_path(local, radius)
            kit.tube(path, [radius] * len(path), **(style or {}), sides=sides, group=group)
        line = Line(
            name, fluid, src, dst, np.array([frame.scene(p) for p in local]), local, radius, frame, supported
        )
        self.lines.append(line)
        return line

    def record(self, frame: Frame, name: str, fluid: str, src: str, dst: str, local, radius: float) -> Line:
        """A line drawn elsewhere (the field pipelines): checked like the others."""
        local = np.asarray(local, float)
        line = Line(
            name, fluid, src, dst, np.array([frame.scene(p) for p in local]), local, radius, frame, False
        )
        self.lines.append(line)
        return line

    # -- supports ------------------------------------------------------------------------------
    def supports(self, kit, frame: Frame, ground: float, rested=lambda p, r: False, spacing: float = 7.0,
                 group: str = "") -> None:  # fmt: skip
        """Posts under every horizontal run of this frame's lines that is off the ground, every
        `spacing` metres at most, moved along the run where a post would hit a pipe or equipment;
        `rested(point, radius)` marks runs that lie on a rack."""
        from ..core.parts import GALVANISED

        for line in [ln for ln in self.lines if ln.frame is frame and ln.supported]:
            r = line.radius
            for p0, p1 in zip(line.local, line.local[1:], strict=False):
                if abs(p0[1] - p1[1]) > 1e-6:
                    continue
                under = p0[1] - r - ground
                length = float(np.linalg.norm(p1 - p0))
                if under < 0.3 or length < 2.0:
                    continue
                u = (p1 - p0) / length
                n = max(1, math.ceil(length / spacing))
                stations = [length * k / n for k in range(1, n)] or [length / 2]
                for st in stations:
                    for shift in (0.0, 0.8, -0.8, 1.6, -1.6, 2.4, -2.4):
                        along = st + shift
                        if along < 0.7 or along > length - 0.7:
                            continue
                        p = p0 + u * along
                        if rested(p, r):
                            break
                        if self._post_free(frame, p, r, ground, line):
                            self._post(kit, p, r, ground, GALVANISED, group)
                            self.posts.append((frame, p, r))
                            break
                    else:
                        self.unsupported.append(
                            f"{line.name} at {np.round(frame.scene(p0 + u * st), 1).tolist()}"
                        )

    def _post(self, kit, p, r: float, ground: float, steel: dict, group: str) -> None:
        a, h, b = p
        top = h - r
        heavy = r > 0.5
        w = 0.35 if heavy else 0.16
        kit.block(
            (a, ground + 0.15, b), (w + 0.4, 0.3, w + 0.4), "formed_concrete", chamfer=0.02, group=group
        )
        kit.block((a, (ground + 0.3 + top - 0.08) / 2, b), (w, top - 0.08 - ground - 0.3, w), **steel, chamfer=0.005,
                  group=group)  # fmt: skip
        kit.block((a, top - 0.04, b), (w + 0.1, 0.08, 2 * r + 0.1), **steel, chamfer=0.005, group=group)

    def _post_free(self, frame: Frame, p, r: float, ground: float, own: Line) -> bool:
        a, h, b = p
        stem = np.array([frame.scene((a, y, b)) for y in np.arange(ground, h - r, 0.25)])
        if len(stem) == 0:
            return True
        for line in self.lines:
            if line is own:
                continue
            if self._near(stem, line, 0.25 + line.radius):
                return False
        for solid in self.solids:
            local = solid.frame.local_all(stem)
            if np.any(np.all((local >= solid.lo - 0.3) & (local <= solid.hi + 0.3), axis=1)):
                return False
        return True

    @staticmethod
    def _near(points: np.ndarray, line: Line, gap: float) -> bool:
        lo, hi = line.path.min(axis=0) - gap, line.path.max(axis=0) + gap
        inside = np.all((points >= lo) & (points <= hi), axis=1)
        if not inside.any():
            return False
        pts = points[inside]
        return any(
            (_segment_distance(pts, p0, p1) < gap).any()
            for p0, p1 in zip(line.path, line.path[1:], strict=False)
        )

    # -- checks --------------------------------------------------------------------------------
    def open_ends(self, tol: float = 1e-3) -> list[str]:
        """Ports without their line(s) and line ends off their ports."""
        problems = []
        use = {name: 0 for name in self.ports}
        for line in self.lines:
            for end, name in ((line.path[0], line.src), (line.path[-1], line.dst)):
                if name not in self.ports:
                    problems.append(f"{line.name}: unknown port {name}")
                    continue
                use[name] += 1
                gap = float(np.linalg.norm(end - self.ports[name].at))
                if gap > tol:
                    problems.append(f"{line.name}: ends {gap:.2f} m off {name}")
        for name, port in self.ports.items():
            need = 2 if port.kind == "junction" else 1
            if use[name] < need or (port.kind != "junction" and use[name] > 1):
                problems.append(f"{name}: {use[name]} line(s)")
        return problems

    def clashes(self, margin: float = 0.05) -> list[str]:
        """Pipes through other pipes (away from the junctions they share) or through equipment."""
        problems = []
        samples = [_samples(line.path) for line in self.lines]
        for i, a in enumerate(self.lines):
            for j in range(i + 1, len(self.lines)):
                b = self.lines[j]
                shared = [self.ports[n].at for n in {a.src, a.dst} & {b.src, b.dst}]
                pts = samples[i]
                for at in shared:
                    pts = pts[np.linalg.norm(pts - at, axis=1) > a.radius + b.radius + 1.2]
                if len(pts) and self._near(pts, b, a.radius + b.radius + margin):
                    problems.append(f"{a.name} x {b.name}")
        for line, pts in zip(self.lines, samples, strict=True):
            own = {self.ports[line.src].equipment, self.ports[line.dst].equipment} - {""}
            ends = [self.ports[line.src].at, self.ports[line.dst].at]
            for solid in self.solids:
                local = solid.frame.local_all(pts)
                grow = line.radius + margin
                inside = np.all((local >= solid.lo - grow) & (local <= solid.hi + grow), axis=1)
                if solid.equipment in own:
                    for at in ends:
                        inside &= np.linalg.norm(pts - at, axis=1) > line.radius + 2.5
                if inside.any():
                    problems.append(f"{line.name} x {solid.name}")
        return problems

    def graph(self) -> dict[str, set[str]]:
        edges: dict[str, set[str]] = {name: set() for name in self.ports}
        for line in self.lines:
            edges[line.src].add(line.dst)
        for src, dst in self.through:
            edges[src].add(dst)
        return edges

    def reaches(self, src: str, without: frozenset = frozenset()) -> set[str]:
        edges, seen, todo = self.graph(), set(), [src]
        while todo:
            node = todo.pop()
            if node in seen or node in without:
                continue
            seen.add(node)
            todo += list(edges[node])
        return seen

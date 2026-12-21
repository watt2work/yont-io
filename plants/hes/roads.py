"""Roads: the valley's public roads from OpenStreetMap and the plant's own access roads.

A plant in a valley without roads reads as a model on a table: every real plant is reached by
a road, and İkizdere's valley carries the D925 along the river. Each road here is a centreline
with a smooth grade line. The terrain is cut and filled to it (Valley.roads, in chunks with
their own bounds so hundreds of segments stay cheap) and the ground maps paint it: asphalt for
paved roads, gravel for tracks and the plant's service roads.

Access roads are routed on the natural ground with a grade limit (A* on a grid), from each
structure to the nearest public road, so on a steep slope they find switchbacks by themselves.
The OSM roads are open data (ODbL, attribution in the scene); the access roads are generated,
not surveyed (ASSUMPTION).
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

import numpy as np

STEP = 5.0  # m between centreline points
CHUNK = 20  # segments per terrain chunk
# Carriageway widths (m) by OSM highway class, and whether the class is paved unless tagged.
WIDTH = {"trunk": 10.0, "primary": 9.0, "secondary": 7.5, "tertiary": 5.5, "unclassified": 4.5, "track": 3.5}
PAVED = {"trunk", "primary", "secondary", "tertiary"}
UNPAVED = {"unpaved", "gravel", "dirt", "ground", "compacted", "fine_gravel", "earth", "grass", "mud", "sand"}


@dataclass
class Road:
    name: str
    points: np.ndarray  # (n, 3): x, elevation (m a.s.l.), z
    width: float
    paved: bool

    def chunks(self, blend: float):
        """(points, half width, blend, bounds) pieces for Valley.roads."""
        half = self.width / 2 + 0.5  # shoulders
        out = []
        for a in range(0, len(self.points) - 1, CHUNK):
            pts = self.points[a : a + CHUNK + 1]
            reach = half + blend
            bounds = (
                float(pts[:, 0].min() - reach),
                float(pts[:, 2].min() - reach),
                float(pts[:, 0].max() + reach),
                float(pts[:, 2].max() + reach),
            )
            out.append((pts, half, blend, bounds, self.paved))
        return out


def _resample(x, z, step: float = STEP):
    d = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
    if d[-1] < step:
        return x[:1], z[:1]
    s = np.arange(0.0, d[-1], step)
    return np.interp(s, d, x), np.interp(s, d, z)


def _smooth(v, window: int):
    """Moving average over `window` points, the ends mirrored."""
    pad = min(int(window) // 2, len(v) - 1)
    if pad < 1:
        return v
    k = 2 * pad + 1
    return np.convolve(np.pad(v, pad, mode="reflect"), np.ones(k) / k, mode="valid")


def _runs(mask):
    """(start, end) index ranges where mask is True."""
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(mask)))
    return out


def _outside(x, z, keep_out):
    """True where (x, z) is clear of every keep-out box (cx, cz, hx, hz, heading)."""
    ok = np.ones(len(x), dtype=bool)
    for cx, cz, hx, hz, heading in keep_out:
        c, s = math.cos(heading), math.sin(heading)
        lx, lz = (x - cx) * c + (z - cz) * s, -(x - cx) * s + (z - cz) * c
        ok &= ~((np.abs(lx) < hx) & (np.abs(lz) < hz))
    return ok


def grade_line(valley, x, z, window_m: float):
    """Elevations along a centreline: the natural ground, smoothed over `window_m`."""
    ground = np.asarray(valley.natural(x, z), dtype=np.float64)
    return _smooth(ground, int(window_m / STEP))


def osm_roads(ways, frame, valley, extent, keep_out=(), margin: float = 250.0) -> tuple[list[Road], list]:
    """Public roads inside `extent` (shrunk by `margin`, where the detailed terrain is) and the
    bridges among them as (points, width) for a deck each. Roads stop short of the stream
    (a crossing without a bridge in OSM would dam it) and of the plant's structures."""
    x0, z0, x1, z1 = extent[0] + margin, extent[1] + margin, extent[2] - margin, extent[3] - margin
    roads, bridges = [], []
    for w in ways:
        tags = w.get("tags", {})
        kind = tags.get("highway", "").removesuffix("_link")
        if kind not in WIDTH or tags.get("tunnel") in ("yes", "building_passage"):
            continue
        g = w["geometry"]
        gx, gz = frame.to_local([n["lat"] for n in g], [n["lon"] for n in g])
        x, z = _resample(np.asarray(gx, float), np.asarray(gz, float))
        if len(x) < 3:
            continue
        width = WIDTH[kind] * (0.75 if tags.get("highway", "").endswith("_link") else 1.0)
        paved = (
            tags.get("surface") not in UNPAVED
            if kind in PAVED
            else tags.get("surface") in ("asphalt", "paved")
        )
        name = tags.get("ref") or tags.get("name") or kind
        if tags.get("bridge") == "yes":
            inside = (x > x0) & (x < x1) & (z > z0) & (z < z1)
            if inside.all():
                level = grade_line(valley, x, z, 400.0)
                ends = np.interp(np.arange(len(x)), [0, len(x) - 1], [level[0], level[-1]])
                bridges.append((np.stack([x, ends, z], axis=1), width))
            continue
        d, _ = valley.channel(x, z)
        ok = (x > x0) & (x < x1) & (z > z0) & (z < z1) & (d > width / 2 + 10.0) & _outside(x, z, keep_out)
        for a, b in _runs(ok):
            if b - a < 8:  # under 40 m: a stub
                continue
            xs, zs = x[a:b], z[a:b]
            level = grade_line(valley, xs, zs, 120.0 if paved else 60.0)
            roads.append(Road(name, np.stack([xs, level, zs], axis=1), width, paved))
    return roads, bridges


def route(valley, start, goals, extent, cell: float = 8.0, grade: float = 0.12, margin: float = 500.0):
    """A* over the natural ground from `start` (x, z) to the nearest of `goals` ((n, 2) points),
    climbing at most `grade` per cell; the cost also weighs the cross slope (a road on a steep
    hillside needs deep cuts). Returns the path as (x, z) arrays, or None."""
    goals = np.asarray(goals, float)
    near = goals[np.argsort(np.hypot(goals[:, 0] - start[0], goals[:, 1] - start[1]))[:400]]
    bx0 = max(extent[0], min(start[0], near[:, 0].min()) - margin)
    bz0 = max(extent[1], min(start[1], near[:, 1].min()) - margin)
    bx1 = min(extent[2], max(start[0], near[:, 0].max()) + margin)
    bz1 = min(extent[3], max(start[1], near[:, 1].max()) + margin)
    xs, zs = np.arange(bx0, bx1, cell), np.arange(bz0, bz1, cell)
    xg, zg = np.meshgrid(xs, zs)
    h = np.asarray(valley.height(xg, zg), dtype=np.float64)  # with the platforms already levelled
    gz, gx = np.gradient(h, cell, cell)
    side = np.hypot(gx, gz)
    d, _ = valley.channel(xg, zg)
    blocked = d < 14.0  # no fording the stream
    nz, nx = h.shape

    def cell_of(px, pz):
        return int(round((pz - bz0) / cell)), int(round((px - bx0) / cell))

    goal_cells = set()
    for px, pz in near:
        i, j = cell_of(px, pz)
        if 0 <= i < nz and 0 <= j < nx:
            goal_cells.add((i, j))
    si, sj = cell_of(*start)
    if not goal_cells or not (0 <= si < nz and 0 <= sj < nx):
        return None
    gi = np.array([c[0] for c in goal_cells])
    gj = np.array([c[1] for c in goal_cells])

    def heuristic(i, j):
        return cell * float(np.min(np.hypot(gi - i, gj - j)))

    # 32 directions (moves up to 3 cells, ~11 degrees apart): on a 1:1 hillside only a line close
    # to the contour keeps a road grade, and 8 directions miss it by up to 22 degrees.
    steps = [
        (di, dj, math.hypot(di, dj) * cell)
        for di in range(-3, 4)
        for dj in range(-3, 4)
        if (di or dj) and math.gcd(abs(di), abs(dj)) == 1
    ]
    best = {(si, sj): 0.0}
    came = {}
    queue = [(heuristic(si, sj), 0.0, si, sj)]
    while queue:
        _, cost, i, j = heapq.heappop(queue)
        if (i, j) in goal_cells:
            path = [(i, j)]
            while path[-1] in came:
                path.append(came[path[-1]])
            path.reverse()
            px = np.array([bx0 + c[1] * cell for c in path])
            pz = np.array([bz0 + c[0] * cell for c in path])
            return px, pz
        if cost > best.get((i, j), math.inf):
            continue
        for di, dj, run in steps:
            a, b = i + di, j + dj
            if not (0 <= a < nz and 0 <= b < nx) or blocked[a, b] or blocked[(i + a) // 2, (j + b) // 2]:
                continue
            rise = abs(h[a, b] - h[i, j]) / run
            if rise > grade:
                continue
            new = cost + run * (1.0 + 2.5 * max(0.0, side[a, b] - 0.35) + 4.0 * rise)
            if new < best.get((a, b), math.inf):
                best[(a, b)] = new
                came[(a, b)] = (i, j)
                heapq.heappush(queue, (new + heuristic(a, b), new, a, b))
    return None


def _chaikin(x, z, rounds: int = 3):
    for _ in range(rounds):
        qx, qz = 0.75 * x[:-1] + 0.25 * x[1:], 0.75 * z[:-1] + 0.25 * z[1:]
        rx, rz = 0.25 * x[:-1] + 0.75 * x[1:], 0.25 * z[:-1] + 0.75 * z[1:]
        x = np.concatenate([[x[0]], np.ravel(np.column_stack([qx, rx])), [x[-1]]])
        z = np.concatenate([[z[0]], np.ravel(np.column_stack([qz, rz])), [z[-1]]])
    return x, z


def access_road(valley, name: str, start, level: float, roads: list[Road], extent, width: float = 4.5):
    """A service road from a structure's platform at `start` (x, z, platform elevation `level`)
    to the nearest public road, or None if no route keeps to a usable grade."""
    if not roads:
        return None
    goals = np.concatenate([r.points[:, [0, 2]] for r in roads])
    levels = np.concatenate([r.points[:, 1] for r in roads])
    for grade in (0.12, 0.16, 0.2):
        found = route(valley, start, goals, extent, grade=grade)
        if found is not None:
            break
    else:
        return None
    x, z = _chaikin(*found)
    x, z = _resample(x, z)
    if len(x) < 4:
        return None
    line = grade_line(valley, x, z, 50.0)
    # Tie the ends: the platform at the start, the public road's level at the junction.
    end = levels[int(np.argmin(np.hypot(goals[:, 0] - x[-1], goals[:, 1] - z[-1])))]
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
    a = np.clip(1 - s / 40.0, 0, 1)
    b = np.clip(1 - (s[-1] - s) / 30.0, 0, 1)
    line = line * (1 - a) * (1 - b) + level * a + end * b
    return Road(name, np.stack([x, line, z], axis=1), width, paved=True)

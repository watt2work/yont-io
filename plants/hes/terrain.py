"""Terrain of the representative valley: heights, the mesh and the generated ground maps.

The valley is not a real place (see the 3D quality standard): a V-shaped mountain-stream
valley with side gullies and rolling relief, fitted to the plant's elevations and cut where
the structures need platforms, pits and trenches. Every function takes scalars or numpy
arrays, so the scene builder can ask single points and the map builder whole grids.

Ground maps, on a regular grid over the terrain extent (row 0 at the smallest z):

- `splat`: weights of the eight ground materials of the terrain library (two RGBA images),
- `macro`: the far-field colour (RGB) and a brightness variation for close range (A),
- `normal`: the terrain normal from the full-resolution heights, finer than the mesh.
"""

import math
from dataclasses import dataclass, field

import numpy as np

from .layout import DATUM, Layout

# Ground materials in splat channel order; ids match the terrain library.
GROUND = (
    "forest_floor",  # forest seen from above: canopy and undergrowth (id kept for the splat layout)
    "meadow",  # clearings and disturbed ground grown over
    "mossy_rock",  # steep slopes still holding moss
    "bare_rock",  # cliffs
    "river_bed",  # stream gravel and cobbles
    "gravel",  # platforms, roads
    "cut_soil",  # fresh cut and fill slopes (unused once regrown)
    "bank",  # rocky ground along the banks
)

# Art direction: mean linear albedo of each ground material in a wet Black Sea valley in early
# summer. The library grades its textures to these, and the far-field image paints with them,
# so near and far agree. Far away, forest shows its canopy (BEECH, SPRUCE) instead of litter.
GROUND_COLOUR = {
    "forest_floor": (0.045, 0.068, 0.026),
    "meadow": (0.050, 0.080, 0.022),
    "mossy_rock": (0.110, 0.115, 0.075),
    "bare_rock": (0.130, 0.128, 0.118),
    "river_bed": (0.175, 0.160, 0.135),
    "gravel": (0.235, 0.228, 0.210),  # crushed limestone: yards and tracks read light grey
    "cut_soil": (0.090, 0.066, 0.040),
    "bank": (0.150, 0.140, 0.118),
}
FAR_COLOUR = GROUND_COLOUR
BEECH = (0.060, 0.095, 0.030)
ASPHALT = (0.034, 0.035, 0.037)  # weathered asphalt, linear
SPRUCE = (0.032, 0.058, 0.034)


# -- noise ------------------------------------------------------------------------------
def _hash(ix, iz, seed: int):
    # 32-bit integer hash; uint32 arithmetic wraps, which is the intended modulo.
    with np.errstate(over="ignore"):
        h = (
            np.asarray(ix).astype(np.uint32) * np.uint32(374761393)
            + np.asarray(iz).astype(np.uint32) * np.uint32(668265263)
            + np.uint32((seed * 144665) & 0xFFFFFFFF)
        )
        h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
        h = h ^ (h >> np.uint32(16))
    return (h & np.uint32(0xFFFFFF)).astype(np.float64) / float(0xFFFFFF)


def value_noise(x, z, seed: int = 0):
    """Smooth value noise in [-1, 1] with unit lattice spacing."""
    x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
    ix, iz = np.floor(x), np.floor(z)
    fx, fz = x - ix, z - iz
    ux, uz = fx * fx * (3 - 2 * fx), fz * fz * (3 - 2 * fz)
    ix, iz = ix.astype(np.int64), iz.astype(np.int64)
    a, b = _hash(ix, iz, seed), _hash(ix + 1, iz, seed)
    c, d = _hash(ix, iz + 1, seed), _hash(ix + 1, iz + 1, seed)
    return 2.0 * (a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz) - 1.0


def fbm(x, z, octaves: int, seed: int = 0, gain: float = 0.5):
    total, amplitude, scale, norm = 0.0, 1.0, 1.0, 0.0
    for k in range(octaves):
        # rotate each octave a little so the lattice never lines up
        angle = 0.6 * k
        ca, sa = math.cos(angle), math.sin(angle)
        total = total + amplitude * value_noise(
            scale * (ca * x - sa * z), scale * (sa * x + ca * z), seed + 17 * k
        )
        norm += amplitude
        amplitude *= gain
        scale *= 2.03
    return total / norm


def _smooth(edge0, edge1, v):
    t = np.clip((np.asarray(v, dtype=np.float64) - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _out(v):
    return float(v) if np.ndim(v) == 0 else v


# -- river axis -------------------------------------------------------------------------
@dataclass
class RiverPath:
    """The river axis by chainage s: metres along the channel, 0 at the weir, growing downstream.

    Vertices are evenly spaced. The scene places structures with `point` and `heading`, and
    the terrain asks `project` (or a precomputed `field`) how far a ground point is from the axis.
    """

    s: np.ndarray
    x: np.ndarray
    z: np.ndarray
    beds: np.ndarray  # river-bed elevation at each vertex, m a.s.l.

    @classmethod
    def through(cls, x, z, origin=(0.0, 0.0), step: float = 10.0, beds=None) -> "RiverPath":
        """Resample a polyline every `step` metres; s = 0 where it passes closest to `origin`."""
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        arc = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
        rough = cls(arc, x, z, np.zeros_like(x))
        zero = float(rough.project(*origin)[0])
        s = np.arange(zero - math.floor(zero / step) * step, arc[-1], step)
        rx, rz = np.interp(s, arc, x), np.interp(s, arc, z)
        b = np.zeros_like(s) if beds is None else np.interp(s, arc, beds)
        return cls(s - zero, rx, rz, b)

    def clipped(self, s0: float, s1: float) -> "RiverPath":
        keep = (self.s >= s0) & (self.s <= s1)
        return RiverPath(self.s[keep], self.x[keep], self.z[keep], self.beds[keep])

    def point(self, s):
        return _out(np.interp(s, self.s, self.x)), _out(np.interp(s, self.s, self.z))

    def bed(self, s):
        return _out(np.interp(s, self.s, self.beds))

    def heading(self, s: float, span: float = 30.0) -> float:
        """Direction of flow at s (radians from +x towards +z), smoothed over +-span."""
        ax, az = self.point(s - span)
        bx, bz = self.point(s + span)
        return math.atan2(bz - az, bx - ax)

    def normal(self, s: float) -> tuple[float, float]:
        """Unit vector square to the flow, towards +z of the local frame (the right bank)."""
        h = self.heading(s)
        return -math.sin(h), math.cos(h)

    def _segments(self):
        ex, ez = np.diff(self.x), np.diff(self.z)
        return self.x[:-1], self.z[:-1], ex, ez, np.maximum(np.hypot(ex, ez), 1e-9), self.s[:-1]

    @staticmethod
    def _nearest(qx, qz, segments, chunk: int = 2048):
        px, pz, ex, ez, length, s0 = segments
        s_out, n_out = np.empty(qx.size), np.empty(qx.size)
        for a in range(0, qx.size, chunk):
            cx, cz = qx[a : a + chunk, None], qz[a : a + chunk, None]
            t = np.clip(((cx - px) * ex + (cz - pz) * ez) / (length * length), 0.0, 1.0)
            dx, dz = cx - (px + t * ex), cz - (pz + t * ez)
            i = np.argmin(dx * dx + dz * dz, axis=1)
            rows = np.arange(i.size)
            s_out[a : a + chunk] = s0[i] + t[rows, i] * length[i]
            n_out[a : a + chunk] = (ex[i] * dz[rows, i] - ez[i] * dx[rows, i]) / length[i]
        return s_out, n_out

    def project(self, x, z):
        """Chainage and signed offset (+ on the right bank) of the nearest point on the axis."""
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        shape = np.broadcast(x, z).shape
        qx, qz = np.broadcast_to(x, shape).ravel(), np.broadcast_to(z, shape).ravel()
        s, n = self._nearest(qx, qz, self._segments())
        return _out(s.reshape(shape)), _out(n.reshape(shape))

    def field(self, extent, step: float = 8.0, tile: int = 32) -> "RiverField":
        """`project` on a grid over extent, tile by tile against only the segments that can be nearest."""
        x0, z0, x1, z1 = extent
        xs, zs = np.arange(x0, x1 + step, step), np.arange(z0, z1 + step, step)
        segments = self._segments()
        px, pz, ex, ez, length, _ = segments
        s_grid, n_grid = np.empty((xs.size, zs.size)), np.empty((xs.size, zs.size))
        reach = tile * step * math.sqrt(2)  # tile diagonal
        for i in range(0, xs.size, tile):
            for k in range(0, zs.size, tile):
                tx, tz = xs[i : i + tile], zs[k : k + tile]
                cx, cz = (tx[0] + tx[-1]) / 2, (tz[0] + tz[-1]) / 2
                t = np.clip(((cx - px) * ex + (cz - pz) * ez) / (length * length), 0.0, 1.0)
                dc = np.hypot(cx - (px + t * ex), cz - (pz + t * ez))
                keep = dc <= dc.min() + reach  # any other segment is farther from every point
                xg, zg = np.meshgrid(tx, tz, indexing="ij")
                s, n = self._nearest(xg.ravel(), zg.ravel(), tuple(a[keep] for a in segments))
                s_grid[i : i + tile, k : k + tile] = s.reshape(xg.shape)
                n_grid[i : i + tile, k : k + tile] = n.reshape(xg.shape)
        return RiverField(x0, z0, step, s_grid, n_grid)


@dataclass
class RiverField:
    """`RiverPath.project` precomputed on a grid, for whole height maps."""

    x0: float
    z0: float
    step: float
    s: np.ndarray  # (nx, nz)
    n: np.ndarray

    def sample(self, x, z):
        """Chainage and distance from the axis; far outside the grid the distance is huge."""
        fx = (np.asarray(x, dtype=np.float64) - self.x0) / self.step
        fz = (np.asarray(z, dtype=np.float64) - self.z0) / self.step
        nx, nz = self.s.shape
        inside = (fx >= 0) & (fx <= nx - 1) & (fz >= 0) & (fz <= nz - 1)
        i = np.clip(np.floor(fx).astype(np.int64), 0, nx - 2)
        k = np.clip(np.floor(fz).astype(np.int64), 0, nz - 2)
        u, v = np.clip(fx - i, 0, 1), np.clip(fz - k, 0, 1)

        def lerp(a):
            return (a[i, k] * (1 - u) + a[i + 1, k] * u) * (1 - v) + (
                a[i, k + 1] * (1 - u) + a[i + 1, k + 1] * u
            ) * v

        corners = np.stack([self.s[i, k], self.s[i + 1, k], self.s[i, k + 1], self.s[i + 1, k + 1]])
        # Near the axis the signed offset is smooth; where the nearest reach changes between
        # corners (far from the axis, inside bends) blend distances instead.
        same = np.ptp(corners, axis=0) < 3 * self.step
        d = np.where(same, np.abs(lerp(self.n)), lerp(np.abs(self.n)))
        s = np.where(same, lerp(self.s), corners[0])
        return np.where(inside, d, 1e5), s


def _local(x, z, cx, cz, angle):
    """Coordinates of (x, z) in a frame at (cx, cz) turned by `angle` (radians, +x towards +z)."""
    c, s = math.cos(angle), math.sin(angle)
    dx, dz = x - cx, z - cz
    return dx * c + dz * s, -dx * s + dz * c


# -- valley -----------------------------------------------------------------------------
@dataclass
class Valley:
    """A representative mountain-stream valley that fits the plant's elevations."""

    lay: Layout
    cuts: list = field(default_factory=list)  # (kind, params), applied in order
    # Gravelled yards (cx, cz, half a, half b, heading): the rest of a levelled platform is
    # grassed over. Without any, every levelled flat is gravel.
    yards: list = field(default_factory=list)
    # Road chunks (points (n, 3) x/elevation/z, half width, blend, bounds, paved), from
    # plants.hes.roads: cut and filled to their grade line before the structures' cuts.
    roads: list = field(default_factory=list)
    _path: RiverPath | None = field(default=None, init=False, repr=False)
    # Slope (rise over run, with jitter) where moss on rock, then bare rock, takes over.
    ROCK = (0.62, 0.92, 0.98, 1.30)
    REGROWN = False  # cut and fill slopes grown over (an old plant)

    @property
    def path(self) -> RiverPath:
        """The river axis by chainage; here chainage and x are nearly the same."""
        if self._path is None:
            xs = np.arange(-2000.0, self.lay.river_length + 1500.0, 5.0)
            self._path = RiverPath.through(
                xs, self.river_z(xs), origin=(0.0, float(self.river_z(0.0))), beds=self._bed(xs)
            )
        return self._path

    def channel(self, x, z):
        """Distance from the river axis and the chainage beside it."""
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        return np.abs(z - self.river_z(x)), x

    def bed_at(self, s):
        """River-bed elevation at chainage s, where the stream bed stays open."""
        return self.thalweg(np.clip(s, 0.0, self.lay.river_length + 200))

    def prepare(self) -> None:
        """Build caches before the valley is shared with worker processes."""

    # Vectorised twins of Layout.river_z and Layout.thalweg (tests keep them equal).
    def river_z(self, x):
        x = np.asarray(x, dtype=np.float64)
        return 18.0 * np.sin(x / 520.0) + 9.0 * np.sin(x / 190.0 + 1.3)

    def thalweg(self, x):
        lay = self.lay
        t = np.clip((np.asarray(x, dtype=np.float64) - lay.weir_x) / lay.river_length, 0.0, 1.0)
        fall = lay.thalweg_weir - lay.thalweg_tailrace
        return lay.thalweg_weir - fall * (0.85 * t + 0.15 * t * t)

    def _bed(self, x):
        x = np.asarray(x, dtype=np.float64)
        bed = self.thalweg(np.clip(x, 0.0, self.lay.river_length + 200))
        return bed + np.where(x < 0, -x * 0.035, 0.0)  # the stream keeps climbing upstream

    def natural(self, x, z):
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        d = z - self.river_z(x)
        floor = 22.0
        reach = np.maximum(0.0, np.abs(d) - floor)
        slope = np.where(d > 0, 0.66, 0.58)
        rise = np.maximum(0.0, slope * reach - 0.00025 * reach * reach)  # slopes ease off to the ridges
        ramp = np.minimum(1.0, reach / 220.0)
        # Rolling relief, then side gullies running down to the stream (stretched across the valley).
        relief = 34.0 * fbm(x / 520.0, z / 520.0, 4, seed=3)
        warp = 0.35 * value_noise(x / 900.0, z / 900.0, seed=11)
        gully = _smooth(0.45, 1.0, 1.0 - np.abs(fbm(x / 380.0 + warp, z / 1300.0, 3, seed=5)))
        gully = gully * np.minimum(1.0, reach / 200.0)
        spur = 0.5 + 0.5 * value_noise(x / 600.0, z / 600.0, seed=9)
        h = self._bed(x) + rise + ramp * relief - (10.0 + 18.0 * spur) * gully
        return _out(h + 0.4 * np.minimum(np.abs(d), floor) / floor)

    def height(self, x, z):
        return _out(self.surface(x, z)[0])

    def surface(self, x, z):
        """Finished ground and the natural ground under it, as arrays."""
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        natural = np.asarray(self.natural(x, z), dtype=np.float64)
        h = natural
        if self.roads:
            h = natural.copy()
            for idx, dist, level, chunk in self._near_roads(x, z):
                blend = chunk[2]
                w = np.where(dist < blend, 0.5 + 0.5 * np.cos(np.pi * np.minimum(dist, blend) / blend), 0.0)
                flat = h.reshape(-1)
                flat[idx] += (level - flat[idx]) * w
        for kind, p in self.cuts:
            if kind == "pad":  # flat platform with a smooth blend, optionally turned
                cx, cz, hx, hz, level, blend, *turn = p
                lx, lz = _local(x, z, cx, cz, turn[0] if turn else 0.0)
                dist = np.hypot(np.maximum(0.0, np.abs(lx) - hx), np.maximum(0.0, np.abs(lz) - hz))
                w = np.where(dist < blend, 0.5 + 0.5 * np.cos(np.pi * np.minimum(dist, blend) / blend), 0.0)
                h = h + (level - h) * w
            elif kind == "pit":  # basin footprint dug to its floor (walls hide the edges)
                cx, cz, hx, hz, level, *turn = p
                lx, lz = _local(x, z, cx, cz, turn[0] if turn else 0.0)
                inside = (np.abs(lx) <= hx) & (np.abs(lz) <= hz)
                h = np.where(inside, np.minimum(h, level), h)
            elif kind in ("trench", "bed"):  # corridor cut under a pipe; a bed also fills up to it
                (ax, ay, az), (bx, by, bz), half, blend = p
                ux, uz = bx - ax, bz - az
                t = np.clip(((x - ax) * ux + (z - az) * uz) / (ux * ux + uz * uz), 0.0, 1.0)
                dist = np.maximum(0.0, np.hypot(x - (ax + t * ux), z - (az + t * uz)) - half)
                floor = ay + t * (by - ay)
                w = np.where(
                    (dist < blend) & ((h > floor) | (kind == "bed")),
                    0.5 + 0.5 * np.cos(np.pi * np.minimum(dist, blend) / blend),
                    0.0,
                )
                h = h + (floor - h) * w
        # The stream bed stays open whatever was levelled next to it.
        d, s = self.channel(x, z)
        bed = self.bed_at(s) + 0.1
        h = np.where((d < 12.0) & (s > -60), np.minimum(h, bed + np.maximum(0.0, d - 6.0) * 0.4), h)
        return h, natural

    def _near_roads(self, x, z):
        """Per road chunk that reaches (x, z): the flat indices it reaches, their distance
        beyond the carriageway edge and the grade-line level beside them."""
        shape = np.broadcast_shapes(np.shape(x), np.shape(z))
        xf = np.broadcast_to(np.asarray(x, dtype=np.float64), shape).reshape(-1)
        zf = np.broadcast_to(np.asarray(z, dtype=np.float64), shape).reshape(-1)
        if not xf.size:
            return
        lo_x, hi_x, lo_z, hi_z = xf.min(), xf.max(), zf.min(), zf.max()
        for chunk in self.roads:
            pts, half, blend, (x0, z0, x1, z1), _ = chunk
            if x1 < lo_x or x0 > hi_x or z1 < lo_z or z0 > hi_z:
                continue
            idx = np.nonzero((xf >= x0) & (xf <= x1) & (zf >= z0) & (zf <= z1))[0]
            if not idx.size:
                continue
            px, pz = xf[idx], zf[idx]
            best = np.full(idx.size, np.inf)
            level = np.zeros(idx.size)
            for (ax, ay, az), (bx, by, bz) in zip(pts[:-1], pts[1:], strict=False):
                ux, uz = bx - ax, bz - az
                t = np.clip(((px - ax) * ux + (pz - az) * uz) / max(ux * ux + uz * uz, 1e-9), 0.0, 1.0)
                d = np.hypot(px - (ax + t * ux), pz - (az + t * uz))
                closer = d < best
                best = np.where(closer, d, best)
                level = np.where(closer, ay + t * (by - ay), level)
            yield idx, np.maximum(0.0, best - half), level, chunk

    def road_cover(self, x, z, jitter=None):
        """(paved, unpaved) coverage of the carriageways, soft over half a metre at the edge."""
        shape = np.broadcast_shapes(np.shape(x), np.shape(z))
        paved, unpaved = np.zeros(int(np.prod(shape))), np.zeros(int(np.prod(shape)))
        for idx, dist, _, chunk in self._near_roads(x, z):
            cover = 1 - _smooth(-0.25, 0.25, dist - 0.5)  # half includes 0.5 m of shoulder
            target = paved if chunk[4] else unpaved
            target[idx] = np.maximum(target[idx], cover)
        return paved.reshape(shape), unpaved.reshape(shape)


# -- mesh -------------------------------------------------------------------------------
def axis(
    start: float,
    end: float,
    fine: list[tuple[float, ...]],
    fine_step: float,
    coarse_step: float,
    growth: float = 1.2,
) -> list[float]:
    """Grid coordinates: `fine_step` inside the `fine` intervals, growing by at most `growth`
    per cell away from them up to `coarse_step`, so the mesh density never jumps (a jump shows
    as a rectangle in the shading and the shadows). An interval (a, b, step) has its own step,
    e.g. a finer patch round a structure whose walls must meet the ground cleanly."""

    def step_at(v: float) -> float:
        steps = (
            (interval[2] if len(interval) > 2 else fine_step)
            + (growth - 1.0) * max(interval[0] - v, 0.0, v - interval[1])
            for interval in fine
        )
        return min([coarse_step, *steps])

    values, v = [start], start
    while v < end:
        v = min(end, v + step_at(v))
        values.append(v)
    return values


def mesh_arrays(valley: Valley, xs: list[float], zs: list[float], skirt: float = 0.0):
    """Positions (y = elevation - datum), normals and triangle indices of the terrain grid."""
    xg, zg = np.meshgrid(np.asarray(xs), np.asarray(zs), indexing="ij")
    h = valley.height(xg, zg)
    hx = np.gradient(h, np.asarray(xs), axis=0)
    hz = np.gradient(h, np.asarray(zs), axis=1)
    n = np.stack([-hx, np.ones_like(h), -hz], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    positions = np.stack([xg, h - DATUM, zg], axis=-1).reshape(-1, 3)
    nx, nz = len(xs), len(zs)
    a = (np.arange(nx - 1)[:, None] * nz + np.arange(nz - 1)[None, :]).ravel()
    b = a + nz
    indices = np.stack([a, a + 1, b, b, a + 1, b + 1], axis=-1).ravel()
    normals = n.reshape(-1, 3)
    if skirt > 0:
        # A curtain hanging `skirt` m down from the border, both faces, so coarser land
        # around it can sit lower without a visible gap.
        ring = np.concatenate(
            [
                np.arange(nz),  # x = first
                np.arange(1, nx) * nz + nz - 1,  # z = last
                (nx - 1) * nz + np.arange(nz - 2, -1, -1),  # x = last, backwards
                np.arange(nx - 2, 0, -1) * nz,  # z = first, backwards
                [0],
            ]
        )
        base = len(positions)
        drop = positions[ring] - np.asarray([0.0, skirt, 0.0])
        top, low = ring[:-1], base + np.arange(len(ring) - 1)
        top2, low2 = ring[1:], base + np.arange(1, len(ring))
        quads = np.stack([top, low, top2, top2, low, low2, top, top2, low, top2, low2, low], axis=-1).ravel()
        positions = np.concatenate([positions, drop])
        normals = np.concatenate([normals, normals[ring]])
        indices = np.concatenate([indices, quads])
    return positions.astype(np.float32), normals.astype(np.float32), indices.astype(np.uint32)


# -- ground maps ------------------------------------------------------------------------
@dataclass
class GroundMaps:
    extent: tuple[float, float, float, float]  # x0, z0, x1, z1
    splat: np.ndarray  # (rows, cols, 8) uint8, sums to 255
    macro: np.ndarray  # (rows, cols, 4) uint8: sRGB far colour + variation
    normal: np.ndarray  # (rows, cols, 3) uint8: world normal (x, y, z) * 0.5 + 0.5


def _srgb(linear):
    linear = np.clip(linear, 0.0, 1.0)
    return np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * np.power(linear, 1 / 2.4) - 0.055)


def _rows(extent, size, r0: int, r1: int):
    """Texel-centre coordinates of rows r0..r1 (exclusive) of a (cols, rows) map over extent."""
    x0, z0, x1, z1 = extent
    cols, rows = size
    x = x0 + (np.arange(cols) + 0.5) * (x1 - x0) / cols
    z = z0 + (np.arange(r0, r1) + 0.5) * (z1 - z0) / rows
    return np.meshgrid(x, z, indexing="xy")


def _yards(yards, xg, zg, jitter):
    """Coverage of the gravelled yards, with a ragged edge about a metre wide."""
    cover = np.zeros_like(xg)
    for cx, cz, hx, hz, angle in yards:
        lx, lz = _local(xg, zg, cx, cz, angle)
        d = np.maximum(np.abs(lx) - hx, np.abs(lz) - hz) + 1.5 * jitter
        cover = np.maximum(cover, 1 - _smooth(-1.0, 1.0, d))
    return cover


def _weights(valley: Valley, xg, zg, h, natural, spacing, roads=None):
    """Material weights (rows, cols, 8): the forest floor overpainted layer by layer."""
    gz, gx = np.gradient(h, spacing[1], spacing[0])
    slope = np.hypot(gx, gz)
    cut = np.abs(h - natural)
    d, s = valley.channel(xg, zg)
    jitter = fbm(xg / 35.0, zg / 35.0, 3, seed=31)
    bed_half = 8.0 + 2.5 * value_noise(xg / 140.0, zg / 140.0, seed=33)
    stream = (s > -900) * (1 - _smooth(bed_half - 1.5, bed_half + 2.5, d + 2.0 * jitter))
    bank = (1 - _smooth(bed_half + 6, bed_half + 18, d + 5.0 * jitter)) * (1 - stream)
    levelled = _smooth(0.5, 1.3, cut)
    # Tall cuts into the hillside are rock faces with a clean crest; fills are earth embankments
    # (grassed on an old plant) however tall.
    tall = _smooth(2.5, 4.0, natural - h + 0.6 * jitter)
    flat = 1 - _smooth(0.10, 0.22, slope)
    # Crags: patches where the slope is moderate but rock comes through anyway.
    m0, m1, b0, b1 = valley.ROCK
    crag = _smooth(0.45, 0.75, fbm(xg / 170.0, zg / 170.0, 4, seed=37)) * _smooth(0.6 * m0, 0.8 * m0, slope)
    rocky = slope + 0.18 * jitter + 0.45 * crag
    clearing = _smooth(0.50, 0.72, fbm(xg / 300.0, zg / 300.0, 3, seed=41)) * (1 - _smooth(0.35, 0.6, slope))
    yard = _yards(valley.yards, xg, zg, jitter) if valley.yards else 1.0
    layers = [
        # (material, coverage) painted bottom to top over the forest floor
        ("meadow", np.maximum(clearing, _smooth(0.15, 0.6, cut) * (1 - levelled))),
        ("mossy_rock", _smooth(m0, m1, rocky)),
        ("bare_rock", _smooth(b0, b1, rocky)),
        ("bank", 0.85 * bank),
        ("river_bed", stream),
        # Low cut and fill slopes of a decades-old plant are grown over; fresh soil only on a new one.
        ("meadow" if valley.REGROWN else "cut_soil", levelled * (1 - flat) * (1 - tall)),
        ("mossy_rock", levelled * (1 - flat) * (1 - tall) * _smooth(0.15, 0.55, jitter) * valley.REGROWN),
        ("bare_rock", levelled * (1 - flat) * tall),  # tall cuts in the gorge are rock faces
        ("meadow", levelled * flat * (1 - yard)),  # verges of a platform beyond its yards
        # A yard is gravelled where it is level, cut or not (never over the stream); without
        # yards every levelled flat is one.
        ("gravel", flat * (yard * (1 - stream) if valley.yards else levelled)),
    ]
    if roads is not None:  # both kinds are the gravel layer; the far map's hue makes asphalt dark
        layers.append(("gravel", np.maximum(*roads)))
    w = np.zeros(h.shape + (len(GROUND),), dtype=np.float32)
    w[..., GROUND.index("forest_floor")] = 1.0
    for name, cover in layers:
        cover = np.clip(cover, 0.0, 1.0).astype(np.float32)
        w *= (1 - cover)[..., None]
        w[..., GROUND.index(name)] += cover
    return w


def _band(valley: Valley, extent, size, r0: int, r1: int, kind: str):
    """One band of rows of a ground map, padded by a row each side for exact gradients."""
    rows = size[1]
    a, b = max(0, r0 - 1), min(rows, r1 + 1)
    xg, zg = _rows(extent, size, a, b)
    h, natural = valley.surface(xg, zg)
    spacing = ((extent[2] - extent[0]) / size[0], (extent[3] - extent[1]) / size[1])
    keep = slice(r0 - a, r0 - a + (r1 - r0))
    roads = valley.road_cover(xg, zg) if valley.roads else None
    w = _weights(valley, xg, zg, h, natural, spacing, roads)
    if kind == "splat":
        splat = np.round(w * 255)
        splat[..., 0] += 255 - splat.sum(axis=-1)  # rounding remainder to the base layer
        return np.clip(splat, 0, 255).astype(np.uint8)[keep]

    # Normal: full-resolution heights plus a little rock and soil roughness the mesh cannot carry.
    # The map ships at half size (two texels across), so nothing finer than ~4 texels: finer relief
    # aliases into streaks that the oblique drone views stretch down the slopes.
    rough = 0.9 * fbm(xg / 14.0, zg / 14.0, 3, seed=21) + 0.35 * fbm(xg / 9.0, zg / 9.0, 2, seed=23)
    # Forest canopy as relief (no trees: see the v1 decision): stands of crowns, the same clumps
    # the macro colour darkens and lightens, so the sun models them as a closed canopy; single
    # crowns come from the detail texture close up.
    canopy = 0.5 * fbm(xg / 16.0, zg / 16.0, 2, seed=51) + 0.5 * fbm(xg / 45.0, zg / 45.0, 3, seed=53)
    rough = rough + w[..., GROUND.index("forest_floor")] * 2.5 * canopy
    hz_, hx_ = np.gradient(h + rough, spacing[1], spacing[0])
    normal = np.stack([-hx_, np.ones_like(h), -hz_], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal8 = np.round((normal * 0.5 + 0.5) * 255).astype(np.uint8)

    colour = w @ np.asarray([FAR_COLOUR[m] for m in GROUND], dtype=np.float32)
    # Mixed forest: beech and alder stands (lighter) against spruce (darker, bluer), spruce
    # more common higher up; crowns as clumps at tree scale.
    forest = w[..., 0:1]
    spruce = _smooth(-0.2, 0.4, fbm(xg / 140.0, zg / 140.0, 3, seed=55) + (h - 900.0) / 900.0)[..., None]
    canopy = (1 - spruce) * np.asarray(BEECH) + spruce * np.asarray(SPRUCE)
    colour = colour + forest * (canopy - np.asarray(FAR_COLOUR["forest_floor"]))
    crowns = 0.6 * fbm(xg / 6.0, zg / 6.0, 2, seed=51) + 0.4 * fbm(xg / 40.0, zg / 40.0, 3, seed=53)
    colour = colour * (1 + forest * (0.6 * crowns[..., None]))
    if roads is not None:  # asphalt: dark, a little patchy; the gravel layer takes this hue
        wear = 1 + 0.25 * fbm(xg / 9.0, zg / 9.0, 2, seed=63)[..., None]
        colour = colour + roads[0][..., None] * (np.asarray(ASPHALT) * wear - colour)
    variation = 0.5 + 0.5 * fbm(xg / 18.0, zg / 18.0, 3, seed=61)
    macro = np.concatenate([_srgb(colour), variation[..., None]], axis=-1)
    macro8 = np.round(np.clip(macro, 0, 1) * 255).astype(np.uint8)
    return macro8[keep], normal8[keep]


_SHARED: Valley | None = None


def _shared_band(extent, size, r0: int, r1: int, kind: str):
    return _band(_SHARED, extent, size, r0, r1, kind)


def ground_maps(
    valley: Valley, extent, size: tuple[int, int], splat_size: tuple[int, int], workers: int | None = None
) -> GroundMaps:
    """Paint the ground from slope, cut depth, distance to the stream and noise.

    `size` (cols, rows) sets the macro and normal maps, `splat_size` the material weights;
    both cover `extent` edge to edge (texel centres, so the shader samples with plain uv).
    Bands of rows are painted in parallel processes.
    """
    import multiprocessing
    import os
    from concurrent.futures import ProcessPoolExecutor

    global _SHARED

    def bands(rows):
        step = max(16, -(-rows // (4 * (workers or os.cpu_count() or 1))))
        return [(r, min(rows, r + step)) for r in range(0, rows, step)]

    # Forked workers inherit the valley (a real one holds elevation tiles of ~100 MB), so it
    # is not pickled for every band.
    valley.prepare()
    _SHARED = valley
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("fork")) as pool:
        macro_jobs = [pool.submit(_shared_band, extent, size, a, b, "macro") for a, b in bands(size[1])]
        splat_jobs = [
            pool.submit(_shared_band, extent, splat_size, a, b, "splat") for a, b in bands(splat_size[1])
        ]
        macro_parts = [job.result() for job in macro_jobs]
        splat = np.concatenate([job.result() for job in splat_jobs])
    macro = np.concatenate([m for m, _ in macro_parts])
    normal = np.concatenate([n for _, n in macro_parts])
    return GroundMaps(extent, splat, macro, normal)

"""Ground of the RES ridge: heights, the mesh and the generated ground maps.

Turguttepe stands on a schist and marble ridge south of Milas (~750-1100 m) in Aegean
maquis country: kermes oak and other evergreen shrubs on most slopes, Turkish red pine in
stands, dry grass on the windswept crests and clearings, rock on the steep faces, and
olive groves and fields on red soil in the lowlands. The real ridge comes from the DEM
(`plants.res.site`); `Ridge` itself draws a representative one, so scenes and tests run
without the elevation tiles.

Ground maps, on a regular grid over the terrain extent (row 0 at the smallest z), as for
the HES valley (`plants.hes.terrain`), so the same viewer material draws both:

- `splat`: weights of the eight ground materials of the RES terrain library (two RGBA images),
- `macro`: the far-field colour (RGB) and a brightness variation for close range (A),
- `normal`: the terrain normal from the full-resolution heights, finer than the mesh.
"""

import math
from dataclasses import dataclass, field

import numpy as np

from ..hes.terrain import GroundMaps, _out, _rows, _smooth, _srgb, fbm, value_noise
from .layout import DATUM

# Ground materials in splat channel order; ids match the RES terrain library.
GROUND = (
    "maquis",  # litter and stones between the evergreen shrubs (the base layer)
    "dry_grass",  # crests, clearings, abandoned terraces
    "pine_litter",  # needles under Turkish red pine
    "outcrop",  # schist and marble faces
    "scree",  # stony ground on steep slopes
    "red_soil",  # fields and olive groves on terra rossa
    "gravel",  # crane pads, roads, the substation yard
    "cut_soil",  # fresh cut and fill slopes
)

# Art direction: mean linear albedo of each ground material on a dry Aegean hill in late
# spring. The library grades its textures to these and the far-field image paints with them,
# so near and far agree. From afar, shrubs, pines and olives show their crowns instead.
GROUND_COLOUR = {
    "maquis": (0.085, 0.068, 0.046),
    "dry_grass": (0.185, 0.150, 0.088),
    "pine_litter": (0.095, 0.068, 0.040),
    # Rock stays warm and close to the soil: weathered schist and marble on these hills are
    # brownish grey, and a cold light grey reads as a hole in the scrub from the air.
    "outcrop": (0.150, 0.132, 0.105),
    "scree": (0.140, 0.118, 0.088),
    "red_soil": (0.160, 0.080, 0.042),
    "gravel": (0.200, 0.180, 0.145),
    "cut_soil": (0.180, 0.135, 0.085),
}
MAQUIS = (0.036, 0.050, 0.022)  # kermes oak and mastic crowns
PINE = (0.026, 0.044, 0.024)  # red pine crowns
OLIVE = (0.075, 0.085, 0.055)  # olive crowns, grey-green

# Terrain library: ground id -> (Poly Haven asset, CC0; metres covered by one texture repeat),
# packed by `python -m plants.assets.terrain --plant res`.
SOURCES = {
    "maquis": ("forest_ground_04", 3.0),
    "dry_grass": ("grass_ground", 2.5),
    "pine_litter": ("forrest_ground_03", 3.0),
    "outcrop": ("dry_riverbed_rock", 5.0),
    "scree": ("rocks_ground_05", 3.0),
    "red_soil": ("red_mud_stones", 3.0),
    "gravel": ("gravel_road", 3.0),
    "cut_soil": ("dirt_aerial_03", 4.0),
}
SKY = "kloofendal_43d_clear_puresky"

# Roughness of each material for the viewer (it uses 0.9 for ids it does not know).
ROUGHNESS = {"maquis": 0.92, "dry_grass": 0.9, "pine_litter": 0.95, "outcrop": 0.75, "scree": 0.85,
             "red_soil": 0.93, "gravel": 0.88, "cut_soil": 0.93}  # fmt: skip


def _local(x, z, cx, cz, angle):
    c, s = math.cos(angle), math.sin(angle)
    dx, dz = x - cx, z - cz
    return dx * c + dz * s, -dx * s + dz * c


# -- lines (roads) ----------------------------------------------------------------------
@dataclass
class Lines:
    """Polylines in the local frame (roads), with the nearest centreline point to any ground point."""

    lines: list[np.ndarray]  # each (n, 2): x, z
    reach: float = 40.0  # beyond this the distance only needs to be "far"

    def __post_init__(self):
        segs = [np.concatenate([p[:-1], p[1:]], axis=1) for p in self.lines if len(p) > 1]
        self.seg = np.concatenate(segs) if segs else np.zeros((0, 4))

    def nearest(self, x, z, chunk: int = 4096):
        """Distance to the nearest line and that nearest point (px, pz); far away: 1e5."""
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        shape = np.broadcast(x, z).shape
        qx, qz = np.broadcast_to(x, shape).ravel(), np.broadcast_to(z, shape).ravel()
        d = np.full(qx.size, 1e5)
        px, pz = qx.copy(), qz.copy()
        if len(self.seg):
            # Only segments whose box comes within `reach` of the chunk's box can matter.
            ax, az, bx, bz = self.seg.T
            lo_x, hi_x = np.minimum(ax, bx) - self.reach, np.maximum(ax, bx) + self.reach
            lo_z, hi_z = np.minimum(az, bz) - self.reach, np.maximum(az, bz) + self.reach
            order = np.lexsort((qz, qx))  # chunks of nearby points
            for a in range(0, qx.size, chunk):
                idx = order[a : a + chunk]
                cx, cz = qx[idx], qz[idx]
                keep = (hi_x >= cx.min()) & (lo_x <= cx.max()) & (hi_z >= cz.min()) & (lo_z <= cz.max())
                if not keep.any():
                    continue
                sax, saz, sbx, sbz = ax[keep], az[keep], bx[keep], bz[keep]
                ex, ez = sbx - sax, sbz - saz
                ll = np.maximum(ex * ex + ez * ez, 1e-9)
                t = np.clip(((cx[:, None] - sax) * ex + (cz[:, None] - saz) * ez) / ll, 0.0, 1.0)
                nx, nz = sax + t * ex, saz + t * ez
                dd = np.hypot(cx[:, None] - nx, cz[:, None] - nz)
                i = np.argmin(dd, axis=1)
                rows = np.arange(i.size)
                d[idx], px[idx], pz[idx] = dd[rows, i], nx[rows, i], nz[rows, i]
            far = d > self.reach
            d[far], px[far], pz[far] = 1e5, qx[far], qz[far]
        return d.reshape(shape), px.reshape(shape), pz.reshape(shape)


@dataclass
class Areas:
    """Land-cover polygons in the local frame by class (OSM landuse/natural), as masks on demand."""

    polygons: dict[str, list[np.ndarray]] = field(default_factory=dict)  # class -> [(n, 2)]
    _edges: dict = field(default_factory=dict, init=False, repr=False)

    def cover(self, kind: str, x, z, feather: float, jitter=0.0):
        """Soft mask: 0 outside, rising to 1 over `feather` metres in from the outline.

        OSM outlines are drawn on imagery a few metres either way; a hard cut along them reads
        as a pasted shape. `jitter` (metres, an array like x) roughens the edge.
        """
        inside = self.mask(kind, x, z)
        if not inside.any():
            return inside
        if kind not in self._edges:
            self._edges[kind] = Lines(self.polygons[kind], reach=feather * 2)
        d, _, _ = self._edges[kind].nearest(x, z)
        return inside * _smooth(0.0, feather, d + jitter)

    def mask(self, kind: str, x, z):
        """1 inside any polygon of `kind` (even-odd rule), else 0."""
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        inside = np.zeros(np.broadcast(x, z).shape, dtype=bool)
        for poly in self.polygons.get(kind, []):
            box = (
                (x >= poly[:, 0].min())
                & (x <= poly[:, 0].max())
                & (z >= poly[:, 1].min())
                & (z <= poly[:, 1].max())
            )
            if not box.any():
                continue
            px, pz = x[box], z[box]
            hit = np.zeros(px.shape, dtype=bool)
            ax, az = poly[:, 0], poly[:, 1]
            bx, bz = np.roll(ax, -1), np.roll(az, -1)
            for k in range(len(ax)):
                crosses = (az[k] > pz) != (bz[k] > pz)
                xi = ax[k] + (pz - az[k]) * (bx[k] - ax[k]) / np.where(bz[k] != az[k], bz[k] - az[k], 1e-12)
                hit ^= crosses & (px < xi)
            inside[box] |= hit
        return inside.astype(np.float64)


# -- the ridge --------------------------------------------------------------------------
@dataclass
class Ridge:
    """A representative ridge along x: crest near 950 m, maquis slopes falling to ~450 m."""

    cuts: list = field(default_factory=list)  # (kind, params), applied in order
    roads: Lines = field(default_factory=lambda: Lines([]))
    areas: Areas = field(default_factory=Areas)
    road_width: float = 5.0
    # Slope (rise over run, with jitter) where scree, then outcrop, takes over.
    ROCK = (0.55, 0.85, 0.95, 1.30)

    def prepare(self) -> None:
        """Build caches before the ridge is shared with worker processes."""

    def crest_z(self, x):
        x = np.asarray(x, dtype=np.float64)
        return 60.0 * np.sin(x / 900.0) + 25.0 * np.sin(x / 330.0 + 0.7)

    def natural(self, x, z):
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        d = z - self.crest_z(x)
        crest = 950.0 + 60.0 * np.sin(x / 1400.0 + 0.4)
        fall = np.where(d > 0, 0.30, 0.36) * np.abs(d) * (1 - np.minimum(np.abs(d), 3000.0) / 9000.0)
        relief = 40.0 * fbm(x / 600.0, z / 600.0, 4, seed=3)
        gully = _smooth(0.5, 1.0, 1.0 - np.abs(fbm(x / 300.0, z / 1100.0, 3, seed=5))) * np.minimum(
            1.0, np.abs(d) / 300.0
        )
        return _out(crest - fall + relief * np.minimum(1.0, np.abs(d) / 400.0) - 25.0 * gully)

    def height(self, x, z):
        return _out(self.surface(x, z)[0])

    def surface(self, x, z):
        """Finished ground and the natural ground under it, as arrays."""
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        natural = np.asarray(self.natural(x, z), dtype=np.float64)
        h = natural
        # Roads: benched into the slope, level across at the centreline's ground.
        if len(self.roads.seg):
            d, px, pz = self.roads.nearest(x, z)
            near = d < self.road_width / 2 + 6.0
            if near.any():
                level = np.asarray(self.natural(px[near], pz[near]), dtype=np.float64)
                dist = np.maximum(0.0, d[near] - self.road_width / 2)
                w = np.where(dist < 6.0, 0.5 + 0.5 * np.cos(np.pi * np.minimum(dist, 6.0) / 6.0), 0.0)
                h = h.copy()
                h[near] = h[near] + (level - h[near]) * w
        for kind, p in self.cuts:
            if kind == "pad":  # flat platform with a smooth blend, optionally turned
                cx, cz, hx, hz, level, blend, *turn = p
                lx, lz = _local(x, z, cx, cz, turn[0] if turn else 0.0)
                dist = np.hypot(np.maximum(0.0, np.abs(lx) - hx), np.maximum(0.0, np.abs(lz) - hz))
                w = np.where(dist < blend, 0.5 + 0.5 * np.cos(np.pi * np.minimum(dist, blend) / blend), 0.0)
                h = h + (level - h) * w
            elif kind == "disc":  # round platform (turbine foundation area)
                cx, cz, radius, level, blend = p
                dist = np.maximum(0.0, np.hypot(x - cx, z - cz) - radius)
                w = np.where(dist < blend, 0.5 + 0.5 * np.cos(np.pi * np.minimum(dist, blend) / blend), 0.0)
                h = h + (level - h) * w
        return h, natural


# -- mesh -------------------------------------------------------------------------------
def mesh_arrays(ground: Ridge, xs, zs, skirt: float = 0.0):
    """Positions (y = elevation - DATUM), normals and triangle indices of the terrain grid."""
    xs, zs = np.asarray(xs, dtype=np.float64), np.asarray(zs, dtype=np.float64)
    xg, zg = np.meshgrid(xs, zs, indexing="ij")
    h = np.asarray(ground.height(xg, zg))
    hx, hz = np.gradient(h, xs, axis=0), np.gradient(h, zs, axis=1)
    n = np.stack([-hx, np.ones_like(h), -hz], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    positions = np.stack([xg, h - DATUM, zg], axis=-1).reshape(-1, 3)
    normals = n.reshape(-1, 3)
    nx, nz = len(xs), len(zs)
    a = (np.arange(nx - 1)[:, None] * nz + np.arange(nz - 1)[None, :]).ravel()
    b = a + nz
    indices = np.stack([a, a + 1, b, b, a + 1, b + 1], axis=-1).ravel()
    if skirt > 0:  # a curtain hanging from the border, both faces, so coarser land can sit lower
        ring = np.concatenate([np.arange(nz), np.arange(1, nx) * nz + nz - 1, (nx - 1) * nz + np.arange(nz - 2, -1, -1),
                               np.arange(nx - 2, 0, -1) * nz, [0]])  # fmt: skip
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
def _edge(x, z):
    return 12.0 * fbm(x / 45.0, z / 45.0, 3, seed=45)  # metres the OSM outlines wander


def _stands(ground: Ridge, x, z, h):
    """Pine stands and fields (olive groves) before slope thins them: OSM where mapped,
    pines on noise patches thinning uphill elsewhere."""
    edge = _edge(x, z)
    farm = np.maximum(
        ground.areas.cover("farmland", x, z, 20.0, edge), ground.areas.cover("orchard", x, z, 20.0, edge)
    )
    pine = np.maximum(ground.areas.cover("forest", x, z, 30.0, edge),
                      _smooth(0.52, 0.70, fbm(x / 420.0, z / 420.0, 3, seed=43) - (h - 800.0) / 1500.0))  # fmt: skip
    return pine, farm


def _cover(ground: Ridge, xg, zg, h, natural, spacing):
    """Material weights (rows, cols, 8) and the tree cover (maquis, pine, olive) for the far colour."""
    gz, gx = np.gradient(h, spacing[1], spacing[0])
    slope = np.hypot(gx, gz)
    cut = np.abs(h - natural)
    jitter = fbm(xg / 30.0, zg / 30.0, 3, seed=31)
    levelled = _smooth(0.4, 1.2, cut)
    flat = 1 - _smooth(0.10, 0.22, slope)
    road = np.zeros_like(h)
    if len(ground.roads.seg):
        d, _, _ = ground.roads.nearest(xg, zg)
        road = 1 - _smooth(ground.road_width / 2 - 0.8, ground.road_width / 2 + 1.2, d + 0.8 * jitter)
    m0, m1, b0, b1 = ground.ROCK
    crag = _smooth(0.5, 0.8, fbm(xg / 150.0, zg / 150.0, 4, seed=37)) * _smooth(0.5 * m0, 0.8 * m0, slope)
    rocky = slope + 0.18 * jitter + 0.5 * crag
    # Land cover: OSM polygons where mapped (with soft, ragged edges), noise patches elsewhere.
    edge = _edge(xg, zg)

    def cover(kind, feather=20.0):
        return ground.areas.cover(kind, xg, zg, feather, edge)

    pine, farm = _stands(ground, xg, zg, h)
    # Dry grass on clearings, more of it towards the windswept crest. Ragged edges, scrub
    # clumps and bare earth inside, so no clearing reads as one flat yellow sheet.
    patches = fbm(xg / 260.0, zg / 260.0, 3, seed=41) + 0.3 * fbm(xg / 45.0, zg / 45.0, 3, seed=42)
    grass = np.maximum(cover("grassland"), _smooth(0.40, 0.65, patches + (h - 900.0) / 450.0))
    grass = grass * (1 - _smooth(0.45, 0.8, slope))
    # Single bushes and small clumps a few metres across, denser in some stretches.
    scrub = _smooth(
        0.0, 0.45, fbm(xg / 7.0, zg / 7.0, 3, seed=39) + 0.35 * fbm(xg / 60.0, zg / 60.0, 2, seed=38)
    )
    grass = grass * (1 - 0.6 * scrub)  # partly: tufts in the grass, not cut-out patches
    earth = grass * 0.5 * _smooth(0.3, 0.55, fbm(xg / 30.0, zg / 30.0, 3, seed=36))
    farm = farm * (1 - _smooth(0.18, 0.35, slope))
    # Quarries (feldspar and marble around Çine and Milas): worked ground of spoil and cut
    # soil in patches, rock only on the steep benches, scrub creeping back at the edges.
    quarry = cover("quarry", 35.0) * (0.45 + 0.4 * _smooth(-0.3, 0.3, fbm(xg / 60.0, zg / 60.0, 3, seed=47)))
    quarry = quarry * (1 - 0.8 * _smooth(0.15, 0.4, fbm(xg / 25.0, zg / 25.0, 3, seed=48)))  # scrub islands
    worked = _smooth(-0.2, 0.2, fbm(xg / 35.0, zg / 35.0, 3, seed=49))  # spoil heaps vs cut faces
    bare = cover("rock", 25.0)
    layers = [
        # (material, coverage) painted bottom to top over the maquis
        ("pine_litter", pine * (1 - grass)),
        ("dry_grass", grass),
        ("red_soil", np.maximum(farm, earth)),
        ("scree", np.maximum(_smooth(m0, m1, rocky), quarry * worked)),
        ("cut_soil", np.maximum(levelled * (1 - flat), quarry * (1 - worked) * 0.9)),
        ("outcrop", np.maximum(_smooth(b0, b1, rocky), np.maximum(bare, quarry * _smooth(0.5, 0.9, slope)))),
        ("gravel", np.maximum(np.maximum(levelled, 0.25 * quarry) * flat, road)),
    ]
    w = np.zeros(h.shape + (len(GROUND),), dtype=np.float32)
    w[..., 0] = 1.0
    for name, cover in layers:
        cover = np.clip(cover, 0.0, 1.0).astype(np.float32)
        w *= (1 - cover)[..., None]
        w[..., GROUND.index(name)] += cover
    return w, farm


def _band(ground: Ridge, extent, size, r0: int, r1: int, kind: str):
    """One band of rows of a ground map, padded by a row each side for exact gradients."""
    rows = size[1]
    a, b = max(0, r0 - 1), min(rows, r1 + 1)
    xg, zg = _rows(extent, size, a, b)
    h, natural = ground.surface(xg, zg)
    spacing = ((extent[2] - extent[0]) / size[0], (extent[3] - extent[1]) / size[1])
    keep = slice(r0 - a, r0 - a + (r1 - r0))
    w, farm = _cover(ground, xg, zg, h, natural, spacing)
    if kind == "splat":
        splat = np.round(w * 255)
        # The rounding remainder goes to the strongest layer, so every texel sums to 255.
        top = np.argmax(splat, axis=-1)[..., None]
        np.put_along_axis(
            splat,
            top,
            np.take_along_axis(splat, top, axis=-1) + 255 - splat.sum(axis=-1, keepdims=True),
            axis=-1,
        )
        return np.clip(splat, 0, 255).astype(np.uint8)[keep]

    # Knolls, rills and rock steps below the mesh's resolution, for shading only.
    rough = (1.4 * fbm(xg / 40.0, zg / 40.0, 2, seed=25) + 0.9 * fbm(xg / 12.0, zg / 12.0, 3, seed=21)
             + 0.35 * fbm(xg / 4.0, zg / 4.0, 2, seed=23))  # fmt: skip
    hz_, hx_ = np.gradient(h + rough, spacing[1], spacing[0])
    normal = np.stack([-hx_, np.ones_like(h), -hz_], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal8 = np.round((normal * 0.5 + 0.5) * 255).astype(np.uint8)

    colour = w @ np.asarray([GROUND_COLOUR[m] for m in GROUND], dtype=np.float32)
    # Shrubs: crowns in clumps a few metres across with gaps showing the ground; pines in
    # denser darker stands; olives as single trees in loose rows on the fields.
    shrub = _smooth(
        -0.02, 0.40, fbm(xg / 4.0, zg / 4.0, 3, seed=51) + 0.3 * fbm(xg / 30.0, zg / 30.0, 2, seed=52)
    )
    maquis = w[..., 0] * shrub
    pines = w[..., GROUND.index("pine_litter")] * _smooth(-0.35, 0.15, fbm(xg / 7.0, zg / 7.0, 3, seed=53))
    gx8, gz8 = np.mod(xg + 2.0 * value_noise(xg / 50, zg / 50, seed=57), 8.0) - 4.0, np.mod(zg, 8.0) - 4.0
    olives = farm * w[..., GROUND.index("red_soil")] * (1 - _smooth(1.6, 2.6, np.hypot(gx8, gz8)))
    olives = olives * _smooth(0.0, 0.3, fbm(xg / 200.0, zg / 200.0, 2, seed=59))  # some fields are bare
    for cover, crown in ((maquis, MAQUIS), (pines, PINE), (olives, OLIVE)):
        colour = colour + cover[..., None] * (np.asarray(crown) - colour)
    colour = colour * (1 + 0.25 * fbm(xg / 60.0, zg / 60.0, 3, seed=61))[..., None]
    variation = 0.5 + 0.5 * fbm(xg / 18.0, zg / 18.0, 3, seed=63)
    macro = np.concatenate([_srgb(colour), variation[..., None]], axis=-1)
    macro8 = np.round(np.clip(macro, 0, 1) * 255).astype(np.uint8)
    return macro8[keep], normal8[keep]


_SHARED: Ridge | None = None


def _shared_band(extent, size, r0: int, r1: int, kind: str):
    return _band(_SHARED, extent, size, r0, r1, kind)


def ground_maps(
    ground: Ridge, extent, size: tuple[int, int], splat_size: tuple[int, int], workers: int | None = None
) -> GroundMaps:
    """Paint the ground from slope, cut depth, roads, land cover and noise, in parallel bands."""
    import multiprocessing
    import os
    from concurrent.futures import ProcessPoolExecutor

    global _SHARED

    def bands(rows):
        step = max(16, -(-rows // (4 * (workers or os.cpu_count() or 1))))
        return [(r, min(rows, r + step)) for r in range(0, rows, step)]

    ground.prepare()
    _SHARED = ground  # forked workers inherit it (a real ridge holds elevation tiles)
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

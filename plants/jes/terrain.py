"""Ground of the JES plain: the mesh and the generated ground maps.

The plant stands on the Alaşehir plain (~150 m) in the Gediz graben: alluvial fans of light
brown soil under sultana vineyards in rows, cotton and cereal fields, dry grass on the field
margins and the stony foothills of the Bozdağ range to the south. Heights come from the DEM
(`plants.jes.site`, through the RES `RealRidge`); roads, pads and land cover work as on the RES
ridge (`plants.res.terrain`), only the painting differs.

Ground maps as for the HES and RES (same viewer material): `splat` weights of the eight ground
materials of the JES terrain library, `macro` the far-field colour with a close-range
brightness variation, `normal` the terrain normal from the full-resolution heights.
"""

import numpy as np

from ..hes.terrain import GroundMaps, _rows, _smooth, _srgb, fbm, value_noise
from ..res.terrain import Areas, Lines, Ridge
from .layout import DATUM

__all__ = ["GROUND", "GROUND_COLOUR", "ROUGHNESS", "SKY", "SOURCES", "Areas", "Lines", "Ridge",
           "ground_maps", "mesh_arrays"]  # fmt: skip

# Ground materials in splat channel order; ids match the JES terrain library.
GROUND = (
    "vineyard",  # tilled alluvial soil between the vine rows (the base layer)
    "dry_grass",  # field margins, fallow, ditch banks
    "stubble",  # harvested cereal and cotton fields
    "foothill",  # stony brown ground of the foothills
    "scree",  # stony slopes
    "stream_bed",  # gravel beds of the seasonal streams
    "gravel",  # pads, roads, the plant yard
    "cut_soil",  # fresh cut and fill slopes
)

# Art direction: mean linear albedo of each ground material on the plain in early summer.
GROUND_COLOUR = {
    "vineyard": (0.205, 0.165, 0.115),
    "dry_grass": (0.190, 0.155, 0.090),
    "stubble": (0.225, 0.190, 0.125),
    "foothill": (0.165, 0.138, 0.100),
    "scree": (0.150, 0.130, 0.098),
    "stream_bed": (0.200, 0.185, 0.155),
    "gravel": (0.205, 0.185, 0.150),
    "cut_soil": (0.195, 0.150, 0.100),
}
VINE = (0.045, 0.072, 0.026)  # vine canopy in rows
TREE = (0.030, 0.048, 0.024)  # poplars and planes along roads and streams
SCRUB = (0.050, 0.060, 0.030)  # foothill shrubs

# Terrain library: ground id -> (Poly Haven asset, CC0; metres covered by one texture repeat),
# packed by `python -m plants.assets.terrain --plant jes`.
SOURCES = {
    "vineyard": ("brown_mud_rocks_01", 3.0),
    "dry_grass": ("grass_ground", 2.5),
    "stubble": ("sparse_grass", 2.5),
    "foothill": ("rocky_terrain_02", 4.0),
    "scree": ("rocks_ground_05", 3.0),
    "stream_bed": ("river_small_rocks", 2.5),
    "gravel": ("gravel_road", 3.0),
    "cut_soil": ("dirt_aerial_03", 4.0),
}
SKY = "kloofendal_43d_clear_puresky"
ROUGHNESS = {"vineyard": 0.93, "dry_grass": 0.9, "stubble": 0.9, "foothill": 0.85, "scree": 0.85,
             "stream_bed": 0.8, "gravel": 0.88, "cut_soil": 0.93}  # fmt: skip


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


# -- parcels ----------------------------------------------------------------------------
PARCEL = 140.0  # m, typical field size on the plain


def _parcels(x, z):
    """Field parcels: (kind 0..1 noise per parcel, row direction in radians, edge 0..1)."""
    wx = x + 25.0 * fbm(x / 300.0, z / 300.0, 2, seed=101)
    wz = z + 25.0 * fbm(x / 300.0 + 7.0, z / 300.0, 2, seed=102)
    cx, cz = np.floor(wx / PARCEL), np.floor(wz / (0.7 * PARCEL))
    kind = value_noise(cx * 1.37 + 0.5, cz * 1.91 + 0.5, seed=103) * 0.5 + 0.5
    turn = np.where(value_noise(cx * 2.3 + 0.5, cz * 0.7 + 0.5, seed=104) > 0, 0.0, np.pi / 2)
    turn = turn + 0.12 * value_noise(cx * 0.9 + 0.5, cz * 1.3 + 0.5, seed=105)
    fx, fz = wx / PARCEL - cx, wz / (0.7 * PARCEL) - cz
    edge = np.minimum(np.minimum(fx, 1 - fx) * PARCEL, np.minimum(fz, 1 - fz) * 0.7 * PARCEL)
    return np.clip(kind, 0, 1), turn, edge


def _cover(ground: Ridge, xg, zg, h, natural, spacing):
    """Material weights (rows, cols, 8), and the vineyard and tree masks for the far colour."""
    gz, gx = np.gradient(h, spacing[1], spacing[0])
    slope = np.hypot(gx, gz)
    cut = np.abs(h - natural)
    jitter = fbm(xg / 30.0, zg / 30.0, 3, seed=31)
    levelled = _smooth(0.3, 1.0, cut)
    flat = 1 - _smooth(0.08, 0.2, slope)
    road = np.zeros_like(h)
    if len(ground.roads.seg):
        d, _, _ = ground.roads.nearest(xg, zg)
        road = 1 - _smooth(ground.road_width / 2 - 0.8, ground.road_width / 2 + 1.2, d + 0.8 * jitter)
    kind, _, edge = _parcels(xg, zg)
    plain = 1 - _smooth(0.05, 0.11, slope + 0.03 * jitter)
    margin = (1 - _smooth(1.5, 4.0, edge + 1.5 * jitter)) * plain  # grass strips between parcels
    # Parcels by their draw: vineyards (most), harvested fields, fallow.
    vineyard = plain * (1 - _smooth(0.60, 0.64, kind)) * (1 - margin)
    stubble = plain * _smooth(0.60, 0.64, kind) * (1 - _smooth(0.83, 0.87, kind)) * (1 - margin)
    fallow = plain * _smooth(0.83, 0.87, kind) * (1 - margin)
    edge_ = fbm(xg / 45.0, zg / 45.0, 3, seed=45) * 12.0
    farm = np.maximum(
        ground.areas.cover("farmland", xg, zg, 20.0, edge_),
        ground.areas.cover("orchard", xg, zg, 20.0, edge_),
    )
    grass = np.maximum(np.maximum(margin, fallow), ground.areas.cover("grassland", xg, zg, 20.0, edge_))
    hill = 1 - plain
    stony = _smooth(0.12, 0.30, slope + 0.1 * jitter)
    stream = np.zeros_like(h)
    if hasattr(ground, "streams") and len(ground.streams.seg):
        d, _, _ = ground.streams.nearest(xg, zg)
        stream = 1 - _smooth(2.0, 5.0, d + 1.5 * jitter)
    layers = [
        ("dry_grass", np.maximum(grass, hill * (1 - stony) * 0.8)),
        ("stubble", np.maximum(stubble, farm * 0.5)),
        ("foothill", hill * stony),
        ("scree", _smooth(0.35, 0.6, slope + 0.15 * jitter)),
        ("stream_bed", stream),
        ("cut_soil", levelled * (1 - flat)),
        ("gravel", np.maximum(levelled * flat, road)),
    ]
    w = np.zeros(h.shape + (len(GROUND),), dtype=np.float32)
    w[..., 0] = 1.0
    for name, cover in layers:
        cover = np.clip(cover, 0.0, 1.0).astype(np.float32)
        w *= (1 - cover)[..., None]
        w[..., GROUND.index(name)] += cover
    trees = np.maximum(stream, margin * _smooth(0.55, 0.75, fbm(xg / 40.0, zg / 40.0, 2, seed=107)))
    return w, vineyard, trees * (1 - road), hill


def _band(ground: Ridge, extent, size, r0: int, r1: int, kind: str):
    """One band of rows of a ground map, padded by a row each side for exact gradients."""
    rows = size[1]
    a, b = max(0, r0 - 1), min(rows, r1 + 1)
    xg, zg = _rows(extent, size, a, b)
    h, natural = ground.surface(xg, zg)
    spacing = ((extent[2] - extent[0]) / size[0], (extent[3] - extent[1]) / size[1])
    keep = slice(r0 - a, r0 - a + (r1 - r0))
    w, vineyard, trees, hill = _cover(ground, xg, zg, h, natural, spacing)
    if kind == "splat":
        splat = np.round(w * 255)
        top = np.argmax(splat, axis=-1)[..., None]
        np.put_along_axis(
            splat,
            top,
            np.take_along_axis(splat, top, axis=-1) + 255 - splat.sum(axis=-1, keepdims=True),
            axis=-1,
        )
        return np.clip(splat, 0, 255).astype(np.uint8)[keep]

    rough = 0.6 * fbm(xg / 40.0, zg / 40.0, 2, seed=25) + 0.3 * fbm(xg / 12.0, zg / 12.0, 3, seed=21)
    hz_, hx_ = np.gradient(h + rough, spacing[1], spacing[0])
    normal = np.stack([-hx_, np.ones_like(h), -hz_], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal8 = np.round((normal * 0.5 + 0.5) * 255).astype(np.uint8)

    colour = w @ np.asarray([GROUND_COLOUR[m] for m in GROUND], dtype=np.float32)
    # Vine rows 3 m apart, the canopy about half of each row; turned per parcel. At ~1 m per
    # texel the rows read as a fine stripe of green over the soil.
    _, turn, _ = _parcels(xg, zg)
    along = xg * np.cos(turn) + zg * np.sin(turn)
    rows_ = 0.5 + 0.5 * np.cos(2 * np.pi * along / 3.0)
    vines = (
        vineyard
        * w[..., 0]
        * (0.35 + 0.45 * rows_)
        * _smooth(-0.4, 0.2, fbm(xg / 90.0, zg / 90.0, 2, seed=109))
    )
    shrubs = hill * _smooth(0.0, 0.45, fbm(xg / 6.0, zg / 6.0, 3, seed=51)) * 0.7
    crowns = trees * _smooth(-0.1, 0.3, fbm(xg / 5.0, zg / 5.0, 3, seed=53))
    for cover, crown in ((vines, VINE), (shrubs, SCRUB), (crowns, TREE)):
        colour = colour + cover[..., None] * (np.asarray(crown) - colour)
    colour = colour * (1 + 0.18 * fbm(xg / 60.0, zg / 60.0, 3, seed=61))[..., None]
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
    """Paint the ground from slope, cut depth, roads, parcels and noise, in parallel bands."""
    import multiprocessing
    import os
    from concurrent.futures import ProcessPoolExecutor

    global _SHARED

    def bands(rows):
        step = max(16, -(-rows // (4 * (workers or os.cpu_count() or 1))))
        return [(r, min(rows, r + step)) for r in range(0, rows, step)]

    ground.prepare()
    _SHARED = ground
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

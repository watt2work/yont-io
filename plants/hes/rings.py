"""The land around the detailed valley: a context ring (~25 km) and a horizon ring (~160 km).

The viewer should feel inside a landscape, not on a floating slab. Each ring is a height grid
the viewer turns into a mesh, with a hole where the finer terrain lies (vertices in the hole
sink below it, so the seam never shows), plus a colour map and a normal map:

- heights: little-endian uint16, row 0 at the smallest z, columns along x;
  elevation = value * SCALE + OFFSET, already lowered for the earth's curvature,
- colour: altitude zones of the eastern Black Sea mountains in early summer (forest to
  ~2000 m, alpine meadow, rock, snow patches on the high north faces, the sea),
- normal: world normal from the elevation tiles at texel resolution, finer than the mesh.
"""

import math
from dataclasses import dataclass

import numpy as np

from ..core.geo import Dem, LocalFrame
from .terrain import BEECH, FAR_COLOUR, SPRUCE, _smooth, _srgb, fbm

SCALE, OFFSET = 0.1, -200.0  # uint16 -> elevation in m (0.1 m steps up to ~6300 m)

MEADOW = (0.085, 0.100, 0.040)  # alpine grassland, yellower than valley meadows
ROCK = FAR_COLOUR["bare_rock"]
SNOW = (0.70, 0.72, 0.76)
SEA = (0.012, 0.035, 0.050)
TEA = (0.045, 0.095, 0.028)  # tea gardens and hazel on the low coastal slopes


@dataclass
class Ring:
    name: str
    extent: tuple[float, float, float, float]  # x0, z0, x1, z1 in the local frame
    step: float  # mesh spacing, m
    hole: tuple[float, float, float, float]  # the finer terrain inside
    heights: np.ndarray  # (rows, cols) uint16
    colour: np.ndarray  # (rows, cols, 4) uint8: sRGB + water mask
    normal: np.ndarray  # (rows, cols, 3) uint8

    def meta(self, folder: str) -> dict:
        rows, cols = self.heights.shape
        return {
            "extent": list(self.extent),
            "size": [cols, rows],
            "hole": list(self.hole),
            "scale": SCALE,
            "offset": OFFSET,
            "heights": f"{folder}/{self.name}-heights.bin",
            "colour": f"{folder}/{self.name}-colour.ktx2",
            "normal": f"{folder}/{self.name}-normal.ktx2",
        }


def _grid(extent, cols: int, rows: int, centres: bool):
    x0, z0, x1, z1 = extent
    if centres:  # texel centres
        x = x0 + (np.arange(cols) + 0.5) * (x1 - x0) / cols
        z = z0 + (np.arange(rows) + 0.5) * (z1 - z0) / rows
    else:  # vertices on the edges
        x, z = np.linspace(x0, x1, cols), np.linspace(z0, z1, rows)
    return np.meshgrid(x, z, indexing="xy")


def _geo(dem: Dem, frame: LocalFrame, x, z):
    """Geographic coordinates, held inside the tiles' coverage: beyond it the edge repeats
    (only the far haze-covered corners of the horizon ring reach that far)."""
    lat, lon = frame.to_geo(x, z)
    b = [t[5] for t in dem.tiles]
    lat = np.clip(lat, min(v.bottom for v in b) + 1e-4, max(v.top for v in b) - 1e-4)
    lon = np.clip(lon, min(v.left for v in b) + 1e-4, max(v.right for v in b) - 1e-4)
    return lat, lon


def _elevation(dem: Dem, frame: LocalFrame, x, z):
    return dem.sample(*_geo(dem, frame, x, z)) - frame.curvature_drop(x, z)


def _paint(dem: Dem, frame: LocalFrame, extent, size: int, band: int = 256):
    """Colour and normal maps (size x size) over extent, painted in bands of rows."""
    spacing = ((extent[2] - extent[0]) / size, (extent[3] - extent[1]) / size)
    colour = np.empty((size, size, 4), np.uint8)
    normal = np.empty((size, size, 3), np.uint8)
    gx_all, gz_all = _grid(extent, size, size, True)
    for r0 in range(0, size, band):
        r1 = min(size, r0 + band)
        a, b = max(0, r0 - 1), min(size, r1 + 1)
        xg, zg = gx_all[a:b], gz_all[a:b]
        raw = dem.sample(*_geo(dem, frame, xg, zg))
        h = raw - frame.curvature_drop(xg, zg)
        gz, gx = np.gradient(h, spacing[1], spacing[0])
        n = np.stack([-gx, np.ones_like(h), -gz], axis=-1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        slope = np.hypot(gx, gz)
        b_rad = math.radians(frame.bearing)  # north in the local frame is (cos b, -sin b)
        north = np.clip(n[..., 0] * math.cos(b_rad) - n[..., 2] * math.sin(b_rad), -1, 1)
        # Zones with ragged edges: treeline ~2000 m, rock from ~2700 m and on cliffs, snow
        # patches above ~3000 m on north faces, the sea where the tiles read 0.
        wobble = 140.0 * fbm(xg / 2500.0, zg / 2500.0, 4, seed=81)
        meadow = _smooth(1850.0, 2100.0, raw + wobble)
        rock = np.maximum(_smooth(2550.0, 2900.0, raw + wobble), _smooth(1.0, 1.5, slope + 0.2 * fbm(xg / 400.0, zg / 400.0, 3, seed=83)))
        snow = _smooth(3050.0, 3350.0, raw + wobble + 350.0 * north) * (1 - _smooth(0.9, 1.3, slope))
        sea = (raw <= 0.5).astype(np.float64)
        spruce = _smooth(-0.2, 0.4, fbm(xg / 900.0, zg / 900.0, 3, seed=85) + (raw - 900.0) / 700.0)[..., None]
        forest = (1 - spruce) * np.asarray(BEECH) + spruce * np.asarray(SPRUCE)
        tea = _smooth(0.55, 0.75, fbm(xg / 600.0, zg / 600.0, 3, seed=87)) * (1 - _smooth(500.0, 900.0, raw))
        c = forest + tea[..., None] * (np.asarray(TEA) - forest)
        c = c + meadow[..., None] * (np.asarray(MEADOW) - c)
        c = c + rock[..., None] * (np.asarray(ROCK) - c)
        c = c + snow[..., None] * (np.asarray(SNOW) - c)
        c = c * (1 + 0.25 * fbm(xg / 120.0, zg / 120.0, 3, seed=89))[..., None]
        # Crown clumps at the scale the near terrain's far map shows them from the air, so the
        # two read alike where they meet (finer clumps cannot be held by 12 m texels).
        c = c * (1 + 0.21 * fbm(xg / 40.0, zg / 40.0, 2, seed=91) * (1 - meadow) * (1 - rock))[..., None]
        c = c + sea[..., None] * (np.asarray(SEA) - c)
        keep = slice(r0 - a, r0 - a + (r1 - r0))
        colour[r0:r1, ..., :3] = np.round(_srgb(c[keep]) * 255)
        colour[r0:r1, ..., 3] = np.round(sea[keep] * 255)
        normal[r0:r1] = np.round((n[keep] * 0.5 + 0.5) * 255)
    return colour, normal


def ring(name: str, dem: Dem, frame: LocalFrame, centre, half: float, step: float, hole, maps: int) -> Ring:
    cx, cz = centre
    cols = int(round(2 * half / step)) + 1
    extent = (cx - half, cz - half, cx + half, cz + half)
    xg, zg = _grid(extent, cols, cols, False)
    h = _elevation(dem, frame, xg, zg)
    heights = np.clip(np.round((h - OFFSET) / SCALE), 0, 65535).astype(np.uint16)
    colour, normal = _paint(dem, frame, extent, maps)
    return Ring(name, extent, (2 * half) / (cols - 1), tuple(hole), heights, colour, normal)


def site_rings(frame: LocalFrame, context_dem: Dem, horizon_dem: Dem, near_extent) -> list[Ring]:
    """Context ring (+-12.5 km, 75 m) round the near terrain, horizon ring (+-80 km, 500 m) round that."""
    x0, z0, x1, z1 = near_extent
    centre = ((x0 + x1) / 2, (z0 + z1) / 2)
    context = ring("context", context_dem, frame, centre, 12500.0, 75.0, near_extent, 2048)
    horizon = ring("horizon", horizon_dem, frame, centre, 80000.0, 500.0, context.extent, 2048)
    return [context, horizon]


def write_rings(rings: list[Ring], folder) -> dict:
    """Heights as .bin, maps as KTX2; returns the scene extras entry."""
    import tempfile
    from pathlib import Path

    from PIL import Image

    from ..core.ktx import encode

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for r in rings:
            (folder / f"{r.name}-heights.bin").write_bytes(r.heights.astype("<u2").tobytes())
            Image.fromarray(r.colour, "RGBA").save(tmp / "colour.png")
            encode([tmp / "colour.png"], folder / f"{r.name}-colour.ktx2", "color")
            size = r.normal.shape[0] if r.name == "context" else r.normal.shape[0] // 2
            Image.fromarray(r.normal, "RGB").resize((size, size), Image.Resampling.BOX).save(tmp / "normal.png")
            encode([tmp / "normal.png"], folder / f"{r.name}-normal.ktx2", "data")
            preview = Image.fromarray(r.colour[..., :3], "RGB")
            preview.thumbnail((768, 768))
            preview.save(folder / f"preview-{r.name}.png")
            out[r.name] = r.meta(folder.name)
    return out

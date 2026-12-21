"""The land around the farm: a context ring (~25 km) and a horizon ring (~160 km).

Same format as the HES rings (`plants.hes.rings`, which the viewer draws), painted with the
south-western Aegean instead: olive groves and fields on the plains, maquis and red pine on
the hills, dry grass and rock on the high tops, the Aegean sea to the west and south.
"""

import math

import numpy as np

from ..core.geo import Dem, LocalFrame
from ..hes.rings import OFFSET, SCALE, Ring, _grid, write_rings
from ..hes.terrain import _smooth, _srgb, fbm
from .terrain import GROUND_COLOUR, MAQUIS, OLIVE, PINE

FIELDS = (0.150, 0.110, 0.060)  # stubble, ploughed red soil and cotton fields, mixed
SEA = (0.010, 0.030, 0.045)

__all__ = ["site_rings", "write_rings"]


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
        raw = dem.sample(*frame.to_geo(xg, zg))
        h = raw - frame.curvature_drop(xg, zg)
        gz, gx = np.gradient(h, spacing[1], spacing[0])
        n = np.stack([-gx, np.ones_like(h), -gz], axis=-1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        slope = np.hypot(gx, gz)
        b_rad = math.radians(frame.bearing)  # north in the local frame is (cos b, -sin b)
        north = np.clip(n[..., 0] * math.cos(b_rad) - n[..., 2] * math.sin(b_rad), -1, 1)
        wobble = 80.0 * fbm(xg / 2500.0, zg / 2500.0, 4, seed=81)
        # Plains: fields and olive groves; hills: maquis with red pine stands (more on north
        # faces and higher up); high tops: dry grass and rock; cliffs: rock.
        plain = (1 - _smooth(0.06, 0.14, slope)) * (1 - _smooth(250.0, 450.0, raw + wobble))
        olive = _smooth(0.45, 0.6, fbm(xg / 900.0, zg / 900.0, 3, seed=87))
        lowland = (1 - olive)[..., None] * np.asarray(FIELDS) + olive[..., None] * np.asarray(OLIVE)
        pine = _smooth(
            0.2, 0.6, fbm(xg / 1500.0, zg / 1500.0, 3, seed=85) + 0.35 * north + (raw - 500.0) / 1200.0
        )
        hill = (1 - pine)[..., None] * np.asarray(MAQUIS) + pine[..., None] * np.asarray(PINE)
        top = _smooth(1050.0, 1300.0, raw + wobble)
        rock = np.maximum(_smooth(0.9, 1.4, slope + 0.2 * fbm(xg / 400.0, zg / 400.0, 3, seed=83)), 0.6 * top)
        c = hill + plain[..., None] * (lowland - hill)
        c = c + top[..., None] * (np.asarray(GROUND_COLOUR["dry_grass"]) - c) * 0.7
        c = c + rock[..., None] * (np.asarray(GROUND_COLOUR["outcrop"]) - c)
        c = c * (1 + 0.25 * fbm(xg / 120.0, zg / 120.0, 3, seed=89))[..., None]
        # Hillside mottling (scrub and rock in patches), baked here instead of in the shader.
        c = c * (1 + 0.21 * fbm(xg / 40.0, zg / 40.0, 2, seed=91))[..., None]
        sea = (raw <= 0.5).astype(np.float64)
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
    h = dem.sample(*frame.to_geo(xg, zg)) - frame.curvature_drop(xg, zg)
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

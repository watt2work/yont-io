"""Real terrain for the plant scenes: elevation tiles, a local metric frame and OSM lines.

Sources are open data kept outside the repository:

- Copernicus DEM GLO-30 / GLO-90 GeoTIFF tiles (free licence, attribution required),
- an OpenStreetMap Overpass JSON extract (ODbL, attribution required).

The scenes use a local frame in metres: +x along a chosen bearing (downstream), +y up,
+z to the right of +x, so it matches three.js (x east, y up, z south) after a rotation about
y. A local tangent plane is accurate to well under a metre over the plant; for the distant
horizon the earth's curvature (with standard refraction) is taken off the heights.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

EARTH_RADIUS = 6_371_000.0
REFRACTION = 0.13  # standard atmospheric refraction coefficient

ATTRIBUTION = {
    "dem": "Copernicus DEM GLO-30/GLO-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, "
    "provided under COPERNICUS by the European Union and ESA; all rights reserved",
    "osm": "© OpenStreetMap contributors, ODbL 1.0",
}


@dataclass(frozen=True)
class LocalFrame:
    lat0: float
    lon0: float
    bearing: float  # degrees clockwise from north of the local +x axis

    def _axes(self):
        b = math.radians(self.bearing)
        return math.sin(b), math.cos(b)  # forward unit vector in (east, north)

    def to_local(self, lat, lon):
        lat, lon = np.asarray(lat, dtype=np.float64), np.asarray(lon, dtype=np.float64)
        east = (lon - self.lon0) * math.radians(1) * EARTH_RADIUS * math.cos(math.radians(self.lat0))
        north = (lat - self.lat0) * math.radians(1) * EARTH_RADIUS
        fe, fn = self._axes()
        return east * fe + north * fn, east * fn - north * fe  # x forward, z to the right

    def to_geo(self, x, z):
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        fe, fn = self._axes()
        east, north = x * fe + z * fn, x * fn - z * fe
        lat = self.lat0 + np.degrees(north / EARTH_RADIUS)
        lon = self.lon0 + np.degrees(east / (EARTH_RADIUS * math.cos(math.radians(self.lat0))))
        return lat, lon

    def curvature_drop(self, x, z):
        """How far the ground falls below the local tangent plane, as a viewer at the origin sees it."""
        d2 = np.asarray(x, dtype=np.float64) ** 2 + np.asarray(z, dtype=np.float64) ** 2
        return d2 * (1 - REFRACTION) / (2 * EARTH_RADIUS)


class Dem:
    """Bilinear heights from a set of GeoTIFF tiles in geographic coordinates (EPSG:4326)."""

    def __init__(self, paths: list[Path]):
        import rasterio

        self.tiles = []
        for path in sorted(paths):
            with rasterio.open(path) as src:
                band = src.read(1).astype(np.float32)
                t = src.transform
                self.tiles.append((band, t.c, t.f, t.a, t.e, src.bounds))
        # Finer tiles first, so they win where tiles overlap.
        self.tiles.sort(key=lambda tile: abs(tile[3]))

    def sample(self, lat, lon):
        lat, lon = np.asarray(lat, dtype=np.float64), np.asarray(lon, dtype=np.float64)
        out = np.full(np.broadcast(lat, lon).shape, np.nan)
        lat, lon = np.broadcast_to(lat, out.shape), np.broadcast_to(lon, out.shape)
        for band, x0, y0, dx, dy, bounds in self.tiles:
            todo = np.isnan(out) & (lon >= bounds.left) & (lon < bounds.right) & (lat > bounds.bottom) & (lat <= bounds.top)
            if not todo.any():
                continue
            col = (lon[todo] - x0) / dx - 0.5
            row = (lat[todo] - y0) / dy - 0.5
            c0 = np.clip(np.floor(col).astype(np.int64), 1, band.shape[1] - 3)
            r0 = np.clip(np.floor(row).astype(np.int64), 1, band.shape[0] - 3)
            wc, wr = _catmull_rom(np.clip(col - c0, 0, 1)), _catmull_rom(np.clip(row - r0, 0, 1))
            # Bicubic: slopes stay continuous across cells, so slope-driven ground has no facets.
            value = 0.0
            for i in range(4):
                line = sum(band[r0 - 1 + i, c0 - 1 + k] * wc[k] for k in range(4))
                value = value + line * wr[i]
            out[todo] = value
        return np.where(np.isnan(out), 0.0, out)  # outside every tile: sea level


def _catmull_rom(t):
    t2, t3 = t * t, t * t * t
    return (
        -0.5 * t3 + t2 - 0.5 * t,
        1.5 * t3 - 2.5 * t2 + 1.0,
        -1.5 * t3 + 2.0 * t2 + 0.5 * t,
        0.5 * t3 - 0.5 * t2,
    )


def dem_tiles(folder: Path, resolution: str) -> list[Path]:
    return sorted((Path(folder) / f"glo{resolution}").glob("*.tif"))


def osm_ways(path: Path) -> list[dict]:
    return [e for e in json.loads(Path(path).read_text())["elements"] if e["type"] == "way"]


def river_chain(ways: list[dict], start: tuple[float, float], reach: int = 40) -> list[tuple[float, float]]:
    """The OSM river line through `start`, followed up- and downstream along connected ways.

    OSM river ways point downstream. Upstream, a junction is resolved towards the way with the
    same name, then the longer one.
    """
    rivers = [w for w in ways if w.get("tags", {}).get("waterway") == "river"]

    def d2(p, q):
        return (p[0] - q[0]) ** 2 + ((p[1] - q[1]) * math.cos(math.radians(q[0]))) ** 2

    first = min(rivers, key=lambda w: min(d2((n["lat"], n["lon"]), start) for n in w["geometry"]))
    name = first.get("tags", {}).get("name")
    chain = [first]
    for _ in range(reach):  # downstream
        tail = chain[-1]["nodes"][-1]
        nxt = [w for w in rivers if w["nodes"][0] == tail and w not in chain]
        if not nxt:
            break
        chain.append(nxt[0])
    for _ in range(reach):  # upstream
        head = chain[0]["nodes"][0]
        prev = [w for w in rivers if w["nodes"][-1] == head and w not in chain]
        if not prev:
            break
        prev.sort(key=lambda w: (w.get("tags", {}).get("name") != name, -len(w["nodes"])))
        chain.insert(0, prev[0])
    points = []
    for w in chain:
        g = [(n["lat"], n["lon"]) for n in w["geometry"]]
        points += g if not points else g[1:]
    return points


def nearest_feature(ways: list[dict], key: str, value: str, near: tuple[float, float]) -> tuple[float, float] | None:
    """Centre of the nearest way tagged key=value, or None."""
    best, best_d = None, float("inf")
    for w in ways:
        if w.get("tags", {}).get(key) != value:
            continue
        lat = sum(n["lat"] for n in w["geometry"]) / len(w["geometry"])
        lon = sum(n["lon"] for n in w["geometry"]) / len(w["geometry"])
        d = (lat - near[0]) ** 2 + ((lon - near[1]) * math.cos(math.radians(near[0]))) ** 2
        if d < best_d:
            best, best_d = (lat, lon), d
    return best

"""The plant on real terrain: the Alaşehir plain from the DEM, roads, streams, land cover and the
154 kV lines from OSM.

The reference plant's position is not public (OSM maps the plain's geothermal plants without
names), so the plant stands on open vineyard ground of the plain (ASSUMPTION): 38.4464 N,
28.4461 E. The point came from a search over the OSM extract (2026-12-08) for the flattest
ground at least 1.5 km from any mapped building, plant or village and within 200 m of a road,
then moved so the plant lies between the tertiary road to its north-east (~150 m) and the
154 kV line to its south-west (~250 m), its long side along the road (`Layout.heading`). The local frame has its origin there and +x pointing east; +z points south.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..core.geo import Dem, LocalFrame, dem_tiles
from ..res.site import COVER, PowerLine, RealRidge, _kv, _local
from .terrain import Areas, Lines

ANCHOR = {"jes": (38.44644, 28.44609)}  # plant centre (lat, lon), ASSUMPTION (see above)
ROADS = {"track", "unclassified", "tertiary", "secondary", "primary", "trunk", "service", "residential"}
STREAMS = {"stream", "ditch", "canal", "river"}


@dataclass
class RealSite:
    frame: LocalFrame
    ground: RealRidge
    horizon: Dem  # 30 m and 90 m tiles for the far rings
    roads: list[np.ndarray]  # mapped roads, local (n, 2)
    lines: list[PowerLine]


def real_site(
    site_id: str, dem_dir: Path, osm_path: Path, extra_roads=(), road_width: float = 5.0
) -> RealSite:
    """The site; `extra_roads` (local polylines) are the plant's own access and well roads."""
    lat0, lon0 = ANCHOR[site_id]
    frame = LocalFrame(lat0, lon0, 90.0)  # +x east
    elements = json.loads(Path(osm_path).read_text())["elements"]
    ways = [e for e in elements if e["type"] == "way" and e.get("geometry")]
    mapped = [_local(frame, w["geometry"]) for w in ways if w.get("tags", {}).get("highway") in ROADS]
    roads = Lines(mapped + [np.asarray(r, dtype=float) for r in extra_roads])
    areas = Areas()
    for w in ways:
        tags = w.get("tags", {})
        for (key, value), kind in COVER.items():
            if tags.get(key) == value and w["nodes"][0] == w["nodes"][-1]:
                areas.polygons.setdefault(kind, []).append(_local(frame, w["geometry"]))
    lines = [
        PowerLine(_local(frame, w["geometry"]), _kv(w["tags"].get("voltage", "")), w["tags"].get("name", ""))
        for w in ways
        if w.get("tags", {}).get("power") == "line"
    ]
    dem = Dem(dem_tiles(dem_dir, "30m"))
    ground = RealRidge(frame, dem, roads, areas, road_width)
    ground.streams = Lines(
        [_local(frame, w["geometry"]) for w in ways if w.get("tags", {}).get("waterway") in STREAMS],
        reach=12.0,
    )
    horizon = Dem(dem_tiles(dem_dir, "30m") + dem_tiles(dem_dir, "90m"))
    return RealSite(frame, ground, horizon, mapped, lines)


def nearest_on(lines: list[np.ndarray], point) -> np.ndarray:
    """The point on the polylines nearest to `point` (local x, z)."""
    best, best_d = np.asarray(point, dtype=float), 1e18
    p = np.asarray(point, dtype=float)
    for line in lines:
        a, b = line[:-1], line[1:]
        e = b - a
        t = np.clip(((p - a) * e).sum(axis=1) / np.maximum((e * e).sum(axis=1), 1e-9), 0, 1)
        q = a + t[:, None] * e
        d = ((q - p) ** 2).sum(axis=1)
        k = int(np.argmin(d))
        if d[k] < best_d:
            best, best_d = q[k], float(d[k])
    return best

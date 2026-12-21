"""The farm on real terrain: turbine positions, roads, land cover and the substation from OSM.

OpenStreetMap maps the reference farm's twelve turbines (traced from aerial imagery) and the
TEİAŞ 154 kV substation beside it. The turbine numbering is not public: here wtg-1 is the
south-eastern end of the row and wtg-12 the north-western end (ASSUMPTION). The local frame
puts the row's centre at the origin and +x along the row from wtg-1 to wtg-12.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..core.geo import Dem, LocalFrame, dem_tiles
from ..hes.terrain import _out, fbm
from .terrain import Areas, Lines, Ridge

FARM = {"res-a": {"plant": 12267653, "substation": 182824675}}  # OSM relation and way ids
ROADS = {"track", "unclassified", "tertiary", "secondary", "secondary_link", "service", "residential"}
COVER = {  # OSM tag -> land-cover class of the ground maps
    ("landuse", "forest"): "forest",
    ("natural", "wood"): "forest",
    ("landuse", "meadow"): "grassland",
    ("natural", "grassland"): "grassland",
    ("natural", "heath"): "grassland",
    ("landuse", "farmland"): "farmland",
    ("landuse", "orchard"): "orchard",
    ("landuse", "quarry"): "quarry",
    ("natural", "bare_rock"): "rock",
}


class RealRidge(Ridge):
    """The real ridge: DEM heights with roughness the 30 m grid cannot hold."""

    def __init__(self, frame: LocalFrame, dem: Dem, roads: Lines, areas: Areas, road_width: float):
        super().__init__(roads=roads, areas=areas, road_width=road_width)
        self.frame, self.dem = frame, dem

    def natural(self, x, z):
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        h = self.dem.sample(*self.frame.to_geo(x, z))
        # Only relief the coarsest mesh cells (20 m) still hold: finer roughness lives in the
        # normal map, or it shows where the mesh changes resolution.
        rough = 1.6 * fbm(x / 90.0, z / 90.0, 2, seed=71)
        return _out(h + rough)


@dataclass(frozen=True)
class PowerLine:
    points: np.ndarray  # local (n, 2), the mapped nodes (towers)
    kv: int  # 0 when OSM gives no voltage
    name: str


@dataclass
class RealSite:
    frame: LocalFrame
    ground: RealRidge
    horizon: Dem  # 30 m and 90 m tiles for the far rings
    turbines: list[tuple[float, float]]  # local (x, z) of wtg-1 .. wtg-n
    substation: np.ndarray | None  # local outline (n, 2) of the OSM substation
    lines: list[PowerLine]
    towers: np.ndarray  # power-line towers, local (n, 2)


def _local(frame: LocalFrame, geometry) -> np.ndarray:
    lat = np.asarray([p["lat"] for p in geometry])
    lon = np.asarray([p["lon"] for p in geometry])
    return np.stack(frame.to_local(lat, lon), axis=-1)


def _kv(voltage: str) -> int:
    """Highest voltage of an OSM `voltage` tag ("154000", "380000;154000") in kV, 0 if none."""
    values = [float(v) for v in voltage.split(";") if v.strip().replace(".", "", 1).isdigit()]
    return round(max(values) / 1000) if values else 0


def turbine_nodes(elements: list[dict]) -> list[tuple[float, float]]:
    """(lat, lon) of the mapped wind turbines."""
    return [(e["lat"], e["lon"]) for e in elements
            if e["type"] == "node" and e.get("tags", {}).get("generator:source") == "wind"]  # fmt: skip


def row_frame(points: list[tuple[float, float]]) -> LocalFrame:
    """Frame at the row's centre, +x along its principal axis, pointing north-west for a SE-NW row."""
    lat0 = sum(p[0] for p in points) / len(points)
    lon0 = sum(p[1] for p in points) / len(points)
    probe = LocalFrame(lat0, lon0, 0.0)  # x north, z east
    xy = np.stack(
        probe.to_local(np.asarray([p[0] for p in points]), np.asarray([p[1] for p in points])), axis=-1
    )
    _, _, vt = np.linalg.svd(xy - xy.mean(axis=0))
    north, east = vt[0]
    bearing = math.degrees(math.atan2(east, north)) % 360.0
    if not 180.0 <= bearing < 360.0:  # point the axis to the western half
        bearing = (bearing + 180.0) % 360.0
    return LocalFrame(lat0, lon0, bearing)


def real_site(site_id: str, dem_dir: Path, osm_path: Path, road_width: float = 5.0) -> RealSite:
    elements = json.loads(Path(osm_path).read_text())["elements"]
    points = turbine_nodes(elements)
    frame = row_frame(points)
    local = sorted((tuple(float(v) for v in frame.to_local(*p)) for p in points), key=lambda p: p[0])
    ways = [e for e in elements if e["type"] == "way" and e.get("geometry")]
    roads = Lines([_local(frame, w["geometry"]) for w in ways if w.get("tags", {}).get("highway") in ROADS])
    areas = Areas()
    for w in ways:
        tags = w.get("tags", {})
        for (key, value), kind in COVER.items():
            if tags.get(key) == value and w["nodes"][0] == w["nodes"][-1]:
                areas.polygons.setdefault(kind, []).append(_local(frame, w["geometry"]))
    sub_id = FARM.get(site_id, {}).get("substation")
    sub = next((w for w in ways if w["id"] == sub_id), None) or next(
        (w for w in ways if w.get("tags", {}).get("power") == "substation"), None)  # fmt: skip
    lines = [
        PowerLine(_local(frame, w["geometry"]), _kv(w["tags"].get("voltage", "")), w["tags"].get("name", ""))
        for w in ways
        if w.get("tags", {}).get("power") in ("line", "minor_line")
    ]
    towers = [
        (e["lat"], e["lon"])
        for e in elements
        if e["type"] == "node" and e.get("tags", {}).get("power") == "tower"
    ]
    towers_local = np.stack(frame.to_local(*np.asarray(towers).T), axis=-1) if towers else np.zeros((0, 2))
    dem = Dem(dem_tiles(dem_dir, "30m"))
    ground = RealRidge(frame, dem, roads, areas, road_width)
    horizon = Dem(dem_tiles(dem_dir, "30m") + dem_tiles(dem_dir, "90m"))
    substation = _local(frame, sub["geometry"]) if sub else None
    return RealSite(frame, ground, horizon, local, substation, lines, towers_local)

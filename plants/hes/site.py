"""The plant on real terrain: anchors on open data, the river path and the valley around it.

The anchors were found on open data, not given by the operator (ASSUMPTION, a few hundred
metres either way): the river points where the Copernicus DEM reaches the design weir
thalweg and the tailwater level, with an OSM 154 kV substation next to the lower one. The
local frame puts the weir at the origin and +x towards the tailwater point; the river itself
bends away from that line, so the scene places structures by chainage along it.
"""

import math
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from ..core.geo import Dem, LocalFrame, dem_tiles, nearest_feature, osm_ways, river_chain
from .layout import Layout
from .terrain import RiverField, RiverPath, Valley, _out, _smooth, fbm

# site -> river points (lat, lon) at the weir and at the tailwater
ANCHORS = {"hes-a": {"weir": (40.76918, 40.57271), "tail": (40.79593, 40.55001)}}
REACH = (-4000.0, 4000.0)  # m of river kept above the weir and below the tailwater


def river_path(
    frame: LocalFrame, dem: Dem, points, tail: tuple[float, float], weir_bed: float, tail_bed: float
) -> RiverPath:
    """The OSM river line by chainage, with a bed profile from the DEM pinned to the design levels."""
    x, z = frame.to_local(np.asarray([p[0] for p in points]), np.asarray([p[1] for p in points]))
    path = RiverPath.through(x, z, origin=(0.0, 0.0), step=10.0)
    length = float(path.project(*tail)[0])
    path = path.clipped(REACH[0], length + REACH[1])
    bed = dem.sample(*frame.to_geo(path.x, path.z))
    # The DEM is a surface model: trees and banks lift the narrow bed. Take the low envelope,
    # make it never rise downstream, then pin the design levels at the weir and the tailwater.
    padded = np.pad(bed, 4, mode="edge")
    bed = np.min(np.lib.stride_tricks.sliding_window_view(padded, 9), axis=-1)
    bed = np.minimum.accumulate(bed)
    at_weir, at_tail = np.interp(0.0, path.s, bed), np.interp(length, path.s, bed)
    t = np.clip(path.s / length, 0.0, 1.0)
    bed = bed + (weir_bed - at_weir) * (1 - t) + (tail_bed - at_tail) * t
    return RiverPath(path.s, path.x, path.z, bed)


class RealValley(Valley):
    """The real valley: DEM heights, the river bed carved in, sub-DEM roughness on top."""

    # Black Sea slopes hold forest up to ~50 degrees; rock shows on cliffs and crags only.
    ROCK = (1.15, 1.5, 1.75, 2.3)
    REGROWN = True  # built 1961: the embankments are overgrown

    def __init__(self, lay: Layout, frame: LocalFrame, dem: Dem, river: RiverPath):
        super().__init__(lay)
        self.frame, self.dem = frame, dem
        self._path = river
        self._field: RiverField | None = None

    def prepare(self) -> None:
        if self._field is None:
            p = self._path.clipped(-2000.0, self.lay.river_length + 2000.0)  # the reach a scene shows
            margin = 1500.0
            extent = (p.x.min() - margin, p.z.min() - margin, p.x.max() + margin, p.z.max() + margin)
            self._field = p.field(extent, step=8.0)

    def channel(self, x, z):
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        if x.size <= 256:  # single points: exact
            s, n = self._path.project(x, z)
            return np.abs(np.asarray(n)), np.asarray(s)
        self.prepare()
        return self._field.sample(x, z)

    def bed_at(self, s):
        return self._path.bed(s)

    def river_z(self, x):
        raise NotImplementedError("the real river is not a function of x; use path")

    def thalweg(self, x):
        raise NotImplementedError("the real river is not a function of x; use path.bed(s)")

    def natural(self, x, z):
        x, z = np.asarray(x, dtype=np.float64), np.asarray(z, dtype=np.float64)
        h = self.dem.sample(*self.frame.to_geo(x, z))
        d, s = self.channel(x, z)
        bed = self._path.bed(s)
        # Channel: a shallow trough ~16 m wide (low-flow thread in the middle), banks at ~1:2.5,
        # blended into the DEM within ~60 m.
        channel = bed - 0.25 + 0.65 * (np.minimum(d, 8.0) / 8.0) ** 1.5 + np.maximum(0.0, d - 8.0) * 0.4
        w = 1 - _smooth(10.0, 60.0, d)
        h = h + (np.minimum(channel, h + 3.0) - h) * w
        # Roughness the 30 m DEM cannot hold: knolls and rock steps (kept off the bed). Only what
        # the coarsest mesh cells (20 m) can carry; finer relief lives in the normal map, or it
        # would show where the mesh is fine and vanish where it is coarse.
        rough = 2.2 * fbm(x / 55.0, z / 55.0, 3, seed=71)
        return _out(h + rough * _smooth(14.0, 50.0, d))


@dataclass
class RealSite:
    lay: Layout
    frame: LocalFrame
    valley: RealValley
    horizon: Dem  # 30 m and 90 m tiles for the far rings
    substation: tuple[float, float] | None  # local (x, z) of the OSM substation near the powerhouse
    ways: list | None = None  # the OSM ways (roads, lines) for the scene


def real_site(site_id: str, lay: Layout, dem_dir: Path, osm_path: Path) -> RealSite:
    anchor = ANCHORS[site_id]
    (la, lo), (lb, lb_lon) = anchor["weir"], anchor["tail"]
    probe = LocalFrame(la, lo, 0.0)
    north, east = probe.to_local(lb, lb_lon)  # bearing 0: x is north, z is east
    frame = LocalFrame(la, lo, math.degrees(math.atan2(float(east), float(north))))
    tail = tuple(float(v) for v in frame.to_local(lb, lb_lon))
    ways = osm_ways(osm_path)
    dem = Dem(dem_tiles(dem_dir, "30m"))
    river = river_path(
        frame, dem, river_chain(ways, anchor["weir"]), tail, lay.thalweg_weir, lay.thalweg_tailrace
    )
    lay = replace(lay, river_length=float(river.project(*tail)[0]))
    valley = RealValley(lay, frame, dem, river)
    sub = nearest_feature(ways, "power", "substation", anchor["tail"])
    substation = tuple(float(v) for v in frame.to_local(*sub)) if sub else None
    horizon = Dem(dem_tiles(dem_dir, "30m") + dem_tiles(dem_dir, "90m"))
    return RealSite(lay, frame, valley, horizon, substation, ways)

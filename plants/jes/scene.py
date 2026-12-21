"""3D scene of the JES plant, built procedurally from the layout (GLB, metres, +Y up).

The plant sits on the real Alaşehir plain (`plants.jes.site`): the power plant inside its
fence, three production well pads and a reinjection pad joined to it by insulated brine lines,
its 154 kV yard and a short line to the mapped 154 kV line. Structures: `plants.jes.structures`.

Every part carries the `equipmentId` of its yont.io asset (well-n, brine-1, turbine-1/2,
condenser-1/2, generator-1, meter-1), so the viewer shows its live samples. The condenser fans
are nodes of their own that turn with `fan_speed` (effect `rotor` about the fan axis).
"""

import math
from dataclasses import dataclass

import numpy as np

from ..core.gltf import Gltf
from ..hes.terrain import axis
from ..res.structures import CATENARY, TOWERS, tower_headings
from ..res.structures import line as power_line
from ..res.structures import substation as substation_yard
from . import calibration as c
from .layout import DATUM, Layout
from .piping import Piping
from .structures import pipeline, plant, wellhead
from .terrain import GROUND, ROUGHNESS, ground_maps, mesh_arrays
from .wells import STEAM_R

TERRAIN_MARGIN = 1200.0  # m of land around the plant and the pads
TEXEL = 1.2  # m per texel of the macro and normal maps, at most
MAP_MAX = 4096
# ASSUMPTION: least height of the lowest phase over open ground for the 154 kV line, a round
# figure above the usual statutory minimum. Mapped spans that sag below it get a tower added.
LINE_CLEARANCE = 8.0  # m
MIN_SPAN = 120.0  # m, no added tower closer than this to its neighbours

PALETTE = {
    "terrain": ((1.0, 1.0, 1.0), 0.0, 0.95),
    "steel": ((0.36, 0.38, 0.40), 0.6, 0.45),
    "wire": ((0.20, 0.21, 0.22), 0.7, 0.5),
}


def _materials(g: Gltf) -> None:
    for name, (color, metal, rough) in PALETTE.items():
        g.material(name, color, metal, rough, vertex_colors=name == "terrain")
    g.material("door", (0.25, 0.27, 0.29), 0.5, 0.5)
    g.material("glass", (0.03, 0.038, 0.042), 0.0, 0.05)
    g.material("fence-mesh", (0.32, 0.33, 0.34), 0.5, 0.6, alpha=0.32)
    g.material("lattice-far", (0.27, 0.28, 0.29), 0.45, 0.8, alpha=0.35)


def y(elevation: float) -> float:
    return elevation - DATUM


def span_clearance(a, b, ground_at, kv: int) -> tuple[float, float]:
    """Least height of the lowest phase over the ground between towers at a and b (x, z), as
    `plants.res.structures.line` hangs it, and where along the span (0..1) it occurs."""
    spec = TOWERS[kv]
    low = 0.4 + spec.arms[0][0] - spec.string  # the lower cross-arm's insulator end
    p0 = np.array([a[0], ground_at(*a) + low, a[1]])
    p1 = np.array([b[0], ground_at(*b) + low, b[1]])
    sag = float(np.sum((p1 - p0) ** 2)) / (8 * CATENARY)
    best = (math.inf, 0.5)
    for t in np.linspace(0.0, 1.0, 81):
        p = p0 + (p1 - p0) * t
        gap = p[1] - 4 * sag * t * (1 - t) - ground_at(p[0], p[2])
        best = min(best, (float(gap), float(t)))
    return best


def line_towers(points, ground_at, kv: int) -> list[tuple[float, float, float, float]]:
    """Towers (x, z, ground y, heading) on the mapped points, with a tower added near the low
    point of every span whose conductor would come closer to the ground than LINE_CLEARANCE."""
    pts = [(float(a), float(b)) for a, b in points]
    k = 0
    while k < len(pts) - 1:
        a, b = pts[k], pts[k + 1]
        length = math.dist(a, b)
        gap, t = span_clearance(a, b, ground_at, kv)
        if gap >= LINE_CLEARANCE or length < 2 * MIN_SPAN:
            k += 1
            continue
        t = min(max(t, MIN_SPAN / length), 1 - MIN_SPAN / length)
        pts.insert(k + 1, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    run = np.asarray(pts)
    return [(a, b, ground_at(a, b), h) for (a, b), h in zip(pts, tower_headings(run), strict=True)]


def _map_sizes(extent) -> tuple[tuple[int, int], tuple[int, int]]:
    w, d = extent[2] - extent[0], extent[3] - extent[1]
    scale = min(1 / TEXEL, MAP_MAX / max(w, d))
    macro = (max(8, round(w * scale / 8) * 8), max(8, round(d * scale / 8) * 8))
    return macro, (macro[0] // 2, macro[1] // 2)


def _l_route(start, end, first: str = "x") -> list[tuple[float, float]]:
    """Two straight legs from `start` to `end`, the first along x or z."""
    (x0, z0), (x1, z1) = start, end
    corner = (x1, z0) if first == "x" else (x0, z1)
    return [(x0, z0), corner, (x1, z1)]


def to_scene(lay: Layout, a: float, b: float) -> tuple[float, float]:
    """A point of the plant frame in the scene frame (plant centre at the origin, +x east)."""
    c, s = math.cos(lay.heading), math.sin(lay.heading)
    return (a * c - b * s, a * s + b * c)


MANIFOLD_PORTS = {-1: "manifold-lo", 0: "manifold", 1: "manifold-hi"}  # by slot
STEAM_PORTS = {-1: "steam-lo", 0: "steam", 1: "steam-hi"}  # the steam header over it


def plan(lay: Layout, road_to=None, reinjection_road_to=None):
    """Scene positions (plant centre at the origin, +x east): pads, pipe routes and road routes.

    Each field line runs from its pad outlet on its own lane west of the plant, turns onto the
    plant's axis 8 m outside the fence and ends on the manifold inside it; the reinjection line
    leaves through the east fence the same way."""
    fa0, _, fa1, _ = lay.fence
    reinj = to_scene(lay, fa1, lay.reinjection_b)
    away = to_scene(lay, fa1 + 8.0, lay.reinjection_b)
    gate = to_scene(lay, *lay.gate)
    outside = to_scene(lay, lay.gate[0], lay.gate[1] - 10.0)
    wells, pipes, roads = [], [], []
    for n, (x, z) in enumerate(lay.wells, start=1):
        outlet = (x + 14.0, z)
        b = lay.header_b + lay.manifold_slots[n - 1] * lay.manifold_pitch
        tie, approach = to_scene(lay, lay.manifold_a, b), to_scene(lay, fa0 - 8.0, b)
        lane = (
            approach[0] - 30.0 - lay.lane_spacing * lay.field_lanes[n - 1]
        )  # its own lane west of the plant
        pipes.append((f"well-{n}", [outlet, (lane, z), (lane, approach[1]), approach, tie]))
        roads.append([(x, z + 9.0), (lane - 4.0, z + 9.0), (lane - 4.0, outside[1]), outside])
        wells.append((x, z))
    rx, rz = lay.reinjection
    pipes.append(("brine-1", [reinj, away, (rx - 14.0, away[1]), (rx - 14.0, rz)]))
    if reinjection_road_to is not None:
        roads.append([(rx, rz - 9.0), (rx - 24.0, rz - 9.0), (rx - 24.0, float(reinjection_road_to[1])),
                      (float(reinjection_road_to[0]), float(reinjection_road_to[1]))])  # fmt: skip
    roads.append([gate, outside] + ([(float(road_to[0]), float(road_to[1]))] if road_to is not None else []))
    return wells, pipes, roads


def site_scene(site_id: str, lay: Layout, ground, frame=None, lines=()) -> "Site":
    g = Gltf("yont.io plants JES site")
    _materials(g)
    piping = Piping()
    wells, pipes, _ = plan(lay)
    level = float(ground.natural(0.0, 0.0))
    fa0, fb0, fa1, fb1 = lay.fence
    fc = to_scene(lay, (fa0 + fa1) / 2, (fb0 + fb1) / 2)
    ground.cuts.append(
        ("pad", (fc[0], fc[1], (fa1 - fa0) / 2 + 3, (fb1 - fb0) / 2 + 3, level, 25.0, lay.heading))
    )
    pads = []
    for x, z in [*wells, lay.reinjection]:
        pl = float(ground.natural(x + 5.0, z))
        pads.append(pl)
        ground.cuts.append(("pad", (x + 5.0, z + 2.0, lay.pad[0] / 2, lay.pad[1] / 2, pl, 15.0)))

    # Substation: between the plant and the nearest mapped 154 kV line, its line bay facing it.
    sub = None
    hv = [ln for ln in lines if ln.kv == 154]
    if hv:
        from .site import nearest_on

        centre = np.asarray(to_scene(lay, *lay.substation_at), dtype=float)
        tap = nearest_on([ln.points for ln in hv], centre)
        heading = lay.heading  # aligned with the plant; the line bay (-a) faces the line's side
        sl = float(ground.natural(*centre))
        half = (lay.substation_size[0] / 2, lay.substation_size[1] / 2)
        ground.cuts.append(
            ("pad", (float(centre[0]), float(centre[1]), half[0] + 3, half[1] + 3, sl, 12.0, heading))
        )
        sub = (centre, heading, sl, tap)

    # Terrain: everything with a margin; 4 m cells round the plant and the pads, up to 20 m.
    xs_ = [p[0] for p in wells] + [lay.reinjection[0], -120.0, 120.0]
    zs_ = [p[1] for p in wells] + [lay.reinjection[1], -150.0, 120.0]
    m = TERRAIN_MARGIN
    extent = tuple(
        float(round(v / 10) * 10) for v in (min(xs_) - m, min(zs_) - m, max(xs_) + m, max(zs_) + m)
    )
    fine_x = [(-260.0, 260.0)] + [(x - 40.0, x + 50.0) for x, _ in [*wells, lay.reinjection]]
    fine_z = [(-260.0, 220.0)] + [(z - 40.0, z + 40.0) for _, z in [*wells, lay.reinjection]]
    xs = axis(extent[0], extent[2], fine_x, 4.0, 20.0)
    zs = axis(extent[1], extent[3], fine_z, 4.0, 20.0)
    positions, normals, indices = mesh_arrays(ground, xs, zs, skirt=40.0)
    mesh = g.mesh(
        "Arazi",
        positions.ravel().tolist(),
        normals.ravel().tolist(),
        indices.tolist(),
        g.materials["terrain"],
    )
    g.node("Arazi", mesh, extras={"role": "terrain"})

    def ground_at(x, z):
        return y(float(ground.height(x, z)))

    anchors = plant(g, lay, (0.0, 0.0), lay.heading, y(level), piping)
    labels = [
        {"text": "Kondenser 1", "at": anchors["condenser-1"], "equipmentId": "condenser-1"},
        {"text": "Kondenser 2", "at": anchors["condenser-2"], "equipmentId": "condenser-2"},
        {"text": "Türbin I", "at": anchors["turbine-1"], "equipmentId": "turbine-1"},
        {"text": "Türbin II", "at": anchors["turbine-2"], "equipmentId": "turbine-2"},
        {"text": "Jeneratör", "at": anchors["generator-1"], "equipmentId": "generator-1"},
        {"text": "Eşanjörler", "at": anchors["brine-1"], "equipmentId": "brine-1"},
        {"text": "Kontrol binası", "at": anchors["meter-1"], "equipmentId": "meter-1"},
    ]
    for n, ((x, z), pl) in enumerate(zip(wells, pads, strict=False), start=1):
        top = wellhead(g, lay, f"Üretim kuyusu {n}", f"well-{n}", (x, z), 0.0, y(pl), piping)["top"]
        labels.append({"text": f"Kuyu {n}", "at": top, "equipmentId": f"well-{n}"})
    rx, rz = lay.reinjection
    top = wellhead(g, lay, "Reenjeksiyon kuyusu", "brine-1", (rx, rz), math.pi, y(pads[-1]), piping,
                   tag="reinjection", separator=False)["top"]  # fmt: skip
    labels.append({"text": "Reenjeksiyon", "at": top, "equipmentId": "brine-1"})
    for eq, route in pipes:
        if eq.startswith("well-"):
            src, dst = f"{eq}.outlet", MANIFOLD_PORTS[lay.manifold_slots[int(eq.split("-")[1]) - 1]]
        else:
            src, dst = "reinjection-out", "reinjection.outlet"
        pipeline(g, lay, f"Akışkan hattı ({eq})", eq, route, ground_at, piping, src, dst)
        if eq.startswith("well-"):  # the separator's steam, over the brine line
            slot = lay.manifold_slots[int(eq.split("-")[1]) - 1]
            pipeline(g, lay, f"Buhar hattı ({eq})", eq, route, ground_at, piping, f"{eq}.steam_outlet",
                     STEAM_PORTS[slot], rise=lay.steam_rise, radius=STEAM_R, fluid="steam")  # fmt: skip

    if sub is not None:
        centre, heading, sl, tap = sub
        gantry = substation_yard(g, (float(centre[0]), float(centre[1])), heading, y(sl), lay.substation_size,
                                 {"equipmentId": "meter-1"})  # fmt: skip
        labels.append(
            {
                "text": "Şalt sahası",
                "at": [float(centre[0]), y(sl) + 30.0, float(centre[1])],
                "equipmentId": "meter-1",
            }
        )
        out = centre + np.array([-math.cos(heading), -math.sin(heading)]) * (
            lay.substation_size[0] / 2 + 40.0
        )
        power_line(g, "ENH 154 kV (bağlantı)", 154, line_towers([out, tap], ground_at, 154), gantry)
    x0, z0, x1, z1 = extent
    for ln in lines:
        if ln.kv not in TOWERS:
            continue
        keep = [(float(a), float(b)) for a, b in ln.points if x0 + 50 < a < x1 - 50 and z0 + 50 < b < z1 - 50]
        if len(keep) < 2:
            continue
        power_line(g, f"ENH {ln.kv} kV", ln.kv, line_towers(keep, ground_at, ln.kv))

    def view(at, clearance, look) -> dict:
        x, z = at
        gy = max(ground_at(x + dx, z + dz) for dx in (-30, 0, 30) for dz in (-30, 0, 30))
        return {
            "at": [round(x, 1), round(gy + clearance, 1), round(z, 1)],
            "look": [round(float(v), 1) for v in look],
        }

    base = y(level)
    w1 = wells[0]

    def at(a, h, b):
        x, z = to_scene(lay, a, b)
        return (x, h, z)

    a0 = -lay.condenser_row / 2  # the banks start here along a
    viewpoints = {
        "overview": {
            "at": [-900.0, round(base + 520.0, 1), -1100.0],
            "look": [-150.0, round(base, 1), -60.0],
            "span": 1500.0,
        },
        "plant": view(to_scene(lay, -150.0, -170.0), 70.0, at(0.0, base + 6.0, 0.0)),
        # Over the level I exhaust duct, onto the first bank's fan deck and its -b edge.
        "condenser": view(
            to_scene(lay, a0 - 6.0, lay.condenser_b - 10.0),
            16.0,
            at(a0 + 22.0, base + 9.0, lay.condenser_b + 10.0),
        ),
        # From the north side, clear of the pipe rack and the vapour crossings, onto the whole set.
        "turbine": view(to_scene(lay, -10.0, 24.0), 9.6, at(0.0, base + 2.9, lay.power_block_b)),
        "exchangers": view(to_scene(lay, -40.0, -40.0), 6.0, at(-55.0, base + 2.5, lay.vessel_b)),
        "well": view((w1[0] - 22.0, w1[1] - 26.0), 9.0, (w1[0] + 5.0, y(pads[0]) + 3.0, w1[1])),
    }
    if sub is not None:
        centre, _, sl, _ = sub
        viewpoints["substation"] = view(
            (float(centre[0]) * 1.6, float(centre[1]) * 1.6),
            30.0,
            (float(centre[0]), y(sl) + 4, float(centre[1])),
        )
    names = {
        **{f"well-{n}": f"Kuyu {n} · üretim kuyusu" for n in range(1, len(wells) + 1)},
        "brine-1": "Jeotermal akışkan hattı · eşanjörler",
        "turbine-1": "Türbin I · yüksek basınç kademesi",
        "turbine-2": "Türbin II · alçak basınç kademesi",
        "condenser-1": "Kondenser 1 · hava soğutmalı",
        "condenser-2": "Kondenser 2 · hava soğutmalı",
        "generator-1": "Jeneratör",
        "meter-1": "Sayaç · şalt sahası",
    }
    extras = {
        "site": site_id,
        "revision": "jes-site-r2",
        "datum": DATUM,
        "axes": "metres; y = elevation - datum; x east from the plant centre, z south",
        "bearing": round(90.0 + math.degrees(lay.heading), 2),
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Genel",
            "plant": "Santral",
            "condenser": "Kondenserler",
            "turbine": "Türbin-jeneratör",
            "exchangers": "Eşanjörler",
            "well": "Kuyu başı",
            "substation": "Şalt sahası",
        },
        "names": names,
        "labels": labels,
        "layout": {
            "installed_mw": c.INSTALLED_MW,
            "wells": len(wells),
            "condenser_fans": [cond.fans for cond in lay.condensers],
            "fan_diameter": lay.condensers[0].fan_diameter,
            "plant_elevation": round(level, 1),
        },
        "terrain": {
            "extent": list(extent),
            "ground": list(GROUND),
            "roughness": [ROUGHNESS[m_] for m_ in GROUND],
            "maps": {
                "splat": [f"{site_id}-terrain/splat0.ktx2", f"{site_id}-terrain/splat1.ktx2"],
                "macro": f"{site_id}-terrain/macro.ktx2",
                "normal": f"{site_id}-terrain/normal.ktx2",
            },
            "library": "library/terrain.json",
        },
        "structures": "library/structures.json",
        "camera": {"minDistance": 6.0, "floor": 1.7},
        "stateNames": {"1": "Devreye alınıyor"},
    }
    if frame is not None:
        from ..core.geo import ATTRIBUTION

        extras["geo"] = {
            "origin": [frame.lat0, frame.lon0],
            "bearing": round(frame.bearing, 3),
            "sources": ATTRIBUTION,
        }
    for label in extras["labels"]:
        label["at"] = [round(float(v), 1) for v in label["at"]]
    g.doc["scenes"][0]["extras"] = extras
    return Site(g, ground, extent, piping)


@dataclass
class Site:
    gltf: Gltf
    ground: object
    extent: tuple[float, float, float, float]
    piping: Piping | None = None

    @property
    def extras(self) -> dict:
        return self.gltf.doc["scenes"][0]["extras"]

    @property
    def glb(self) -> bytes:
        return self.gltf.to_glb()


def write_ground_maps(site: Site, folder) -> None:
    """Paint the ground maps and encode them to KTX2 next to the scene."""
    import tempfile
    import time
    from pathlib import Path

    from PIL import Image

    from ..core.ktx import encode

    macro_size, splat_size = _map_sizes(site.extent)
    started = time.perf_counter()
    maps = ground_maps(site.ground, site.extent, macro_size, splat_size)
    print(f"  painted {macro_size[0]}x{macro_size[1]} in {time.perf_counter() - started:.0f} s", flush=True)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        images = {
            "splat0": Image.fromarray(maps.splat[..., 0:4], "RGBA"),
            "splat1": Image.fromarray(maps.splat[..., 4:8], "RGBA"),
            "macro": Image.fromarray(maps.macro, "RGBA"),
            "normal": Image.fromarray(maps.normal, "RGB").resize(
                (macro_size[0] // 2, macro_size[1] // 2), Image.Resampling.BOX
            ),
        }
        for name, image in images.items():
            image.save(tmp / f"{name}.png")
            encode([tmp / f"{name}.png"], folder / f"{name}.ktx2", "color" if name == "macro" else "data")
        preview = Image.fromarray(maps.macro[..., :3], "RGB")
        preview.thumbnail((1024, 1024))
        preview.save(folder / "preview-macro.png")


def main(argv=None) -> int:
    """Write the plant's scene: python -m plants.jes.scene --site jes --out DIR"""
    import argparse
    import json
    import time
    from pathlib import Path

    from .layout import layout
    from .model import PRESETS
    from .site import nearest_on, real_site

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", choices=sorted(PRESETS), default="jes")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-maps", action="store_true", help="skip the ground maps and rings (needs toktx)")
    parser.add_argument("--dem", type=Path, default=Path.home() / "data/dem", help="Copernicus DEM folder")
    parser.add_argument(
        "--osm", type=Path, default=Path.home() / "data/osm/alasehir.json", help="Overpass JSON extract"
    )
    args = parser.parse_args(argv)
    lay = layout()
    args.out.mkdir(parents=True, exist_ok=True)
    probe = real_site(args.site, args.dem, args.osm)
    road_to = nearest_on(probe.roads, to_scene(lay, lay.gate[0], lay.gate[1] - 10.0)) if probe.roads else None
    rx, rz = lay.reinjection
    reinjection_road_to = nearest_on(probe.roads, (rx - 24.0, rz)) if probe.roads else None
    _, _, roads = plan(lay, road_to, reinjection_road_to)
    real = real_site(args.site, args.dem, args.osm, extra_roads=roads, road_width=lay.road_width)
    site = site_scene(args.site, lay, real.ground, real.frame, real.lines)
    print(f"plant at {site.extras['layout']['plant_elevation']} m, extent {site.extent}")
    if not args.no_maps:
        from ..core.geo import Dem, dem_tiles
        from ..res.rings import site_rings, write_rings

        started = time.perf_counter()
        rings = site_rings(real.frame, real.horizon, Dem(dem_tiles(args.dem, "90m")), site.extent)
        site.extras["rings"] = write_rings(rings, args.out / f"{args.site}-terrain")
        print(f"  rings in {time.perf_counter() - started:.0f} s", flush=True)
    target = args.out / f"{args.site}-site.glb"
    target.write_bytes(site.glb)
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    if not args.no_maps:
        write_ground_maps(site, args.out / f"{args.site}-terrain")
        print(f"ground maps in {args.out / f'{args.site}-terrain'}")
    manifest = args.out / "manifest.json"
    if not manifest.exists():
        manifest.write_text(json.dumps({"site": args.site, "title": f"{args.site} · jeotermal santral",
                                        "scenes": {"site": target.name}}, ensure_ascii=False) + "\n")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

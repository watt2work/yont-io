"""3D scene of the RES farm, built procedurally from the layout (GLB, metres, +Y up).

The farm sits on the real ridge when its elevation and OSM data are at hand (see
`plants.res.site`), on a drawn representative ridge otherwise. The turbines are modelled in
detail in `plants.res.turbine` (tower, nacelle, spinner and blade meshes built once and shared
by every turbine; the plinth, stair and landing at each tower foot drawn in place).

Each turbine is a node tree, so the viewer can move its parts from live samples:

    WTG-n (equipmentId wtg-n)          at the foundation top
      Kule                             turned so the door faces the crane pad; shell, door
      Nasel (yaw)                      turns about y; cover, skylights, cooler, sensors, lights
        Rotor eğimi                    at the hub centre; fixed shaft tilt
          Rotor (rotor)                turns about its x axis; spinner
            Kanat k                    fixed 120 degree spacing and cone; spinner opening
              Kanat k hatve (pitch)    turns about the blade axis (y); the blade

Node extras carry `equipmentId` (the yont.io asset id) and a `bind` object the viewer applies
to each new sample; besides the HES effects (see `plants.hes.scene`) this scene uses:

- `yaw`: rotation.y = radians(`bearing` - value); value is the compass direction the rotor
  faces (nacelle_position), `bearing` the compass bearing of the scene's +x axis,
- `rotor`: the node turns about local x at value rpm (rotor_speed), `direction` -1 being
  clockwise seen from upwind, as utility turbines turn,
- `pitch`: rotation.y = radians(value) * `direction` (pitch_angle; 0 = working, 90 = feathered).
"""

import math
from dataclasses import dataclass

import numpy as np

from ..core.gltf import Gltf
from ..hes.terrain import axis
from . import calibration as c
from .calibration import UNIT_STATE
from .layout import DATUM, Layout
from .structures import TOWERS, tower_headings
from .structures import line as power_line
from .structures import substation as substation_yard
from .terrain import GROUND, ROUGHNESS, Ridge, ground_maps, mesh_arrays
from .turbine import foot, turbine, turbine_meshes
from .turbine import materials as turbine_materials

TERRAIN_MARGIN = 1500.0  # m of land around the turbines and the substation
TEXEL = 1.4  # m per texel of the macro and normal maps, at most
MAP_MAX = 4096

PALETTE = {
    "terrain": ((1.0, 1.0, 1.0), 0.0, 0.95),
    "concrete": ((0.60, 0.61, 0.60), 0.0, 0.85),
    "concrete-dark": ((0.42, 0.44, 0.45), 0.0, 0.9),
    "gravel": ((0.48, 0.45, 0.40), 0.0, 0.95),
    "steel": ((0.36, 0.38, 0.40), 0.6, 0.45),
    "galvanised": ((0.55, 0.57, 0.58), 0.7, 0.5),
    "wire": ((0.20, 0.21, 0.22), 0.7, 0.5),
    "wall": ((0.80, 0.80, 0.76), 0.0, 0.8),
    "roof": ((0.45, 0.20, 0.14), 0.1, 0.7),
    "transformer": ((0.36, 0.42, 0.36), 0.4, 0.6),
}


def _materials(g: Gltf) -> None:
    for name, (color, metal, rough) in PALETTE.items():
        g.material(name, color, metal, rough, vertex_colors=name == "terrain")
    g.material("door", (0.25, 0.27, 0.29), 0.5, 0.5)
    g.material("light", (0.6, 0.05, 0.04), 0.0, 0.4, emissive=(1.0, 0.08, 0.05))
    turbine_materials(g)
    # Scene materials the structure kit names (windows, fence), as in the HES scene.
    g.material("glass", (0.03, 0.038, 0.042), 0.0, 0.05)
    g.material("fence-mesh", (0.32, 0.33, 0.34), 0.5, 0.6, alpha=0.32)


def y(elevation: float) -> float:
    return elevation - DATUM


# -- the site ---------------------------------------------------------------------------
def _terrain(g: Gltf, ground: Ridge, xs, zs) -> None:
    positions, normals, indices = mesh_arrays(ground, xs, zs, skirt=40.0)
    mesh = g.mesh(
        "Arazi",
        positions.ravel().tolist(),
        normals.ravel().tolist(),
        indices.tolist(),
        g.materials["terrain"],
    )
    g.node("Arazi", mesh, extras={"role": "terrain"})


def _map_sizes(extent) -> tuple[tuple[int, int], tuple[int, int]]:
    w, d = extent[2] - extent[0], extent[3] - extent[1]
    scale = min(1 / TEXEL, MAP_MAX / max(w, d))
    # Multiples of 8, so the half-size maps keep the block-compressed multiple of 4 (WebGPU needs it).
    macro = (max(8, round(w * scale / 8) * 8), max(8, round(d * scale / 8) * 8))
    return macro, (macro[0] // 2, macro[1] // 2)


def _box_frame(outline: np.ndarray):
    """Centre, half sizes and heading (radians, +x towards +z) of an outline's oriented box."""
    pts = outline[:-1] if np.allclose(outline[0], outline[-1]) else outline
    centre = pts.mean(axis=0)
    _, _, vt = np.linalg.svd(pts - centre)
    heading = math.atan2(vt[0][1], vt[0][0])
    ch, sh = math.cos(heading), math.sin(heading)
    a = (pts - centre) @ np.asarray([ch, sh])
    b = (pts - centre) @ np.asarray([-sh, ch])
    mid = (
        centre
        + ((a.max() + a.min()) / 2) * np.asarray([ch, sh])
        + ((b.max() + b.min()) / 2) * np.asarray([-sh, ch])
    )
    return mid, ((a.max() - a.min()) / 2, (b.max() - b.min()) / 2), heading


def _line_exit(lines, centre, radius: float):
    """Unit (x, z) direction from `centre` to where the line ending there leaves `radius`, or None."""
    best = None
    for ln in lines:
        pts = np.asarray(getattr(ln, "points", ln), dtype=float)
        d = np.hypot(pts[:, 0] - centre[0], pts[:, 1] - centre[1])
        if d.min() > radius + 30:
            continue
        if d[-1] < d[0]:
            pts, d = pts[::-1], d[::-1]
        out = np.nonzero(d > radius)[0]
        if len(out) and (best is None or d.min() < best[0]):
            v = pts[out[0]] - np.asarray(centre)
            best = (d.min(), v / np.linalg.norm(v))
    return None if best is None else (float(best[1][0]), float(best[1][1]))


def representative_positions(ground: Ridge, count: int) -> list[tuple[float, float]]:
    xs = np.linspace(-1500.0, 1500.0, count)
    return [(float(x), float(ground.crest_z(x))) for x in xs]


def site_scene(site_id: str, lay: Layout, ground: Ridge | None = None, positions=None, frame=None,
               substation: np.ndarray | None = None, lines=()) -> "Site":  # fmt: skip
    """The site scene on the real ridge (with its `frame`) or, if `ground` is omitted, the drawn one."""
    g = Gltf("yont.io plants RES site")
    _materials(g)
    ground = ground or Ridge(road_width=lay.road_width)
    positions = positions or representative_positions(ground, lay.turbines)
    t = lay.turbine
    bearing = frame.bearing if frame is not None else 90.0  # drawn ridge: +x is east
    meshes = turbine_meshes(g, t)

    # Platforms: a round foundation area at each tower and the crane pad beside it, towards
    # the access road (or the +z side on the drawn ridge).
    bases, doors = [], []
    for x, z in positions:
        level = float(ground.natural(x, z))
        bases.append(level)
        if len(ground.roads.seg):
            _, px, pz = ground.roads.nearest(np.asarray([x]), np.asarray([z]))
            dx, dz = float(px[0]) - x, float(pz[0]) - z
        else:
            dx, dz = 0.0, 1.0
        norm = math.hypot(dx, dz) or 1.0
        ux, uz = dx / norm, dz / norm
        doors.append(math.atan2(uz, ux))  # the tower door faces the crane pad and the road
        off = min(norm, 26.0)
        cx, cz = x + ux * max(off, 22.0), z + uz * max(off, 22.0)
        ground.cuts += [
            (
                "pad",
                (
                    cx,
                    cz,
                    lay.crane_pad[0] / 2,
                    lay.crane_pad[1] / 2,
                    level - 0.3,
                    lay.pad_blend,
                    math.atan2(uz, ux) + math.pi / 2,
                ),
            ),
            ("disc", (x, z, 12.0, level, 10.0)),
        ]
    sub = None
    if substation is not None and len(substation) >= 3:
        # Position and orientation from OSM; the yard's size is assumed (the mapped outline is
        # too small for a 154 kV bay). Turned so the line leaves the yard towards -a.
        centre, _, heading = _box_frame(substation)
        half = (lay.substation_size[0] / 2, lay.substation_size[1] / 2)
        exit_ = _line_exit(lines, centre, max(half) + 15.0)
        if exit_ is not None:
            heading = max((heading + k * math.pi / 2 for k in range(4)),
                          key=lambda h: -(math.cos(h) * exit_[0] + math.sin(h) * exit_[1]))  # fmt: skip
        level = float(ground.natural(*centre))
        sub = (centre, half, heading, level)
        ground.cuts.append(
            ("pad", (float(centre[0]), float(centre[1]), half[0] + 3, half[1] + 3, level, 12.0, heading))
        )

    # Terrain: the turbines and the substation with a margin; a 5 m grid along the row,
    # where the pads are (the DEM itself has 30 m cells), growing gradually to 20 m.
    px = np.asarray([p[0] for p in positions] + ([sub[0][0]] if sub else []))
    pz = np.asarray([p[1] for p in positions] + ([sub[0][1]] if sub else []))
    m = TERRAIN_MARGIN
    extent = tuple(
        float(round(v / 10) * 10) for v in (px.min() - m, pz.min() - m, px.max() + m, pz.max() + m)
    )
    x_fine = [(px.min() - 150.0, px.max() + 150.0)]
    z_fine = [(min(p[1] for p in positions) - 120.0, max(p[1] for p in positions) + 120.0)]
    if sub:
        z_fine.append((sub[0][1] - sub[1][1] - 60.0, sub[0][1] + sub[1][1] + 60.0))
    xs = axis(extent[0], extent[2], x_fine, 5.0, 20.0)
    zs = axis(extent[1], extent[3], z_fine, 5.0, 20.0)
    _terrain(g, ground, xs, zs)

    # Turbines, facing the prevailing wind at a typical working point.
    for n, ((x, z), level, door) in enumerate(zip(positions, bases, doors, strict=True), start=1):
        at = (x, y(level) + t.pedestal_height, z)
        turbine(g, meshes, t, n, at, bearing, c.DIRECTION_MEAN_DEG, 2.0, door)
        foot(g, t, n, at, y(level), door)

    # Substation: the 154 kV yard and its control building (plants.res.structures).
    labels = []
    gantry = None
    if sub:
        (cx, cz), _, heading, level = sub
        gantry = substation_yard(g, (float(cx), float(cz)), heading, y(level), lay.substation_size,
                                 {"equipmentId": "meter-1"})  # fmt: skip
        labels.append(
            {"text": "Trafo merkezi", "at": [float(cx), y(level) + 35, float(cz)], "equipmentId": "meter-1"}
        )

    # Overhead lines: lattice towers at the mapped line nodes, three conductors between them.
    x0, z0, x1, z1 = extent

    def in_yard(a: float, b: float) -> bool:  # the line ends on the gantries; no tower inside the fence
        if not sub:
            return False
        (sx, sz), (hx, hz), heading, _ = sub
        da, db = a - sx, b - sz
        u, v = (
            da * math.cos(heading) + db * math.sin(heading),
            -da * math.sin(heading) + db * math.cos(heading),
        )
        return abs(u) < hx + 10 and abs(v) < hz + 10

    for ln in lines:
        if ln.kv not in TOWERS:
            continue
        pts = np.asarray(ln.points, dtype=float)
        start = None
        if sub and gantry is not None:
            (sx, sz), (hx, hz), heading, _ = sub
            d = np.hypot(pts[:, 0] - sx, pts[:, 1] - sz)
            if d[-1] < d[0]:
                pts, d = pts[::-1], d[::-1]
            if d[0] < max(hx, hz) + 30:
                # A terminal tower just outside the fence (not mapped: ASSUMPTION), then the mapped nodes.
                exit_ = _line_exit([ln], (sx, sz), max(hx, hz) + 15.0)
                if exit_ is not None:
                    reach = abs(hx * exit_[0] * math.cos(heading) + hx * exit_[1] * math.sin(heading)) + 30.0
                    pts = np.vstack([[sx + exit_[0] * reach, sz + exit_[1] * reach], pts])
                    start = gantry
        keep = [(float(a), float(b)) for a, b in pts
                if x0 + 50 < a < x1 - 50 and z0 + 50 < b < z1 - 50 and not in_yard(float(a), float(b))]  # fmt: skip
        if len(keep) < 2:
            continue
        run = np.asarray(keep)
        towers = [
            (a, b, y(float(ground.height(a, b))), h)
            for (a, b), h in zip(keep, tower_headings(run), strict=True)
        ]
        power_line(g, f"ENH {ln.kv} kV", ln.kv, towers, start)

    def view(at, clearance, look) -> dict:
        x, z = at
        ground_y = max(float(ground.height(x + dx, z + dz)) for dx in (-40, 0, 40) for dz in (-40, 0, 40))
        return {
            "at": [round(x, 1), round(y(ground_y) + clearance, 1), round(z, 1)],
            "look": [round(float(v), 1) for v in look],
        }

    hub = t.hub_height
    mid = len(positions) // 2
    (fx, fz), (lx_, lz_) = positions[0], positions[-1]
    row = math.hypot(lx_ - fx, lz_ - fz) or 1.0
    ux, uz = (lx_ - fx) / row, (lz_ - fz) / row  # along the row
    nx, nz = -uz, ux  # across it, towards +z
    cx, cz = float(px[: len(positions)].mean()), float(pz[: len(positions)].mean())
    crest = y(max(bases))
    mx, mz = positions[mid]
    viewpoints = {
        "overview": {
            "at": [round(cx - 2400 * nx, 1), round(crest + 900, 1), round(cz - 2400 * nz, 1)],
            "look": [round(cx, 1), round(crest + 40, 1), round(cz, 1)],
            "span": row + 900,
        },
        "row": view((fx - 420 * ux - 120 * nx, fz - 420 * uz - 120 * nz), 70.0, (cx, crest + hub * 0.6, cz)),
        # The whole turbine, base to blade tip, from ~200 m off the row.
        "turbine": view(
            (mx - 190 * nx + 90 * ux, mz - 190 * nz + 90 * uz), 30.0, (mx, y(bases[mid]) + hub * 0.6, mz)
        ),
    }
    # Close up: the nacelle and rotor from ahead and to the side, at hub height; the tower foot
    # from the crane pad, door and stair in view.
    turn = math.radians(bearing - c.DIRECTION_MEAN_DEG)
    fwd = (math.cos(turn), -math.sin(turn))  # the rotor's facing in the scene (x, z)
    side = (-fwd[1], fwd[0])
    top = y(bases[mid]) + t.pedestal_height + t.tower_height
    hx_, hz_ = mx + fwd[0] * t.overhang, mz + fwd[1] * t.overhang
    k = math.radians(58.0)
    viewpoints["nacelle"] = {
        "at": [round(hx_ + 34 * (fwd[0] * math.cos(k) + side[0] * math.sin(k)), 1), round(top + 12.0, 1),
               round(hz_ + 34 * (fwd[1] * math.cos(k) + side[1] * math.sin(k)), 1)],
        "look": [round(mx + fwd[0] * 0.5, 1), round(top + 1.6, 1), round(mz + fwd[1] * 0.5, 1)],
    }  # fmt: skip
    dh = doors[mid]
    dx_, dz_ = math.cos(dh + 0.6), math.sin(dh + 0.6)
    viewpoints["base"] = {
        "at": [round(mx + 13 * dx_, 1), round(y(bases[mid]) + 2.2, 1), round(mz + 13 * dz_, 1)],
        "look": [round(mx + 1.5 * math.cos(dh), 1), round(y(bases[mid]) + 2.6, 1), round(mz + 1.5 * math.sin(dh), 1)],
    }  # fmt: skip
    if sub:
        (scx, scz), _, _, level = sub
        dx, dz = scx - cx, scz - cz
        d = math.hypot(dx, dz) or 1.0
        viewpoints["substation"] = view(
            (scx + 85 * dx / d, scz + 85 * dz / d), 32.0, (scx, y(level) + 4, scz)
        )
    for n, ((x, z), level) in enumerate(zip(positions, bases, strict=True), start=1):
        labels.append(
            {"text": f"WTG-{n}", "at": [x, y(level) + t.tip_height + 18, z], "equipmentId": f"wtg-{n}"}
        )
    names = {f"wtg-{n}": f"WTG-{n} · türbin" for n in range(1, len(positions) + 1)}
    names["meter-1"] = "Sayaç · trafo merkezi"
    extras = {
        "site": site_id,
        "revision": "res-site-r1",
        "datum": DATUM,
        "axes": "metres; y = elevation - datum; x along the turbine row from wtg-1, z to the right of x",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Genel",
            "row": "Türbin dizisi",
            "turbine": "Türbin",
            "nacelle": "Nasel",
            "base": "Kule dibi",
            "substation": "Trafo merkezi",
        },
        "names": names,
        "labels": labels,
        "layout": {
            "installed_mw": round(lay.turbines * c.TURBINE_RATED_MW, 2),
            "turbines": lay.turbines,
            "rotor_diameter": t.rotor_diameter,
            "hub_height": t.hub_height,
            "tip_height": round(t.tip_height, 1),
            "row_length": round(row, 1),
            "spacing_rotor_diameters": round(row / max(1, len(positions) - 1) / t.rotor_diameter, 2),
            "base_elevations": [round(v, 1) for v in bases],
        },
        "terrain": {
            "extent": list(extent),
            "ground": list(GROUND),
            "roughness": [ROUGHNESS[m] for m in GROUND],
            "maps": {
                "splat": [f"{site_id}-terrain/splat0.ktx2", f"{site_id}-terrain/splat1.ktx2"],
                "macro": f"{site_id}-terrain/macro.ktx2",
                "normal": f"{site_id}-terrain/normal.ktx2",
            },
            "library": "library/terrain.json",
        },
        "structures": "library/structures.json",
        # Let the camera come close to a door or a stair: 6 m from its target, 1.8 m above ground.
        "camera": {"minDistance": 6.0, "floor": 1.8},
        # unit_state 1 is "ready": below cut-in, rotor idling. The viewer's default reads "Yol veriyor".
        "stateNames": {str(UNIT_STATE["ready"]): "Rüzgâr bekliyor"},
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
    return Site(g, ground, extent)


@dataclass
class Site:
    gltf: Gltf
    ground: Ridge
    extent: tuple[float, float, float, float]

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
    """Write the farm's scene: python -m plants.res.scene --site res-a --out DIR"""
    import argparse
    import json
    from pathlib import Path

    from .layout import layout
    from .model import PRESETS

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", choices=sorted(PRESETS), default="res-a")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-maps", action="store_true", help="skip the ground maps and rings (needs toktx)")
    parser.add_argument(
        "--dem", type=Path, default=Path.home() / "data/dem", help="Copernicus DEM folder (glo30m/, glo90m/)"
    )
    parser.add_argument(
        "--osm", type=Path, default=Path.home() / "data/osm/turguttepe.json", help="Overpass JSON extract"
    )
    parser.add_argument(
        "--representative", action="store_true", help="the drawn ridge instead of the real one"
    )
    args = parser.parse_args(argv)
    lay = layout()
    args.out.mkdir(parents=True, exist_ok=True)
    from .site import FARM, real_site

    real = None
    if not args.representative and args.site in FARM and args.dem.exists() and args.osm.exists():
        real = real_site(args.site, args.dem, args.osm, lay.road_width)
        site = site_scene(args.site, lay, real.ground, real.turbines, real.frame, real.substation, real.lines)
        print(
            f"real ridge: bearing {real.frame.bearing:.1f} deg, {len(real.turbines)} turbines, row {site.extras['layout']['row_length']} m"
        )
    else:
        site = site_scene(args.site, lay)
        print("representative ridge")
    if real is not None and not args.no_maps:
        import time

        from ..core.geo import Dem, dem_tiles
        from .rings import site_rings, write_rings

        started = time.perf_counter()
        rings = site_rings(real.frame, real.horizon, Dem(dem_tiles(args.dem, "90m")), site.extent)
        site.extras["rings"] = write_rings(rings, args.out / f"{args.site}-terrain")
        print(f"  rings in {time.perf_counter() - started:.0f} s", flush=True)
    target = args.out / f"{args.site}-site.glb"
    target.write_bytes(site.glb)
    print(f"{target} ({target.stat().st_size // 1024} KB), extent {site.extent}")
    from .nacelle import scene as nacelle_scene

    target = args.out / f"{args.site}-nacelle.glb"
    target.write_bytes(nacelle_scene(args.site, lay))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    if not args.no_maps:
        write_ground_maps(site, args.out / f"{args.site}-terrain")
        print(f"ground maps in {args.out / f'{args.site}-terrain'}")
    manifest = args.out / "manifest.json"
    if not manifest.exists():
        manifest.write_text(
            json.dumps(
                {
                    "site": args.site,
                    "title": f"{args.site} · rüzgar santrali",
                    "scenes": {"site": target.name},
                }
            )
            + "\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

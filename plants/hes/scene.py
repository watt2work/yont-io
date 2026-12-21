"""3D scenes of the HES plant, built procedurally from the layout (GLB, metres, +Y up).

Two scenes share one equipment vocabulary with the simulator and yont.io:

- `site`: the valley with the weir and intake, the headrace alignment, the forebay, the
  penstock and the powerhouse, switchyard and tailrace.
- `powerhouse`: the generator floor with both units (see `powerhouse_scene`).
- `control` and `switchgear`: the control room and the electrical room of the annex
  (see `annex_scene`).

The site sits on the real valley when its elevation and OSM data are at hand (see
`plants.hes.site`), on a drawn representative valley otherwise. Structures are placed by
chainage along the river axis, each group in a frame turned to the local flow direction.

Node extras carry `equipmentId` (the yont.io asset id) and, where the scene shows live state, a
`bind` object the viewer applies to each new sample:

- `level`: the node's y follows `value - datum` (water surfaces; value in m a.s.l.),
- `opacity`: material opacity follows value / `full` (spilled or released water); before the
  first sample it shows `initial` (default 0, so no spill is drawn without data),
- `heat`: colour runs from steel to warning between `low` and `high` (trash rack loss),
- `spin`: the node turns at `rpm` while the unit is running (unit_state 2).
"""

import math
from dataclasses import dataclass

import numpy as np

from ..core.gltf import Gltf, rotation_about_y
from . import calibration as c
from . import structures
from .layout import DATUM, Layout
from .terrain import GROUND, RiverPath, Valley, axis, ground_maps, mesh_arrays

TERRAIN_MARGIN = 1000.0  # m of valley around the river reach and the structures
# Roads (OSM public roads, service roads, their cuts, paint and bridges) are off: drawn on the
# 4 m terrain they read as scars, not roads (user decision 2026-12-05). plants.hes.roads stays
# for when they can be modelled properly.
ROADS = False
TEXEL = 1.4  # m per texel of the macro and normal maps, at most
MAP_MAX = 4096

PALETTE = {
    "terrain": ((1.0, 1.0, 1.0), 0.0, 0.95),
    "concrete": ((0.60, 0.61, 0.60), 0.0, 0.85),
    "concrete-dark": ((0.42, 0.44, 0.45), 0.0, 0.9),
    "steel": ((0.30, 0.36, 0.42), 0.6, 0.45),
    "penstock": ((0.20, 0.33, 0.43), 0.55, 0.45),
    "rack": ((0.22, 0.24, 0.26), 0.7, 0.4),
    "roof": ((0.16, 0.30, 0.45), 0.4, 0.5),
    "wall": ((0.80, 0.82, 0.78), 0.0, 0.8),
    "glass": ((0.03, 0.038, 0.042), 0.0, 0.05),  # dark, reflective panes
    "road-paint": ((0.80, 0.80, 0.76), 0.0, 0.7),  # line marking
    "yellow": ((0.95, 0.66, 0.12), 0.2, 0.5),
    "transformer": ((0.36, 0.42, 0.36), 0.4, 0.6),
    "marker": ((0.95, 0.66, 0.12), 0.1, 0.6),
}
WATER = ((0.035, 0.075, 0.068), 0.0, 0.08)  # grey-green mountain river; the viewer adds flow and foam


def _materials(g: Gltf) -> None:
    for name, (color, metal, rough) in PALETTE.items():
        g.material(name, color, metal, rough, vertex_colors=name == "terrain")
    color, metal, rough = WATER
    g.material("water", color, metal, rough, alpha=0.85)
    g.material("water-spill", (0.78, 0.88, 0.92), 0.0, 0.3, alpha=0.75)
    g.material("tunnel-ghost", (0.20, 0.60, 0.85), 0.0, 0.5, alpha=0.35, emissive=(0.05, 0.18, 0.28))
    g.material("void", (0.012, 0.012, 0.012), 0.0, 1.0)  # openings into the dark (draft tubes)
    g.material("fence-mesh", (0.32, 0.33, 0.34), 0.5, 0.6, alpha=0.32)  # chain link seen as a haze
    g.material("lattice-far", (0.25, 0.26, 0.27), 0.45, 0.8, alpha=0.5)  # lattice steel from afar


def y(elevation: float) -> float:
    return elevation - DATUM


@dataclass(frozen=True)
class Place:
    """A local frame on the site: origin (x, z) and +x turned to `heading` (radians, +x towards +z)."""

    x: float
    z: float
    heading: float

    def xz(self, a: float, b: float) -> tuple[float, float]:
        ch, sh = math.cos(self.heading), math.sin(self.heading)
        return self.x + a * ch - b * sh, self.z + a * sh + b * ch

    def p(self, a: float, height: float, b: float) -> tuple[float, float, float]:
        wx, wz = self.xz(a, b)
        return wx, height, wz

    @property
    def rotation(self) -> list[float]:
        return rotation_about_y(-self.heading)


def _terrain(g: Gltf, valley: Valley, xs: list[float], zs: list[float]) -> None:
    """The terrain mesh."""
    positions, normals, indices = mesh_arrays(valley, xs, zs, skirt=40.0)
    mesh = g.mesh(
        "Arazi",
        positions.ravel().tolist(),
        normals.ravel().tolist(),
        indices.tolist(),
        g.materials["terrain"],
    )
    g.node("Arazi", mesh, extras={"role": "terrain"})


def _ribbon(
    g: Gltf,
    name: str,
    path: RiverPath,
    s0: float,
    s1: float,
    width: float,
    height,
    material: str,
    extras=None,
):
    """A water surface along the river axis from chainage s0 to s1; `height(s)` in m a.s.l.

    Made wider than the wetted channel so the banks clip it into a natural shoreline. UVs run
    across (0..1) and along the flow (metres of chainage), for the viewer's flowing water.
    """
    positions, normals, indices, uvs = [], [], [], []
    steps = max(2, int((s1 - s0) / 10))
    for k in range(steps + 1):
        s = s0 + (s1 - s0) * k / steps
        (x, z), (nx, nz), h = path.point(s), path.normal(s), y(height(s))
        positions += [x - nx * width / 2, h, z - nz * width / 2, x + nx * width / 2, h, z + nz * width / 2]
        normals += [0, 1, 0, 0, 1, 0]
        uvs += [0.0, s, 1.0, s]
        if k:
            a = 2 * (k - 1)
            indices += [a, a + 1, a + 2, a + 2, a + 1, a + 3]
    mesh = g.mesh(name, positions, normals, indices, g.materials[material], uvs=uvs)
    return g.node(name, mesh, extras={**(extras or {}), "water": {"width": width, "flowing": True}})


def _route(
    valley: Valley, start, end, segment: float = 30.0, lift: float = 1.0, hang: float = 25.0
) -> list[tuple[float, float, float]]:
    """Vertices of a pipe or chute running downhill `lift` metres above the natural slope.

    It only falls; where the ground rises again it crosses in a shallow cut. Where the ground
    drops away it may stay up to `hang` m above the straight line between the ends (a pipe on
    saddles); a chute on the ground passes `hang=math.inf`. For the penstock every vertex is a
    bend with an anchor block; the two ends are fixed by the forebay outlet and the unit inlet.
    """
    dx, dz = end[0] - start[0], end[2] - start[2]
    horizontal = math.hypot(dx, dz)
    count = max(2, round(horizontal / segment))
    points = [start]
    for k in range(1, count):
        t = k / count
        x, z = start[0] + t * dx, start[2] + t * dz
        ground = y(valley.natural(x, z)) + lift
        straight = start[1] + t * (end[1] - start[1])
        level = min(points[-1][1] - 0.5, max(ground, straight - hang))
        points.append((x, level, z))
    points.append(end)
    return points


def _forebay_place(
    valley: Valley, near: tuple[float, float], weir: Place, level: float, s_max: float
) -> Place:
    """The forebay: on the right-bank hillside near the powerhouse where the ground reaches
    `level`, so it needs little earthwork; long side along the contour, +z uphill.

    Among the spots at that level it takes the one closest to the powerhouse, pulled a
    little towards the weir where the headrace comes from.
    """
    r = np.arange(120.0, 900.0, 8.0)
    a = np.radians(np.arange(0.0, 360.0, 2.0))
    rr, aa = np.meshgrid(r, a)
    xs, zs = near[0] + rr * np.cos(aa), near[1] + rr * np.sin(aa)
    h = np.asarray(valley.natural(xs, zs))
    s, n = valley.path.project(xs, zs)
    miss = np.abs(h - level)
    ok = (miss < 1.5) & (n > 40.0) & (s > 0.0) & (s < s_max)
    score = rr + 0.15 * np.hypot(xs - weir.x, zs - weir.z) + np.where(ok, 0.0, 1e6 + 1e3 * miss)
    i = np.unravel_index(int(np.argmin(score)), score.shape)
    fx, fz = float(xs[i]), float(zs[i])
    # Uphill direction from the slope over +-20 m (finer relief would only add noise).
    gx = (valley.natural(fx + 20, fz) - valley.natural(fx - 20, fz)) / 40
    gz = (valley.natural(fx, fz + 20) - valley.natural(fx, fz - 20)) / 40
    norm = math.hypot(gx, gz) or 1.0
    ux, uz = gx / norm, gz / norm
    return Place(fx, fz, math.atan2(-ux, uz))  # local +z = (-sin h, cos h) = uphill


def _map_sizes(extent) -> tuple[tuple[int, int], tuple[int, int]]:
    """Macro/normal and splat map sizes (cols, rows), at most TEXEL m per texel.

    Compressed textures need sides in multiples of 4, also for the half-size maps: so 8.
    """
    w, d = extent[2] - extent[0], extent[3] - extent[1]
    scale = min(1 / TEXEL, MAP_MAX / max(w, d))
    macro = (max(8, round(w * scale / 8) * 8), max(8, round(d * scale / 8) * 8))
    return macro, (macro[0] // 2, macro[1] // 2)


def site_scene(site_id: str, lay: Layout, valley: Valley | None = None, frame=None, ways=None) -> "Site":
    """The site scene; `valley` is the real one (with its `frame`) or, if omitted, the drawn one."""
    g = Gltf("yont.io plants HES site")
    _materials(g)
    valley = valley or Valley(lay)
    path = valley.path
    spec, unit = lay.spec, lay.unit

    def box(place: Place, name, center, size, material, extras=None):
        return g.box(name, place.p(*center), size, material, rotation=place.rotation, extras=extras)

    # Key places --------------------------------------------------------------------------
    weir = Place(*path.point(0.0), path.heading(0.0))  # +x downstream, +z right bank
    s_ph = lay.powerhouse_x
    ph = Place(*path.point(s_ph), path.heading(s_ph))
    off = lay.powerhouse_offset  # building centre on the right bank
    ph_len, ph_wid, ph_hgt = lay.powerhouse_size
    floor_el = lay.tailwater + 3.0  # generator floor, ASSUMPTION
    axis_el = lay.tailwater - 2.0  # spiral-case centre: runner set below tailwater
    fb_len, fb_wid = lay.forebay_size
    fb_floor = lay.forebay_level - 3.5
    fb_top = lay.forebay_spill_crest + 0.7
    fb = _forebay_place(valley, ph.xz(0.0, off), weir, fb_top, s_ph + 100.0)
    # The penstock leaves the forebay at the end nearer the powerhouse.
    to_ph = (ph.xz(0.0, off)[0] - fb.x) * math.cos(fb.heading) + (ph.xz(0.0, off)[1] - fb.z) * math.sin(
        fb.heading
    )
    end = 1.0 if to_ph >= 0 else -1.0
    pen_start = fb.p(end * (fb_len / 2 + 6), y(fb_floor + 1.2), 0.0)
    pen_end = ph.p(-ph_len / 2 + 6, y(axis_el), off + ph_wid / 2 + 4)
    penstock = _route(valley, pen_start, pen_end)
    st_len, st_wid, st_dep = lay.sand_trap
    st = (14 + st_len / 2, lay.weir_length / 2 + 10)  # sand trap on the right bank, below the weir
    bench = lay.weir_crest + 2.0  # right-bank bench of the intake works
    # Forebay spill chute: out of the spill trough's outlet square to its wall for a few metres
    # (so the chute's walls close on the outlet's jambs), then to the nearest point of the river.
    chute_start = fb.p(0.0, y(lay.forebay_spill_crest - 1.0), -fb_wid / 2 - 4.2)
    chute_lead = fb.p(0.0, y(lay.forebay_spill_crest - 1.4), -fb_wid / 2 - 10.2)
    s_c, n_c = path.project(chute_lead[0], chute_lead[2])
    (rx, rz), (nx, nz) = path.point(s_c), path.normal(s_c)
    side = 6.0 if n_c >= 0 else -6.0
    chute = [
        chute_start,
        *_route(
            valley,
            chute_lead,
            (rx + side * nx, y(path.bed(s_c) + 1.0), rz + side * nz),
            segment=20.0,
            lift=0.4,
            hang=math.inf,  # an open channel lies on the ground, it never stands on stilts
        ),
    ]
    # Headrace: out of the sand trap's outlet basin on the hill side, a short channel to the
    # tunnel portal, the tunnel to a portal behind the forebay, a channel into its end wall.
    diameter = lay.tunnel_diameter
    up_invert = bench - st_dep + 1.0
    exit_xz = weir.xz(st[0] + st_len / 2 + 3.25, st[1] + st_wid / 2 + 0.25)
    down_xz = fb.xz(-end * (fb_len / 2 + 10), 0.0)
    up_heading = math.atan2(down_xz[1] - exit_xz[1], down_xz[0] - exit_xz[0])
    up_approach = 11.0  # far enough that the portal sits in the slope above the bench
    up_portal = Place(
        exit_xz[0] + up_approach * math.cos(up_heading),
        exit_xz[1] + up_approach * math.sin(up_heading),
        up_heading,
    )
    down_invert = fb_floor + 1.0
    down_portal = Place(*down_xz, fb.heading + (math.pi if end > 0 else 0.0))  # +a away from the forebay
    down_approach = 9.7

    tail_half = (off - ph_wid / 2) / 2
    valley.cuts += [
        ("pad", (*fb.xz(0, 0), fb_len / 2 + 8, fb_wid / 2 + 8, fb_top + 0.2, 20.0, fb.heading)),
        ("pad", (*ph.xz(8, off), ph_len / 2 + 30, ph_wid / 2 + 12, floor_el - 0.2, 18.0, ph.heading)),
        (
            "pad",
            (
                *ph.xz(-4, tail_half),
                unit.spacing * spec.units / 2,
                tail_half,
                lay.tailwater - 1.5,
                6.0,
                ph.heading,
            ),
        ),
        # Intake platform: a narrow bench along the bank, only as wide as the sand trap needs,
        # so it cuts little into the steep gorge side.
        ("pad", (*weir.xz(st[0] + 6, st[1]), st_len / 2 + 18, st_wid / 2 + 4, bench, 8.0, weir.heading)),
        # Earth cover over the tunnel behind the forebay portal.
        (
            "pad",
            (*down_portal.xz(8.0, 0.0), 5.0, 6.0, down_invert + diameter + 1.5, 6.0, down_portal.heading),
        ),
        ("pit", (*fb.xz(0, 0), fb_len / 2 + 0.6, fb_wid / 2 + 0.6, fb_floor, fb.heading)),
        ("pit", (*fb.xz(end * (fb_len / 2 + 3.2), 0), 3.2, 3.6, fb_floor, fb.heading)),
        (
            "pit",
            (
                *fb.xz(0, -fb_wid / 2 - 2.1),
                c.FOREBAY_SPILL_LENGTH / 2 + 0.5,
                1.5,
                lay.forebay_spill_crest - 1.0,
                fb.heading,
            ),
        ),
        (
            "pit",
            (
                *down_portal.xz((1.0 - down_approach) / 2, 0),
                (down_approach + 1.0) / 2,
                diameter / 2,
                down_invert,
                down_portal.heading,
            ),
        ),
        (
            "pit",
            (
                *weir.xz(st[0] + 3.25, st[1]),
                st_len / 2 + 3.25,
                st_wid / 2 + 0.25,
                bench - st_dep,
                weir.heading,
            ),
        ),
        (
            "pit",
            (
                *up_portal.xz((1.0 - up_approach) / 2, 0),
                (up_approach + 1.0) / 2,
                diameter / 2,
                up_invert,
                up_heading,
            ),
        ),
        (
            "pit",
            (
                *weir.xz(6.4, -lay.weir_length / 2 - 2.3),
                14.8,
                1.1,
                lay.weir_crest - 0.2 - 7 * 0.22 - 1.5,
                weir.heading,
            ),
        ),
    ]
    # Gravel only where a plant has yards: round the hall, annex and erection-bay apron, the
    # switchyard, the tailrace, the forebay and the intake bench; the rest of each platform and
    # the earth cover over the tunnel are grassed over.
    sy = ph_len / 2 + 18
    valley.yards += [
        (*ph.xz(-3.5, off), (ph_len + 19) / 2, ph_wid / 2 + 4, ph.heading),
        (*ph.xz(sy, off), 15.0, 12.0, ph.heading),
        (*ph.xz(-4, tail_half), unit.spacing * spec.units / 2, tail_half, ph.heading),
        (*fb.xz(0, 0), fb_len / 2 + 8, fb_wid / 2 + 4, fb.heading),
        (*weir.xz(st[0] + 6, st[1]), st_len / 2 + 18, st_wid / 2 + 4, weir.heading),
    ]
    # The penstock leaves the intake chamber deep under the forebay platform: concrete walls
    # line its cut on both sides until it is shallow, so no raw slot opens round the pipe. The
    # walled stretch is a near-vertical cut the walls hide; the rest a shallow bed.
    a, b = penstock[0], penstock[1]
    seg = math.dist((a[0], a[2]), (b[0], b[2]))
    ux, uz = (b[0] - a[0]) / seg, (b[2] - a[2]) / seg
    pen_walls = []  # (x, z, floor, top) a metre apart, scene y
    for k in range(int(seg)):
        t = (k + 0.5) / seg
        x, z = a[0] + t * (b[0] - a[0]), a[2] + t * (b[2] - a[2])
        floor = a[1] + t * (b[1] - a[1]) - 1.6
        top = max(float(y(valley.height(x - s * 3.6 * uz, z + s * 3.6 * ux))) for s in (-1, 1))
        if top - floor < 1.0 and k > 3:
            break
        pen_walls.append((x, z, floor, top + 0.25))
    cut_at = a
    if pen_walls:
        t = len(pen_walls) / seg
        cut_at = tuple(a[i] + t * (b[i] - a[i]) for i in range(3))
        valley.cuts.append(
            (
                "trench",
                ((a[0], a[1] + DATUM - 1.6, a[2]), (cut_at[0], cut_at[1] + DATUM - 1.6, cut_at[2]), 2.5, 0.6),
            )
        )
    for a, b in zip([cut_at, *penstock[1:]], penstock[1:], strict=False):  # shallow bed under each segment
        valley.cuts.append(
            ("trench", ((a[0], a[1] + DATUM - 1.6, a[2]), (b[0], b[1] + DATUM - 1.6, b[2]), 2.5, 6.0))
        )
    for a, b in zip(chute, chute[1:], strict=False):  # the chute's slab rests on its bed, cut or fill
        valley.cuts.append(
            ("bed", ((a[0], a[1] + DATUM - 0.45, a[2]), (b[0], b[1] + DATUM - 0.45, b[2]), 1.6, 4.0))
        )

    # Terrain: the river reach and the structures with a margin; fine grid at the structures.
    ss = np.arange(-900.0, lay.river_length + 700.0, 20.0)
    px, pz = path.point(ss)
    px, pz = np.append(px, [fb.x, ph.x]), np.append(pz, [fb.z, ph.z])
    m = TERRAIN_MARGIN
    extent = tuple(
        float(round(v / 10) * 10) for v in (px.min() - m, pz.min() - m, px.max() + m, pz.max() + m)
    )
    pts = [(fb.x, fb.z), (ph.x, ph.z)] + [(p[0], p[2]) for p in penstock]
    x_fine = [
        (weir.x - 220.0, weir.x + 220.0),
        (min(p[0] for p in pts) - 150.0, max(p[0] for p in pts) + 150.0),
    ]
    z_fine = [
        (weir.z - 220.0, weir.z + 220.0),
        (min(p[1] for p in pts) - 150.0, max(p[1] for p in pts) + 150.0),
    ]
    # 2 m patches where basin walls meet the ground: the intake works and the forebay.
    for place, a0, a1, b0, b1 in (
        (weir, -14.0, 66.0, -16.0, 40.0),
        (fb, -fb_len / 2 - 16.0, fb_len / 2 + 9.0, -fb_wid / 2 - 6.0, fb_wid / 2 + 3.0),
    ):
        corners = [place.xz(a, b) for a in (a0, a1) for b in (b0, b1)]
        x_fine.append((min(p[0] for p in corners), max(p[0] for p in corners), 2.0))
        z_fine.append((min(p[1] for p in corners), max(p[1] for p in corners), 2.0))
    # Roads: the valley's public roads from OSM, and a service road from each structure's
    # platform to the nearest of them (plants.hes.roads). Cut and filled before the platforms.
    bridges = []
    ph_road = None
    units_at = [-ph_len / 2 + 6.0 + n * unit.spacing for n in range(spec.units)]
    if ROADS and ways and frame is not None:
        from . import roads as road_kit

        keep_out = [
            (q[0], q[1], q[2], q[3], q[6] if len(q) > 6 else 0.0)  # up to the platform edge
            for k, q in valley.cuts
            if k == "pad"
        ]
        public, bridges = road_kit.osm_roads(ways, frame, valley, extent, keep_out)
        service = []
        for name, (sx, sz), level, paved in (
            ("Santral binası yolu", ph.xz(8, off), floor_el - 0.2, True),
            ("Yükleme havuzu yolu", fb.xz(0, 0), fb_top + 0.2, False),
            ("Regülatör yolu", weir.xz(st[0] + 6, st[1]), bench, False),
        ):
            road = road_kit.access_road(valley, name, (sx, sz), level, public, extent)
            if road is not None:
                road.paved = paved
                service.append(road)
                if name == "Santral binası yolu":
                    ph_road = road
        plan = _compound_plan(ph, off, ph_len, ph_wid, units_at, penstock, lay.penstock_diameter, ph_road)
        for road in public + service:
            valley.roads += road.chunks(7.0 if road.paved and road.width > 6 else 4.5)
        print(
            f"  roads: {len(public)} public, service to {', '.join(r.name for r in service) or 'none'}",
            flush=True,
        )
    if ph_road is None:
        plan = _compound_plan(ph, off, ph_len, ph_wid, units_at, penstock, lay.penstock_diameter, None)
    valley.yards.append(plan["yard"])  # the whole compound is gravelled
    xs = axis(extent[0], extent[2], x_fine, 4.0, 20.0)
    zs = axis(extent[1], extent[3], z_fine, 4.0, 20.0)
    _terrain(g, valley, xs, zs)
    for points, width in bridges:
        structures.bridge(g, [(px, y(pe), pz) for px, pe, pz in points], width)

    # River: upstream reach, weir pond, bypassed reach (environmental flow and spill),
    # downstream of the tailrace.
    # The river runs on to the edge of the detailed terrain both ways (not past it: the rings
    # beyond have no carved channel).
    def inside(s: float) -> bool:
        x, z = path.point(s)
        return extent[0] + 150 < x < extent[2] - 150 and extent[1] + 150 < z < extent[3] - 150

    reach = np.arange(-2000.0, lay.river_length + 2000.0, 10.0)
    s_first = float(next(s for s in reach if inside(s)))
    s_last = float(next(s for s in reach[::-1] if inside(s)))
    _ribbon(
        g,
        "Nehir (memba)",
        path,
        s_first,
        -70.0,
        28.0,
        lambda s: valley.natural(*path.point(s)) + 0.6,
        "water",
    )
    pond_el = lay.weir_crest + 0.3
    box(
        weir,
        "Regülatör göleti",
        (-39.5, y(pond_el), 0),
        (73, 0.12, 26),
        "water",
        extras={"equipmentId": "intake-1", "bind": {"signal": "water_level", "effect": "level"}},
    )
    bypass_end = s_ph + 10
    _ribbon(
        g,
        "Can suyu",
        path,
        4.0,
        bypass_end,
        10.0,
        lambda s: path.bed(s) + 0.0,
        "water",
        extras={
            "equipmentId": "intake-1",
            "bind": {
                "signal": "environmental_flow",
                "effect": "opacity",
                "full": c.ENVIRONMENTAL_FLOW,
                "initial": c.ENVIRONMENTAL_FLOW,  # always released
            },
        },
    )
    _ribbon(
        g,
        "Savaklanan su",
        path,
        4.0,
        bypass_end,
        26.0,
        lambda s: path.bed(s) + 0.55,
        "water",
        extras={
            "equipmentId": "intake-1",
            "bind": {"signal": "spill_flow", "effect": "opacity", "full": 15.0},
        },
    )
    _ribbon(g, "Nehir (mansap)", path, bypass_end, s_last, 30.0, lambda s: path.bed(s) + 0.8, "water")

    # Weir, intake works and headrace (plants.hes.structures) -------------------------------
    crest = y(lay.weir_crest)
    base = y(lay.thalweg_weir - 2.0)
    intake = {"equipmentId": "intake-1"}
    structures.intake(
        g,
        (weir.x, weir.z),
        weir.heading,
        lay,
        crest,
        base,
        y(lay.thalweg_weir - 0.3),
        y(bench),
        st,
        intake,
        rack_bind={
            "equipmentId": "intake-1",
            "bind": {
                "signal": "rack_differential",
                "effect": "heat",
                "low": 4.0,
                "high": c.RACK_CLEAN_TRIGGER_CM,
            },
        },
        spill_bind={
            "equipmentId": "intake-1",
            "bind": {"signal": "spill_flow", "effect": "opacity", "full": 10.0},
        },
    )
    tunnel_start = structures.portal(
        g,
        "Tünel giriş ağzı",
        (up_portal.x, up_portal.z),
        up_heading,
        y(up_invert),
        diameter,
        y(bench),
        up_approach,
        y(valley.height(*up_portal.xz(3.0, 0.0))),
        water=y(up_invert) + 1.6,
    )
    tunnel_end = structures.portal(
        g,
        "Tünel çıkış ağzı",
        (down_portal.x, down_portal.z),
        down_portal.heading,
        y(down_invert),
        diameter,
        y(fb_top + 0.2),
        down_approach,
        y(valley.height(*down_portal.xz(3.0, 0.0))),
        water=None,
    )
    g.pipe(
        "İletim tüneli", tunnel_start, tunnel_end, diameter, "tunnel-ghost", extras={"overlay": "waterway"}
    )
    tunnel = Place(
        tunnel_start[0],
        tunnel_start[2],
        math.atan2(tunnel_end[2] - tunnel_start[2], tunnel_end[0] - tunnel_start[0]),
    )
    tunnel_drawn = math.hypot(tunnel_end[0] - tunnel_start[0], tunnel_end[2] - tunnel_start[2])
    for k in range(1, 80):
        if k * 100 > tunnel_drawn - 60:
            break
        mx, mz = tunnel.xz(k * 100.0, 0.0)
        g.cylinder("Tünel güzergâh işareti", (mx, y(valley.height(mx, mz)) + 1.0, mz), 0.3, 2.0, "marker")

    # Forebay, its spill chute ------------------------------------------------------------
    forebay = {"equipmentId": "forebay-1"}
    level_bind = {"equipmentId": "forebay-1", "bind": {"signal": "water_level", "effect": "level"}}
    spill_bind = {
        "equipmentId": "forebay-1",
        "bind": {"signal": "spill_flow", "effect": "opacity", "full": 6.0},
    }
    structures.forebay(
        g,
        (fb.x, fb.z),
        fb.heading,
        end,
        lay,
        y(fb_floor),
        y(fb_top),
        y(lay.forebay_level),
        y(lay.forebay_spill_crest),
        c.FOREBAY_SPILL_LENGTH,
        y(down_invert),
        diameter,
        forebay,
        spill_bind,
    )
    box(
        fb,
        "Yükleme havuzu suyu",
        (0, y(lay.forebay_level), 0),
        (fb_len, 0.1, fb_wid),
        "water",
        extras=level_bind,
    )
    box(
        fb,
        "Yükleme havuzu suyu",
        (end * (fb_len / 2 + 0.95), y(lay.forebay_level), 0),
        (1.9, 0.1, 7.0),
        "water",
        extras=level_bind,
    )
    box(
        fb,
        "Yükleme havuzu suyu",
        (-end * (fb_len / 2 + 5.3), y(lay.forebay_level), 0),
        (10.6, 0.1, diameter),
        "water",
        extras=level_bind,
    )
    structures.chute(g, chute, 2.0, forebay, spill_bind)

    # Penstock: follows the slope, anchor blocks at every bend, saddles in between -------
    structures.penstock(g, penstock, lay.penstock_diameter, lambda x, z: y(valley.height(x, z)))
    if pen_walls:
        structures.cut_walls(g, "Cebri boru çıkış duvarları", pen_walls, (ux, uz), 2.75)
    penstock_length = sum(math.dist(a, b) for a, b in zip(penstock, penstock[1:], strict=False))

    # Powerhouse, tailrace, switchyard, line (plants.hes.structures) -------------------------
    fl = y(floor_el)
    structures.powerhouse(g, ph.xz(0.0, off), ph.heading, lay, fl, y(lay.tailwater), units_at)
    branches = [
        (
            ph.p(ux, pen_end[1], off + ph_wid / 2 + 4),
            ph.p(ux, pen_end[1], off + ph_wid / 2),
            unit.inlet_diameter,
            {"equipmentId": f"turbine-{n + 1}"},
        )
        for n, ux in enumerate(units_at)
    ]
    structures.manifold(
        g,
        pen_end,
        ph.p(units_at[-1], pen_end[1], off + ph_wid / 2 + 4),
        lay.penstock_diameter * 0.85,
        branches,
    )
    gantry = structures.switchyard(g, ph.xz(sy, off), ph.heading, fl, meter={"equipmentId": "meter-1"})
    structures.compound(
        g,
        plan["origin"],
        ph.heading,
        fl - 0.2,
        plan["rect"],
        gate=plan["gate"],
        gaps=plan["gaps"],
        parking=plan["parking"],
        lamps=plan["lamps"],
    )
    towers = []
    for k, dx in enumerate((90, 260)):
        tx, tz = ph.xz(sy + dx, off + 40 + 60 * k)
        towers.append((tx, tz, y(valley.height(tx, tz)), ph.heading))
    structures.line(g, gantry, towers)

    def clear(cam, target) -> bool:
        return all(
            target[1] + t * (cam[1] - target[1])
            > y(valley.height(target[0] + t * (cam[0] - target[0]), target[2] + t * (cam[2] - target[2]))) + 2
            for t in np.linspace(0.08, 0.95, 24)
        )

    def view(look, place: Place, toward: tuple[float, float], distance: float, pitch: float) -> dict:
        """A camera stop `distance` m from `look`, `pitch` degrees above it, with a clear line of
        sight. It starts from the direction `toward` (in `place`'s frame) and swings to either
        side, then steeper, until no ground is in the way; it stays 15 m above the ground.
        First choice is a stop that also sees past both sides of the subject (no hillside
        filling half the frame); failing that, one that sees the subject itself."""
        start = place.heading + math.atan2(toward[1], toward[0])
        candidates = []
        for tilt in (pitch, pitch + 10, pitch + 20, pitch + 30):
            p = math.radians(tilt)
            for k in range(36):
                az = start + math.radians(10 * ((k + 1) // 2) * (1 if k % 2 else -1))
                cam = (
                    look[0] + distance * math.cos(p) * math.cos(az),
                    look[1] + distance * math.sin(p),
                    look[2] + distance * math.cos(p) * math.sin(az),
                )
                if cam[1] >= y(valley.height(cam[0], cam[2])) + 15 and clear(cam, look):
                    candidates.append((cam, az))
        if not candidates:
            return {"at": [round(v, 1) for v in cam], "look": [round(float(v), 1) for v in look]}
        for cam, az in candidates:
            sides = []
            for sign in (-1, 1):
                sx, sz = (
                    look[0] - sign * 0.4 * distance * math.sin(az),
                    look[2] + sign * 0.4 * distance * math.cos(az),
                )
                sides.append((sx, max(look[1], y(valley.height(sx, sz)) + 5), sz))
            if all(clear(cam, side) for side in sides):
                break
        else:
            cam, az = candidates[0]
        return {"at": [round(v, 1) for v in cam], "look": [round(float(v), 1) for v in look]}

    # Overview: an oblique drone view from the left bank, across the river at the headrace
    # hillside, weir and powerhouse both in frame.
    cx, cz = (weir.x + ph.x) / 2, (weir.z + ph.z) / 2
    span = math.hypot(ph.x - weir.x, ph.z - weir.z)
    line = Place(cx, cz, math.atan2(ph.z - weir.z, ph.x - weir.x))
    centre = (
        cx,
        y(float(np.mean([valley.height(*path.point(s)) for s in np.linspace(0, lay.river_length, 9)]))) + 60,
        cz,
    )
    viewpoints = {
        "overview": {**view(centre, line, (0.35, -1.0), 0.75 * span + 1500, 32.0), "span": span + 800},
        "intake": view(weir.p(5, crest, 8), weir, (1.0, -0.7), 170.0, 24.0),
        # On foot at the weir: walking up the bypassed reach towards the crest, the rack and the
        # local panel (eye height over the ground), and on the abutment over the crest.
        "weirwalk": {
            "at": [
                round(float(v), 2)
                for v in weir.p(
                    27.3,
                    y(valley.height(*weir.xz(27.3, lay.weir_length / 2 - 3.5))) + 1.7,
                    lay.weir_length / 2 - 3.5,
                )
            ],
            "look": [round(float(v), 2) for v in weir.p(-3.3, crest + 2.5, lay.weir_length / 2 - 4.2)],
        },
        "weirtop": {
            "at": [round(float(v), 2) for v in weir.p(-0.5, crest + 2.5 + 1.7, lay.weir_length / 2 + 0.6)],
            "look": [round(float(v), 2) for v in weir.p(-2.5, crest, -lay.weir_length / 2 + 3.0)],
        },
        "forebay": view(fb.p(0, y(fb_top), 0), fb, (0.6 * end, -1.0), 150.0, 28.0),
        "powerhouse": view(ph.p(0, fl + 6, off * 0.6), ph, (0.9, -1.0), 200.0, 22.0),
    }
    mid = penstock[len(penstock) // 2]
    extras = {
        "site": site_id,
        "revision": "hes-site-r2",
        "datum": DATUM,
        "axes": "metres; y = elevation - datum; x from the weir towards the tailwater, z to the right of x",
        "viewpoints": viewpoints,
        "viewpointNames": {"weirwalk": "Regülatörde yürüyüş", "weirtop": "Savak kreti"},
        # On foot: the camera may come down to eye height and close to the structures.
        "camera": {"floor": 1.6, "minDistance": 2.0},
        "labels": [
            {"text": "Regülatör", "at": list(weir.p(0, crest + 25, 0)), "equipmentId": "intake-1"},
            {"text": "İletim tüneli", "at": list(tunnel.p(tunnel_drawn / 2, y(lay.weir_crest) + 120, 0))},
            {"text": "Yükleme havuzu", "at": list(fb.p(0, y(fb_top) + 25, 0)), "equipmentId": "forebay-1"},
            {"text": "Cebri boru", "at": [mid[0], mid[1] + 25, mid[2]]},
            {"text": "Santral binası", "at": list(ph.p(0, fl + ph_hgt + 22, off))},
            {"text": "Şalt sahası", "at": list(ph.p(sy, fl + 20, off)), "equipmentId": "meter-1"},
        ],
        "layout": {
            "installed_mw": round(spec.units * spec.unit_rated_mw, 2),
            "design_flow": spec.design_flow,
            "gross_head": spec.gross_head,
            "river_length": round(lay.river_length, 1),
            "tunnel_length": lay.tunnel_length,
            "tunnel_drawn": round(tunnel_drawn, 1),
            "tunnel_diameter": round(lay.tunnel_diameter, 2),
            "penstock_length": round(penstock_length, 1),
            "penstock_diameter": round(lay.penstock_diameter, 2),
            "forebay": [round(v, 2) for v in lay.forebay_size],
            "unit_speed_rpm": unit.speed_rpm,
        },
        "terrain": {
            "extent": list(extent),
            "ground": list(GROUND),
            "maps": {
                "splat": [f"{site_id}-terrain/splat0.ktx2", f"{site_id}-terrain/splat1.ktx2"],
                "macro": f"{site_id}-terrain/macro.ktx2",
                "normal": f"{site_id}-terrain/normal.ktx2",
            },
            "library": "library/terrain.json",
        },
        "structures": "library/structures.json",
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
    return Site(g, valley, extent)


@dataclass
class Site:
    gltf: Gltf
    valley: Valley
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
    maps = ground_maps(site.valley, site.extent, macro_size, splat_size)
    print(f"  painted {macro_size[0]}x{macro_size[1]} in {time.perf_counter() - started:.0f} s", flush=True)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        images = {
            "splat0": Image.fromarray(maps.splat[..., 0:4], "RGBA"),
            "splat1": Image.fromarray(maps.splat[..., 4:8], "RGBA"),
            "macro": Image.fromarray(maps.macro, "RGBA"),
            # Shading detail beyond the mesh needs less than the colour: half resolution.
            "normal": Image.fromarray(maps.normal, "RGB").resize(
                (macro_size[0] // 2, macro_size[1] // 2), Image.Resampling.BOX
            ),
        }
        for name, image in images.items():
            # Row 0 is the smallest z; KTX2 keeps the first row at v = 0, so no flip.
            started = time.perf_counter()
            image.save(tmp / f"{name}.png")
            encode([tmp / f"{name}.png"], folder / f"{name}.ktx2", "color" if name == "macro" else "data")
            print(f"  {name}.ktx2 in {time.perf_counter() - started:.0f} s", flush=True)
        preview = Image.fromarray(maps.macro[..., :3], "RGB")
        preview.thumbnail((1024, 1024))
        preview.save(folder / "preview-macro.png")


def _compound_plan(ph, off, ph_len, ph_wid, units_at, penstock, diameter, road) -> dict:
    """The fenced compound on the powerhouse platform (structures.compound): the gate where the
    access road leaves the fence line, openings where the tailrace and the penstock cross it.
    The access road is cut back to start at the gate (the compound inside is yard)."""
    ox, oz = ph.xz(0.0, off)
    cos, sin = math.cos(ph.heading), math.sin(ph.heading)

    def local(x, z):
        return (x - ox) * cos + (z - oz) * sin, -(x - ox) * sin + (z - oz) * cos

    a0, b0, a1, b1 = -ph_len / 2 - 20, -ph_wid / 2 - 10, ph_len / 2 + 36, ph_wid / 2 + 10
    corners = [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]
    centre = (units_at[0] + units_at[-1]) / 2
    half = (units_at[-1] - units_at[0] + 5.0) / 2 + 1.0
    gaps = [(0, centre - half - a0, centre + half - a0)]
    pts = [local(p[0], p[2]) for p in penstock]
    for (pa, pb), (qa, qb) in zip(pts, pts[1:], strict=False):  # the pipe through the uphill side
        if (pb - b1) * (qb - b1) <= 0 and pb != qb:
            a = pa + (qa - pa) * (b1 - pb) / (qb - pb)
            gaps.append((2, a1 - a - diameter / 2 - 1.5, a1 - a + diameter / 2 + 1.5))
    gate, exit_at = (3, b1), None  # no road: the upstream end, opposite the annex door
    if road is not None:
        for k, (x, _, z) in enumerate(road.points):
            a, b = local(x, z)
            if a0 < a < a1 and b0 < b < b1:
                continue
            if b >= b1:
                gate = (2, a1 - min(max(a, a0 + 6), a1 - 6))
            elif b <= b0:
                gate = (0, min(max(a, a0 + 6), a1 - 6) - a0)
            elif a <= a0:
                gate = (3, b1 - min(max(b, b0 + 6), b1 - 6))
            else:
                gate = (1, min(max(b, b0 + 6), b1 - 6) - b0)
            exit_at = k
            break
    for k, g0, g1 in gaps:  # keep the gate clear of the openings
        if k == gate[0] and g0 - 5 < gate[1] < g1 + 5:
            gate = (k, g0 - 5 if gate[1] < (g0 + g1) / 2 else g1 + 5)
    (pa, pb), (qa, qb) = corners[gate[0]], corners[(gate[0] + 1) % 4]
    f = gate[1] / math.hypot(qa - pa, qb - pb)
    ga, gb = pa + (qa - pa) * f, pb + (qb - pb) * f
    gate_xz = (ox + ga * cos - gb * sin, oz + ga * sin + gb * cos)
    if road is not None and exit_at is not None:  # from the gate on, outside the fence
        level = road.points[0, 1]
        head = np.array([[gate_xz[0], level, gate_xz[1]]])
        road.points = np.concatenate([head, road.points[exit_at + 1 :]])
    yard = (
        ox + ((a0 + a1) / 2) * cos - ((b0 + b1) / 2) * sin,
        oz + ((a0 + a1) / 2) * sin + ((b0 + b1) / 2) * cos,
    )
    print(
        f"  compound: gate on side {gate[0]} at {gate[1]:.0f} m, openings {[(k, round(g0)) for k, g0, _ in gaps]}",
        flush=True,
    )
    return {
        "origin": (ox, oz),
        "rect": (a0, b0, a1, b1),
        "gate": gate,
        "gaps": gaps,
        "yard": (*yard, (a1 - a0) / 2, (b1 - b0) / 2, ph.heading),
        "parking": (a0 + 2.0, -ph_len / 2 - 3.0, b1 - 0.5),
        "lamps": [(a0 + 1.5, b0 + 1.5), (a0 + 1.5, b1 - 1.5), (a1 - 1.5, b0 + 1.5), (a1 - 1.5, b1 - 1.5)],
    }


def powerhouse_scene(site_id: str, lay: Layout) -> bytes:
    """The machine hall seen from inside (`plants.hes.hall`): generator floor with both units,
    inlet valves in their pits, governors, control boards, bridge crane, erection bay. Local
    metres, generator floor at y = 0, x along the hall towards the erection bay, z towards the
    penstock; the shell is the site scene's building."""
    from . import hall

    g = Gltf("yont.io plants HES powerhouse")
    _materials(g)
    hall.materials(g)
    unit = lay.unit
    L, W, H = lay.powerhouse_size
    units_at = [-L / 2 + 6.0 + n * unit.spacing for n in range(lay.spec.units)]
    bays = max(3, round(L / 6.2))
    columns = [-L / 2 + k * L / bays for k in range(bays + 1)]
    wall = W / 2 - 0.3
    eave = H - 0.5  # the shell's floor argument is the plinth, 0.5 m below the generator floor
    structures.powerhouse(g, (0.0, 0.0), 0.0, lay, -0.5, -3.5, units_at, interior=True)
    holes = hall.openings(lay, units_at)
    hall.floors(g, L, W, [*holes["pits"], holes["stair"]], units_at)
    hall.pit_railings(g, holes["pits"])
    hall.stair(g, holes["stair"])
    radius, top = unit.generator_diameter / 2, unit.generator_height
    starts = []
    for n, ux in enumerate(units_at, 1):
        a0 = hall.board_start(ux, columns)
        starts.append(a0)
        hall.generator(g, ux, n, radius, top, trench_a=min(a0 + 4.4, max(a0 + 0.4, ux)))
        hall.inlet_valve(g, ux, n, unit.inlet_diameter, wall)
        hall.unit_internals(g, ux, n, unit, top, inlet_end=2.3)
        hall.governor(g, ux + 3.3, -3.4, n, lay.spec.unit_rated_mw)
        hall.boards(g, a0, n, wall, lay.spec.unit_rated_mw)
    aux = hall.auxiliaries(g, L, W, units_at)
    erection = units_at[-1] + max(5.0, unit.spacing / 2 + 0.9)
    ac, tb = (erection + L / 2) / 2, 0.8
    hall.crane(g, L, W, columns, ac, tb, hook=2.9)
    hall.roof(g, L, W, columns, eave, structures.PITCH)
    # Doors in the shell (structures.powerhouse): personnel door in the second bay of the uphill
    # wall, erection-bay shutter and a door in the downstream gable.
    door_at = (columns[1] + columns[2]) / 2 - 1.0
    hall.furnishings(
        g,
        L,
        W,
        columns,
        erection,
        (ac - 0.25, tb),
        door=(door_at - 0.6, door_at + 0.6),
        gable_doors=[(-W / 4 - 2.6, -W / 4 + 2.6), (W / 4 - 0.2, W / 4 + 1.0)],
    )
    hall.details(g, L, W, columns, erection, units_at, radius, door=(door_at - 0.6, door_at + 0.6))
    # Indoors the panes are seen against the sky: clear glass lets the daylight and sun in.
    glass = g.doc["materials"][g.materials["glass"]]
    glass["pbrMetallicRoughness"]["baseColorFactor"] = [0.55, 0.62, 0.66, 0.16]
    glass["alphaMode"] = "BLEND"
    glass["doubleSided"] = True

    first, last = units_at[0], units_at[-1]
    viewpoints = {
        "overview": {"at": [-L / 2 + 1.0, 8.2, wall - 1.6], "look": [erection, 1.6, -1.5]},
        "unit": {"at": [last + 5.6, 3.2, -1.2], "look": [last, 1.8, 0.0]},
        "valve": {"at": [first - 1.8, 1.7, 3.3], "look": [first + 0.3, hall.AXIS + 0.2, 5.4]},
        "panels": {"at": [starts[0] + 7.0, 1.8, -2.2], "look": [starts[0] + 2.2, 1.2, -wall + 0.6]},
        "governor": {"at": [first + 3.6, 1.8, -wall + 0.6], "look": [first + 2.4, 1.0, -3.4]},
        "crane": {"at": [erection - 4.5, 1.8, -3.5], "look": [ac, 7.0, 0.5]},
    }
    labels = []
    for n, ux in enumerate(units_at, 1):
        labels.append({"text": f"Ünite {n}", "at": [ux, top + 2.0, 0.0], "equipmentId": f"generator-{n}"})
        labels.append({"text": f"Giriş vanası {n}", "at": [ux, 1.4, 5.0], "equipmentId": f"turbine-{n}"})
        labels.append(
            {"text": f"Hız regülatörü {n}", "at": [ux + 3.3, 2.3, -3.4], "equipmentId": f"turbine-{n}"}
        )
    labels += [
        {"text": "Kumanda panoları", "at": [starts[0] + 2.4, 2.7, -wall + 0.4]},
        {"text": "Köprülü vinç", "at": [ac, 10.2, -3.5]},
        {"text": "Yedek çark", "at": [ac - 0.25, 1.9, tb]},
        {"text": "Soğutma suyu", "at": aux["cooling-water"], "equipmentId": "cooling-water"},
        {"text": "Yatak yağlama", "at": aux["bearing-oil"], "equipmentId": "bearing-oil"},
        {"text": "Basınçlı hava", "at": aux["compressed-air"], "equipmentId": "compressed-air"},
        {"text": "CO2 söndürme", "at": aux["co2"], "equipmentId": "co2"},
    ]
    for item in [*labels, *viewpoints.values()]:
        for key in ("at", "look"):
            if key in item:
                item[key] = [round(float(v), 2) for v in item[key]]
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "powerhouse",
        "revision": "hes-powerhouse-r1",
        "datum": 0.0,
        "axes": "metres; generator floor at y = 0; x along the hall towards the erection bay, z towards the penstock",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Salon",
            "unit": f"Ünite {len(units_at)}",
            "valve": "Giriş vanası",
            "panels": "Panolar",
            "governor": "Hız regülatörü",
            "crane": "Vinç ve montaj alanı",
        },
        "names": {
            **{
                f"turbine-{n}": f"Türbin {n} · giriş vanası ve regülatör" for n in range(1, len(units_at) + 1)
            },
            **{f"unit-{n}": f"Ünite {n}" for n in range(1, len(units_at) + 1)},
            "cooling-water": "Soğutma suyu sistemi",
            "bearing-oil": "Yatak yağlama sistemi",
            "compressed-air": "Basınçlı hava sistemi",
            "co2": "Jeneratör CO2 söndürme sistemi",
        },
        "labels": labels,
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.8,
            "maxDistance": 32.0,
            "near": 0.05,
            "maxPolar": 0.94,
            "box": [-L / 2 + 0.8, 0.4, -wall + 0.5, L / 2 - 0.8, eave - 1.2, wall - 0.5],
            "targetBox": [
                -L / 2 + 0.5,
                hall.BASEMENT + 0.5,
                -wall + 0.3,
                L / 2 - 0.5,
                eave - 1.0,
                wall - 0.3,
            ],
        },
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.35,
            "hemisphere": ["#e8eef4", "#8a8170", 0.35],
            "shadowBox": [-L / 2 - 1, hall.BASEMENT, -W / 2 - 1, L / 2 + 1, H + 2, W / 2 + 1],
            # The high-bay lamps light the floor in pools (no shadows: cheap point lights).
            "lamps": {
                "at": hall.lamp_points(L, W, columns, eave),
                "colour": "#ffe6c4",
                "intensity": 30.0,
                "distance": 22.0,
            },
        },
        "layout": {
            "units": len(units_at),
            "unit_rated_mw": lay.spec.unit_rated_mw,
            "speed_rpm": unit.speed_rpm,
            "generator_diameter": round(unit.generator_diameter, 2),
            "inlet_diameter": round(unit.inlet_diameter, 2),
            "spacing": round(unit.spacing, 2),
            "hall": [round(L, 2), W, H],
        },
    }
    return g.to_glb()


def annex_scene(site_id: str, lay: Layout) -> bytes:
    """The electrical room of the control annex seen from inside (`plants.hes.annex`), the
    `switchgear` scene. Same frame as the machine hall; the camera stays in the room and turns
    about itself (`camera.look` "around": an orbit in a room this tight keeps hitting the walls)."""
    from . import annex, hall

    room = "switchgear"
    g = Gltf(f"yont.io plants HES {room}")
    _materials(g)
    hall.materials(g)
    annex.materials(g)
    unit = lay.unit
    L, W, H = lay.powerhouse_size
    units_at = [-L / 2 + 6.0 + n * unit.spacing for n in range(lay.spec.units)]
    structures.powerhouse(g, (0.0, 0.0), 0.0, lay, -0.5, -3.5, units_at, interior=True)
    units, rated = lay.spec.units, lay.spec.unit_rated_mw
    annex.stair_and_partitions(g, L)
    down = annex.electrical_room(g, L, units, rated)
    glass = g.doc["materials"][g.materials["glass"]]
    glass["pbrMetallicRoughness"]["baseColorFactor"] = [0.55, 0.62, 0.66, 0.16]
    glass["alphaMode"] = "BLEND"
    glass["doubleSided"] = True

    a0, a1, half = annex.bounds(L)
    viewpoints = {
        "overview": {"at": [a0 + 0.7, 2.6, -0.1], "look": [a1 - 1.5, 0.9, 3.6]},
        "switchgear": {"at": [a0 + 3.6, 1.65, -0.05], "look": [a0 + 3.9, 1.5, 1.8]},
        "transformer": {"at": [a1 - 2.6, 1.7, 2.5], "look": [a1 - 0.95, 0.9, 4.45]},
        "battery": {"at": [a0 + 2.0, 1.65, 4.1], "look": [a0 + 3.4, 0.5, 5.4]},
    }
    names = {
        "overview": "Oda",
        "switchgear": "OG hücreleri",
        "transformer": "İç ihtiyaç trafosu",
        "battery": "Akü grubu",
    }
    labels = [
        {"text": "Orta gerilim hücreleri", "at": down["switchgear"]},
        {"text": "İç ihtiyaç trafosu", "at": down["transformer"]},
        {"text": "AG iç ihtiyaç panosu", "at": down["lv"]},
        {"text": "DC pano · redresörler · UPS", "at": down["dc"]},
        {"text": "Akü grubu", "at": down["battery"]},
    ]
    box = [a0 + 0.5, 0.6, -0.15, a1 - 0.75, annex.SOFFIT - 0.35, half - 0.5]
    target = [a0 + 0.2, 0.1, -0.4, a1 - 0.1, annex.SOFFIT - 0.1, half - 0.1]
    shadow = [a0 - 0.5, -0.5, -1.0, a1 + 0.5, annex.SOFFIT + 0.5, half + 0.5]
    for item in [*labels, *viewpoints.values()]:
        for key in ("at", "look"):
            if key in item:
                item[key] = [round(float(v), 2) for v in item[key]]
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": room,
        "revision": f"hes-{room}-r1",
        "datum": 0.0,
        "axes": "metres; annex ground floor at y = 0; x along the hall towards the erection bay, z towards the penstock",
        "viewpoints": viewpoints,
        "viewpointNames": names,
        "labels": labels,
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.5,
            "maxDistance": 9.0,
            "near": 0.05,
            "maxPolar": 0.94,
            "look": "around",
            "box": [round(v, 2) for v in box],
            "targetBox": [round(v, 2) for v in target],
        },
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.35,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.45],
            "shadowBox": [round(v, 2) for v in shadow],
            "lamps": {
                "at": [[round(v, 2) for v in p] for p in annex.lamp_points(L)],
                "colour": "#eef2f2",
                "intensity": 9.0,
                "distance": 9.0,
            },
        },
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the plant's scenes: python -m plants.hes.scene --site hes-a --out DIR"""
    import argparse
    from pathlib import Path

    from .layout import layout
    from .model import PRESETS

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", choices=sorted(PRESETS), default="hes-a")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-maps", action="store_true", help="skip the ground maps (needs toktx)")
    parser.add_argument(
        "--no-rings", action="store_true", help="skip the context and horizon rings (needs toktx)"
    )
    parser.add_argument(
        "--dem", type=Path, default=Path.home() / "data/dem", help="Copernicus DEM folder (glo30m/, glo90m/)"
    )
    parser.add_argument(
        "--osm", type=Path, default=Path.home() / "data/osm/ikizdere.json", help="Overpass JSON extract"
    )
    parser.add_argument(
        "--representative", action="store_true", help="the drawn valley instead of the real one"
    )
    args = parser.parse_args(argv)
    lay = layout(PRESETS[args.site])
    args.out.mkdir(parents=True, exist_ok=True)
    from .site import ANCHORS, real_site

    if not args.representative and args.site in ANCHORS and args.dem.exists() and args.osm.exists():
        real = real_site(args.site, lay, args.dem, args.osm)
        site = site_scene(args.site, real.lay, real.valley, real.frame, real.ways)
        print(
            f"real valley: bearing {real.frame.bearing:.1f} deg, river {real.lay.river_length:.0f} m weir to tailwater"
        )
        if not args.no_rings:
            import time

            from ..core.geo import Dem, dem_tiles
            from .rings import site_rings, write_rings

            started = time.perf_counter()
            rings = site_rings(real.frame, real.horizon, Dem(dem_tiles(args.dem, "90m")), site.extent)
            site.extras["rings"] = write_rings(rings, args.out / f"{args.site}-terrain")
            print(f"  rings in {time.perf_counter() - started:.0f} s", flush=True)
    else:
        site = site_scene(args.site, lay)
        print("representative valley")
    target = args.out / f"{args.site}-site.glb"
    target.write_bytes(site.glb)
    print(f"{target} ({target.stat().st_size // 1024} KB), extent {site.extent}")
    hall = args.out / f"{args.site}-powerhouse.glb"
    hall.write_bytes(powerhouse_scene(args.site, lay))
    print(f"{hall} ({hall.stat().st_size // 1024} KB)")
    target = args.out / f"{args.site}-switchgear.glb"
    target.write_bytes(annex_scene(args.site, lay))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    if not args.no_maps:
        write_ground_maps(site, args.out / f"{args.site}-terrain")
        print(f"ground maps in {args.out / f'{args.site}-terrain'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

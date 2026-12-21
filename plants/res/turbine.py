"""A V90-2.0 class wind turbine in detail, from the turbine's public general specification.

Built with the structure kit (`plants.core.kit`) the way the HES structures are: parts at real
sizes, chamfered, merged per material. The moving parts (nacelle, rotor, blades) are shared
meshes in their own frames under the yaw / rotor / pitch node tree, so the viewer can turn them;
the parts at the tower foot are drawn per turbine in scene coordinates and weathered there.

Reference card (3D standard, part 4)
- Source: Vestas, General Specification V90-1.8/2.0 MW 50 Hz VCS, document 0004-6207 V14
  (2013-09-24), public. Taken from it: rotor 90 m, clockwise seen from the front, tilt 6 deg,
  hub coning 2 deg; 44 m blades, maximum chord 3.512 m, tip chord 0.391 m at R44.5, 27 deg twist
  from root to tip, Risø-P and FFA-W3 airfoils; hub height measured from the ground, with the
  foundation top 0.2 m above it and 1.7 m from the tower top flange to the hub centre; conical
  tubular tower in flanged sections; GRP nacelle cover with wind sensors and skylights on the
  roof and a free-wind water cooler on its rear roof; step-up transformer in the back of the
  nacelle (so no kiosk at the tower foot); RAL 7035 light grey tower, nacelle and blades.
- Read off the specification's outline drawings (Figures 10-1, 10-2; within ~0.3 m): nacelle
  10.4 m long, 3.5 m wide, 4.0 m high (also the brochure's transport sizes), hub 4.4 m ahead of
  the tower axis, the cooler leaning back to ~1.9 m above the roof with its top plate, sensor
  masts and two obstruction lights, the spinner and the 2.0 m round blade root.
- ASSUMPTION: the airfoils (Risø-P is not public: FFA-W3-like sections from the NACA 4-digit
  thickness law with camber and a blunt trailing edge on the thick inboard sections), the chord
  and twist between the stated points (widest at 10 m radius), tower diameters (4.15 m / 2.3 m,
  usual for 80 m towers of this class), flange heights, the door, stair and landing, and the
  tip colour (plain; the specification offers orange or red tips as options).
- Appearance only: no manufacturer marks, no logos. Live signals: `equipmentId` on every part,
  `bind` on the yaw, rotor and pitch nodes (see `plants.res.scene`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core import parts
from ..core.gltf import Gltf, rotation_about_y
from ..core.kit import Kit
from ..core.kit import yaw as turn
from ..core.parts import GALVANISED, paint
from .layout import TurbineSize

RAL_7035 = (0.597, 0.630, 0.604)  # light grey, linear RGB
NO_GROUND = -1.0e4

# name: (linear colour, metalness, roughness, surface). The tower, cover and blades are a new
# factory coating (`coating`: an even gloss with a faint orange peel, no wear), whose colour is
# the material's own colour; the steel parts take the structure library's worn `paint`, the
# colour turned into the tint that gives it on that surface. `opening` stays a plain dark (a
# hole, a grille's shadow).
MATERIALS = {
    "tower-paint": (RAL_7035, 0.0, 0.3, "coating"),  # gloss 50-75 %
    "nacelle-grp": (RAL_7035, 0.0, 0.36, "coating"),
    "blade-grp": (RAL_7035, 0.0, 0.48, "coating"),  # gloss < 30 %
    "seam": (tuple(0.78 * v for v in RAL_7035), 0.0, 0.45, "coating"),
    "opening": ((0.03, 0.032, 0.035), 0.0, 0.8, None),  # grilles, gaps, vents
    "radiator": ((0.13, 0.135, 0.14), 0.5, 0.45, "paint"),
    "steel-dark": ((0.16, 0.165, 0.17), 0.6, 0.45, "paint"),
    "turbine-door": ((0.33, 0.35, 0.35), 0.05, 0.6, "paint"),  # painted steel, matt: no sky mirror
}


def materials(g: Gltf) -> None:
    for name, (colour, metal, rough, surface) in MATERIALS.items():
        if surface == "coating":  # textures average to white: the colour is the finish's colour
            g.material(name, colour, metal, rough, extras={"surface": surface})
        elif surface:
            g.material(name, paint(colour), metal, rough, extras={"surface": surface})
        else:
            g.material(name, colour, metal, rough)


# -- smooth surfaces into a kit buffer ---------------------------------------------------------
def _loft(
    kit: Kit,
    rings,
    material: str,
    cap_start: bool = False,
    cap_end: bool = False,
    group: str = "",
    inward: bool = False,
    skip=None,
) -> None:
    """A smooth surface through closed rings of points (m rings of k points), into the kit's buffer
    for `material`, so it merges with the kit parts of that material. Normals point outwards, or
    inwards with `inward` (the inside face of a shell seen from within). `skip(centre)` drops the
    quads whose centre it returns True for: openings such as skylights."""
    p = np.asarray(rings, dtype=np.float64)
    m, k, _ = p.shape
    along = np.gradient(p, axis=0)
    around = np.roll(p, -1, axis=1) - np.roll(p, 1, axis=1)
    n = np.cross(around, along)
    centre = p.mean(axis=1, keepdims=True)
    if np.sum(n * (p - centre)) < 0:
        n = -n
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)
    p1 = np.concatenate([p, p[:, :1]], axis=1)
    n1 = np.concatenate([n, n[:, :1]], axis=1)
    w = k + 1
    a = (np.arange(m - 1)[:, None] * w + np.arange(k)[None, :]).ravel()
    tris = np.stack([a, a + w, a + 1, a + 1, a + w, a + w + 1], axis=-1).reshape(-1, 3)
    flat = p1.reshape(-1, 3)
    # UVs in metres, as the kit's: u round the ring (arc length), v along the rings.
    u = np.concatenate(
        [np.zeros((m, 1)), np.cumsum(np.linalg.norm(np.diff(p1, axis=1), axis=-1), axis=1)], axis=1
    )
    v = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p.mean(axis=1), axis=0), axis=-1))])
    uv = np.stack([u, np.broadcast_to(v[:, None], u.shape)], axis=-1).reshape(-1, 2)
    t0 = tris[0]
    face = np.cross(flat[t0[1]] - flat[t0[0]], flat[t0[2]] - flat[t0[0]])
    if face @ n1.reshape(-1, 3)[t0[0]] < 0:
        tris = tris[:, [0, 2, 1]]
    if inward:
        n1, tris = -n1, tris[:, [0, 2, 1]]
    if skip is not None:
        centres = (p1[:-1, :-1] + p1[1:, 1:]) / 2  # (m-1, k, 3), one per quad in `tris` order
        keep = ~np.array([bool(skip(c)) for c in centres.reshape(-1, 3)])
        tris = tris.reshape(-1, 2, 3)[keep].reshape(-1, 3)
    key = (group, kit.g.materials[material])
    buf = kit.buffers[key]
    base = len(buf["p"]) // 3
    buf["p"].extend(flat.ravel().tolist())
    buf["n"].extend(n1.reshape(-1, 3).ravel().tolist())
    buf["uv"].extend(uv.ravel().tolist())
    buf["w"].extend([NO_GROUND] * (3 * len(flat)))
    buf["i"].extend((tris + base).ravel().tolist())
    for ring, nxt, on in ((p[0], p[1], cap_start), (p[-1], p[-2], cap_end)):
        if not on:
            continue
        c = ring.mean(axis=0)
        normal = c - nxt.mean(axis=0)
        normal /= np.linalg.norm(normal) or 1.0
        if inward:
            normal = -normal
        base = len(buf["p"]) // 3
        pts = np.vstack([c, ring])
        buf["p"].extend(pts.ravel().tolist())
        buf["n"].extend(np.tile(normal, len(pts)).tolist())
        e1 = np.cross(normal, [0.0, 1.0, 0.0] if abs(normal[1]) < 0.9 else [1.0, 0.0, 0.0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(normal, e1)
        buf["uv"].extend(
            np.stack([(pts - c) @ e1, (pts - c) @ e2], axis=-1).ravel().tolist()
        )  # planar, metres
        buf["w"].extend([NO_GROUND] * (3 * len(pts)))
        for i in range(k):
            tri = [base, base + 1 + i, base + 1 + (i + 1) % k]
            if np.cross(pts[tri[1] - base] - c, pts[tri[2] - base] - c) @ normal < 0:
                tri = [tri[0], tri[2], tri[1]]
            buf["i"].extend(tri)


def _ring_x(x: float, yz) -> np.ndarray:
    """A ring across the x axis at `x`; `yz` is (k, 2)."""
    yz = np.asarray(yz)
    return np.stack([np.full(len(yz), x), yz[:, 0], yz[:, 1]], axis=-1)


def _ring_y(y: float, xz) -> np.ndarray:
    xz = np.asarray(xz)
    return np.stack([xz[:, 0], np.full(len(xz), y), xz[:, 1]], axis=-1)


def _circle(radius: float, sides: int) -> np.ndarray:
    a = 2 * np.pi * np.arange(sides) / sides
    return np.stack([radius * np.cos(a), radius * np.sin(a)], axis=-1)


def _smooth(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


# -- blade ------------------------------------------------------------------------------------
STATIONS = [0.0, 0.5, 1.0, 1.2, 1.8, 2.5, 3.2, 4.0, 4.8, 5.6, 6.4, 7.2, 8.1, 9.0, 10.5, 12.0, 14.0, 16.0, 18.0,
            20.5, 23.0, 25.5, 28.0, 30.5, 33.0, 35.5, 38.0, 40.0, 41.5, 42.5, 43.2, 43.5, 43.75, 43.9, 43.98]  # fmt: skip


def chord(t: TurbineSize, s: float) -> float:
    """Chord at `s` metres from the blade root: round root, widest at `max_chord_radius`, then a
    near-straight taper to the stated tip chord at R44.5 and a rounded tip."""
    s_max = t.max_chord_radius - t.root_radius
    s_tip = t.tip_chord_radius - t.root_radius
    if s <= t.root_cylinder:
        return t.blade_root_diameter
    if s <= s_max:
        u = (s - t.root_cylinder) / (s_max - t.root_cylinder)
        return t.blade_root_diameter + (t.blade_max_chord - t.blade_root_diameter) * (1 - (1 - u) ** 2)
    if s <= s_tip:
        u = (s - s_max) / (s_tip - s_max)
        return t.blade_tip_chord + (t.blade_max_chord - t.blade_tip_chord) * (1 - u) ** 1.1
    u = min(1.0, (s - s_tip) / (t.blade_length - s_tip))
    return t.blade_tip_chord * math.sqrt(max(0.0, 1 - u * u))


def thickness_ratio(t: TurbineSize, s: float) -> float:
    """Thickness over chord: round root, ~36 % at the widest chord, 18 % from ~2/3 of the span."""
    return float(np.interp(s, [0.0, t.root_cylinder, 3.5, 6.0, 9.0, 15.0, 22.0, 28.0, t.blade_length],
                           [1.0, 1.0, 0.78, 0.5, 0.36, 0.30, 0.24, 0.21, 0.18]))  # fmt: skip


def twist_deg(t: TurbineSize, s: float) -> float:
    """Twist, 27 deg in all from root to tip; most of it inboard, where the inflow is steep."""
    total = t.twist_total_deg
    return float(np.interp(s, [0.0, 4.0, 9.0, 15.0, 22.0, 28.0, 35.0, t.blade_length],
                           np.array([1.0, 0.85, 0.6, 0.41, 0.26, 0.17, 0.09, 0.0]) * total - 1.0))  # fmt: skip


def _airfoil(u: np.ndarray, tc: float) -> tuple[np.ndarray, np.ndarray]:
    """Unit-chord section around the loop parameter u (0 leading edge, pi trailing edge, upper
    side first): (position along the chord 0..1, offset towards the suction side)."""
    x = 0.5 * (1 - np.cos(u))
    yt = 5 * tc * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
    te = float(np.interp(tc, [0.18, 0.25, 0.36, 0.6, 1.0], [0.004, 0.01, 0.05, 0.12, 0.2]))  # blunt inboard
    yt = yt + x * te / 2
    m, p = float(np.interp(tc, [0.18, 0.36, 1.0], [0.035, 0.02, 0.0])), 0.4
    yc = np.where(x < p, m / p**2 * (2 * p * x - x**2), m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x**2))
    side = np.sign(np.sin(u))
    return x, yc + side * yt


def blade_sections(t: TurbineSize, around: int = 64) -> np.ndarray:
    """Rings of the blade (stations, around, 3) in the pitch frame: +y along the blade from its
    root flange, chord along z with the leading edge at -z, the pressure side upwind (+x); the
    pitch axis at 30 % chord."""
    u = 2 * np.pi * np.arange(around) / around
    r = t.blade_root_diameter / 2
    rings = []
    for s in STATIONS:
        s = min(s, t.blade_length - 0.02)
        c, tc = chord(t, s), thickness_ratio(t, s)
        xf, off = _airfoil(u, tc)
        z_af, x_af = c * (xf - 0.3), -c * off
        b = _smooth((s - t.root_cylinder) / (7.0 - t.root_cylinder))
        z = (1 - b) * (-r * np.cos(u)) + b * z_af
        x = (1 - b) * (-r * np.sin(u)) + b * x_af
        tw = math.radians(twist_deg(t, s))
        ct, st = math.cos(tw), math.sin(tw)
        rings.append(np.stack([x * ct - z * st, np.full_like(x, s), x * st + z * ct], axis=-1))
    return np.asarray(rings)


# -- templates --------------------------------------------------------------------------------
@dataclass
class Template:
    meshes: list[tuple[str, int]]  # (label, mesh index)


@dataclass
class TurbineMeshes:
    tower: Template
    nacelle: Template
    rotor: Template  # spinner
    collar: Template  # spinner opening around each blade root, fixed to the hub
    blade: Template


def _template(kit: Kit) -> Template:
    return Template([(label, mesh) for label, mesh, _ in kit.meshes()])


def _tower(g: Gltf, t: TurbineSize) -> Template:
    """Tower shell from the foundation top (y = 0) to the top flange, door towards +x."""
    kit = Kit(g, "Kule", (0.0, 0.0), 0.0, NO_GROUND)
    h_top = t.tower_height
    heights = sorted(set(np.linspace(0.0, h_top, 14).tolist()) | set(t.tower_flanges))

    def radius(h):
        return (t.tower_base_diameter + (t.tower_top_diameter - t.tower_base_diameter) * h / h_top) / 2

    _loft(kit, [_ring_y(h, _circle(radius(h), 64)) for h in heights], "tower-paint", cap_end=True)
    for h in t.tower_flanges:  # flange joints: a thin line round the tower
        _loft(kit, [_ring_y(h + d, _circle(radius(h) + 0.008, 64)) for d in (-0.03, 0.03)], "seam")
    # Door: steel leaf in a thick collar welded into the shell, a lamp over it.
    sill, top, half = t.door_sill, t.door_sill + t.door_height, t.door_width / 2
    r = radius(sill + 1.0)
    mid = (sill + top) / 2
    kit.block((r - 0.01, mid, 0.0), (0.1, top - sill, 2 * half), material="turbine-door", chamfer=0.01)
    for sign in (-1, 1):
        kit.block((r - 0.02, mid + 0.05, sign * (half + 0.07)), (0.3, top - sill + 0.24, 0.14), material="tower-paint",
                  chamfer=0.02)  # fmt: skip
    for h in (sill - 0.06, top + 0.08):
        kit.block((r - 0.02, h, 0.0), (0.3, 0.14, 2 * half + 0.28), material="tower-paint", chamfer=0.02)
    kit.block((r + 0.07, sill + 1.05, half - 0.12), (0.05, 0.03, 0.14), material="steel-dark", chamfer=0.004)
    kit.block((r + 0.1, top + 0.45, 0.0), (0.18, 0.12, 0.3), material="steel-dark", chamfer=0.01)
    rg = radius(top - 0.4)
    for sign in (-1, 1):  # ventilation grilles either side of the door, on the shell
        phi = sign * math.asin(0.95 / rg)
        kit.block(((rg - 0.01) * math.cos(phi), top - 0.4, (rg - 0.01) * math.sin(phi)), (0.06, 0.35, 0.45),
                  material="opening", rot=turn(phi), chamfer=0.01)  # fmt: skip
    return _template(kit)


def _nacelle_section(t: TurbineSize, x: float, scale: float, sides: int = 72) -> np.ndarray:
    """Rounded-box section of the cover (superellipse, exponent 4), scaled about its centre."""
    a = 2 * np.pi * np.arange(sides) / sides
    c, s = np.cos(a), np.sin(a)
    z = t.nacelle_width / 2 * scale * np.sign(c) * np.abs(c) ** 0.5
    y = t.nacelle_centre + t.nacelle_height / 2 * scale * np.sign(s) * np.abs(s) ** 0.5
    return _ring_x(x, np.stack([y, z], axis=-1))


# The cover's nose (ASSUMPTION, after current walk-in nacelles): over its last NOSE metres the
# rounded box narrows and drops onto the shaft axis, ending in a rounded rim square to the tilted
# shaft, FRONT_GAP short of the spinner; the rear keeps its rounding over TAIL.
NOSE, EDGE, TAIL = 0.75, 0.2, 1.0
FRONT_HALF = (1.95, 1.9)  # m, half width and half height of the front face before its rim
FRONT_GAP = 0.06  # m, cover rim to the spinner, along the shaft


def axis_height(t: TurbineSize, x: float) -> float:
    """Height of the tilted shaft axis over the top flange at `x` (nacelle frame)."""
    return t.hub_above_flange - (t.overhang - x) * math.tan(math.radians(t.tilt_deg))


def spinner_back(t: TurbineSize) -> float:
    """Shaft-frame x of the spinner's back edge: FRONT_GAP ahead of the cover's front face."""
    return -(t.overhang - t.nacelle_front) / math.cos(math.radians(t.tilt_deg)) + FRONT_GAP


def cover_stations(t: TurbineSize, middle: int = 9) -> list[float]:
    """Section positions of the cover, front to back: dense over the nose and the rounded tail."""
    front, rear = t.nacelle_front, t.nacelle_front - t.nacelle_length
    xs = [front - EDGE * (1 - math.cos(k / 6 * math.pi / 2)) for k in range(7)]
    xs += [front - EDGE - (NOSE - EDGE) * k / 6 for k in range(1, 7)]
    xs += np.linspace(front - NOSE - 0.6, rear + TAIL + 0.6, middle).tolist()
    xs += [rear + TAIL * (1 - math.sin(k / 10 * math.pi / 2)) for k in range(11)]
    return xs


def cover_section(t: TurbineSize, x: float, inset: float = 1.0, sides: int = 72) -> np.ndarray:
    """Section of the cover at `x`, shrunk by `inset` about its centre (the shell's inside face)."""
    front, rear = t.nacelle_front, t.nacelle_front - t.nacelle_length
    b = _smooth((x - (front - NOSE)) / NOSE)
    half_w = t.nacelle_width / 2 + (FRONT_HALF[0] - t.nacelle_width / 2) * b
    half_h = t.nacelle_height / 2 + (FRONT_HALF[1] - t.nacelle_height / 2) * b
    centre = t.nacelle_centre + (axis_height(t, front) - t.nacelle_centre) * b
    power = 0.5 + 0.14 * b  # superellipse exponent 4 easing towards 3 at the front
    scale = inset
    if x > front - EDGE:  # the rounded rim
        d = min(1.0, (x - (front - EDGE)) / EDGE)
        scale *= 1 - 0.09 * (1 - math.sqrt(max(0.0, 1 - d * d)))
    elif x < rear + TAIL:
        d = min(0.9999, ((rear + TAIL) - x) / TAIL)
        scale *= (1 - d**2.5) ** (1 / 2.5)
    a = 2 * np.pi * np.arange(sides) / sides
    c, s = np.cos(a), np.sin(a)
    z = half_w * scale * np.sign(c) * np.abs(c) ** power
    y = centre + half_h * scale * np.sign(s) * np.abs(s) ** power
    # Square to the tilted shaft at the front: higher points lean back.
    xs = x - b * (y - axis_height(t, front)) * math.tan(math.radians(t.tilt_deg))
    return np.stack([xs, y, z], axis=-1)


def cover_hole(t: TurbineSize, radius: float, sides: int = 72) -> np.ndarray:
    """A circle round the shaft in the plane of the cover's front face."""
    tilt = math.radians(t.tilt_deg)
    centre = np.array([t.nacelle_front, axis_height(t, t.nacelle_front), 0.0])
    up = np.array([-math.sin(tilt), math.cos(tilt), 0.0])
    a = 2 * np.pi * np.arange(sides) / sides
    return centre + radius * (np.sin(a)[:, None] * up + np.cos(a)[:, None] * np.array([0.0, 0.0, 1.0]))


def _nacelle(g: Gltf, t: TurbineSize) -> Template:
    """Nacelle in the yaw frame: x towards the rotor from the tower axis, y up from the top flange."""
    kit = Kit(g, "Nasel", (0.0, 0.0), 0.0, NO_GROUND)
    front = t.nacelle_front
    rings = [cover_section(t, x) for x in cover_stations(t)]
    _loft(kit, [cover_hole(t, 1.05), *rings], "nacelle-grp", cap_end=True)
    kit.cylinder((front - 0.3, axis_height(t, front - 0.3), 0), (front + 0.02, axis_height(t, front + 0.02), 0), 1.06,
                 material="opening", sides=48)  # the shaft opening behind the spinner  # fmt: skip
    cover_fittings(kit, t)
    return _template(kit)


def cover_fittings(
    kit: Kit, t: TurbineSize, kinds=("cover", "cooler", "sensors", "lights"), group=None
) -> None:
    """What the nacelle carries on its cover besides the shell, one source for the site turbine and the nacelle
    cutaway (nacelle.py), so both show the same nacelle: panel joints, lifting points, drip rails, roof vents and the
    side air intakes ('cover'); the free-wind water cooler on the rear roof ('cooler'); the wind sensors on its top
    plate with their lightning rings ('sensors'); the two obstacle lights ('lights'). `kinds` picks what to draw,
    `group(kind)` the cutaway's part each kind belongs to (the site draws them all in one)."""

    def g(kind: str) -> dict:
        return {"group": group(kind)} if group else {}

    front, rear = t.nacelle_front, t.nacelle_front - t.nacelle_length
    roof = t.nacelle_centre + t.nacelle_height / 2
    W = t.nacelle_width / 2
    if "cover" in kinds:
        for x in (front - 1.6, front - 4.4, front - 7.2, front - 9.9):  # cover panel joints
            _loft(kit, [cover_section(t, x + d, 1.006) for d in (-0.025, 0.025)], "seam", **g("cover"))
        for side in (-1, 1):  # lifting points and the drip rail along the roof edges
            for x in (front - 1.2, rear + 1.9):
                kit.block(
                    (
                        x,
                        t.nacelle_centre
                        + t.nacelle_height / 2 * (1 - (1.62 / (t.nacelle_width / 2)) ** 4) ** 0.25
                        + 0.02,
                        side * 1.62,
                    ),
                    (0.22, 0.07, 0.12),
                    material="steel-dark",
                    chamfer=0.02,
                    **g("cover"),
                )
            kit.beam((front - 0.95, t.nacelle_centre + 1.05, side * 2.27), (rear + 1.3, t.nacelle_centre + 1.05, side * 2.27),
                     0.035, 0.03, material="seam", **g("cover"))  # fmt: skip
        # Roof skylights and vents, side air intakes at the back.
        for x, z in ((front - 0.9, 0.5), (front - 2.3, -0.45), (front - 3.6, -0.45)):
            kit.block((x, roof - 0.005, z), (1.1, 0.07, 0.75), material="opening", chamfer=0.01, **g("cover"))
            for k in range(5):
                kit.block(
                    (x - 0.4 + k * 0.2, roof + 0.03, z),
                    (0.05, 0.03, 0.68),
                    material="nacelle-grp",
                    chamfer=0.005,
                    **g("cover"),
                )
        for sign in (-1, 1):
            kit.block((rear + 1.6, t.nacelle_centre + 0.4, sign * (W - 0.005)), (1.5, 0.22, 0.05), material="opening",
                      chamfer=0.01, **g("cover"))  # fmt: skip
    # Free-wind cooler on the rear roof: a sloping front fairing, the radiator core under a top
    # plate, the plate carrying the wind sensors (lightning rings over them) and two lights.
    c2 = rear + 0.8  # the cooler keeps its place at the back of the (lengthened) cover
    c1, c0 = c2 + 2.3, c2 + 4.75
    plate = roof + t.cooler_height
    if "cooler" in kinds:
        kit.prism([(c0, roof - 0.05), (c1, roof - 0.05), (c1, plate - 0.07), (c1 + 0.2, plate - 0.07)], "b", -1.55, 3.1,
                  material="nacelle-grp", **g("cooler"))  # fmt: skip
        core = ((c1 + c2) / 2, (roof + plate) / 2)
        kit.block(
            (core[0], core[1], 0.0),
            (c1 - c2, plate - roof, 2.9),
            material="radiator",
            chamfer=0.0,
            **g("cooler"),
        )
        fins = dict(material="steel-dark", chamfer=0.0)
        for k in range(int((c1 - c2) / 0.16)):  # fins seen through the open sides
            for sign in (-1, 1):
                kit.block(
                    (c1 - 0.1 - k * 0.16, core[1], sign * 1.46),
                    (0.03, plate - roof - 0.1, 0.05),
                    **fins,
                    **g("cooler"),
                )
        for k in range(int(2.8 / 0.14)):  # and on the back face
            kit.block(
                (c2 - 0.02, core[1], -1.35 + k * 0.14),
                (0.05, plate - roof - 0.1, 0.03),
                **fins,
                **g("cooler"),
            )
        for h in (roof + 0.1, plate - 0.12):
            kit.block(
                (c2 - 0.03, h, 0.0), (0.06, 0.1, 2.9), material="nacelle-grp", chamfer=0.01, **g("cooler")
            )
        for a in (c1 + 0.05, c2 + 0.08):
            for sign in (-1, 1):
                kit.block(
                    (a, core[1], sign * 1.5),
                    (0.14, plate - roof, 0.14),
                    material="nacelle-grp",
                    chamfer=0.02,
                    **g("cooler"),
                )
        kit.block(
            ((c1 + c2) / 2 - 0.1, plate, 0.0),
            (c1 - c2 + 0.6, 0.12, 3.5),
            material="nacelle-grp",
            chamfer=0.05,
            **g("cooler"),
        )
    for sign in (-1, 1):
        mast = np.array([c2 + 0.9, plate + 0.06, sign * 0.55])
        if "sensors" in kinds:
            kit.cylinder(mast, mast + (0, 1.2, 0), 0.035, material="steel-dark", sides=8, **g("sensors"))
            kit.cylinder(
                mast + (0, 1.2, 0), mast + (0, 1.34, 0), 0.05, material="steel-dark", sides=10, **g("sensors")
            )
            head = mast + (0, 1.34, 0)
            if sign < 0:  # cup anemometer: three arms with cups on a short spindle
                kit.cylinder(head, head + (0, 0.08, 0), 0.015, material="steel-dark", sides=8, **g("sensors"))
                for k in range(3):
                    q = 2 * math.pi * k / 3
                    arm = np.array([math.cos(q), 0.0, math.sin(q)])
                    tip = head + (0, 0.06, 0) + 0.16 * arm
                    kit.cylinder(
                        head + (0, 0.06, 0),
                        tip,
                        0.006,
                        material="steel-dark",
                        sides=6,
                        caps=False,
                        **g("sensors"),
                    )
                    side = np.array([-arm[2], 0.0, arm[0]])
                    kit.cylinder(
                        tip - 0.03 * side,
                        tip + 0.03 * side,
                        0.04,
                        radius1=0.012,
                        material="seam",
                        sides=10,
                        **g("sensors"),
                    )
            else:  # wind vane: tail fin and nose weight on a spindle
                kit.cylinder(head, head + (0, 0.1, 0), 0.015, material="steel-dark", sides=8, **g("sensors"))
                kit.cylinder(
                    head + (0.22, 0.08, 0),
                    head + (-0.3, 0.08, 0),
                    0.008,
                    material="steel-dark",
                    sides=6,
                    **g("sensors"),
                )
                kit.block(
                    head + (-0.3, 0.12, 0), (0.18, 0.14, 0.008), material="seam", chamfer=0.0, **g("sensors")
                )
                kit.cylinder(
                    head + (0.22, 0.08, 0),
                    head + (0.27, 0.08, 0),
                    0.02,
                    material="steel-dark",
                    sides=8,
                    **g("sensors"),
                )
            ring = [
                mast + (0.3 * math.sin(a), 1.55 + 0.3 * math.cos(a), 0)
                for a in np.linspace(0, 2 * math.pi, 13)
            ]
            for p, q in zip(ring, ring[1:], strict=False):
                kit.cylinder(p, q, 0.012, material="steel-dark", sides=6, caps=False, **g("sensors"))
            kit.cylinder(
                mast + (0, 0.9, 0),
                mast + (0, 1.25, 0),
                0.012,
                material="steel-dark",
                sides=6,
                caps=False,
                **g("sensors"),
            )
        if "lights" in kinds:
            light = np.array([c2 + 0.35, plate + 0.06, sign * 1.3])
            kit.cylinder(light, light + (0, 0.15, 0), 0.09, material="steel-dark", sides=12, **g("lights"))
            kit.cylinder(
                light + (0, 0.15, 0),
                light + (0, 0.42, 0),
                0.12,
                radius1=0.08,
                material="light",
                sides=12,
                **g("lights"),
            )


def _spinner(g: Gltf, t: TurbineSize) -> Template:
    """Spinner in the rotor frame: x along the shaft (upwind), origin at the hub centre."""
    kit = Kit(g, "Göbek", (0.0, 0.0), 0.0, NO_GROUND)
    back = spinner_back(t)
    R, shoulder, tip = t.spinner_diameter / 2, 0.35, t.spinner_length + back
    rings = []
    for x in np.linspace(back, shoulder, 6):
        rings.append(_ring_x(x, _circle(R * (0.95 + 0.05 * _smooth((x - back) / (shoulder - back))), 48)))
    for k in range(1, 15):
        u = k / 15
        x = shoulder + (tip - shoulder) * u
        rings.append(_ring_x(x, _circle(R * (1 - u**2.2) ** (1 / 2.2), 48)))
    _loft(kit, rings, "nacelle-grp", cap_start=True, cap_end=True)
    kit.cylinder(
        (back - 0.12, 0, 0), (back, 0, 0), R * 0.9, material="opening", sides=48
    )  # gap to the nacelle
    return _template(kit)


def _collar(g: Gltf, t: TurbineSize) -> Template:
    """The spinner opening round a blade root, in the blade arm's frame (+y along the blade)."""
    kit = Kit(g, "Kanat yuvası", (0.0, 0.0), 0.0, NO_GROUND)
    r = t.blade_root_diameter / 2
    out = t.spinner_diameter / 2 - t.root_radius  # where the blade leaves the spinner
    kit.cylinder((0, out - 0.25, 0), (0, out + 0.12, 0), r + 0.2, material="nacelle-grp", sides=40)
    return _template(kit)


def _blade(g: Gltf, t: TurbineSize) -> Template:
    kit = Kit(g, "Kanat", (0.0, 0.0), 0.0, NO_GROUND)
    _loft(kit, blade_sections(t), "blade-grp", cap_end=True)
    out = t.spinner_diameter / 2 - t.root_radius
    r = t.blade_root_diameter / 2
    kit.cylinder(
        (0, out + 0.12, 0), (0, out + 0.17, 0), r + 0.015, material="steel-dark", sides=40, caps=False
    )
    return _template(kit)


def turbine_meshes(g: Gltf, t: TurbineSize) -> TurbineMeshes:
    return TurbineMeshes(_tower(g, t), _nacelle(g, t), _spinner(g, t), _collar(g, t), _blade(g, t))


# -- one turbine --------------------------------------------------------------------------------
def _attach(g: Gltf, template: Template, extras: dict, parent: int) -> None:
    for label, mesh in template.meshes:
        g.node(label, mesh, extras=extras, parent=parent)


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]  # fmt: skip


def foot(g: Gltf, t: TurbineSize, n: int, at: tuple[float, float, float], ground: float, door: float) -> None:
    """Foundation plinth, the steel stair and landing at the door; drawn in scene coordinates.

    `at` is the foundation top under the tower axis, `ground` the pad level (scene y) and `door`
    the heading (radians, +x towards +z) the door faces."""
    eq = {"equipmentId": f"wtg-{n}"}
    kit = Kit(g, f"WTG-{n} kule dibi", (at[0], at[2]), door, ground, extras=eq)
    top = at[1]
    r0 = t.tower_base_diameter / 2
    kit.cylinder((0, ground - 0.5, 0), (0, top, 0), t.pedestal_diameter / 2, "formed_concrete", sides=56)
    kit.cylinder(
        (0, top, 0), (0, top + 0.05, 0), r0 + 0.12, "formed_concrete", tint=(0.8, 0.8, 0.8), sides=56
    )
    land = top + t.door_sill - 0.04
    half = 0.8
    a0, a1 = math.sqrt(r0**2 - half**2) - 0.02, r0 + 1.45
    kit.block(((a0 + a1) / 2, land - 0.03, 0), (a1 - a0, 0.05, 2 * half), "tread", chamfer=0.005)
    for b in (-half, half):
        kit.beam((a0, land - 0.12, b), (a1, land - 0.12, b), 0.06, 0.16, **GALVANISED)
    for b in (-half + 0.05, half - 0.05):
        kit.cylinder((a1 - 0.05, ground - 0.1, b), (a1 - 0.05, land - 0.2, b), 0.05, sides=8, **GALVANISED)
    # Stair down from the landing, away from the tower: equal risers of 18 cm or less.
    rise_total = land - ground
    count = max(1, math.ceil(rise_total / 0.18))
    rise, going, width = rise_total / count, 0.26, 0.9
    end = a1 + (count - 1) * going
    for sign in (-1, 1):
        kit.beam((a1, land - 0.05, sign * (width / 2 + 0.03)), (end + 0.15, ground, sign * (width / 2 + 0.03)), 0.04,
                 0.18, **GALVANISED)  # fmt: skip
    # Concrete footings under the landing posts and the stair foot, a little proud of the pad.
    kit.block((a1 - 0.05, ground - 0.2, 0), (0.45, 0.5, 2 * half + 0.3), "formed_concrete", chamfer=0.02)
    kit.block((end + 0.1, ground - 0.2, 0), (0.55, 0.5, width + 0.4), "formed_concrete", chamfer=0.02)
    for k in range(1, count):
        h = land - k * rise
        a = a1 + (k - 0.5) * going
        kit.block((a, h - 0.02, 0), (going, 0.04, width), "tread", chamfer=0.004)
    rail = dict(spacing=1.2)
    for sign in (-1, 1):
        parts.railing(
            kit,
            [(a0 + 0.35, land, sign * half), (a1, land, sign * half), (a1, land, sign * width / 2)],
            **rail,
        )
        parts.railing(kit, [(a1, land, sign * (width / 2 + 0.03)), (end, ground + rise, sign * (width / 2 + 0.03))],
                      toe=False, **rail)  # fmt: skip
    kit.emit()


def turbine(g: Gltf, meshes: TurbineMeshes, t: TurbineSize, n: int, at: tuple[float, float, float], bearing: float,
            facing: float, pitch: float, door: float) -> int:  # fmt: skip
    """Turbine wtg-n with its foundation top at `at`; `facing` is the compass direction of the rotor,
    `door` the heading of the tower door (radians, +x towards +z)."""
    eq = f"wtg-{n}"
    tag = {"equipmentId": eq}
    root = g.node(f"WTG-{n}", translation=at, extras=tag)
    tower = g.node("Kule", rotation=rotation_about_y(-door), extras=tag, parent=root)
    _attach(g, meshes.tower, tag, tower)
    yaw = g.node("Nasel", translation=(0, t.tower_height, 0), rotation=rotation_about_y(math.radians(bearing - facing)),
                 extras={"equipmentId": eq, "bind": {"signal": "nacelle_position", "effect": "yaw", "bearing": round(bearing, 3)}},
                 parent=root)  # fmt: skip
    _attach(g, meshes.nacelle, tag, yaw)
    tilt = math.radians(t.tilt_deg)
    hub = g.node("Rotor eğimi", translation=(t.overhang, t.hub_above_flange, 0),
                 rotation=[0.0, 0.0, math.sin(tilt / 2), math.cos(tilt / 2)], parent=yaw)  # fmt: skip
    rotor = g.node("Rotor", extras={"equipmentId": eq, "bind": {"signal": "rotor_speed", "effect": "rotor", "direction": -1}},
                   parent=hub)  # fmt: skip
    _attach(g, meshes.rotor, tag, rotor)
    cone = math.radians(t.cone_deg)
    for k in range(3):
        a = 2 * math.pi * k / 3
        # Spacing about x, then the cone: a small turn about z leaning the blade upwind (+x).
        q = _qmul(
            (math.sin(a / 2), 0.0, 0.0, math.cos(a / 2)), (0.0, 0.0, math.sin(-cone / 2), math.cos(-cone / 2))
        )
        arm = g.node(f"Kanat {k + 1}", translation=(0.0, t.root_radius * math.cos(a), t.root_radius * math.sin(a)),
                     rotation=q, parent=rotor)  # fmt: skip
        _attach(g, meshes.collar, tag, arm)
        blade = g.node(f"Kanat {k + 1} hatve", rotation=rotation_about_y(-math.radians(pitch)),
                       extras={"equipmentId": eq, "bind": {"signal": "pitch_angle", "effect": "pitch", "direction": -1}},
                       parent=arm)  # fmt: skip
        _attach(g, meshes.blade, tag, blade)
    return root

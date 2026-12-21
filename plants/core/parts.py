"""Building and switchyard parts made of kit primitives, at real-world sizes.

Every function draws into a `Kit` in the structure's frame (a, h = scene y, b). Sizes follow the
3D standard: doors 2.1 m, railings 1.1 m, steps 18 cm or less; chamfered concrete edges.
Electrical parts (transformer, insulators, gantry, lattice tower, fence) are generic: no
manufacturer shapes or marks.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .kit import Kit

NEUTRAL = 0.62  # mean grey of the painted layers in the structure library


def paint(rgb) -> tuple[float, float, float]:
    """Tint that gives this linear colour on a painted (neutral) surface."""
    return tuple(min(1.0, v / NEUTRAL) for v in rgb)


GALVANISED = dict(surface="paint", tint=paint((0.27, 0.28, 0.29)), metal=0.45, rough=0.8)
DARK_FRAME = dict(surface="paint", tint=paint((0.06, 0.065, 0.07)), rough=0.8)
PORCELAIN = dict(surface="paint", tint=paint((0.11, 0.055, 0.035)), rough=0.35)  # brown glaze
ALUMINIUM = dict(surface="paint", tint=paint((0.55, 0.56, 0.57)), metal=0.8, rough=0.45)


@dataclass(frozen=True)
class Opening:
    at: float  # centre along the wall
    width: float
    bottom: float  # scene y
    top: float


def _slab(kit: Kit, axis: str, a0: float, a1: float, h0: float, h1: float, plane: float, thick: float, **kw):
    """A block between a0..a1 along the wall's axis, h0..h1 high, centred on `plane` across it."""
    if a1 - a0 < 0.01 or h1 - h0 < 0.01:
        return
    mid, hmid = (a0 + a1) / 2, (h0 + h1) / 2
    if axis == "a":
        kit.block((mid, hmid, plane), (a1 - a0, h1 - h0, thick), **kw)
    else:
        kit.block((plane, hmid, mid), (thick, h1 - h0, a1 - a0), **kw)


def _at(axis: str, along: float, h: float, across: float) -> tuple[float, float, float]:
    return (along, h, across) if axis == "a" else (across, h, along)


def wall(
    kit: Kit,
    axis: str,
    start: float,
    end: float,
    plane: float,
    thick: float,
    bottom: float,
    top: float,
    openings: Sequence[Opening] = (),
    **kw,
):
    """A straight wall along `axis` ('a' or 'b') with rectangular holes for the openings.

    Openings may sit above one another (a window over a door); the wall is cut into vertical
    strips at every opening edge and each strip into the solid pieces between its holes.
    """
    kw.setdefault("surface", "plaster")
    kw.setdefault("chamfer", 0.015)
    edges = sorted(
        {start, end, *(o.at - o.width / 2 for o in openings), *(o.at + o.width / 2 for o in openings)}
    )
    edges = [e for e in edges if start <= e <= end]
    for a0, a1 in zip(edges, edges[1:], strict=False):
        mid = (a0 + a1) / 2
        holes = sorted((o.bottom, o.top) for o in openings if o.at - o.width / 2 <= mid <= o.at + o.width / 2)
        cursor = bottom
        for h0, h1 in holes:
            _slab(kit, axis, a0, a1, cursor, max(cursor, h0), plane, thick, **kw)
            cursor = max(cursor, h1)
        _slab(kit, axis, a0, a1, cursor, top, plane, thick, **kw)


def window(
    kit: Kit, axis: str, o: Opening, plane: float, thick: float, out: float, pane: float = 1.2, sill=True
):
    """Glazing set back in an opening: frame, mullions, a transom on tall ones, a concrete sill.

    `out` is +1 or -1: the side of the wall (across its axis) that faces outside.
    """
    face = plane + out * thick / 2
    glass = plane + out * (thick / 2 - 0.16)
    width, height = o.width, o.top - o.bottom
    _slab(
        kit,
        axis,
        o.at - width / 2,
        o.at + width / 2,
        o.bottom,
        o.top,
        glass - out * 0.02,
        0.02,
        material="glass",
        group="",
    )
    frame = dict(DARK_FRAME, chamfer=0.004)
    f = 0.07
    _slab(kit, axis, o.at - width / 2, o.at + width / 2, o.bottom, o.bottom + f, glass, 0.08, **frame)
    _slab(kit, axis, o.at - width / 2, o.at + width / 2, o.top - f, o.top, glass, 0.08, **frame)
    _slab(kit, axis, o.at - width / 2, o.at - width / 2 + f, o.bottom, o.top, glass, 0.08, **frame)
    _slab(kit, axis, o.at + width / 2 - f, o.at + width / 2, o.bottom, o.top, glass, 0.08, **frame)
    panes = max(1, round(width / pane))
    for k in range(1, panes):
        x = o.at - width / 2 + k * width / panes
        _slab(kit, axis, x - 0.03, x + 0.03, o.bottom, o.top, glass, 0.07, **frame)
    if height > 1.9:
        t = o.bottom + 0.68 * height
        _slab(kit, axis, o.at - width / 2, o.at + width / 2, t - 0.03, t + 0.03, glass, 0.07, **frame)
    if sill:
        _slab(
            kit,
            axis,
            o.at - width / 2 - 0.05,
            o.at + width / 2 + 0.05,
            o.bottom - 0.06,
            o.bottom + 0.01,
            face + out * 0.02 - out * 0.1,
            0.24,
            surface="formed_concrete",
            chamfer=0.01,
        )


def door(
    kit: Kit,
    axis: str,
    o: Opening,
    plane: float,
    thick: float,
    out: float,
    tint=(0.24, 0.27, 0.30),
    shutter=False,
):
    """A steel door leaf (or a corrugated sliding door) set back in its opening, with a frame."""
    face = plane + out * thick / 2
    leaf = plane + out * (thick / 2 - 0.1)
    if shutter:
        _slab(
            kit,
            axis,
            o.at - o.width / 2,
            o.at + o.width / 2,
            o.bottom,
            o.top,
            leaf,
            0.05,
            surface="sheet",
            tint=paint((0.42, 0.44, 0.45)),
            metal=0.4,
            rough=0.8,
            chamfer=0.005,
        )
        _slab(
            kit,
            axis,
            o.at - o.width / 2 - 0.15,
            o.at + o.width / 2 + 0.15,
            o.top,
            o.top + 0.45,
            face + out * 0.2,
            0.4,
            surface="paint",
            tint=paint((0.30, 0.32, 0.33)),
            chamfer=0.01,
        )  # roll or track housing
    else:
        _slab(
            kit,
            axis,
            o.at - o.width / 2,
            o.at + o.width / 2,
            o.bottom,
            o.top,
            leaf,
            0.05,
            surface="paint",
            tint=paint(tint),
            chamfer=0.005,
        )
        handle = o.at + o.width / 2 - 0.15
        size = (0.14, 0.03, 0.05) if axis == "a" else (0.05, 0.03, 0.14)
        kit.block(_at(axis, handle, o.bottom + 1.05, leaf + out * 0.05), size, **ALUMINIUM, chamfer=0.005)
    frame = dict(DARK_FRAME, chamfer=0.004)
    _slab(
        kit,
        axis,
        o.at - o.width / 2 - 0.05,
        o.at - o.width / 2,
        o.bottom,
        o.top + 0.05,
        face - out * 0.03,
        0.08,
        **frame,
    )
    _slab(
        kit,
        axis,
        o.at + o.width / 2,
        o.at + o.width / 2 + 0.05,
        o.bottom,
        o.top + 0.05,
        face - out * 0.03,
        0.08,
        **frame,
    )
    _slab(
        kit,
        axis,
        o.at - o.width / 2 - 0.05,
        o.at + o.width / 2 + 0.05,
        o.top,
        o.top + 0.05,
        face - out * 0.03,
        0.08,
        **frame,
    )


def railing(
    kit: Kit,
    points: Sequence[tuple[float, float, float]],
    height: float = 1.1,
    spacing: float = 1.5,
    style=None,
    toe: bool = True,
):
    """A handrail along a polyline (a, h, b) of its foot: posts, top and knee rails, toe board."""
    style = style or GALVANISED
    pts = [np.asarray(p, float) for p in points]
    for p, q in zip(pts, pts[1:], strict=False):
        length = float(np.linalg.norm((q - p)[[0, 2]]))
        count = max(1, math.ceil(length / spacing))
        for k in range(count + 1):
            if k == 0 and p is not pts[0]:
                continue
            f = p + (q - p) * k / count
            kit.cylinder(f, f + (0, height, 0), 0.024, sides=8, **style)
        for rise, radius in ((height, 0.025), (height * 0.5, 0.018)):
            kit.cylinder(p + (0, rise, 0), q + (0, rise, 0), radius, sides=8, caps=False, **style)
        if toe:
            kit.beam(p + (0, 0.06, 0), q + (0, 0.06, 0), 0.01, 0.12, **style)


def stairs(
    kit: Kit,
    axis: str,
    start: float,
    top: float,
    bottom: float,
    width: float,
    across: float,
    direction: float,
    landing: float = 0.0,
    going: float = 0.3,
    **kw,
):
    """A concrete flight from `top` (at `start` along `axis`) down to `bottom`, walking off in `direction`.

    Rises are equal and at most 18 cm; an optional landing at the top. Returns the far end.
    """
    count = max(1, math.ceil((top - bottom) / 0.18 - 1e-6))
    rise = (top - bottom) / count
    profile = [(start, bottom), (start, top)]
    x = start + direction * landing
    if landing > 0:
        profile.append((x, top))
    for k in range(1, count):
        h = top - k * rise
        profile += [(x, h), (x + direction * going, h)]
        x += direction * going
    profile.append((x, bottom))
    kw.setdefault("surface", "formed_concrete")
    kit.prism(profile, "b" if axis == "a" else "a", across - width / 2, width, **kw)
    return x


def insulator(
    kit: Kit, base, height: float, radius: float = 0.12, pitch: float = 0.11, down: bool = False, style=None
):
    """A post (or, `down`, a hanging string) of sheds on a core, with metal end fittings."""
    style = style or PORCELAIN
    base = np.asarray(base, float)
    sign = -1.0 if down else 1.0
    end = base + (0, sign * height, 0)
    kit.cylinder(base, base + (0, sign * 0.12, 0), radius * 0.85, sides=12, **GALVANISED)
    kit.cylinder(
        base + (0, sign * 0.12, 0), end - (0, sign * 0.12, 0), radius * 0.45, sides=10, caps=False, **style
    )
    count = max(2, int((height - 0.3) / pitch))
    for k in range(count):
        y = base[1] + sign * (0.2 + k * (height - 0.35) / count)
        r = radius if k % 2 == 0 else radius * 0.75
        kit.cylinder(
            (base[0], y, base[2]), (base[0], y + sign * 0.025, base[2]), r, sides=14, radius1=r * 0.8, **style
        )
    kit.cylinder(end - (0, sign * 0.12, 0), end, radius * 0.6, sides=12, **GALVANISED)
    return end


def lattice_column(
    kit: Kit,
    base,
    height: float,
    bottom: float,
    top: float | None = None,
    panel: float = 1.0,
    member: float = 0.07,
    style=None,
    group: str = "",
    far: str | None = None,
):
    """A square lattice column (four legs, horizontals and diagonals), tapering from bottom to top width.

    The members go into `group`; with `far`, that group gets the column's see-through
    silhouette as well (its four faces in the `lattice-far` material), for the distance where
    the members would draw thinner than a pixel."""
    style = dict(style or GALVANISED, chamfer=0.0, group=group)
    top = bottom if top is None else top
    base = np.asarray(base, float)
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]

    def corner(k, t):
        half = (bottom + (top - bottom) * t) / 2
        sa, sb = corners[k % 4]
        return base + (sa * half, height * t, sb * half)

    for k in range(4):
        kit.beam(corner(k, 0), corner(k, 1), member, member, **style)
    panels = max(1, round(height / panel))
    for p in range(panels):
        t0, t1 = p / panels, (p + 1) / panels
        for k in range(4):
            kit.beam(corner(k, t1), corner(k + 1, t1), member * 0.7, member * 0.7, **style)
            a, b = (corner(k, t0), corner(k + 1, t1)) if p % 2 == 0 else (corner(k + 1, t0), corner(k, t1))
            kit.beam(a, b, member * 0.6, member * 0.6, **style)
    if far is not None:
        for k in range(4):
            face = [corner(k, 0), corner(k + 1, 0), corner(k + 1, 1), corner(k, 1)]
            kit.polygon(face, material="lattice-far", group=far)


def lattice_beam(
    kit: Kit,
    p0,
    p1,
    depth: float = 0.8,
    width: float = 0.8,
    panel: float = 1.0,
    member: float = 0.06,
    style=None,
    group: str = "",
    far: str | None = None,
):
    """A horizontal box truss from p0 to p1 (centre line); `group` and `far` as for a column."""
    style = dict(style or GALVANISED, chamfer=0.0, group=group)
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    along = p1 - p0
    side = np.cross(along / np.linalg.norm(along), (0.0, 1.0, 0.0))
    side /= np.linalg.norm(side)
    up = np.array([0.0, 1.0, 0.0])
    chords = [(sa * width / 2, sh * depth / 2) for sa, sh in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for s, h in chords:
        kit.beam(p0 + side * s + up * h, p1 + side * s + up * h, member, member, **style)
    panels = max(1, round(float(np.linalg.norm(along)) / panel))
    for k in range(panels + 1):
        c = p0 + along * k / panels
        ring = [c + side * s + up * h for s, h in chords]
        for j in range(4):
            kit.beam(ring[j], ring[(j + 1) % 4], member * 0.7, member * 0.7, **style)
        if k < panels:
            n = p0 + along * (k + 1) / panels
            nxt = [n + side * s + up * h for s, h in chords]
            for j in range(4):
                a, b = (ring[j], nxt[(j + 1) % 4]) if k % 2 == 0 else (ring[(j + 1) % 4], nxt[j])
                kit.beam(a, b, member * 0.6, member * 0.6, **style)
    if far is not None:
        ends = [[p + side * s + up * h for s, h in chords] for p in (p0, p1)]
        for j in range(4):
            face = [ends[0][j], ends[0][(j + 1) % 4], ends[1][(j + 1) % 4], ends[1][j]]
            kit.polygon(face, material="lattice-far", group=far)


def lattice_tower(
    kit: Kit,
    base,
    height: float,
    arms: Sequence[tuple[float, float]],
    spread: float = 6.0,
    waist: float = 1.4,
    group: str = "",
    far: str | None = None,
):
    """A transmission tower: tapering lattice body, a peak, and cross-arms (height, half span).

    Returns the attachment points (a, h, b) at the arm tips, two per arm (both sides of the
    tower across `b`); a line runs along `a`. `group` and `far` as for a column.
    """
    base = np.asarray(base, float)
    lattice_column(kit, base, height * 0.72, spread, waist, panel=2.2, member=0.12, group=group, far=far)
    lattice_column(
        kit,
        base + (0, height * 0.72, 0),
        height * 0.28,
        waist,
        0.3,
        panel=1.6,
        member=0.09,
        group=group,
        far=far,
    )
    tips = []
    for h, span in arms:
        for side in (-1, 1):
            root = base + (0, h, side * waist / 2)
            tip = base + (0, h, side * span)
            for da in (-waist / 2, waist / 2):
                kit.beam(root + (da, 0, 0), tip, 0.08, 0.08, **GALVANISED, chamfer=0.0, group=group)
                kit.beam(root + (da, 1.4, 0), tip, 0.06, 0.06, **GALVANISED, chamfer=0.0, group=group)
            if far is not None:  # the arm's bottom and its sloping ties as two see-through planes
                for lift in (0.0, 1.4):
                    plane = [root + (-waist / 2, lift, 0), root + (waist / 2, lift, 0), tip]
                    kit.polygon(plane, material="lattice-far", group=far)
            tips.append(tip)
    return tips


def conductor(kit: Kit, p0, p1, sag: float = 0.0, radius: float = 0.016, segments: int = 8):
    """A line or busbar from p0 to p1; with `sag` it hangs as a parabola that deep at mid-span."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    pts = [
        p0 + (p1 - p0) * t - np.array([0.0, 4 * sag * t * (1 - t), 0.0])
        for t in np.linspace(0, 1, segments + 1)
    ]
    for a, b in zip(pts, pts[1:], strict=False):
        kit.cylinder(a, b, radius, sides=6, caps=False, **ALUMINIUM)


def transformer(
    kit: Kit,
    center,
    length: float = 4.2,
    width: float = 2.4,
    height: float = 3.0,
    colour=(0.17, 0.20, 0.18),
    group: str = "",
):
    """An oil-immersed power transformer on its plinth: tank, ribs, radiator banks, conservator,
    HV and LV bushings. `center` is the middle of the plinth top; returns the HV terminals."""
    c = np.asarray(center, float)
    # Factory enamel, not the library's "paint": that plate texture's seams and stains read as
    # overlapping surfaces on a smooth tank. Unknown surfaces stay plain PBR in the viewer.
    tank = dict(surface="enamel", tint=paint(colour), rough=0.55, group=group)
    a0, h0, b0 = c
    kit.block((a0, h0 + height / 2, b0), (length, height, width), **tank, chamfer=0.04)
    kit.block((a0, h0 + height + 0.06, b0), (length + 0.12, 0.12, width + 0.12), **tank, chamfer=0.02)
    kit.block((a0, h0 + 0.1, b0), (length + 0.16, 0.2, width + 0.16), **tank, chamfer=0.02)
    for k in range(1, int(length / 0.7)):
        x = a0 - length / 2 + k * length / int(length / 0.7)
        for side in (-1, 1):
            kit.block(
                (x, h0 + height / 2, b0 + side * (width / 2 + 0.04)),
                (0.1, height - 0.3, 0.08),
                **tank,
                chamfer=0.01,
            )
    # Radiators: two banks per long side, plates square to the tank wall, with headers.
    for side in (-1, 1):
        for bank in (-1, 1):
            centre_a = a0 + bank * length * 0.24
            b_mid = b0 + side * (width / 2 + 0.55)
            for k in range(14):
                x = centre_a - 0.45 + k * 0.07
                kit.block((x, h0 + 1.55, b_mid), (0.018, 2.3, 0.62), **tank, chamfer=0.0)
            for hh in (h0 + 0.45, h0 + 2.65):
                kit.cylinder((centre_a - 0.5, hh, b_mid), (centre_a + 0.5, hh, b_mid), 0.07, sides=10, **tank)
                kit.cylinder(
                    (centre_a, hh, b0 + side * width / 2),
                    (centre_a, hh, b_mid - side * 0.3),
                    0.06,
                    sides=10,
                    **tank,
                )
    # Conservator on brackets above one end, with its pipe to the tank.
    ca = a0 + length / 2 - 0.6
    top = h0 + height + 0.12
    kit.cylinder((ca - 0.0, top + 1.0, b0 - 1.0), (ca, top + 1.0, b0 + 1.0), 0.32, sides=16, **tank)
    for db in (-0.6, 0.6):
        kit.beam((ca, top, b0 + db), (ca, top + 0.72, b0 + db), 0.12, 0.12, **tank)
    kit.cylinder((ca, top + 0.7, b0), (ca - 0.6, top, b0), 0.04, sides=8, **tank)
    # Bushings: three HV across the tank near one end, three smaller LV near the other.
    terminals = []
    for k in (-1, 0, 1):
        foot = (a0 - length / 2 + 0.7, top, b0 + k * 0.7)
        terminals.append(insulator(kit, foot, 1.7, radius=0.13))
        insulator(kit, (a0 + 0.2, top, b0 + k * 0.5), 0.7, radius=0.09)
    kit.block(
        (a0 + length / 2 + 0.35, h0 + 1.2, b0 + width / 2 - 0.5), (0.5, 1.4, 0.8), **tank, chamfer=0.02
    )  # control box
    return terminals


def fence(
    kit: Kit,
    corners: Sequence[tuple[float, float]],
    ground: float,
    height: float = 2.2,
    spacing: float = 2.5,
    gate: tuple[int, float, float] | None = None,
    closed: bool = True,
):
    """A mesh fence round a closed polygon of (a, b) corners (or along an open polyline with
    `closed=False`); `gate` = (side index, centre, width) left open."""
    n = len(corners)
    for k in range(n if closed else n - 1):
        p = np.array([corners[k][0], ground, corners[k][1]])
        q = np.array([corners[(k + 1) % n][0], ground, corners[(k + 1) % n][1]])
        length = float(np.linalg.norm(q - p))
        d = (q - p) / length
        spans = [(0.0, length)]
        if gate and gate[0] == k:
            spans = [(0.0, gate[1] - gate[2] / 2), (gate[1] + gate[2] / 2, length)]
        for s0, s1 in spans:
            count = max(1, math.ceil((s1 - s0) / spacing))
            for j in range(count + 1):
                f = p + d * (s0 + (s1 - s0) * j / count)
                kit.cylinder(f, f + (0, height, 0), 0.035, sides=8, **GALVANISED)
                kit.beam(
                    f + (0, height, 0),
                    f + (0, height + 0.35, 0) - np.cross(d, (0, 1, 0)) * 0.25,
                    0.03,
                    0.03,
                    **GALVANISED,
                )
            a, b = p + d * s0, p + d * s1
            for h in (0.05, height):
                kit.cylinder(a + (0, h, 0), b + (0, h, 0), 0.022, sides=6, caps=False, **GALVANISED)
            for h in (height + 0.12, height + 0.24, height + 0.34):  # barbed wire on the arms
                off = -np.cross(d, (0, 1, 0)) * 0.25 * (h - height) / 0.35
                kit.cylinder(
                    a + (0, h, 0) + off, b + (0, h, 0) + off, 0.006, sides=4, caps=False, **GALVANISED
                )
            mid = (a + b) / 2 + (0, height / 2 + 0.025, 0)
            kit.block(
                mid,
                (float(np.linalg.norm(b - a)), height - 0.05, 0.01),
                material="fence-mesh",
                rot=_flat_rot(d),
                chamfer=0.0,
            )


def _flat_rot(d) -> np.ndarray:
    ex = np.asarray(d, float)
    ez = np.cross(ex, (0.0, 1.0, 0.0))
    ez /= np.linalg.norm(ez)
    return np.stack([ex, np.array([0.0, 1.0, 0.0]), ez], axis=1)


# -- signs -------------------------------------------------------------------------------------
SIGN_YELLOW = dict(surface="enamel", tint=paint((0.96, 0.74, 0.05)), rough=0.4)
SIGN_BLUE = dict(surface="enamel", tint=paint((0.04, 0.28, 0.64)), rough=0.4)
SIGN_GREEN = dict(surface="enamel", tint=paint((0.03, 0.48, 0.22)), rough=0.4)
SIGN_WHITE = dict(surface="enamel", tint=paint((0.92, 0.92, 0.90)), rough=0.4)
SIGN_BLACK = dict(surface="enamel", tint=paint((0.03, 0.03, 0.03)), rough=0.5)
PLATE = 0.004  # sign layer thickness


def circle(u: float, y: float, r: float, n: int = 24) -> list[tuple[float, float]]:
    return [(u + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def sign_layer(kit: Kit, axis: str, plane: float, out: int, k: int, profile, style) -> None:
    """The k-th thin layer of a sign on the face `plane` across `axis`, stacked outwards (`out` ±1)."""
    at = plane + out * k * PLATE if out > 0 else plane - (k + 1) * PLATE
    kit.prism(profile, axis, at, PLATE, chamfer=0.0, **style)


def warning_sign(kit: Kit, axis: str, plane: float, out: int, u: float, y: float, size: float = 0.32) -> None:
    """Yellow triangle with black rim and exclamation mark (the ISO 7010 general warning look) on a
    face across `axis` at `plane`, facing `out`; `u` along the face, `y` the centre height."""
    h = size * math.sqrt(3) / 2

    def tri(s):
        return [(u - s * size / 2, y - s * h / 3), (u + s * size / 2, y - s * h / 3), (u, y + 2 * s * h / 3)]

    sign_layer(kit, axis, plane, out, 0, tri(1.0), SIGN_BLACK)
    sign_layer(kit, axis, plane, out, 1, tri(0.8), SIGN_YELLOW)
    k = size / 0.32
    bar = [
        (u - 0.012 * k, y - 0.01 * k),
        (u + 0.012 * k, y - 0.01 * k),
        (u + 0.016 * k, y + 0.1 * k),
        (u - 0.016 * k, y + 0.1 * k),
    ]
    dot = [
        (u - 0.014 * k, y - 0.055 * k),
        (u + 0.014 * k, y - 0.055 * k),
        (u + 0.014 * k, y - 0.03 * k),
        (u - 0.014 * k, y - 0.03 * k),
    ]
    for shape in (bar, dot):
        sign_layer(kit, axis, plane, out, 2, shape, SIGN_BLACK)

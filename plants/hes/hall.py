"""The machine hall of the HES plant seen from inside: the generator floor with both units.

Local metres, generator floor at y = 0; +a along the hall towards the erection bay (downstream),
+b across it towards the penstock (uphill); unit axes at `units_at` along a, on b = 0. The shell is
the building of the site scene (`structures.powerhouse`), so columns, windows and roof match what
is seen from outside.

Sizes come from `plants.hes.layout`: generator housing diameter and height, unit spacing, inlet
diameter, building size and levels (spiral-case centre 5 m below the generator floor: tailwater
- 2 m against a floor at tailwater + 3 m). Equipment arrangement and colours are those of a
generic small vertical Francis plant (ASSUMPTION); nothing is copied from the reference plant.

Live signals on the nodes (see `plants.hes.scene`):
- generator-n: the shaft cap turns while the unit runs (`spin`, unit_state 2); the stator housing
  shifts towards the warning colour with the stator temperature (`heat`); green status lamps on
  the unit and on its control board follow the unit state (`opacity`: stopped, starting, running).
- turbine-n: main inlet valve and governor oil unit (selection).
"""

from __future__ import annotations

import math

import numpy as np

from ..core import parts
from ..core.gltf import Gltf
from ..core.kit import Kit, axes, yaw
from ..core.parts import GALVANISED, SIGN_BLUE, SIGN_GREEN, SIGN_YELLOW, paint
from .layout import Layout
from .structures import PIPE

AXIS = -5.0  # spiral-case and inlet-valve centre below the generator floor
BASEMENT = -6.4  # turbine floor under the generator floor, ASSUMPTION
SLAB = 0.3  # generator floor slab thickness

GENERATOR = dict(surface="paint", tint=paint((0.075, 0.19, 0.24)), metal=0.3, rough=0.5)
GOVERNOR = dict(surface="paint", tint=paint((0.36, 0.41, 0.45)), metal=0.3, rough=0.5)
CABINET = dict(surface="enamel", tint=paint((0.80, 0.81, 0.79)), metal=0.1, rough=0.45)  # RAL 7035, smooth
STEEL = dict(surface="paint", tint=paint((0.34, 0.36, 0.38)), metal=0.4, rough=0.6)
DARK = dict(surface="paint", tint=paint((0.07, 0.075, 0.08)), metal=0.2, rough=0.6)
STAINLESS = dict(surface="paint", tint=paint((0.70, 0.71, 0.72)), metal=0.9, rough=0.25)
WATER_PIPE = dict(surface="paint", tint=paint((0.15, 0.40, 0.22)), metal=0.2, rough=0.5)  # green: water
OIL_PIPE = dict(surface="paint", tint=paint((0.40, 0.24, 0.10)), metal=0.2, rough=0.5)  # brown: oil
RED = dict(surface="paint", tint=paint((0.62, 0.07, 0.05)), metal=0.1, rough=0.4)
YELLOW = dict(surface="paint", tint=paint((0.86, 0.66, 0.07)), rough=0.6)
CONCRETE = dict(surface="formed_concrete")
FLOOR = dict(material="epoxy")  # smooth floor coating: plain, the paint layer's mottling reads as dirt
CRANE = dict(material="crane-yellow")
DADO = dict(surface="paint", tint=paint((0.36, 0.42, 0.42)), rough=0.6)  # painted wall base
BASE_FLOOR = dict(surface="paint", tint=paint((0.26, 0.27, 0.27)), rough=0.8)
TREAD = dict(surface="tread", tint=(0.85, 0.86, 0.87), metal=0.6, rough=0.5)


class Indoor(Kit):
    """A kit for indoor parts: no rain streaks from the tops; grime only near `ground`."""

    def _weather(self, verts, ground, top, water):
        return (self.ground if ground is None else ground, 1.0e4, self.water)


# Pipe colours after DIN 2403: water green, oil brown, air grey (RAL 7004).
AIR_PIPE = dict(surface="paint", tint=paint((0.45, 0.46, 0.47)), metal=0.2, rough=0.5)
MOTOR = dict(surface="paint", tint=paint((0.20, 0.33, 0.45)), metal=0.3, rough=0.5)  # pump sets
SKID = dict(surface="paint", tint=paint((0.22, 0.23, 0.24)), metal=0.3, rough=0.6)
UP = np.array([0.0, 1.0, 0.0])


def _blade_outline(thickness: float = 0.18, n: int = 9) -> list[tuple[float, float]]:
    """A symmetric NACA 4-digit section, (chord position 0 nose .. 1 tail, half thickness),
    round the outline: the upper side from the tail to the nose, the lower side back."""
    xs = [0.5 * (1 - math.cos(math.pi * k / n)) for k in range(n + 1)]
    half = [
        5 * thickness * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
        for x in xs
    ]
    upper = [(x, t) for x, t in zip(xs, half, strict=True)][::-1]
    lower = [(x, -t) for x, t in zip(xs, half, strict=True)][1:-1]
    return upper + lower


_BLADE = _blade_outline()


# -- small parts -----------------------------------------------------------------------------
def _unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _across(d) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors square to `d` (the first horizontal when it can be)."""
    d = _unit(d)
    e1 = _unit(np.cross(d, UP) if abs(d[1]) < 0.9 else np.cross(d, (1.0, 0.0, 0.0)))
    return e1, np.cross(d, e1)


def _bolts(kit, centre, normal, radius, n, size=0.03, length=0.04, group="", style=STEEL) -> None:
    """A circle of `n` hexagon bolt heads on a flange face (`normal` points out of the face)."""
    c, d = np.asarray(centre, float), _unit(normal)
    e1, e2 = _across(d)
    for k in range(n):
        a = 2 * math.pi * (k + 0.5) / n
        p = c + radius * (math.cos(a) * e1 + math.sin(a) * e2)
        kit.cylinder(p, p + length * d, size, sides=6, group=group, **style)


def _route(points, bend: float) -> list[np.ndarray]:
    """A pipe run through `points` with its corners rounded (radius about `bend`)."""
    pts = []
    for p in points:
        p = np.asarray(p, float)
        if not pts or np.linalg.norm(p - pts[-1]) > 1e-6:
            pts.append(p)
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:], strict=False):
        r = min(bend, 0.45 * np.linalg.norm(b - a), 0.45 * np.linalg.norm(c - b))
        p0, p1 = b + r * _unit(a - b), b + r * _unit(c - b)
        for k in range(7):
            t = k / 6
            out.append((1 - t) ** 2 * p0 + 2 * (1 - t) * t * b + t**2 * p1)
    out.append(pts[-1])
    return out


def _pipe(kit, points, r, style, group="", flanges=()) -> None:
    """A pipe along `points` with smooth bends; flanged joints at the given point indices."""
    kit.tube(_route(points, 2.5 * r), r, sides=14 if r > 0.05 else 10, group=group, **style)
    pts = [np.asarray(p, float) for p in points]
    for i in flanges:
        d = _unit(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
        kit.cylinder(pts[i] - 0.025 * d, pts[i] + 0.025 * d, 1.6 * r + 0.03, sides=16, group=group, **style)


def _wall_brackets(kit, a0, a1, y, b_wall, b_pipe, every=2.4, group="") -> None:
    """Pipe brackets from the wall at `b_wall` out to the run at `b_pipe` (along a, height y)."""
    n = max(1, round(abs(a1 - a0) / every))
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n
        kit.block(
            (a, y - 0.12, (b_wall + b_pipe) / 2),
            (0.06, 0.06, abs(b_wall - b_pipe) + 0.12),
            chamfer=0.0,
            group=group,
            **GALVANISED,
        )


def _handwheel(kit, centre, normal, radius, group="", style=RED) -> None:
    """A spoked handwheel: rim ring, hub and three spokes."""
    c, d = np.asarray(centre, float), _unit(normal)
    e1, e2 = _across(d)
    ring = [c + radius * (math.cos(a) * e1 + math.sin(a) * e2) for a in np.linspace(0, 2 * math.pi, 25)]
    kit.tube(ring, 0.01 + 0.05 * radius, sides=8, caps=(False, False), group=group, **style)
    kit.cylinder(c - 0.02 * d, c + 0.02 * d, 0.025 + 0.1 * radius, sides=10, group=group, **style)
    for k in range(3):
        a = 2 * math.pi * k / 3
        tip = c + radius * (math.cos(a) * e1 + math.sin(a) * e2)
        kit.cylinder(c, tip, 0.007 + 0.03 * radius, sides=6, group=group, **style)


def _gate_valve(kit, at, along, r, group="", body=None, up=UP) -> None:
    """An inline gate valve on a pipe of radius `r`: flanged body, bonnet, rising stem, handwheel."""
    body = body or PIPE
    p, d, u = np.asarray(at, float), _unit(along), _unit(up)
    half = 1.5 * r + 0.04
    kit.cylinder(p - half * d, p + half * d, 1.2 * r + 0.01, sides=16, group=group, **body)
    for s in (-1, 1):
        q = p + s * half * d
        kit.cylinder(q - 0.02 * d, q + 0.02 * d, 1.6 * r + 0.03, sides=16, group=group, **body)
        _bolts(
            kit, q + s * 0.02 * d, s * d, 1.35 * r + 0.02, 8, size=0.008 + 0.04 * r, length=0.02, group=group
        )
    top = p + (2.6 * r + 0.08) * u
    kit.cylinder(p, top, 0.75 * r + 0.01, sides=12, group=group, **body)  # bonnet
    kit.cylinder(
        top - 0.02 * u, top + 0.02 * u, 0.9 * r + 0.02, sides=12, group=group, **body
    )  # bonnet flange
    stem = top + (0.12 + 0.8 * r) * u
    kit.cylinder(top, stem, 0.008 + 0.06 * r, sides=8, group=group, **STAINLESS)
    _handwheel(kit, stem, u, 0.07 + 1.3 * r, group=group)


def _butterfly(kit, at, along, r, group="", body=None) -> None:
    """A wafer butterfly valve with its worm gearbox and handwheel on the side."""
    body = body or PIPE
    p, d = np.asarray(at, float), _unit(along)
    e1, _ = _across(d)
    kit.cylinder(p - 0.06 * d, p + 0.06 * d, 1.45 * r + 0.02, sides=20, group=group, **body)
    box = p + (1.45 * r + 0.12) * e1
    kit.cylinder(p, box, 0.03 + 0.12 * r, sides=10, group=group, **body)
    kit.block(box, (0.16, 0.16, 0.16), chamfer=0.015, group=group, **DARK)
    _handwheel(kit, box + 0.14 * d, d, 0.09 + 0.6 * r, group=group)


def _pump(kit, at, facing, size: float = 1.0, group="", colour=None) -> np.ndarray:
    """A horizontal end-suction pump set on its baseplate (`at` on the floor, `facing` from the
    motor to the pump): motor with fins and fan cowl, coupling guard, volute with the suction
    nozzle ahead and the discharge nozzle up. Returns the discharge nozzle's top."""
    colour = colour or MOTOR
    p, d = np.asarray(at, float), _unit(facing)
    rm, lm = 0.16 * size, 0.5 * size
    kit.beam(
        p - 0.75 * size * d + 0.05 * UP, p + 0.6 * size * d + 0.05 * UP, 0.44 * size, 0.1, group=group, **SKID
    )
    axis = p + (0.1 + rm + 0.08) * UP
    m0 = axis - 0.65 * size * d
    m1 = m0 + lm * d
    kit.cylinder(m0, m1, rm, sides=20, group=group, **colour)  # motor
    for j in range(9):  # cooling fins
        q = m0 + (0.08 + j * (lm - 0.14) / 8) * d
        kit.cylinder(q - 0.008 * d, q + 0.008 * d, rm + 0.02, sides=20, group=group, **colour)
    kit.cylinder(
        m0 - 0.13 * size * d, m0, rm * 0.9, radius1=rm + 0.01, sides=20, group=group, **colour
    )  # fan cowl
    kit.block(
        m0 + 0.5 * lm * d + (rm + 0.06) * UP, (0.14, 0.12, 0.14), chamfer=0.01, group=group, **colour
    )  # terminal box
    for q in (m0 + 0.12 * d, m1 - 0.08 * d):  # motor feet
        kit.block(
            q - 0.5 * (rm + 0.08) * UP, (0.1, rm + 0.08, 0.3 * size), chamfer=0.0, group=group, **colour
        )
    kit.cylinder(m1, m1 + 0.2 * size * d, 0.085 * size, sides=12, group=group, **YELLOW)  # coupling guard
    v = m1 + 0.33 * size * d
    kit.cylinder(
        v - 0.08 * size * d, v + 0.08 * size * d, rm * 1.3, sides=20, group=group, **colour
    )  # volute
    kit.block(v - 0.5 * (rm + 0.08) * UP, (0.12, rm + 0.08, 0.2 * size), chamfer=0.0, group=group, **colour)
    suction = v + 0.3 * size * d
    kit.cylinder(v + 0.08 * size * d, suction, 0.075 * size, sides=12, group=group, **colour)
    kit.cylinder(suction - 0.02 * d, suction, 0.11 * size, sides=14, group=group, **colour)
    out = v + (rm * 1.3 + 0.16 * size) * UP
    kit.cylinder(v, out, 0.06 * size, sides=12, group=group, **colour)
    kit.cylinder(out - 0.02 * UP, out, 0.095 * size, sides=14, group=group, **colour)
    return out


def _receiver(kit, at, radius, height, group="", style=None) -> tuple[float, float]:
    """A vertical pressure vessel on three legs: shell, dished heads, safety valve, gauge, drain.
    Returns the shell's bottom and top heights."""
    style = style or GOVERNOR
    x, y0, z = at
    leg = 0.35
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.5
        foot = (x + 0.75 * radius * math.cos(a), y0, z + 0.75 * radius * math.sin(a))
        kit.cylinder(foot, (foot[0], y0 + leg + 0.15, foot[2]), 0.03, sides=8, group=group, **STEEL)
        kit.cylinder(foot, (foot[0], y0 + 0.015, foot[2]), 0.07, sides=10, group=group, **STEEL)
    b = y0 + leg + 0.25 * radius
    t = b + height
    kit.cylinder((x, y0 + leg, z), (x, b, z), 0.45 * radius, radius1=radius, sides=24, group=group, **style)
    kit.cylinder((x, b, z), (x, t, z), radius, sides=24, group=group, **style)
    kit.cylinder(
        (x, t, z), (x, t + 0.25 * radius, z), radius, radius1=0.45 * radius, sides=24, group=group, **style
    )
    kit.cylinder(
        (x, t + 0.25 * radius, z), (x, t + 0.25 * radius + 0.16, z), 0.035, sides=8, group=group, **STAINLESS
    )
    kit.cylinder(
        (x, t + 0.25 * radius + 0.12, z),
        (x, t + 0.25 * radius + 0.22, z),
        0.05,
        sides=10,
        group=group,
        **YELLOW,
    )  # safety valve
    face = np.array([x, b + 0.55 * height, z]) + np.array([radius, 0.0, 0.0])
    kit.cylinder(face, face + (0.05, 0, 0), 0.02, sides=8, group=group, **STEEL)
    kit.cylinder(face + (0.05, 0, 0), face + (0.08, 0, 0), 0.06, sides=16, material="gauge", group=group)
    kit.block(
        (x, b + 0.45 * height, z - radius - 0.005), (0.22, 0.16, 0.01), chamfer=0.0, group=group, **STAINLESS
    )  # name plate
    return b, t


def materials(g: Gltf) -> None:
    """Emissive and lamp materials of the hall (the shell's come from the site palette)."""
    g.material("lamp", (1.0, 0.97, 0.9), 0.0, 0.5, emissive=(1.0, 0.95, 0.82))
    g.material("screen", (0.02, 0.05, 0.08), 0.0, 0.2, emissive=(0.10, 0.32, 0.52))
    g.material("lamp-green", (0.10, 0.55, 0.20), 0.0, 0.3, alpha=0.95, emissive=(0.15, 1.0, 0.35))
    g.material("lamp-amber", (0.55, 0.36, 0.05), 0.0, 0.3, emissive=(0.25, 0.16, 0.02))
    g.material("lamp-red", (0.45, 0.04, 0.03), 0.0, 0.3, emissive=(0.12, 0.01, 0.01))
    g.material("gauge", (0.92, 0.92, 0.9), 0.0, 0.3)
    g.material("copper", (0.80, 0.42, 0.22), 1.0, 0.35)
    g.material("lamination", (0.30, 0.32, 0.34), 0.7, 0.45)
    g.material("led-green", (0.05, 0.5, 0.15), 0.0, 0.3, emissive=(0.2, 1.0, 0.4))
    g.material("led-amber", (0.6, 0.35, 0.02), 0.0, 0.3, emissive=(1.0, 0.55, 0.05))
    g.material("led-red", (0.6, 0.05, 0.03), 0.0, 0.3, emissive=(1.0, 0.1, 0.05))
    g.material("led-off", (0.08, 0.09, 0.08), 0.0, 0.3)
    g.material("epoxy", (0.16, 0.20, 0.19), 0.0, 0.32)
    g.material("crane-yellow", (0.74, 0.50, 0.05), 0.1, 0.5)
    g.material("exit-sign", (0.06, 0.42, 0.16), 0.0, 0.4, emissive=(0.08, 0.75, 0.25))
    g.material("stain", (0.04, 0.035, 0.03), 0.0, 0.2, alpha=0.32)  # oil on the floor coating
    g.material("track", (0.05, 0.05, 0.05), 0.0, 0.6, alpha=0.12)  # tyre marks
    g.material("oil", (0.55, 0.30, 0.04), 0.0, 0.2, emissive=(0.06, 0.03, 0.0))  # oil in a level glass
    g.material("oil-glass", (0.80, 0.85, 0.85), 0.0, 0.05, alpha=0.25)


def floors(g: Gltf, L: float, W: float, holes: list[tuple[float, float, float, float]], units_at):
    """Generator floor slab with its openings, the basement under it, the generator barrels."""
    kit = Indoor(g, "Döşemeler", (0.0, 0.0), 0.0, ground=BASEMENT)
    x0, x1, z0, z1 = -L / 2 - 0.25, L / 2 + 0.25, -W / 2 - 0.25, W / 2 + 0.25
    edges = sorted({x0, x1, *(h[0] for h in holes), *(h[1] for h in holes)})
    for a0, a1 in zip(edges, edges[1:], strict=False):
        mid = (a0 + a1) / 2
        cuts = sorted((h[2], h[3]) for h in holes if h[0] <= mid <= h[1])
        cursor = z0
        for b0, b1 in [*cuts, (z1, z1)]:
            if b0 - cursor > 0.01:
                kit.block(
                    (mid, -SLAB / 2, (cursor + b0) / 2), (a1 - a0, SLAB, b0 - cursor), chamfer=0.0, **FLOOR
                )
            cursor = max(cursor, b1)
    # Galvanised edge angles round the openings.
    for a0, a1, b0, b1 in holes:
        for b in (b0, b1):
            kit.block(((a0 + a1) / 2, -0.04, b), (a1 - a0, 0.08, 0.02), chamfer=0.0, **GALVANISED)
        for a in (a0, a1):
            kit.block((a, -0.04, (b0 + b1) / 2), (0.02, 0.08, b1 - b0), chamfer=0.0, **GALVANISED)
    # Basement: floor, walls, pilasters under the hall columns, the concrete round each unit.
    kit.block((0, BASEMENT - 0.2, 0), (L + 0.5, 0.4, W + 0.5), chamfer=0.0, **BASE_FLOOR)
    depth = -SLAB - BASEMENT
    mid = (BASEMENT - SLAB) / 2
    for side in (-1, 1):
        kit.block((0, mid, side * (W / 2 - 0.15)), (L, depth, 0.3), chamfer=0.0, **CONCRETE)
        kit.block((side * (L / 2 - 0.15), mid, 0), (0.3, depth, W), chamfer=0.0, **CONCRETE)
    bays = max(3, round(L / 6.2))
    for k in range(bays + 1):
        a = -L / 2 + k * L / bays
        for side in (-1, 1):
            kit.block((a, mid, side * (W / 2 - 0.15)), (0.5, depth, 0.6), chamfer=0.02, **CONCRETE)
    for ux in units_at:
        kit.cylinder((ux, BASEMENT, 0), (ux, -SLAB, 0), 2.6, sides=40, **CONCRETE)
    kit.emit()


def generator(g: Gltf, ux: float, n: int, radius: float, height: float, trench_a: float) -> None:
    """Generator housing on the floor: sole plate, stator housing, coolers, top bracket, exciter,
    terminal box, ladder and railing, the turning shaft cap and a status lamp."""
    R, top = radius, height
    unit, gen = f"unit-{n}", f"generator-{n}"
    kit = Indoor(
        g, f"Jeneratör {n} kaidesi ve merdiveni", (0.0, 0.0), 0.0, ground=-100.0, extras={"assembly": unit}
    )
    kit.path = [f"Ünite {n}", f"Jeneratör {n}"]
    eq = kit.group(
        f"generator-{n}",
        {
            "equipmentId": gen,
            "part": "Jeneratör gövdesi",
            "assembly": unit,
            "shell": True,
            "info": "Taban plakası, hava soğutucuları ve klemens kutusu. Soğutucular stator havasını su ile soğutur.",
        },
    )
    stator = kit.group(
        f"stator-{n}",
        {
            "equipmentId": gen,
            "part": "Stator gövdesi",
            "assembly": unit,
            "shell": True,
            "info": "Stator çekirdeğini taşıyan kaynaklı gövde; renk stator sıcaklığını gösterir.",
            "bind": {"signal": "stator_temperature", "effect": "heat", "low": 75.0, "high": 100.0},
        },
    )
    bracket = kit.group(
        f"bracket-{n}",
        {
            "equipmentId": gen,
            "part": "Üst taşıyıcı ve kılavuz yatak",
            "assembly": unit,
            "explode": [0.0, 4.2, 0.0],
            "info": "Altı kollu üst taşıyıcı, üst kılavuz yatak ve kapak sacı; rotor sökülürken önce bu kalkar.",
        },
    )
    exciter = kit.group(
        f"exciter-{n}",
        {
            "equipmentId": gen,
            "part": "Uyarma makinesi",
            "assembly": unit,
            "explode": [0.0, 5.4, 0.0],
            "shell": True,
            "info": "Mil ucundaki fırçasız uyarma makinesi; rotor sargılarına alan akımı verir.",
        },
    )
    lamp = kit.group(
        f"lamp-{n}",
        {
            "equipmentId": gen,
            "part": "Durum lambası",
            "assembly": unit,
            "bind": {"signal": "unit_state", "effect": "opacity", "full": 2.0},
        },
    )
    # Plinth with a yellow safety ring round it.
    kit.cylinder((ux, 0.0, 0), (ux, 0.006, 0), R + 0.9, sides=56, **YELLOW)
    kit.cylinder((ux, 0.0, 0), (ux, 0.12, 0), R + 0.75, sides=56, **CONCRETE)
    # Housing: sole plate, stator barrel, top flange, cover plate.
    kit.cylinder((ux, 0.12, 0), (ux, 0.24, 0), R + 0.1, sides=56, group=eq, **DARK)
    kit.cylinder((ux, 0.24, 0), (ux, top - 0.3, 0), R, sides=56, group=stator, **GENERATOR)
    kit.cylinder((ux, top - 0.3, 0), (ux, top - 0.18, 0), R + 0.07, sides=56, group=stator, **GENERATOR)
    kit.cylinder((ux, top - 0.18, 0), (ux, top - 0.1, 0), R - 0.02, sides=56, group=bracket, **TREAD)
    for k in range(28):  # flange bolts
        t = 2 * math.pi * k / 28
        p = np.array([ux + (R + 0.035) * math.cos(t), top - 0.18, (R + 0.035) * math.sin(t)])
        kit.cylinder(p, p + (0, 0.035, 0), 0.018, sides=6, group=bracket, **STEEL)
    kit.cylinder(
        (ux, top - 0.55, 0), (ux, top - 0.18, 0), 0.42, sides=32, group=bracket, **DARK
    )  # guide bearing
    # Upper bracket arms and the exciter housing with inspection windows.
    for k in range(6):
        t = math.pi / 6 + k * math.pi / 3
        d = np.array([math.cos(t), 0.0, math.sin(t)])
        c = np.array([ux, top + 0.02, 0.0])
        kit.beam(c + 0.78 * d, c + (R - 0.25) * d, 0.2, 0.25, group=bracket, **GENERATOR)
    kit.cylinder((ux, top - 0.1, 0), (ux, top + 0.75, 0), 0.78, sides=40, group=exciter, **GENERATOR)
    kit.cylinder((ux, top + 0.75, 0), (ux, top + 0.82, 0), 0.82, sides=40, group=exciter, **DARK)
    for k in range(4):
        t = math.pi / 4 + k * math.pi / 2
        kit.block(
            (ux + 0.785 * math.cos(t), top + 0.36, 0.785 * math.sin(t)),
            (0.03, 0.24, 0.34),
            rot=yaw(t),
            chamfer=0.0,
            material="glass",
            group=exciter,
        )
    # Air coolers round the housing, water pipes from the floor.
    for k in range(4):
        t = math.radians(45 + 90 * k)
        c, s = math.cos(t), math.sin(t)
        kit.block(
            (ux + (R + 0.18) * c, 1.25, (R + 0.18) * s),
            (0.36, 1.5, 1.15),
            rot=yaw(t),
            chamfer=0.03,
            group=eq,
            **GOVERNOR,
        )
        for k2 in range(7):  # cover strips over the cooler tubes
            kit.block(
                (ux + (R + 0.365) * c, 0.65 + 0.2 * k2, (R + 0.365) * s),
                (0.012, 0.03, 1.0),
                rot=yaw(t),
                chamfer=0.0,
                group=eq,
                **STEEL,
            )
        for off in (-0.3, 0.3):
            px, pz = ux + (R + 0.28) * c - off * s, (R + 0.28) * s + off * c
            kit.cylinder((px, 0.12, pz), (px, 0.5, pz), 0.045, sides=10, **WATER_PIPE)
            kit.cylinder((px, 0.42, pz), (px, 0.48, pz), 0.07, sides=10, **WATER_PIPE)  # flange
    # Terminal box towards the control boards, the cable duct and the floor trench cover.
    kit.block((ux, 1.0, -(R + 0.25)), (0.9, 1.1, 0.5), chamfer=0.02, group=eq, **GENERATOR)
    kit.block((ux, 0.3, -(R + 0.3)), (0.5, 0.4, 0.4), chamfer=0.01, group=eq, **DARK)
    kit.block((ux + 0.2, 1.2, -(R + 0.505)), (0.25, 0.12, 0.01), chamfer=0.0, **STAINLESS)  # rating plate
    kit.cylinder((ux - 0.25, 1.55, -(R + 0.25)), (ux - 0.25, 1.6, -(R + 0.25)), 0.05, sides=12, **DARK)
    kit.cylinder(
        (ux - 0.25, 1.6, -(R + 0.25)),
        (ux - 0.25, 1.75, -(R + 0.25)),
        0.045,
        sides=12,
        material="lamp-green",
        group=lamp,
    )
    kit.cylinder((ux - 0.25, 1.75, -(R + 0.25)), (ux - 0.25, 1.78, -(R + 0.25)), 0.05, sides=12, **DARK)
    trench = kit.group(f"trench-{n}", {"part": "Kablo kanalı kapağı"})  # floor, not the unit's
    b0, b1 = -(R + 0.75), -6.45
    if abs(trench_a - ux) > 0.01:  # the trench steps sideways to the boards
        kit.block(
            ((ux + trench_a) / 2, 0.006, -(R + 1.2)),
            (abs(trench_a - ux) + 0.7, 0.012, 0.7),
            chamfer=0.0,
            group=trench,
            **TREAD,
        )
        b0 = -(R + 1.55)
        kit.block(
            (ux, 0.006, (-(R + 0.75) - (R + 1.55)) / 2), (0.7, 0.012, 0.8), chamfer=0.0, group=trench, **TREAD
        )
    kit.block((trench_a, 0.006, (b0 + b1) / 2), (0.7, 0.012, b0 - b1), chamfer=0.0, group=trench, **TREAD)
    # Ladder to the top and a railing round the cover plate.
    lx = ux - (R + 0.42)
    for z in (-0.22, 0.22):
        kit.cylinder((lx, 0.12, z), (lx, top + 1.0, z), 0.025, sides=8, **YELLOW)
        kit.cylinder((lx, top + 1.0, z), (ux - R + 0.1, top + 1.0, z), 0.025, sides=8, **YELLOW)
        kit.cylinder((ux - R + 0.1, top + 1.0, z), (ux - R + 0.1, top - 0.1, z), 0.025, sides=8, **YELLOW)
    for k in range(1, int((top - 0.1) / 0.3) + 1):
        kit.cylinder((lx, 0.12 + 0.3 * k, -0.22), (lx, 0.12 + 0.3 * k, 0.22), 0.016, sides=6, **YELLOW)
    ring = R - 0.12
    angles = np.radians(np.linspace(192, 528, 15))
    rail = [(ux + ring * math.cos(t), top - 0.1, ring * math.sin(t)) for t in angles]
    parts.railing(kit, rail, height=1.0, spacing=1.2, style=dict(YELLOW, group=bracket))
    kit.emit()
    shaft_cap(g, ux, n, top + 0.82, rpm=600.0)


def shaft_cap(g: Gltf, ux: float, n: int, base: float, rpm: float) -> None:
    """The cap on the shaft end above the exciter; it turns while the unit runs. Built in its own
    frame and placed by node translation, so the viewer can turn it about its own axis."""
    kit = Indoor(g, f"Ünite {n} mil başı", (0.0, 0.0), 0.0, ground=-100.0)
    kit.cylinder((0, base, 0), (0, base + 0.22, 0), 0.42, sides=32, **DARK)
    kit.cylinder((0, base + 0.22, 0), (0, base + 0.26, 0), 0.36, sides=32, **STAINLESS)
    kit.cylinder((0, base + 0.26, 0), (0, base + 0.36, 0), 0.12, sides=16, **STAINLESS)
    for k in range(8):
        t = 2 * math.pi * k / 8
        p = np.array([0.27 * math.cos(t), base + 0.26, 0.27 * math.sin(t)])
        kit.cylinder(p, p + (0, 0.03, 0), 0.025, sides=6, **STEEL)
    for t in (0.0, math.pi):  # yellow marks that show the turning
        kit.block(
            (0.425 * math.cos(t), base + 0.11, 0.425 * math.sin(t)),
            (0.02, 0.2, 0.16),
            rot=yaw(t),
            chamfer=0.0,
            **YELLOW,
        )
    bind = {
        "equipmentId": f"generator-{n}",
        "part": "Mil başı",
        "assembly": f"unit-{n}",
        "path": [f"Ünite {n}", f"Jeneratör {n}", "Mil başı"],
        "explode": [0.0, 5.4, 0.0],  # rides on the exciter
        "bind": {"signal": "unit_state", "effect": "spin", "rpm": rpm},
    }
    for label, mesh, _ in kit.meshes():
        g.node(label, mesh, translation=(ux, 0.0, 0.0), extras=bind)


def _tube(kit, ux: float, y0: float, y1: float, r0: float, r1: float, n: int, **style) -> None:
    """A thick-walled ring about the unit axis (x = ux, z = 0), built from n blocks."""
    rm, wall = (r0 + r1) / 2, r1 - r0
    width = 2 * math.pi * r1 / n * 1.03
    for k in range(n):
        a = 2 * math.pi * k / n
        kit.block(
            (ux + rm * math.cos(a), (y0 + y1) / 2, rm * math.sin(a)),
            (wall, y1 - y0, width),
            rot=yaw(a),
            chamfer=0.0,
            **style,
        )


def unit_internals(g: Gltf, ux: float, n: int, size, top: float, inlet_end: float) -> None:
    """What the housings and the floor hide: stator core and windings, the salient-pole rotor,
    the shaft with its lower bracket, and the Francis turbine under the floor (spiral case with
    stay ring, guide vanes and their regulating ring, head cover, runner, draft tube).

    Every part carries `assembly` and an `explode` offset: the viewer pulls the unit apart along
    its shaft, the way it is dismantled (rotor up through the stator, runner down). Sizes come
    from the layout's textbook first sizes (ASSUMPTION): air gap from the generator size, 50 Hz
    poles from the speed, runner D3, spiral inlet from the inlet pipe. `inlet_end` is where the
    inlet valve's downstream pipe stops (z), the spiral inlet bends over to meet it there."""
    unit, gen, tur = f"unit-{n}", f"generator-{n}", f"turbine-{n}"
    kit = Indoor(g, f"Ünite {n} iç aksamı", (0.0, 0.0), 0.0, ground=-100.0, extras={"assembly": unit})
    poles = round(2 * 60 * 50 / size.speed_rpm)
    bore = (size.generator_diameter - 1.8) / 2  # air gap radius
    d3 = size.runner_diameter

    def part(key, name, equipment, info, explode=(0.0, 0.0, 0.0), shell=False, path=None, enclosed=True):
        extras = {
            "id": f"{unit}/{key}",
            "equipmentId": equipment,
            "part": name,
            "assembly": unit,
            "info": info,
            "explode": [round(float(v), 3) for v in explode],
            "path": path or [f"Ünite {n}", f"Jeneratör {n}" if equipment == gen else f"Türbin {n}", name],
        }
        if shell:
            extras["shell"] = True
        if enclosed:  # inside a housing or under the floor: drawn only while inspected
            extras["enclosed"] = True
        return kit.group(f"{key}-{n}", extras)

    # Generator --------------------------------------------------------------------------
    core = part(
        "stator-core",
        "Stator çekirdeği ve sargıları",
        gen,
        f"Saclardan paketlenmiş çekirdek, oluklarda bakır sargılar; hava aralığı çapı {2 * bore:.2f} m.",
    )
    y0, y1 = 0.55, top - 0.55
    _tube(kit, ux, y0, y1, bore + 0.02, bore + 0.52, 48, material="lamination", group=core)
    for k in range(72):  # winding bars in the bore slots
        a = 2 * math.pi * (k + 0.5) / 72
        r = bore + 0.03
        kit.block(
            (ux + r * math.cos(a), (y0 + y1) / 2, r * math.sin(a)),
            (0.03, y1 - y0 + 0.1, 0.028),
            rot=yaw(a),
            chamfer=0.0,
            material="copper",
            group=core,
        )
    for yb in (y0 - 0.17, y1 + 0.02):  # end windings
        _tube(kit, ux, yb, yb + 0.15, bore + 0.05, bore + 0.26, 48, material="copper", group=core)
    rotor = part(
        "rotor",
        "Rotor",
        gen,
        f"{poles} kutuplu çıkık kutuplu rotor, {size.speed_rpm:.0f} d/dk; kutup bobinleri bakır.",
        explode=(0.0, top + 0.2, 0.0),
    )
    rim = bore - 0.3
    _tube(kit, ux, y0 - 0.05, y1 + 0.05, rim - 0.14, rim, 40, **DARK, group=rotor)
    kit.cylinder((ux, y0 - 0.1, 0), (ux, y1 + 0.1, 0), 0.3, sides=24, group=rotor, **GENERATOR)  # hub
    for k in range(6):  # spider arms
        a = 2 * math.pi * k / 6
        d = np.array([math.cos(a), 0.0, math.sin(a)])
        for yy in (y0 + 0.1, y1 - 0.1):
            kit.beam(
                np.array([ux, yy, 0]) + 0.28 * d,
                np.array([ux, yy, 0]) + (rim - 0.12) * d,
                0.12,
                0.16,
                group=rotor,
                **GENERATOR,
            )
    for k in range(poles):
        a = 2 * math.pi * k / poles
        c, s_ = math.cos(a), math.sin(a)
        mid, h = (y0 + y1) / 2, y1 - y0
        kit.block(
            (ux + (rim + 0.12) * c, mid, (rim + 0.12) * s_),
            (0.24, h, 0.22),
            rot=yaw(a),
            chamfer=0.01,
            material="lamination",
            group=rotor,
        )
        kit.block(
            (ux + (rim + 0.11) * c, mid, (rim + 0.11) * s_),
            (0.16, h + 0.06, 0.32),
            rot=yaw(a),
            chamfer=0.02,
            material="copper",
            group=rotor,
        )  # field coil
        kit.block(
            (ux + (rim + 0.265) * c, mid, (rim + 0.265) * s_),
            (0.05, h, 0.36),
            rot=yaw(a),
            chamfer=0.01,
            material="lamination",
            group=rotor,
        )  # pole shoe
    shaft = part(
        "shaft",
        "Mil",
        gen,
        "Jeneratör ve türbin milleri flanşla bağlı; ünite bunun etrafında sökülür.",
        enclosed=False,
    )
    kit.cylinder((ux, AXIS + 0.12, 0), (ux, top + 0.82, 0), 0.16, sides=24, group=shaft, **STAINLESS)
    for yc in (-0.9, AXIS + 1.35):  # couplings
        kit.cylinder((ux, yc - 0.07, 0), (ux, yc + 0.07, 0), 0.32, sides=24, group=shaft, **STEEL)
    lower = part(
        "lower-bracket",
        "Alt taşıyıcı ve itme yatağı",
        gen,
        "Ünitenin dönen ağırlığını ve su itmesini taşıyan itme yatağı, yağ kazanı ile.",
        enclosed=False,
    )
    kit.cylinder((ux, -1.35, 0), (ux, -0.6, 0), 0.6, sides=32, group=lower, **GOVERNOR)
    kit.cylinder((ux, -0.6, 0), (ux, -0.52, 0), 0.66, sides=32, group=lower, **DARK)
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        d = np.array([math.cos(a), 0.0, math.sin(a)])
        kit.beam(
            np.array([ux, -1.0, 0]) + 0.55 * d,
            np.array([ux, -1.0, 0]) + 2.1 * d,
            0.3,
            0.4,
            group=lower,
            **GENERATOR,
        )

    # Turbine ----------------------------------------------------------------------------
    y = AXIS
    r1 = 0.58 * d3  # runner inlet radius
    gv = r1 + 0.16  # guide vane pitch circle
    stay_in, stay_out = gv + 0.14, gv + 0.36
    T, D = f"Ünite {n}", [f"Ünite {n}", f"Türbin {n}", "Distribütör"]
    cover = part(
        "head-cover",
        "Türbin kapağı",
        tur,
        "Çarkın üstünü kapatan basınç taşıyıcı kapak; distribütör sökülürken ilk bu kalkar.",
        explode=(0.0, 2.3, 0.0),
        path=[T, f"Türbin {n}", "Türbin kapağı"],
    )
    kit.cylinder((ux, y + 0.12, 0), (ux, y + 0.3, 0), stay_in, sides=40, group=cover, **GOVERNOR)
    seal = part(
        "shaft-seal",
        "Mil sızdırmazlığı",
        tur,
        "Milin kapaktan geçtiği yerde suyu tutan salmastra / karbon segmentli conta.",
        explode=(0.0, 2.8, 0.0),
        path=[T, f"Türbin {n}", "Mil sızdırmazlığı ve yatak", "Mil sızdırmazlığı"],
    )
    kit.cylinder((ux, y + 0.3, 0), (ux, y + 0.62, 0), 0.32, sides=24, group=seal, **DARK)
    bearing = part(
        "turbine-guide-bearing",
        "Türbin kılavuz yatağı",
        tur,
        "Mili çarkın hemen üstünde merkezde tutan yağlı yatak; yatak sıcaklığı buradan da izlenir.",
        explode=(0.0, 3.3, 0.0),
        path=[T, f"Türbin {n}", "Mil sızdırmazlığı ve yatak", "Türbin kılavuz yatağı"],
    )
    kit.cylinder((ux, y + 0.62, 0), (ux, y + 1.05, 0), 0.38, sides=24, group=bearing, **GOVERNOR)
    bottom = part(
        "bottom-ring",
        "Alt halka",
        tur,
        "Ayar kanatlarının alt yataklarını taşıyan halka; kanatlar bununla kapak arasında döner.",
        explode=(0.0, -0.6, 0.0),
        path=D + ["Alt halka"],
    )
    _tube(kit, ux, y - 0.15, y - 0.1, r1 + 0.02, stay_in, 36, group=bottom, **GOVERNOR)
    ring = part(
        "regulating-ring",
        "Ayar halkası",
        tur,
        "Kapak üstünde dönen halka; servomotorlar çevirince bağlantı kolları bütün kanatları birlikte açar.",
        explode=(0.0, 1.5, 0.0),
        path=D + ["Ayar halkası"],
    )
    _tube(kit, ux, y + 0.62, y + 0.72, stay_in - 0.02, stay_in + 0.1, 36, **YELLOW, group=ring)
    vanes = 20  # differs from the runner's 15 blades, as it must
    for k in range(vanes):
        a = 2 * math.pi * k / vanes
        c, s_ = math.cos(a), math.sin(a)
        tag = f"{k + 1:02d}"
        out = np.array([c, 0.0, s_])
        vane = part(
            f"guide-vane-{tag}",
            f"Ayar kanadı {tag}",
            tur,
            f"{vanes} kanattan biri: profil kanat ve gövdesi; açıklık ekrandaki 'Ayar kanadı' değeri.",
            explode=tuple(0.5 * out),
            path=D + ["Ayar kanatları", f"Ayar kanadı {tag}"],
        )
        # Blade: a symmetric profile 0.2 m chord, 18 % thick, turning on its stem at 40 % chord;
        # the round nose faces out into the stay vanes' flow.
        chord_dir = np.array([-math.sin(a - 0.45), 0.0, math.cos(a - 0.45)])
        if (np.array([gv * c, 0.0, gv * s_]) + chord_dir) @ out < (
            np.array([gv * c, 0.0, gv * s_]) - chord_dir
        ) @ out:
            chord_dir = -chord_dir
        side = np.array([chord_dir[2], 0.0, -chord_dir[0]])
        nose = np.array([ux + gv * c, 0.0, gv * s_]) + 0.4 * 0.2 * chord_dir
        kit.prism(
            [tuple((nose - 0.2 * x * chord_dir + 0.2 * t * side)[[0, 2]]) for x, t in _BLADE],
            "h",
            y - 0.1,
            0.2,
            group=vane,
            **STAINLESS,
        )
        stem0, stem1 = (ux + gv * c, y + 0.1, gv * s_), (ux + gv * c, y + 0.7, gv * s_)
        kit.cylinder(stem0, stem1, 0.022, sides=8, group=vane, **STAINLESS)
        # Lever clamped on the stem top, its free end pinned to a link that runs to the ring.
        stem = np.array([ux + gv * c, y + 0.64, gv * s_])
        b = a + 0.13
        pin = np.array([ux + (gv + 0.05) * math.cos(b), y + 0.64, (gv + 0.05) * math.sin(b)])
        b = a + 0.25
        eye = np.array([ux + (stay_in + 0.04) * math.cos(b), y + 0.68, (stay_in + 0.04) * math.sin(b)])
        lever = part(
            f"vane-lever-{tag}",
            f"Kanat kolu {tag}",
            tur,
            "Kanat gövdesine kamalı kol; kırılma pimi aşırı yükte kanadı korur.",
            explode=tuple(0.5 * out + (0.0, 0.9, 0.0)),
            path=D + ["Kanat kolları", f"Kanat kolu {tag}"],
        )
        kit.cylinder(stem - (0, 0.03, 0), stem + (0, 0.03, 0), 0.04, sides=10, group=lever, **STEEL)
        kit.beam(stem, pin, 0.03, 0.05, group=lever, **STEEL)
        link = part(
            f"vane-link-{tag}",
            f"Bağlantı kolu {tag}",
            tur,
            "Kanat kolunu ayar halkasına bağlayan pimli kol.",
            explode=tuple(0.65 * out + (0.0, 1.2, 0.0)),
            path=D + ["Bağlantı kolları", f"Bağlantı kolu {tag}"],
        )
        kit.beam(pin + (0, 0.04, 0), eye, 0.025, 0.04, group=link, **STAINLESS)
        kit.cylinder(pin, pin + (0, 0.06, 0), 0.016, sides=8, group=link, **STAINLESS)
    runner = part(
        "runner",
        "Francis çarkı",
        tur,
        f"Paslanmaz çelik çark, çıkış çapı D3 {d3:.2f} m; sudan aldığı gücü mile verir.",
        explode=(0.0, -1.8, 0.0),
    )
    kit.cylinder((ux, y + 0.06, 0), (ux, y + 0.12, 0), r1, sides=32, group=runner, **STAINLESS)  # crown
    kit.cylinder((ux, y + 0.06, 0), (ux, y - 0.36, 0), 0.2, radius1=0.05, sides=24, group=runner, **STAINLESS)
    _tube(kit, ux, y - 0.18, y - 0.04, d3 / 2, d3 / 2 + 0.03, 32, **STAINLESS, group=runner)  # band
    for k in range(15):
        a = 2 * math.pi * k / 15
        p0 = np.array([ux + (r1 - 0.02) * math.cos(a), y + 0.0, (r1 - 0.02) * math.sin(a)])
        b = a + 0.55
        p1 = np.array([ux + 0.2 * math.cos(b), y - 0.14, 0.2 * math.sin(b)])
        kit.beam(p0, p1, 0.018, 0.14, up=(0.0, 1.0, 0.0), group=runner, **STAINLESS)
    spiral = part(
        "spiral",
        "Salyangoz ve sabit kanatlar",
        tur,
        "Salyangoz suyu çarkın çevresine eşit dağıtır; sabit kanatlı halka basıncı taşır.",
        shell=True,
        enclosed=False,
    )
    for yy in (y + 0.1, y - 0.16):
        _tube(kit, ux, yy, yy + 0.06, stay_in, stay_out + 0.1, 40, group=spiral, **PIPE)
    for k in range(12):
        a = 2 * math.pi * (k + 0.5) / 12
        rm = (stay_in + stay_out) / 2
        kit.block(
            (ux + rm * math.cos(a), y - 0.03, rm * math.sin(a)),
            (0.2, 0.2, 0.04),
            rot=yaw(a + 0.5),
            chamfer=0.005,
            group=spiral,
            **PIPE,
        )
    r0 = min(0.62, size.inlet_diameter / 2)
    r_inlet = size.inlet_diameter / 2

    def section(t):  # t = 0 at the inlet, 1 after a full turn
        r = max(0.1, r0 * math.sqrt(max(0.0, 1.0 - 0.94 * t)))
        rc = stay_out + r - 0.06  # the inner side sits on the stay ring
        phi = -2 * math.pi * t  # from +x towards -z: the inlet flow runs along -z
        return np.array([ux + rc * math.cos(phi), y, rc * math.sin(phi)]), r

    # One seamless shell from the inlet valve's pipe end to the closed nose: an S-bend over from
    # the valve axis, a straight run in, then the turn shrinking round the stay ring.
    start, _ = section(0.0)
    bend0 = np.array([start[0], y, 0.2])
    end = np.array([ux, y, inlet_end])
    p1, p2 = end - (0, 0, 0.95), bend0 + (0, 0, 0.95)
    path, radii = [], []
    for k in range(17):
        t = k / 16
        path.append((1 - t) ** 3 * end + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t**2 * p2 + t**3 * bend0)
        radii.append(r_inlet + (r0 - r_inlet) * t)
    for k in range(1, 97):
        q, r = section(k / 96)
        if k == 1:  # the straight run from the bend into the turn
            path.append(start)
            radii.append(r0)
        path.append(q)
        radii.append(r)
    kit.tube(path, radii, sides=32, caps=(False, True), group=spiral, **PIPE)
    # Stiffening ribs (welded flats) across the turn, as on a fabricated spiral case.
    for k in range(1, 12):
        q, r = section(k / 12)
        out = np.array([q[0] - ux, 0.0, q[2]]) / math.hypot(q[0] - ux, q[2])  # away from the shaft
        up = np.array([0.0, 1.0, 0.0])
        rib = [q + (r + 0.02) * (math.cos(a) * out + math.sin(a) * up) for a in np.linspace(-1.75, 1.75, 13)]
        kit.tube(rib, 0.03, sides=8, group=spiral, **PIPE)

    # Servomotors: two double-acting cylinders working the ring as a couple, from opposite
    # sides. They lie level clear above the spiral case and the inlet bend, each rod eye pinned
    # in a forked lug standing on the ring (between two links), each cylinder's rear eye in a
    # bracket on a stool welded to the casing. Lugs sit where the risers of the oil lines miss
    # the lower bracket's arms.
    ys = y + max(r0, 0.66) + 0.24  # servo axis height
    for side, a in (("A", math.radians(41.3)), ("B", math.radians(221.3))):
        c, s_ = math.cos(a), math.sin(a)
        radial = np.array([c, 0.0, s_])
        along = np.array([s_, 0.0, -c])  # from the rod eye towards the cylinder, round the ring
        eye = np.array([ux, ys, 0.0]) + (stay_in + 0.17) * radial
        name = f"Servomotor {side}"
        key = f"servomotor-{side.lower()}"
        S = D + ["Servomotorlar", name]
        lift = 0.7 * radial + (0.0, 1.5, 0.0)

        def piece(suffix, label, info, explode, key=key, S=S, name=name):
            return part(
                f"{key}-{suffix}", f"{name} {label}", tur, info, explode=explode, path=S + [f"{name} {label}"]
            )

        body = piece(
            "cylinder",
            "silindiri",
            "Çift etkili hidrolik silindir: gömlek, ön ve arka kapak, gergi saplamaları. Açma ve kapama yağı iki uçtan girer.",
            lift,
        )
        rod = piece(
            "rod",
            "piston kolu",
            "Krom kaplı piston kolu ve çatal başı; pimle ayar halkasının kulağına bağlı.",
            lift - 0.4 * along,
        )
        stand = piece(
            "bracket",
            "konsolu",
            "Silindirin arka mafsalını taşıyan çatal konsol; salyangoz sacına kaynaklı ayak üstünde.",
            (0.0, 0.0, 0.0),
        )
        sensor = piece(
            "position",
            "konum vericisi",
            "Strok ölçen doğrusal konum vericisi; regülatör ayar kanadı açıklığını bundan okur.",
            lift + (0.0, 0.35, 0.0),
        )
        lines = piece(
            "lines",
            "yağ hatları",
            "Regülatörün valf bloğundan gelen açma ve kapama hatları; flanşlı ağız, döşemeye çıkan borular.",
            lift + 0.35 * radial,
        )

        def at(s, off=0.0, h=0.0, along=along, radial=radial, eye=eye):
            return eye + s * along + off * radial + (0.0, h, 0.0)

        # Lug on the ring (part of the ring): a post with a gusset and two fork cheeks.
        post = np.array([ux, 0.0, 0.0]) + (stay_in + 0.05) * radial
        kit.block(
            (post[0], (y + 0.72 + ys + 0.08) / 2, post[2]),
            (0.1, ys + 0.08 - y - 0.72, 0.15),
            rot=yaw(a),
            chamfer=0.01,
            group=ring,
            **YELLOW,
        )
        for h in (-0.045, 0.045):
            cheek = np.array([ux, ys + h, 0.0]) + (stay_in + 0.12) * radial
            kit.block(cheek, (0.19, 0.025, 0.15), rot=yaw(a), chamfer=0.006, group=ring, **YELLOW)
        kit.cylinder(at(0, 0, -0.075), at(0, 0, 0.075), 0.022, sides=12, group=ring, **STAINLESS)  # pin
        for h in (-0.075, 0.075):
            kit.cylinder(
                at(0, 0, h), at(0, 0, h + math.copysign(0.012, h)), 0.034, sides=12, group=ring, **STEEL
            )

        # Rod: eye on the pin, neck, chromed rod into the gland.
        kit.cylinder(at(0, 0, -0.03), at(0, 0, 0.03), 0.048, sides=16, group=rod, **STEEL)
        kit.cylinder(at(0.035), at(0.1), 0.04, sides=14, group=rod, **STEEL)
        kit.cylinder(at(0.1), at(0.42), 0.03, sides=16, group=rod, **STAINLESS)
        # Cylinder: gland and wiper, front flange, tube, rear flange, tie rods, rear cap and eye.
        kit.cylinder(at(0.4), at(0.45), 0.065, sides=18, group=body, **DARK)
        for s0, s1 in ((0.45, 0.51), (1.21, 1.27)):
            kit.cylinder(at(s0), at(s1), 0.16, sides=24, group=body, **GOVERNOR)
        _bolts(kit, at(0.45), -along, 0.125, 8, size=0.014, length=0.025, group=body)
        _bolts(kit, at(1.27), along, 0.125, 8, size=0.014, length=0.025, group=body)
        kit.cylinder(at(0.51), at(1.21), 0.125, sides=24, group=body, **GOVERNOR)
        for k in range(4):
            t = math.pi / 4 + k * math.pi / 2
            off, h = 0.142 * math.cos(t), 0.142 * math.sin(t)
            kit.cylinder(at(0.43, off, h), at(1.29, off, h), 0.011, sides=6, group=body, **STEEL)
        kit.cylinder(at(1.27), at(1.33), 0.11, radius1=0.07, sides=18, group=body, **GOVERNOR)
        kit.block(at(1.365), (0.07, 0.05, 0.07), rot=axes(along), chamfer=0.008, group=body, **GOVERNOR)
        kit.cylinder(at(1.4, 0, -0.03), at(1.4, 0, 0.03), 0.05, sides=16, group=body, **STEEL)
        # Oil ports on the outer side: stub, flange, the line out and straight up into the floor.
        for k, s in enumerate((0.62, 1.1)):
            kit.cylinder(at(s, 0.1), at(s, 0.2), 0.032, sides=12, group=body, **GOVERNOR)
            kit.cylinder(at(s, 0.2), at(s, 0.225), 0.056, sides=14, group=body, **GOVERNOR)
            _bolts(kit, at(s, 0.225), radial, 0.042, 4, size=0.008, length=0.015, group=body)
            _pipe(
                kit,
                [at(s, 0.225), at(s, 0.34 + 0.1 * k), at(s, 0.34 + 0.1 * k, -ys - SLAB)],
                0.026,
                OIL_PIPE,
                group=lines,
            )

        # Bracket: fork cheeks round the rear eye on a cantilever, a stool standing on the
        # casing's crown under it, a saddle plate and gussets.
        rear = at(1.4)
        for h in (-0.045, 0.045):
            kit.block(
                at(1.44, 0, h), (0.2, 0.025, 0.17), rot=axes(along), chamfer=0.006, group=stand, **STEEL
            )
        kit.cylinder(at(1.4, 0, -0.075), at(1.4, 0, 0.075), 0.022, sides=12, group=stand, **STAINLESS)
        phi = math.atan2(rear[2], rear[0] - ux)
        centre, r = section(((-phi) % (2 * math.pi)) / (2 * math.pi))
        crown = y + r
        foot = np.array([centre[0], 0.0, centre[2]])
        arm_y = ys - 0.0575 - 0.035  # under the lower cheek
        reach = np.array([rear[0], arm_y, rear[2]]) - (foot[0], arm_y, foot[2])
        reach /= max(np.linalg.norm(reach), 1e-6)
        kit.beam(
            foot + (0, arm_y, 0) - 0.075 * reach,
            at(1.4, 0, arm_y - ys) + 0.12 * reach,
            0.16,
            0.07,
            group=stand,
            **STEEL,
        )
        kit.block(
            (foot[0], (crown + arm_y) / 2, foot[2]),
            (0.15, arm_y - crown, 0.15),
            rot=yaw(phi),
            chamfer=0.01,
            group=stand,
            **STEEL,
        )
        kit.block(
            (foot[0], crown + 0.01, foot[2]),
            (0.3, 0.03, 0.26),
            rot=yaw(phi),
            chamfer=0.005,
            group=stand,
            **STEEL,
        )
        side_ = np.array([-reach[2], 0.0, reach[0]])
        for k in (-1, 1):  # gussets either side of the stool
            g0 = foot + (0, crown + 0.03, 0) + k * 0.13 * side_
            g1 = foot + (0, arm_y - 0.05, 0) + k * 0.07 * side_
            kit.beam(g0, g1, 0.02, 0.08, up=reach, group=stand, **STEEL)

        # Position transmitter riding on top: housing on two brackets, its rod to the rod end.
        kit.beam(at(0.55, 0, 0.2), at(1.17, 0, 0.2), 0.055, 0.055, group=sensor, **CABINET)
        for s in (0.62, 1.1):
            kit.beam(at(s, 0, 0.125), at(s, 0, 0.175), 0.03, 0.02, group=sensor, **STEEL)
        kit.cylinder(at(0.55, 0, 0.2), at(0.12, 0, 0.2), 0.009, sides=8, group=sensor, **STAINLESS)
        kit.beam(at(0.12, 0, 0.2), at(0.12, 0, 0.04), 0.02, 0.02, group=sensor, **STEEL)
        kit.block(at(1.2, 0, 0.2), (0.06, 0.07, 0.07), rot=axes(along), chamfer=0.006, group=sensor, **DARK)

    draft = part(
        "draft-tube",
        "Emme borusu",
        tur,
        "Çarktan çıkan suyu yavaşlatarak kuyruksuyuna veren konik boru ve dirsek; enerjinin bir kısmını geri kazanır.",
        explode=(0.0, -3.4, 0.0),
        shell=True,
        enclosed=False,
    )
    r_top = d3 / 2 + 0.03
    path = [np.array([ux, y - 0.18, 0.0]), np.array([ux, y - 1.3, 0.0])]
    radii = [r_top, r_top + 0.13]
    bend = 0.95
    for k in range(1, 13):  # the elbow: down, then along -z to the tailrace
        f = k / 12 * math.pi / 2
        path.append(np.array([ux, y - 1.3 - bend * math.sin(f), -bend + bend * math.cos(f)]))
        radii.append(r_top + 0.13 + 0.08 * k / 12)
    path.append(path[-1] + (0, 0, -2.6))
    radii.append(radii[-1] + 0.2)
    kit.tube(path, radii, sides=32, caps=(False, False), group=draft, **PIPE)
    for q, r in ((path[0], radii[0]), (path[-1], radii[-1])):  # flanges at both ends
        axis_ = (0, 1, 0) if q is path[0] else (0, 0, 1)
        kit.cylinder(
            q - 0.04 * np.array(axis_), q + 0.04 * np.array(axis_), r + 0.09, sides=32, group=draft, **PIPE
        )
    kit.emit()


def inlet_valve(g: Gltf, ux: float, n: int, diameter: float, wall: float) -> None:
    """Main inlet valve (MIV) in its pit, in the parts it is taken apart into: the spherical body on
    its trunnions with the inlet pipe and the dismantling joint; the bolted inspection cover and
    trunnion bearing covers; lever, counterweight and opening servomotor with the position switch
    box; the bypass (filling) line with its valves; and the valve's own hydraulic power unit on
    the generator floor beside the pit, with its oil lines down to the servomotor."""
    kit = Indoor(g, f"Giriş vanası {n}", (0.0, 0.0), 0.0, ground=BASEMENT, extras={"assembly": f"unit-{n}"})
    kit.path = [f"Ünite {n}", "Giriş vanası"]

    def part(key, name, info, explode=(0.0, 0.0, 0.0)):
        return kit.group(
            f"{key}-{n}",
            {
                "equipmentId": f"turbine-{n}",
                "part": name,
                "assembly": f"unit-{n}",
                "info": info,
                "explode": list(explode),
            },
        )

    eq = part(
        "valve",
        "Küresel giriş vanası (MIV)",
        "Türbini cebri borudan ayıran küresel vana: iki yarım gövde cıvatalı, döner küre iki muylu üzerinde.",
    )
    cover = part(
        "valve-cover",
        "Vana bakım kapağı ve yatak kapakları",
        "Gövde üstündeki cıvatalı bakım kapağı (sızdırmazlık halkalarına erişim) ve muylu yataklarının kapakları.",
        explode=(0.0, 1.3, 0.0),
    )
    servo = part(
        "valve-servo",
        "Vana servomotoru ve ağırlıklı kol",
        "Yağ basıncıyla açan servomotor; basınç kesilince ağırlıklı kol vanayı kapatır. Konum şalter kutusu kolun ucunda.",
        explode=(1.1, 0.0, 0.0),
    )
    bypass = part(
        "valve-bypass",
        "Bypass (dolum) hattı",
        "Vana açılmadan önce salyangozu doldurup basıncı eşitleyen küçük hat: el vanası ve motorlu dolum vanası.",
        explode=(0.0, 0.9, 0.0),
    )
    hpu = part(
        "valve-hpu",
        "Vana hidrolik ünitesi",
        "Vana servomotorunu süren yağ ünitesi: tank, iki motor pompa, akümülatör, valf bloğu ve manometreler.",
        explode=(0.0, 0.0, -1.2),
    )
    r, y0, bv = diameter / 2, AXIS, 5.0
    rb = r + 0.42  # body
    v = dict(sides=36, group=eq, **PIPE)
    # Inlet pipe through the wall, the body halves with their bolted joint flanges, outlet side.
    kit.cylinder((ux, y0, wall + 0.4), (ux, y0, bv + 1.3), r, **v)
    for b in (wall - 0.08, bv + 1.32, bv - 1.32, bv - 1.8):
        kit.cylinder((ux, y0, b - 0.06), (ux, y0, b + 0.06), r + 0.16, **v)
        for s in (-1, 1):
            _bolts(kit, (ux, y0, b + s * 0.06), (0, 0, s), r + 0.09, 20, size=0.025, length=0.035, group=eq)
    kit.cylinder((ux, y0, bv + 1.26), (ux, y0, bv + 0.6), r + 0.2, radius1=rb, **v)
    kit.cylinder((ux, y0, bv + 0.6), (ux, y0, bv - 0.6), rb, **v)
    kit.cylinder((ux, y0, bv - 0.6), (ux, y0, bv - 1.26), rb, radius1=r + 0.2, **v)
    for b in (bv + 0.1, bv - 0.1):  # the body's split joint
        kit.cylinder((ux, y0, b - 0.05), (ux, y0, b + 0.05), rb + 0.1, sides=36, group=eq, **PIPE)
    for s in (-1, 1):
        _bolts(kit, (ux, y0, bv + s * 0.15), (0, 0, s), rb + 0.03, 28, size=0.03, length=0.05, group=eq)
    kit.cylinder(
        (ux, y0, bv - 1.38), (ux, y0, bv - 1.74), r + 0.07, sides=36, group=eq, **STEEL
    )  # dismantling joint
    for k in range(10):  # its tie rods
        a = 2 * math.pi * (k + 0.5) / 10
        p = np.array([ux + (r + 0.12) * math.cos(a), y0 + (r + 0.12) * math.sin(a), 0.0])
        kit.cylinder(p + (0, 0, bv - 1.86), p + (0, 0, bv - 1.26), 0.018, sides=6, group=eq, **STAINLESS)
    kit.cylinder((ux, y0, bv - 1.86), (ux, y0, 2.3), r, **v)
    # Trunnions in their bearing housings on concrete pedestals; saddles under the pipes.
    kit.cylinder((ux - r - 0.95, y0, bv), (ux + r + 0.95, y0, bv), 0.3, sides=20, group=eq, **PIPE)
    for side in (-1, 1):
        a = ux + side * (r + 0.6)
        kit.cylinder((a - 0.15, y0, bv), (a + 0.15, y0, bv), 0.42, sides=20, group=eq, **STEEL)
        kit.block(
            (a, (BASEMENT + y0 - 0.3) / 2, bv), (0.6, y0 - 0.3 - BASEMENT, 0.9), chamfer=0.03, **CONCRETE
        )
        # Bearing cover: bolted disc on the housing's outer face.
        face = np.array([a + side * 0.15, y0, bv])
        kit.cylinder(face, face + (side * 0.05, 0, 0), 0.36, sides=24, group=cover, **PIPE)
        _bolts(kit, face + (side * 0.05, 0, 0), (side, 0, 0), 0.3, 10, size=0.022, length=0.03, group=cover)
        kit.cylinder(
            face + (side * 0.05, 0, 0), face + (side * 0.09, 0, 0), 0.08, sides=12, group=cover, **YELLOW
        )  # grease nipple cap
    for b in (wall - 0.5, 2.9):
        kit.block(
            (ux, (BASEMENT + y0 - r + 0.15) / 2, b), (2 * r + 0.3, y0 - r + 0.15 - BASEMENT, 0.5), **CONCRETE
        )
    # Inspection cover on the crown of the body: flanged nozzle, blind cover, bolts, lifting eye.
    crown = np.array([ux, y0 + rb - 0.05, bv - 0.25])
    kit.cylinder(crown, crown + (0, 0.22, 0), 0.3, sides=28, group=cover, **PIPE)
    kit.cylinder(crown + (0, 0.22, 0), crown + (0, 0.3, 0), 0.4, sides=28, group=cover, **PIPE)
    _bolts(kit, crown + (0, 0.3, 0), (0, 1, 0), 0.34, 16, size=0.025, length=0.04, group=cover)
    eye = crown + (0, 0.42, 0)
    kit.tube(
        [
            eye + (-0.07, -0.08, 0),
            eye + (-0.07, 0.0, 0),
            eye + (0, 0.06, 0),
            eye + (0.07, 0.0, 0),
            eye + (0.07, -0.08, 0),
        ],
        0.018,
        sides=8,
        group=cover,
        **YELLOW,
    )
    # Drain under the body, air valve on the inlet pipe.
    _gate_valve(kit, (ux, y0 - rb - 0.25, bv + 0.35), (0, 1, 0), 0.05, group=eq, up=(1, 0, 0))
    kit.cylinder(
        (ux, y0 - rb + 0.02, bv + 0.35), (ux, y0 - rb - 0.15, bv + 0.35), 0.05, sides=12, group=eq, **PIPE
    )
    kit.cylinder(
        (ux, y0 + r - 0.02, wall - 0.8), (ux, y0 + r + 0.25, wall - 0.8), 0.04, sides=10, group=eq, **PIPE
    )
    kit.cylinder(
        (ux, y0 + r + 0.25, wall - 0.8), (ux, y0 + r + 0.45, wall - 0.8), 0.09, sides=14, group=eq, **YELLOW
    )
    # Lever, counterweight and the hydraulic servomotor on the +a side.
    la = ux + r + 0.9
    tip = np.array([la, y0 + 1.35, bv - 0.55])
    kit.beam((la, y0, bv), tip, 0.14, 0.32, up=(1.0, 0.0, 0.0), group=servo, **DARK)
    kit.block(tip, (0.42, 0.5, 0.6), chamfer=0.03, group=servo, **DARK)
    kit.cylinder((la - 0.08, y0, bv), (la + 0.12, y0, bv), 0.24, sides=20, group=servo, **DARK)  # lever hub
    foot = np.array([la, BASEMENT + 0.35, bv + 1.7])
    joint = np.array([la, y0 + 0.65, bv - 0.25])
    rod_start = foot + 0.62 * (joint - foot)
    kit.block((la, BASEMENT + 0.15, bv + 1.7), (0.4, 0.3, 0.5), chamfer=0.02, group=servo, **STEEL)
    kit.cylinder(foot, rod_start, 0.13, sides=16, group=servo, **GOVERNOR)
    for f in (0.04, 0.96):  # cylinder end caps
        q = foot + f * (rod_start - foot)
        kit.cylinder(
            q - 0.03 * _unit(rod_start - foot),
            q + 0.03 * _unit(rod_start - foot),
            0.16,
            sides=16,
            group=servo,
            **GOVERNOR,
        )
    kit.cylinder(rod_start, joint, 0.05, sides=12, group=servo, **STAINLESS)
    switch = np.array([la + 0.32, y0 + 0.35, bv + 0.4])  # position switch box with its indicator
    kit.block(switch, (0.12, 0.3, 0.24), chamfer=0.015, group=servo, **CABINET)
    kit.cylinder(
        switch + (0.06, 0.06, 0), switch + (0.09, 0.06, 0), 0.05, sides=14, material="gauge", group=servo
    )
    kit.beam(switch - (0.06, 0, 0), (la + 0.12, y0, bv), 0.03, 0.03, group=servo, **STEEL)
    # Bypass over the body: hand isolating valve and the motorised filling valve.
    by = [
        (ux - 0.55, y0 + r * 0.8, bv + 1.75),
        (ux - 0.55, y0 + rb + 0.55, bv + 1.75),
        (ux - 0.55, y0 + rb + 0.55, bv - 1.95),
        (ux - 0.55, y0 + r * 0.8, bv - 1.95),
    ]
    _pipe(kit, by, 0.07, PIPE, group=bypass)
    _gate_valve(kit, (ux - 0.55, y0 + rb + 0.55, bv + 0.85), (0, 0, 1), 0.07, group=bypass)
    mv = np.array([ux - 0.55, y0 + rb + 0.55, bv - 0.9])
    _gate_valve(kit, mv, (0, 0, 1), 0.07, group=bypass, up=(0, 1, 0))
    kit.block(mv + (0, 0.45, 0), (0.2, 0.22, 0.26), chamfer=0.02, group=bypass, **MOTOR)  # actuator
    # Hydraulic power unit on the generator floor beside the pit, oil lines down to the servomotor.
    ha, hb = ux + 3.3, 5.9
    kit.block((ha, 0.04, hb), (1.3, 0.08, 0.9), chamfer=0.01, group=hpu, **SKID)
    kit.block((ha, 0.43, hb), (1.2, 0.7, 0.8), chamfer=0.03, group=hpu, **GOVERNOR)  # tank
    kit.block((ha, 0.8, hb), (1.24, 0.04, 0.84), chamfer=0.01, group=hpu, **DARK)
    kit.cylinder(
        (ha + 0.45, 0.82, hb + 0.25), (ha + 0.45, 0.92, hb + 0.25), 0.05, sides=12, group=hpu, **YELLOW
    )  # filler
    kit.block(
        (ha - 0.6, 0.45, hb - 0.405), (0.04, 0.4, 0.02), chamfer=0.0, group=hpu, material="glass"
    )  # level glass
    for z in (-0.2, 0.2):  # two vertical motor pumps on the tank lid
        c = np.array([ha - 0.25, 0.82, hb + z])
        kit.cylinder(c, c + (0, 0.14, 0), 0.09, sides=14, group=hpu, **MOTOR)
        kit.cylinder(c + (0, 0.14, 0), c + (0, 0.48, 0), 0.12, sides=18, group=hpu, **MOTOR)
        kit.cylinder(c + (0, 0.48, 0), c + (0, 0.54, 0), 0.1, radius1=0.12, sides=18, group=hpu, **MOTOR)
    acc = np.array([ha + 0.45, 0.82, hb - 0.15])  # bladder accumulator
    kit.cylinder(acc, acc + (0, 0.7, 0), 0.11, sides=18, group=hpu, **RED)
    kit.cylinder(acc + (0, 0.7, 0), acc + (0, 0.78, 0), 0.11, radius1=0.04, sides=18, group=hpu, **RED)
    block = np.array([ha + 0.1, 0.94, hb + 0.15])  # valve manifold with its solenoid valves
    kit.block(block, (0.32, 0.18, 0.22), chamfer=0.01, group=hpu, **STEEL)
    for k in range(3):
        kit.block(block + (-0.1 + 0.1 * k, 0.15, 0), (0.06, 0.12, 0.12), chamfer=0.01, group=hpu, **DARK)
    gauge = block + (0, 0.05, -0.12)
    kit.cylinder(gauge, gauge + (0, 0, -0.04), 0.045, sides=14, material="gauge", group=hpu)
    for k, dz in enumerate((-0.12, 0.12)):  # pressure and return lines down the pit edge
        z = hb + 0.62 + dz
        line = [
            (ha - 0.55, 0.62, hb + 0.3 + dz),
            (ha - 0.55, 0.62, z),
            (ux + 2.32, 0.62, z),
            (ux + 2.32, BASEMENT + 0.55, z),
            (la + 0.25, BASEMENT + 0.55, z),
            (la + 0.25, BASEMENT + 0.55, bv + 1.7 + 0.1 * (2 * k - 1)),
            (la + 0.05, BASEMENT + 0.45, bv + 1.7 + 0.1 * (2 * k - 1)),
        ]
        _pipe(kit, line, 0.022, OIL_PIPE, group=hpu)
    kit.emit()


def _gauge(kit, at, normal, r=0.06, angle=1.2, group="") -> None:
    """A pressure gauge: steel case, white dial, black needle; `normal` is the face direction."""
    c, d = np.asarray(at, float), _unit(normal)
    e1, e2 = _across(d)
    kit.cylinder(c - 0.03 * d, c, r + 0.008, sides=18, group=group, **STAINLESS)
    kit.cylinder(c, c + 0.004 * d, r, sides=18, material="gauge", group=group)
    tip = c + 0.006 * d + 0.8 * r * (math.cos(angle) * e1 + math.sin(angle) * e2)
    kit.cylinder(c + 0.006 * d, tip, 0.003, sides=4, group=group, **DARK)


def _ball_valve(kit, at, along, r, lever=(0.0, 0.0, 1.0), group="", handle=None) -> None:
    """A ball valve on a line along `along`: body, stem and a flat lever (red or yellow)."""
    c, d = np.asarray(at, float), _unit(along)
    kit.cylinder(c - 2.2 * r * d, c + 2.2 * r * d, 1.5 * r, sides=10, group=group, **STEEL)
    stem = c + UP * 2.0 * r
    kit.cylinder(c, stem, 0.35 * r, sides=8, group=group, **STAINLESS)
    end = stem + np.asarray(lever, float) * (6.0 * r + 0.06)
    kit.beam(stem, end, 0.02, 0.008, group=group, **(handle or RED))


def governor(g: Gltf, a: float, b: float, n: int, rated_mw: float = 5.0) -> None:
    """The governor station of unit `n` beside the generator, as the operator meets it: the oil
    pressure unit in its drip tray (sump tank with level glass, thermometer and breather, two
    vertical motor pumps on the lid, duplex pressure filter, valve block with solenoid and
    proportional valves, gauge board), two bladder accumulators, the water-cooled oil cooler, a
    hand pump, the opening and closing lines to the guide-vane servomotors under the floor, and
    the digital governor cabinet with its live HMI. Sizes of a small Francis unit (ASSUMPTION)."""
    kit = Indoor(
        g, f"Regülatör yağ ünitesi {n}", (0.0, 0.0), 0.0, ground=-100.0, extras={"assembly": f"unit-{n}"}
    )
    kit.path = [f"Ünite {n}", "Hız regülatörü"]
    eq = kit.group(
        f"governor-{n}",
        {
            "equipmentId": f"turbine-{n}",
            "part": "Hız regülatörü yağ ünitesi",
            "assembly": f"unit-{n}",
            "info": "Basınçlı yağ tankı, iki motor pompa, filtre, valf bloğu ve akümülatörler; ayar kanadı servomotorlarını sürer.",
        },
    )
    tur, gen = f"turbine-{n}", f"generator-{n}"
    hmi = kit.group(
        f"governor-hmi-{n}",
        {
            "equipmentId": tur,
            "part": "Dijital hız regülatörü panosu",
            "assembly": f"unit-{n}",
            "bind": {
                "effect": "display",
                "flip": True,
                "title": f"REGÜLATÖR {n}",
                "state": [gen, "unit_state"],
                "bar": [tur, "guide_vane_opening", 100.0],
                "rows": [
                    [tur, "guide_vane_opening", "Ayar kanadı", "%", 1],
                    [tur, "flow", "Debi", "m³/s", 2],
                    [tur, "net_head", "Net düşü", "m", 1],
                    [gen, "active_power", "Aktif güç", "MW", 2],
                ],
                "trend": [gen, "active_power", 0.0, rated_mw, "Güç", "MW"],
            },
        },
    )
    running = kit.group(
        f"governor-run-{n}",
        {"equipmentId": gen, "bind": {"signal": "unit_state", "effect": "opacity", "full": 2.0}},
    )
    ta, tb, th, foot = 1.9, 1.1, 0.85, 0.1  # sump tank
    lid = foot + th
    front = b - tb / 2  # the face towards the aisle (-b)

    # Drip tray with a lip, the tank on its feet, lid flange and bolts.
    ca = a + 0.2
    kit.block((ca, 0.015, b), (2.6, 0.03, 1.6), chamfer=0.0, **GALVANISED)
    for s in (-1, 1):
        kit.block((ca, 0.07, b + s * 0.79), (2.6, 0.12, 0.02), chamfer=0.0, **GALVANISED)
        kit.block((ca + s * 1.29, 0.07, b), (0.02, 0.12, 1.6), chamfer=0.0, **GALVANISED)
    for sa in (-1, 1):
        for sb in (-1, 1):
            kit.block((a + sa * 0.8, 0.065, b + sb * 0.4), (0.12, 0.07, 0.12), chamfer=0.0, **DARK)
    kit.block((a, foot + th / 2, b), (ta, th, tb), chamfer=0.02, group=eq, **GOVERNOR)
    kit.block((a, lid + 0.015, b), (ta + 0.06, 0.03, tb + 0.06), chamfer=0.005, group=eq, **GOVERNOR)
    for k in range(9):
        for s in (-1, 1):
            p = (a - ta / 2 + 0.1 + k * (ta - 0.2) / 8, lid + 0.03, b + s * (tb / 2 + 0.005))
            kit.cylinder(p, (p[0], p[1] + 0.02, p[2]), 0.011, sides=6, **STEEL)
    # Inspection cover, breather, filler cap and lifting lugs on the lid.
    kit.cylinder(
        (a - 0.6, lid + 0.03, b + 0.25), (a - 0.6, lid + 0.05, b + 0.25), 0.2, sides=24, group=eq, **GOVERNOR
    )
    _bolts(kit, (a - 0.6, lid + 0.05, b + 0.25), UP, 0.17, 8, size=0.012, length=0.015)
    kit.cylinder((a - 0.82, lid + 0.03, b - 0.3), (a - 0.82, lid + 0.18, b - 0.3), 0.025, sides=10, **STEEL)
    kit.cylinder((a - 0.82, lid + 0.18, b - 0.3), (a - 0.82, lid + 0.3, b - 0.3), 0.06, sides=14, **DARK)
    for sa in (-1, 1):
        kit.block((a + sa * 0.88, lid + 0.08, b), (0.03, 0.1, 0.1), chamfer=0.005, **GOVERNOR)

    # Aisle face: level glass with min / max marks, thermometer, heater box, drain valve, nameplate, sign.
    kit.block((a - 0.62, foot + 0.45, front - 0.01), (0.09, 0.62, 0.02), chamfer=0.003, **DARK)
    kit.cylinder(
        (a - 0.62, foot + 0.16, front - 0.03),
        (a - 0.62, foot + 0.74, front - 0.03),
        0.017,
        sides=10,
        material="oil-glass",
    )
    kit.cylinder(
        (a - 0.62, foot + 0.15, front - 0.03),
        (a - 0.62, foot + 0.53, front - 0.03),
        0.014,
        sides=10,
        material="oil",
    )
    for y in (foot + 0.25, foot + 0.65):
        kit.block((a - 0.56, y, front - 0.025), (0.03, 0.008, 0.01), chamfer=0.0, material="lamp-red")
    _gauge(kit, (a - 0.3, foot + 0.6, front - 0.035), (0, 0, -1), r=0.055, angle=1.9)
    kit.block((a - 0.3, foot + 0.6, front - 0.012), (0.03, 0.03, 0.03), chamfer=0.0, **STAINLESS)
    kit.block((a + 0.2, foot + 0.38, front - 0.06), (0.22, 0.2, 0.12), chamfer=0.01, **CABINET)
    kit.block((a + 0.2, foot + 0.38, front - 0.123), (0.12, 0.03, 0.004), chamfer=0.0, material="gauge")
    kit.cylinder(
        (a + 0.2, foot + 0.25, front - 0.06), (a + 0.2, foot + 0.15, front - 0.06), 0.012, sides=6, **DARK
    )
    kit.cylinder(
        (a + 0.78, foot + 0.1, front), (a + 0.78, foot + 0.1, front - 0.12), 0.022, sides=10, **STEEL
    )
    _ball_valve(kit, (a + 0.78, foot + 0.1, front - 0.12), (0, 0, -1), 0.02, lever=(1, 0, 0))
    kit.block((a - 0.05, foot + 0.74, front - 0.004), (0.32, 0.12, 0.008), chamfer=0.0, material="gauge")
    for k in range(3):
        kit.block(
            (a - 0.05, foot + 0.765 - 0.025 * k, front - 0.009), (0.26, 0.008, 0.002), chamfer=0.0, **DARK
        )
    parts.warning_sign(kit, "b", front - 0.005, -1, a + 0.55, foot + 0.62, size=0.18)

    # Two vertical motor pumps on the lid: lantern, motor with fan cowl, terminal box, delivery
    # pipe with check valve up to the valve block.
    block_at = np.array([a + 0.45, lid + 0.55, b + 0.15])
    for k, pb in enumerate((b - 0.22, b + 0.28)):
        pa = a - 0.15
        kit.cylinder((pa, lid + 0.03, pb), (pa, lid + 0.06, pb), 0.17, sides=20, **DARK)
        kit.cylinder(
            (pa, lid + 0.06, pb), (pa, lid + 0.24, pb), 0.12, radius1=0.15, sides=16, group=eq, **GOVERNOR
        )
        kit.cylinder((pa, lid + 0.24, pb), (pa, lid + 0.27, pb), 0.17, sides=20, group=eq, **MOTOR)
        kit.cylinder((pa, lid + 0.27, pb), (pa, lid + 0.68, pb), 0.15, sides=20, group=eq, **MOTOR)
        for j in range(12):  # cooling fins
            t = 2 * math.pi * j / 12
            kit.block(
                (pa + 0.155 * math.cos(t), lid + 0.47, pb + 0.155 * math.sin(t)),
                (0.02, 0.36, 0.02),
                chamfer=0.0,
                group=eq,
                **MOTOR,
            )
        kit.cylinder(
            (pa, lid + 0.68, pb), (pa, lid + 0.82, pb), 0.155, radius1=0.13, sides=20, **DARK
        )  # fan cowl
        for j in range(6):
            y = lid + 0.72 + 0.016 * j
            kit.cylinder((pa, y, pb), (pa, y + 0.006, pb), 0.135, sides=18, **GALVANISED)
        kit.block(
            (pa, lid + 0.52, pb - 0.2 if k == 0 else pb + 0.2), (0.12, 0.12, 0.1), chamfer=0.01, **MOTOR
        )
        kit.block(
            (pa - 0.08, lid + 0.37, pb), (0.012, 0.06, 0.12), chamfer=0.0, material="gauge"
        )  # rating plate
        out = np.array([pa + 0.17, lid + 0.15, pb])
        _pipe(
            kit,
            [
                out,
                out + (0.15, 0, 0),
                (block_at[0] - 0.2, out[1], block_at[2] + (pb - b) * 0.4),
                (block_at[0] - 0.2, block_at[1] - 0.1, block_at[2] + (pb - b) * 0.4),
            ],
            0.022,
            STEEL,
        )
        kit.cylinder(out + (0.06, 0, 0), out + (0.13, 0, 0), 0.035, sides=10, **STEEL)  # check valve

    # Duplex pressure filter with the change-over lever and a red clogging indicator.
    fa, fb = a + 0.75, b - 0.35
    for s in (-0.09, 0.09):
        kit.cylinder((fa + s, lid + 0.08, fb), (fa + s, lid + 0.48, fb), 0.065, sides=16, **STEEL)
        kit.cylinder((fa + s, lid + 0.48, fb), (fa + s, lid + 0.52, fb), 0.07, sides=16, **DARK)
    kit.block((fa, lid + 0.56, fb), (0.32, 0.08, 0.12), chamfer=0.01, **STEEL)
    kit.beam((fa, lid + 0.61, fb), (fa, lid + 0.61, fb - 0.2), 0.025, 0.01, **RED)
    kit.cylinder((fa + 0.12, lid + 0.6, fb), (fa + 0.12, lid + 0.64, fb), 0.012, sides=8, material="lamp-red")

    # Valve block on a stand: solenoid valves with coils and plugs, proportional valve with its
    # electronics, pressure transmitter, relief valve.
    for s in (-1, 1):
        kit.block(
            (block_at[0] + s * 0.18, (lid + block_at[1]) / 2, block_at[2]),
            (0.05, block_at[1] - lid, 0.05),
            chamfer=0.0,
            **STEEL,
        )
    kit.block(tuple(block_at), (0.5, 0.18, 0.3), chamfer=0.01, group=eq, **STEEL)
    for k in range(3):
        x = block_at[0] - 0.16 + 0.16 * k
        top = block_at[1] + 0.09
        kit.block((x, top + 0.03, block_at[2]), (0.06, 0.06, 0.2), chamfer=0.005, **STEEL)
        for s in (-1, 1):
            kit.block(
                (x, top + 0.06, block_at[2] + s * 0.07), (0.07, 0.07, 0.07), chamfer=0.006, **DARK
            )  # coil
            kit.block(
                (x, top + 0.06, block_at[2] + s * 0.115),
                (0.05, 0.05, 0.03),
                chamfer=0.004,
                **RED if k == 0 else YELLOW,
            )  # plug
    pv = block_at + (0.0, -0.17, -0.17)
    kit.cylinder(pv + (-0.15, 0, 0), pv + (0.15, 0, 0), 0.04, sides=14, **STEEL)
    kit.cylinder(pv + (0.15, 0, 0), pv + (0.25, 0, 0), 0.045, sides=14, **DARK)
    kit.cylinder(
        block_at + (-0.25, 0.0, 0.0), block_at + (-0.32, 0.0, 0.0), 0.025, sides=10, **STAINLESS
    )  # transmitter
    kit.cylinder(block_at + (-0.32, 0.0, 0.0), block_at + (-0.38, 0.0, 0.0), 0.03, sides=10, **DARK)
    kit.cylinder(
        block_at + (0.18, 0.09, 0.1), block_at + (0.18, 0.22, 0.1), 0.025, sides=10, **YELLOW
    )  # relief

    # Gauge board on two posts at the aisle end: system, accumulator and pilot pressure, two
    # pressure switches and a lamp that shows the pumps running with the unit.
    ga, gb = a + 1.05, front - 0.05
    for s in (-1, 1):
        kit.block((ga + s * 0.32, 0.8, gb + 0.03), (0.05, 1.6, 0.05), chamfer=0.0, **STEEL)
    kit.block((ga, 1.45, gb + 0.03), (0.75, 0.42, 0.02), chamfer=0.005, **STEEL)
    for k, ang in enumerate((1.0, 1.25, 2.2)):
        _gauge(kit, (ga - 0.24 + 0.24 * k, 1.5, gb + 0.015), (0, 0, -1), r=0.075, angle=ang)
        kit.block(
            (ga - 0.24 + 0.24 * k, 1.33, gb + 0.016), (0.16, 0.035, 0.004), chamfer=0.0, material="gauge"
        )
    for k in range(2):
        kit.block((ga - 0.12 + 0.24 * k, 1.04, gb + 0.01), (0.07, 0.12, 0.06), chamfer=0.006, **DARK)
    kit.cylinder(
        (ga + 0.3, 1.2, gb + 0.02),
        (ga + 0.3, 1.2, gb - 0.01),
        0.025,
        sides=12,
        material="lamp-green",
        group=running,
    )
    _pipe(
        kit,
        [(ga - 0.24, 1.5, gb + 0.05), (ga - 0.24, 1.5, b + 0.1), block_at + (0.25, 0, 0)],
        0.008,
        STAINLESS,
    )

    # Bladder accumulators beside the tank, clamped to a frame, with safety blocks and gas valves.
    for ab in (b - 0.25, b + 0.3):
        aa = a + ta / 2 + 0.38
        kit.cylinder((aa, 0.12, ab), (aa, 0.3, ab), 0.08, sides=12, **STEEL)
        kit.block((aa, 0.21, ab), (0.18, 0.14, 0.16), chamfer=0.01, **STEEL)  # safety block
        kit.beam((aa, 0.25, ab - 0.08), (aa, 0.25, ab - 0.22), 0.02, 0.008, **RED)
        kit.cylinder((aa, 0.3, ab), (aa, 0.42, ab), 0.13, radius1=0.2, sides=24, group=eq, **GOVERNOR)
        kit.cylinder((aa, 0.42, ab), (aa, 1.62, ab), 0.2, sides=24, group=eq, **GOVERNOR)
        kit.cylinder((aa, 1.62, ab), (aa, 1.76, ab), 0.2, radius1=0.08, sides=24, group=eq, **GOVERNOR)
        kit.cylinder((aa, 1.76, ab), (aa, 1.84, ab), 0.03, sides=10, **STAINLESS)
        kit.cylinder((aa, 1.84, ab), (aa, 1.88, ab), 0.035, sides=10, **DARK)
        for y in (0.7, 1.4):
            kit.cylinder((aa, y, ab), (aa, y + 0.05, ab), 0.212, sides=24, caps=False, **GALVANISED)
        parts.warning_sign(kit, "b", ab - 0.205, -1, aa, 1.15, size=0.14)
        _pipe(
            kit,
            [(aa, 0.21, ab), (aa - 0.3, 0.21, ab), (aa - 0.3, lid + 0.4, ab), block_at + (0.25, -0.05, 0)],
            0.018,
            STEEL,
        )
    aa = a + ta / 2 + 0.38
    for s in (-1, 1):
        kit.block((aa + 0.26, 0.95, b + s * 0.55), (0.06, 1.9, 0.06), chamfer=0.0, **STEEL)
    for y in (0.72, 1.42):
        kit.block((aa + 0.26, y, b + 0.02), (0.05, 0.06, 1.16), chamfer=0.0, **STEEL)

    # Plate oil cooler at the far end with its cooling water (green) and oil lines (brown).
    oa, ob = a - 0.3, b + tb / 2 + 0.22
    kit.block((oa, 0.55, ob), (0.5, 0.6, 0.22), chamfer=0.01, **STEEL)
    for k in range(14):
        kit.block((oa - 0.2 + k * 0.03, 0.55, ob), (0.012, 0.52, 0.24), chamfer=0.0, **STAINLESS)
    for k, y in enumerate((0.75, 0.35)):
        x = oa - 0.2 + 0.14 * k
        _pipe(kit, [(x, y, ob + 0.11), (x, y, ob + 0.3), (x, -0.2, ob + 0.3)], 0.03, WATER_PIPE)
    for y in (0.75, 0.35):
        _pipe(kit, [(oa + 0.2, y, ob - 0.11), (oa + 0.2, y, b + tb / 2 - 0.01)], 0.025, OIL_PIPE)

    # Hand pump with its lever for stroking the guide vanes with the unit dead.
    hp = np.array([a - ta / 2 - 0.15, 0.0, b - 0.15])
    kit.block(tuple(hp + (0, 0.35, 0)), (0.14, 0.7, 0.14), chamfer=0.01, **GOVERNOR)
    kit.cylinder(hp + (0, 0.7, 0), hp + (0, 0.78, 0), 0.05, sides=12, **STEEL)
    kit.beam(hp + (0, 0.78, 0), hp + (-0.05, 1.05, -0.45), 0.025, 0.025, **RED)
    _pipe(kit, [hp + (0.07, 0.5, 0), hp + (0.15, 0.5, 0)], 0.015, STEEL)

    # Opening and closing lines to the servomotors: down from the valve block into the floor,
    # each with a flanged joint and an isolating valve.
    for k, s in enumerate((-0.07, 0.07)):
        p0 = block_at + (0.25, -0.05, 0.1 + s)
        pts = [
            p0,
            p0 + (0.15, 0, 0),
            (p0[0] + 0.15, 0.6, b + tb / 2 + 0.12 + s),
            (a + ta / 2 + 0.1, 0.6, b + tb / 2 + 0.12 + s),
            (a + ta / 2 + 0.1, -0.2, b + tb / 2 + 0.12 + s),
        ]
        _pipe(kit, pts, 0.03, OIL_PIPE, flanges=(3,))
        _ball_valve(
            kit,
            (a + ta / 2 + 0.1, 0.35, b + tb / 2 + 0.12 + s),
            (0, 1, 0),
            0.03,
            lever=(0, 0, 1 if k else -1),
            handle=YELLOW,
        )
    kit.block(
        (a + ta / 2 + 0.1, 0.01, b + tb / 2 + 0.12), (0.4, 0.02, 0.4), chamfer=0.0, **TREAD
    )  # floor sleeve plate

    # Floor marking round the station.
    x0, x1, z0, z1 = a - ta / 2 - 0.5, a + ta / 2 + 0.85, b - tb / 2 - 0.45, b + tb / 2 + 0.55
    for z in (z0, z1):
        kit.block(((x0 + x1) / 2, 0.003, z), (x1 - x0, 0.006, 0.08), chamfer=0.0, **YELLOW)
    for x in (x0, x1):
        kit.block((x, 0.003, (z0 + z1) / 2), (0.08, 0.006, z1 - z0), chamfer=0.0, **YELLOW)

    # Digital governor cabinet at the other end of the tank, facing the aisle: live HMI, mode
    # selector, raise / lower buttons, emergency stop, lamps, a conduit to the valve block.
    cw, cd, ch = 0.8, 0.6, 2.0
    cx, cz = a - ta / 2 - 0.95, b - 0.05
    cf = cz - cd / 2  # front face (-b)
    kit.block((cx, 0.05, cz), (cw, 0.1, cd), chamfer=0.0, **DARK)
    kit.block((cx, 0.1 + ch / 2, cz), (cw, ch, cd), chamfer=0.008, **CABINET)
    kit.block((cx, 0.1 + ch + 0.05, cz), (cw, 0.1, cd), chamfer=0.01, **DARK)
    kit.block((cx, 1.5, cf - 0.006), (0.56, 0.42, 0.012), chamfer=0.0, **DARK)
    kit.block((cx, 1.5, cf - 0.013), (0.5, 0.36, 0.004), chamfer=0.0, material="screen", group=hmi)
    kit.block((cx, 1.95, cf - 0.004), (0.36, 0.06, 0.008), chamfer=0.0, material="gauge")
    kit.block((cx - 0.15, 1.2, cf - 0.02), (0.1, 0.1, 0.04), chamfer=0.005, **YELLOW)  # e-stop collar
    kit.cylinder((cx - 0.15, 1.2, cf - 0.04), (cx - 0.15, 1.2, cf - 0.08), 0.035, sides=14, **RED)
    for x, mat in ((0.03, "led-green"), (0.13, "led-red")):  # raise / lower
        kit.cylinder((cx + x, 1.2, cf), (cx + x, 1.2, cf - 0.025), 0.022, sides=12, **DARK)
        kit.cylinder((cx + x, 1.2, cf - 0.025), (cx + x, 1.2, cf - 0.035), 0.018, sides=12, material=mat)
    kit.cylinder((cx + 0.26, 1.2, cf), (cx + 0.26, 1.2, cf - 0.02), 0.03, sides=14, **DARK)  # auto / manual
    kit.block((cx + 0.26, 1.2, cf - 0.03), (0.012, 0.05, 0.02), chamfer=0.0, **STAINLESS)
    for i, (mat, kw) in enumerate(
        (("lamp-green", dict(group=running)), ("lamp-amber", {}), ("lamp-red", {}))
    ):
        x = cx - 0.2 + 0.2 * i
        kit.cylinder((x, 1.02, cf), (x, 1.02, cf - 0.03), 0.026, sides=12, material=mat, **kw)
    kit.block((cx + cw / 2 - 0.1, 0.95, cf - 0.02), (0.03, 0.16, 0.03), chamfer=0.004, **DARK)  # handle
    for y in (0.3, 0.55):
        kit.block((cx, y, cf - 0.005), (0.5, 0.15, 0.01), chamfer=0.0, **DARK)  # louvres
    kit.block((cx, 1.68, cf - 0.004), (0.2, 0.03, 0.004), chamfer=0.0, material="led-green")  # speed OK strip
    _pipe(
        kit,
        [
            (cx + 0.2, 0.1 + ch + 0.1, cz),
            (cx + 0.2, 1.75, cz),
            (a - 0.15, 1.75, cz),
            (a - 0.15, lid + 0.85, b - 0.22),
        ],
        0.02,
        GALVANISED,
    )
    kit.emit()


def auxiliaries(g: Gltf, L: float, W: float, units_at: list[float]) -> dict:
    """Station services on the generator floor (ASSUMPTION: a typical arrangement for a small
    two-unit plant): the cooling water skid between the valve pits on the uphill wall, its supply
    and return headers along that wall to each unit; the bearing oil (lubrication) unit with its
    oil cooler on the river wall; the compressed air station (brakes, seals) by the second unit's
    boards; the generator CO2 bottles at the gable. Returns label anchors (scene metres)."""
    wall = W / 2 - 0.3
    kit = Indoor(g, "Yardımcı sistemler", (0.0, 0.0), 0.0, ground=-100.0)

    def part(key, name, assembly, info, explode=(0.0, 0.0, 0.0), equipment=None):
        return kit.group(
            key,
            {
                "equipmentId": equipment or assembly,
                "part": name,
                "assembly": assembly,
                "info": info,
                "explode": list(explode),
            },
        )

    first, second = units_at[0], units_at[-1]
    labels = {}
    # -- cooling water: strainer, two pumps (duty/standby), plate heat exchanger ------------------
    ca0, ca1 = first + 4.3, second - 2.75  # between the valve pits
    cm = (ca0 + ca1) / 2
    pumps = part(
        "cw-pumps",
        "Soğutma suyu pompaları",
        "cooling-water",
        "İki pompa (biri yedek) jeneratör hava soğutucularına ve yatak yağı soğutucusuna su basar.",
        explode=(0.0, 0.0, -0.9),
    )
    strainer = part(
        "cw-strainer",
        "Dubleks süzgeç",
        "cooling-water",
        "Kuyruksuyundan alınan suyu süzer; bir sepet temizlenirken diğeri çalışır.",
        explode=(0.0, 0.9, 0.0),
    )
    phe = part(
        "cw-exchanger",
        "Plakalı ısı eşanjörü",
        "cooling-water",
        "Kapalı devre soğutma suyunu nehir suyuyla soğutur; plakalar sökülüp temizlenir.",
        explode=(0.0, 0.0, 0.9),
    )
    cw = part(
        "cw-pipes",
        "Soğutma suyu boruları ve vanaları",
        "cooling-water",
        "Gidiş ve dönüş kolektörleri duvar boyunca ünitelere iner; her inişte kesme vanası ve debimetre.",
    )
    kit.block((cm, 0.04, 5.15), (ca1 - ca0, 0.08, 3.4), chamfer=0.01, group=pumps, **SKID)
    outs = []
    for x in (cm - 0.55, cm + 0.55):
        outs.append(_pump(kit, (x, 0.08, 3.95), (0, 0, 1), size=1.0, group=pumps))
    # Duplex strainer: two baskets with domed covers, changeover lever.
    for dx in (-0.22, 0.22):
        c = np.array([cm - 0.6 + dx, 0.08, 5.6])
        kit.cylinder(c + (0, 0.1, 0), c + (0, 0.75, 0), 0.17, sides=20, group=strainer, **PIPE)
        kit.cylinder(c + (0, 0.75, 0), c + (0, 0.8, 0), 0.21, sides=20, group=strainer, **PIPE)
        kit.cylinder(c + (0, 0.8, 0), c + (0, 0.92, 0), 0.19, radius1=0.08, sides=20, group=strainer, **PIPE)
        kit.cylinder(c, c + (0, 0.1, 0), 0.12, sides=12, group=strainer, **STEEL)
        _bolts(kit, c + (0, 0.8, 0), (0, 1, 0), 0.19, 8, size=0.015, length=0.02, group=strainer)
    kit.cylinder((cm - 0.82, 0.45, 5.6), (cm - 0.38, 0.45, 5.6), 0.07, sides=12, group=strainer, **PIPE)
    kit.beam(
        (cm - 0.6, 0.98, 5.6), (cm - 0.6, 1.12, 5.95), 0.03, 0.03, group=strainer, **RED
    )  # changeover lever
    # Plate heat exchanger: fixed and pressure frame plates, plate pack, tie bars, nozzles.
    hx, hz = cm + 0.6, 5.9
    for z in (hz - 0.5, hz + 0.45):
        kit.block((hx, 0.85, z), (0.5, 1.5, 0.08), chamfer=0.01, group=phe, **MOTOR)
    for k in range(26):
        kit.block((hx, 0.82, hz - 0.43 + k * 0.03), (0.44, 1.3, 0.018), chamfer=0.0, group=phe, **STAINLESS)
    for dx, y in ((-0.28, 0.25), (0.28, 0.25), (-0.28, 1.45), (0.28, 1.45)):
        kit.cylinder((hx + dx, y, hz - 0.6), (hx + dx, y, hz + 0.75), 0.02, sides=8, group=phe, **STEEL)
    kit.block((hx, 1.62, hz + 0.1), (0.06, 0.06, 1.3), chamfer=0.0, group=phe, **STEEL)  # carrying bar
    kit.block((hx, 0.08, hz + 0.75), (0.1, 0.16, 0.1), chamfer=0.0, group=phe, **STEEL)  # support column
    nozzles = []
    for dx in (-0.14, 0.14):
        for y in (0.4, 1.3):
            q = np.array([hx + dx, y, hz - 0.54])
            kit.cylinder(q, q + (0, 0, -0.18), 0.06, sides=12, group=phe, **PIPE)
            kit.cylinder(q + (0, 0, -0.18), q + (0, 0, -0.22), 0.1, sides=14, group=phe, **PIPE)
            nozzles.append(q + (0, 0, -0.22))
    # Skid piping: strainer to the pumps' suctions, discharges to the exchanger.
    for k, x in enumerate((cm - 0.55, cm + 0.55)):
        _pipe(
            kit,
            [(cm - 0.6, 0.45, 5.4), (cm - 0.6, 0.45, 4.78), (x, 0.45, 4.78), (x, 0.42, 4.45)],
            0.06,
            PIPE,
            group=cw,
        )
        top = outs[k]
        y1 = top[1] + 0.5
        _pipe(
            kit,
            [
                top,
                (x, y1, top[2]),
                (x, y1, 4.9),
                (hx - 0.14, y1, 4.9),
                (hx - 0.14, 0.4, 4.9),
                tuple(nozzles[0]),
            ],
            0.055,
            PIPE,
            group=cw,
        )
        _gate_valve(kit, top + (0, 0.28, 0), (0, 1, 0), 0.055, group=cw, up=(0, 0, 1))
    _pipe(
        kit,
        [(cm - 0.6, 0.0, 6.9), (cm - 0.6, 0.12, 6.9), (cm - 0.6, 0.45, 6.6), (cm - 0.6, 0.45, 5.85)],
        0.07,
        PIPE,
        group=cw,
    )  # from the floor
    # Headers along the uphill wall at 2.5 m (supply) and 2.85 m (return), drops to each unit.
    hb, ya, yr = wall - 0.6, 2.5, 2.85  # clear of the wall columns
    a_lo, a_hi = first - 2.75, second + 2.75
    _pipe(
        kit,
        [
            tuple(nozzles[3]),
            (hx + 0.14, 1.3, 4.98),
            (hx + 0.14, ya, 4.98),
            (hx + 0.14, ya, hb),
            (a_lo, ya, hb),
        ],
        0.08,
        WATER_PIPE,
        group=cw,
    )
    _pipe(kit, [(hx + 0.14, ya, hb), (a_hi, ya, hb)], 0.08, WATER_PIPE, group=cw)
    _pipe(kit, [(a_lo, yr, hb), (a_hi, yr, hb)], 0.08, WATER_PIPE, group=cw)
    _pipe(
        kit,
        [tuple(nozzles[1]), (hx - 0.14, 1.3, 4.98), (hx - 0.14, yr, 4.98), (hx - 0.14, yr, hb)],
        0.07,
        WATER_PIPE,
        group=cw,
    )
    _pipe(
        kit, [tuple(nozzles[2]), (hx + 0.14, 0.4, 4.98), (hx + 0.14, 0.0, 4.98)], 0.06, WATER_PIPE, group=cw
    )
    _wall_brackets(kit, a_lo, a_hi, ya, wall, hb, group=cw)
    _wall_brackets(kit, a_lo, a_hi, yr, wall, hb, group=cw)
    for ux in units_at:
        for k, (y, a) in enumerate(((ya, ux - 2.75), (yr, ux + 2.65))):
            if a > ca0 - 0.3 and a < ca1 + 0.3:
                a = ca0 - 0.35 if k == 0 else ca1 + 0.35
            _pipe(kit, [(a, y, hb), (a, 0.0, hb)], 0.06, WATER_PIPE, group=cw)
            kit.cylinder((a, 0.0, hb), (a, 0.06, hb), 0.13, sides=16, group=cw, **STEEL)  # floor sleeve
            _butterfly(kit, (a, 1.35, hb), (0, 1, 0), 0.06, group=cw, body=WATER_PIPE)
            if k == 0:  # flow meter on the supply drop
                kit.cylinder((a, 0.75, hb), (a, 0.95, hb), 0.09, sides=14, group=cw, **STEEL)
                kit.block((a, 0.85, hb - 0.12), (0.12, 0.12, 0.08), chamfer=0.01, group=cw, **CABINET)
    labels["cooling-water"] = [cm, 2.1, 5.0]
    # -- bearing oil (lubrication) unit on the river wall between the board rows -----------------
    la0, la1 = first + 1.0, second - 2.9
    lm, lb, zb = (la0 + la1) / 2, -wall + 0.75, -wall + 0.6
    tank = part(
        "lo-tank",
        "Yağ tankı ve pompalar",
        "bearing-oil",
        "Yatak yağlama tankı: iki motor pompa (biri yedek), seviye göstergesi, havalandırma filtresi.",
        explode=(0.0, 0.0, 0.8),
    )
    filt = part(
        "lo-filter",
        "Dubleks yağ filtresi",
        "bearing-oil",
        "Yatağa giden yağı süzer; fark basıncı yükselince diğer filtreye geçilir.",
        explode=(0.0, 0.8, 0.0),
    )
    cooler = part(
        "lo-cooler",
        "Yağ soğutucusu",
        "bearing-oil",
        "Gövde-boru tipi soğutucu: yatak yağını soğutma suyuyla soğutur.",
        explode=(0.0, 0.7, 0.6),
    )
    oil = part(
        "lo-pipes",
        "Yağ boruları",
        "bearing-oil",
        "Basınç ve dönüş hatları duvar boyunca ünitelerin itme ve kılavuz yataklarına iner.",
    )
    tl = min(2.2, la1 - la0 - 1.6)
    t0 = la0 + 0.1
    kit.block((t0 + tl / 2, 0.5, lb), (tl, 0.9, 0.9), chamfer=0.03, group=tank, **GOVERNOR)
    kit.block((t0 + tl / 2, 0.97, lb), (tl + 0.04, 0.04, 0.94), chamfer=0.01, group=tank, **DARK)
    kit.block((t0 + 0.2, 0.5, lb + 0.455), (0.05, 0.6, 0.02), chamfer=0.0, group=tank, material="glass")
    kit.cylinder(
        (t0 + tl - 0.25, 0.99, lb - 0.25),
        (t0 + tl - 0.25, 1.25, lb - 0.25),
        0.07,
        sides=14,
        group=tank,
        **DARK,
    )  # breather
    for k in range(2):
        c = np.array([t0 + 0.5 + 0.55 * k, 0.99, lb])
        kit.cylinder(c, c + (0, 0.18, 0), 0.1, sides=14, group=tank, **MOTOR)
        kit.cylinder(c + (0, 0.18, 0), c + (0, 0.6, 0), 0.14, sides=18, group=tank, **MOTOR)
        kit.cylinder(c + (0, 0.6, 0), c + (0, 0.66, 0), 0.11, radius1=0.14, sides=18, group=tank, **MOTOR)
        kit.block(c + (0, 0.4, 0.17), (0.12, 0.12, 0.08), chamfer=0.01, group=tank, **MOTOR)
    fx = t0 + tl + 0.45
    for dz in (-0.18, 0.18):
        c = np.array([fx, 0.0, lb + dz])
        kit.cylinder(c + (0, 0.25, 0), c + (0, 0.95, 0), 0.13, sides=18, group=filt, **GOVERNOR)
        kit.cylinder(c + (0, 0.95, 0), c + (0, 1.02, 0), 0.16, sides=18, group=filt, **GOVERNOR)
        kit.cylinder(c, c + (0, 0.25, 0), 0.04, sides=8, group=filt, **STEEL)
    kit.cylinder((fx, 0.6, lb - 0.32), (fx, 0.6, lb + 0.32), 0.05, sides=10, group=filt, **OIL_PIPE)
    kit.block((fx, 1.12, lb), (0.14, 0.1, 0.1), chamfer=0.01, group=filt, **DARK)
    kit.cylinder((fx, 1.12, lb + 0.05), (fx, 1.12, lb + 0.09), 0.04, sides=12, material="gauge", group=filt)
    cx0, cx1 = fx + 0.35, la1 - 0.1
    kit.cylinder((cx0, 0.85, lb), (cx1, 0.85, lb), 0.17, sides=22, group=cooler, **WATER_PIPE)
    for x in (cx0, cx1):
        kit.cylinder((x - 0.04, 0.85, lb), (x + 0.04, 0.85, lb), 0.22, sides=22, group=cooler, **WATER_PIPE)
        kit.block((x, 0.36, lb), (0.08, 0.62, 0.3), chamfer=0.0, group=cooler, **STEEL)
    for x in (cx0 + 0.15, cx1 - 0.15):
        kit.cylinder((x, 1.02, lb), (x, 1.15, lb), 0.05, sides=10, group=cooler, **OIL_PIPE)
    for x in (cx0 + 0.3, cx1 - 0.3):
        kit.cylinder((x, 0.68, lb), (x, 0.4, lb + 0.0), 0.04, sides=10, group=cooler, **WATER_PIPE)
    _pipe(
        kit,
        [(t0 + 0.5, 1.65, lb), (t0 + 0.5, 1.75, lb), (fx, 1.75, lb), (fx, 1.12, lb)],
        0.035,
        OIL_PIPE,
        group=oil,
    )
    _pipe(
        kit,
        [(cx1 - 0.15, 1.15, lb), (cx1 - 0.15, 3.35, lb), (cx1 - 0.15, 3.35, zb)],
        0.04,
        OIL_PIPE,
        group=oil,
    )
    yo = 3.35  # over the boards, clear of the wall columns
    o_lo, o_hi = first + 0.05, second - 2.75
    _pipe(kit, [(o_lo, yo, zb), (o_hi + 0.25, yo, zb)], 0.04, OIL_PIPE, group=oil)
    _pipe(kit, [(o_lo + 0.25, yo + 0.25, zb), (o_hi + 0.25, yo + 0.25, zb)], 0.05, OIL_PIPE, group=oil)
    _pipe(kit, [(t0 + tl - 0.6, yo + 0.25, zb), (t0 + tl - 0.6, 0.99, lb)], 0.05, OIL_PIPE, group=oil)
    _wall_brackets(kit, o_lo, o_hi + 0.25, yo, -wall, zb, group=oil)
    for a in (o_lo, o_hi):  # pressure and return drops to each unit's bearings, under the floor
        for d in (0.0, 0.25):
            _pipe(kit, [(a + d, yo + d, zb), (a + d, 0.0, zb)], 0.035, OIL_PIPE, group=oil)
        kit.cylinder((a + 0.12, 0.0, zb), (a + 0.12, 0.06, zb), 0.2, sides=16, group=oil, **STEEL)
        _gate_valve(kit, (a, 1.5, zb), (0, 1, 0), 0.035, group=oil, up=(0, 0, 1))
    labels["bearing-oil"] = [lm, 2.1, lb]
    # -- compressed air station past the second unit's boards -----------------------------------
    aa = second + 2.9
    air = part(
        "air-station",
        "Basınçlı hava istasyonu",
        "compressed-air",
        "İki kompresör ve hava tankları: jeneratör frenleri, mil sızdırmazlığı ve bakım havası.",
        explode=(0.0, 0.0, 0.8),
    )
    receivers = part(
        "air-receivers",
        "Hava tankları",
        "compressed-air",
        "Frenleme için ayrılmış hava tankları; emniyet ventili ve manometreli.",
        explode=(0.0, 0.8, 0.0),
    )
    ab = -wall + 0.55
    for k in range(2):
        _receiver(kit, (aa + 0.25 + 0.75 * k, 0.0, ab), 0.28, 1.3, group=receivers)
    comp = np.array([aa + 0.6, 0.0, ab + 1.0])
    kit.block(
        comp + (0, 0.45, 0), (1.4, 0.9, 0.7), chamfer=0.04, group=air, **CABINET
    )  # packaged compressors
    for k in range(6):
        kit.block(
            comp + (-0.5 + 0.2 * k, 0.6, 0.355), (0.12, 0.3, 0.01), chamfer=0.0, group=air, **DARK
        )  # louvres
    kit.block(comp + (0.45, 0.72, 0.355), (0.24, 0.16, 0.01), chamfer=0.0, group=air, material="screen")
    _pipe(
        kit,
        [comp + (-0.5, 0.9, 0), comp + (-0.5, 1.6, 0), (aa + 0.25, 1.6, ab), (aa + 0.25, 1.98, ab)],
        0.03,
        AIR_PIPE,
        group=air,
    )
    drops = [o_lo + 0.6, second + 2.65]  # beside the oil drops and past the second unit's boards
    _pipe(
        kit,
        [(aa + 1.0, 1.98, ab), (aa + 1.0, 3.0, ab), (aa + 1.0, 3.0, zb), (drops[0], 3.0, zb)],
        0.03,
        AIR_PIPE,
        group=air,
    )
    for a in drops:
        _pipe(kit, [(a, 3.0, zb), (a, 0.0, zb)], 0.025, AIR_PIPE, group=air)
        _gate_valve(kit, (a, 1.55, zb), (0, 1, 0), 0.025, group=air, up=(0, 0, 1))
    labels["compressed-air"] = [aa + 0.6, 2.4, ab + 0.4]
    # -- generator CO2 bottles at the upstream gable ---------------------------------------------
    co2 = part(
        "co2",
        "Jeneratör CO2 söndürme tüpleri",
        "co2",
        "Jeneratör içindeki yangını boğan CO2 tüpleri: tartı rafı, kolektör ve boşaltma vanaları.",
    )
    ga, gb = -L / 2 + 0.55, -2.6
    kit.block((ga - 0.1, 1.0, gb), (0.06, 2.0, 2.4), chamfer=0.0, group=co2, **GALVANISED)
    for k in range(8):
        z = gb - 1.0 + k * 0.28
        kit.cylinder((ga + 0.12, 0.05, z), (ga + 0.12, 1.45, z), 0.12, sides=16, group=co2, **RED)
        kit.cylinder(
            (ga + 0.12, 1.45, z), (ga + 0.12, 1.55, z), 0.12, radius1=0.05, sides=16, group=co2, **RED
        )
        kit.cylinder((ga + 0.12, 1.55, z), (ga + 0.12, 1.66, z), 0.03, sides=8, group=co2, **STEEL)
    kit.cylinder((ga + 0.12, 1.75, gb - 1.15), (ga + 0.12, 1.75, gb + 1.15), 0.04, sides=10, group=co2, **RED)
    kit.block((ga - 0.05, 1.2, gb), (0.04, 0.05, 2.4), chamfer=0.0, group=co2, **GALVANISED)
    reach = first - 2.9  # beside the first generator's housing, down into it under the floor
    _pipe(
        kit,
        [
            (ga + 0.12, 1.75, gb + 1.15),
            (ga + 0.12, 3.6, gb + 1.15),
            (reach, 3.6, gb + 1.15),
            (reach, 0.0, gb + 1.15),
        ],
        0.04,
        RED,
        group=co2,
    )
    labels["co2"] = [ga + 0.3, 2.3, gb]
    kit.emit()
    return labels


def boards(g: Gltf, a0: float, n: int, wall: float, rated_mw: float) -> None:
    """A row of six control cabinets along the river wall: unit control board (live HMI screen,
    stack light, lamps, start/stop, emergency stop), protection relays, excitation (temperature
    screen), voltage regulator, motor control, charger. Screens carry `display` binds the viewer
    draws from live samples; status LEDs glow, the stack light's green follows the unit state."""
    kit = Indoor(g, f"Ünite {n} panoları", (0.0, 0.0), 0.0, ground=-100.0)
    gen, tur = f"generator-{n}", f"turbine-{n}"
    running = {"equipmentId": gen, "bind": {"signal": "unit_state", "effect": "opacity", "full": 2.0}}
    lamp = kit.group(f"board-lamp-{n}", running)
    stack = kit.group(f"board-stack-{n}", running)
    hmi = kit.group(
        f"board-hmi-{n}",
        {
            "equipmentId": gen,
            "bind": {
                "effect": "display",
                "title": f"ÜNİTE {n}",
                "state": [gen, "unit_state"],
                "bar": [gen, "active_power", rated_mw],
                "rows": [
                    [gen, "active_power", "Aktif güç", "MW", 2],
                    [tur, "guide_vane_opening", "Ayar kanadı", "%", 1],
                    [tur, "flow", "Debi", "m³/s", 2],
                    [tur, "net_head", "Net düşü", "m", 1],
                    [gen, "bearing_temperature", "Yatak sıcaklığı", "°C", 1],
                    [gen, "stator_temperature", "Stator sıcaklığı", "°C", 1],
                ],
            },
        },
    )
    temps = kit.group(
        f"board-temps-{n}",
        {
            "equipmentId": gen,
            "bind": {
                "effect": "display",
                "title": "UYARMA · SICAKLIK",
                "rows": [
                    [gen, "stator_temperature", "Stator", "°C", 1],
                    [gen, "bearing_temperature", "Yatak", "°C", 1],
                    [gen, "bearing_vibration", "Titreşim", "mm/s", 2],
                ],
            },
        },
    )
    w, d, h = 0.8, 0.6, 2.0
    back = -wall + 0.05
    bc = back + d / 2
    front = back + d
    count = 6
    kit.block((a0 + count * w / 2, 0.05, bc), (count * w, 0.1, d), chamfer=0.0, **DARK)
    kit.block((a0 + count * w / 2, 0.1 + h + 0.05, bc), (count * w, 0.1, d), chamfer=0.01, **DARK)

    def led(a, y, mat, r=0.009):
        kit.cylinder((a, y, front), (a, y, front + 0.012), r, sides=10, material=mat)

    def gauge(a, y, angle, r=0.07):
        kit.cylinder((a, y, front), (a, y, front + 0.012), r, sides=20, material="gauge")
        kit.cylinder((a, y, front + 0.012), (a, y, front + 0.016), r * 0.12, sides=8, **DARK)
        tip = (a + 0.8 * r * math.cos(angle), y + 0.8 * r * math.sin(angle), front + 0.015)
        kit.cylinder((a, y, front + 0.015), tip, 0.0025, sides=4, material="lamp-red")

    for k in range(count):
        a = a0 + (k + 0.5) * w
        kit.block((a, 0.1 + h / 2, bc), (w - 0.012, h, d), chamfer=0.008, **CABINET)
        kit.block((a + w / 2 - 0.1, 1.05, front + 0.02), (0.03, 0.16, 0.03), chamfer=0.004, **DARK)  # handle
        kit.block((a, 1.95, front + 0.004), (0.3, 0.06, 0.008), chamfer=0.0, material="gauge")  # tag
        led(a - 0.33, 1.95, "led-green")  # supply healthy
        if k == 0:  # unit control board
            kit.block((a, 1.47, front + 0.006), (0.62, 0.48, 0.012), chamfer=0.0, **DARK)
            kit.block(
                (a, 1.47, front + 0.013), (0.56, 0.42, 0.004), chamfer=0.0, material="screen", group=hmi
            )
            for x, mat in ((-0.15, "lamp-green"), (0.0, "lamp-amber"), (0.15, "lamp-red")):
                kw = dict(group=lamp) if mat == "lamp-green" else {}
                kit.cylinder(
                    (a + x, 1.15, front), (a + x, 1.15, front + 0.03), 0.028, sides=12, material=mat, **kw
                )
            # Start / stop push buttons, local-remote selector, emergency stop.
            for x, mat in ((-0.22, "led-green"), (-0.12, "led-red")):
                kit.cylinder((a + x, 0.98, front), (a + x, 0.98, front + 0.025), 0.024, sides=12, **DARK)
                kit.cylinder(
                    (a + x, 0.98, front + 0.025), (a + x, 0.98, front + 0.035), 0.02, sides=12, material=mat
                )
            kit.cylinder((a + 0.2, 0.98, front), (a + 0.2, 0.98, front + 0.02), 0.03, sides=14, **DARK)
            kit.block((a + 0.2, 0.98, front + 0.03), (0.012, 0.05, 0.02), chamfer=0.0, **STAINLESS)
            kit.block((a + 0.04, 0.98, front + 0.02), (0.14, 0.14, 0.04), chamfer=0.005, **YELLOW)
            kit.cylinder(
                (a + 0.04, 0.98, front + 0.04), (a + 0.04, 0.98, front + 0.08), 0.04, sides=14, **RED
            )
            # Stack light on the roof: green follows the unit, amber and red dark.
            top = 0.1 + h + 0.1
            kit.cylinder((a - 0.28, top, bc), (a - 0.28, top + 0.08, bc), 0.025, sides=12, **DARK)
            for i, (mat, kw) in enumerate(
                (("lamp-green", dict(group=stack)), ("lamp-amber", {}), ("lamp-red", {}))
            ):
                y0 = top + 0.08 + 0.075 * i
                kit.cylinder(
                    (a - 0.28, y0, bc), (a - 0.28, y0 + 0.07, bc), 0.035, sides=14, material=mat, **kw
                )
        elif k == 1:  # protection relays: each with a small display and status LEDs
            for row in range(3):
                for col in range(2):
                    p = (a - 0.15 + 0.3 * col, 1.65 - 0.3 * row, front + 0.01)
                    kit.block(p, (0.2, 0.22, 0.02), chamfer=0.004, **DARK)
                    kit.block(
                        (p[0], p[1] + 0.04, p[2] + 0.011), (0.12, 0.06, 0.002), chamfer=0.0, material="screen"
                    )
                    for i, mat in enumerate(("led-green", "led-green", "led-off", "led-off")):
                        led(p[0] - 0.06 + 0.04 * i, p[1] - 0.05, mat, r=0.007)
            kit.block((a, 0.55, front + 0.006), (0.5, 0.3, 0.01), chamfer=0.0, **DARK)  # test blocks
            for i in range(8):
                kit.block(
                    (a - 0.21 + 0.06 * i, 0.55, front + 0.02), (0.035, 0.2, 0.02), chamfer=0.003, **STAINLESS
                )
        elif k == 2:  # excitation: temperature screen, field meters, louvres
            kit.block((a, 1.55, front + 0.006), (0.4, 0.28, 0.012), chamfer=0.0, **DARK)
            kit.block(
                (a, 1.55, front + 0.013), (0.36, 0.24, 0.004), chamfer=0.0, material="screen", group=temps
            )
            gauge(a - 0.14, 1.2, math.radians(70))
            gauge(a + 0.14, 1.2, math.radians(110))
            kit.block((a, 0.35, front + 0.005), (0.5, 0.22, 0.01), chamfer=0.0, **DARK)
        elif k == 3:  # voltage regulator: meters, selector, LEDs, louvres
            gauge(a - 0.14, 1.55, math.radians(95), r=0.08)
            gauge(a + 0.14, 1.55, math.radians(60), r=0.08)
            for i, mat in enumerate(("led-green", "led-green", "led-amber", "led-off", "led-off")):
                led(a - 0.16 + 0.08 * i, 1.3, mat)
            kit.cylinder((a, 1.1, front), (a, 1.1, front + 0.02), 0.03, sides=14, **DARK)
            kit.block((a, 1.1, front + 0.03), (0.012, 0.05, 0.02), chamfer=0.0, **STAINLESS)
            for y in (0.35, 1.8):
                kit.block((a, y, front + 0.005), (0.5, 0.18, 0.01), chamfer=0.0, **DARK)
        elif k == 4:  # motor control centre: drawers with run / fault LEDs
            for row in range(6):
                y = 0.35 + 0.28 * row
                kit.block((a, y + 0.13, front + 0.003), (w - 0.04, 0.008, 0.006), chamfer=0.0, **DARK)
                kit.block((a + 0.25, y, front + 0.015), (0.08, 0.04, 0.03), chamfer=0.004, **DARK)
                led(a - 0.28, y + 0.03, "led-green" if row % 3 != 2 else "led-off")
                led(a - 0.24, y + 0.03, "led-amber" if row == 4 else "led-off")
        else:  # battery charger: display and meters
            kit.block((a, 1.55, front + 0.006), (0.2, 0.12, 0.012), chamfer=0.0, material="screen")
            gauge(a - 0.12, 1.25, math.radians(80), r=0.06)
            gauge(a + 0.12, 1.25, math.radians(100), r=0.06)
            for i, mat in enumerate(("led-green", "led-green", "led-off")):
                led(a - 0.06 + 0.06 * i, 1.05, mat)
            kit.block((a, 0.35, front + 0.005), (0.5, 0.22, 0.01), chamfer=0.0, **DARK)
    kit.emit()


def crane(g: Gltf, L: float, W: float, columns: list[float], ac: float, tb: float, hook: float) -> None:
    """Runway on concrete corbels at the crane band, double-girder bridge crane parked at `ac`,
    trolley at `tb` across the hall, the hook block lowered to `hook` (top of the block)."""
    kit = Indoor(g, "Köprülü vinç", (0.0, 0.0), 0.0, ground=-100.0)
    rail_b = W / 2 - 0.95
    for side in (-1, 1):
        b = side * rail_b
        for a in columns:
            kit.block((a, 6.55, side * (W / 2 - 0.75)), (0.5, 0.5, 0.9), chamfer=0.03, **CONCRETE)
        span = (columns[0] + 0.25, columns[-1] - 0.25)
        mid, length = (span[0] + span[1]) / 2, span[1] - span[0]
        kit.block((mid, 6.82, b), (length, 0.04, 0.32), chamfer=0.0, **STEEL)
        kit.block((mid, 7.06, b), (length, 0.44, 0.025), chamfer=0.0, **STEEL)
        kit.block((mid, 7.3, b), (length, 0.04, 0.32), chamfer=0.0, **STEEL)
        kit.block((mid, 7.36, b), (length, 0.08, 0.06), chamfer=0.005, **DARK)  # rail
    # Bridge: end carriages with wheels and buffers, two box girders, walkway.
    for side in (-1, 1):
        b = side * rail_b
        kit.block((ac, 7.82, b), (3.2, 0.55, 0.45), chamfer=0.02, **CRANE)
        for da in (-1.25, 1.25):
            kit.cylinder((ac + da, 7.6, b - 0.15), (ac + da, 7.6, b + 0.15), 0.2, sides=16, **DARK)
        for end in (-1, 1):
            kit.cylinder((ac + end * 1.6, 7.75, b), (ac + end * 1.85, 7.75, b), 0.11, sides=12, **RED)
            for k in range(3):  # hazard stripes on the carriage ends
                kit.block((ac + end * 1.601, 7.66 + 0.16 * k, b), (0.01, 0.07, 0.44), chamfer=0.0, **DARK)
    girder_b = rail_b + 0.2
    for da in (-0.8, 0.8):
        kit.block((ac + da, 8.25, 0), (0.45, 0.95, 2 * girder_b), chamfer=0.02, **CRANE)
        kit.block((ac + da, 8.76, 0), (0.08, 0.06, 2 * girder_b - 0.6), chamfer=0.005, **DARK)
    walk = ac + 0.8 + 0.225 + 0.4
    kit.block((walk, 7.82, 0), (0.8, 0.04, 2 * girder_b - 0.4), chamfer=0.0, **TREAD)
    for z in np.linspace(-girder_b + 0.6, girder_b - 0.6, 5):
        kit.block((walk, 7.75, z), (0.8, 0.1, 0.08), chamfer=0.0, **CRANE)
    parts.railing(
        kit, [(walk + 0.38, 7.84, -girder_b + 0.3), (walk + 0.38, 7.84, girder_b - 0.3)], style=YELLOW
    )
    # Trolley with hoist drum, gearbox, motor and its panel.
    kit.block((ac, 8.95, tb), (2.1, 0.3, 1.9), chamfer=0.02, **CRANE)
    da = -0.25
    kit.cylinder((ac + da, 9.45, tb - 0.6), (ac + da, 9.45, tb + 0.6), 0.32, sides=24, **STEEL)
    for z in (-0.66, 0.66):
        kit.block((ac + da, 9.4, tb + z), (0.85, 0.85, 0.1), chamfer=0.02, **CRANE)
    kit.block((ac + da, 9.4, tb + 0.95), (0.6, 0.65, 0.45), chamfer=0.03, **CRANE)
    kit.cylinder((ac + 0.55, 9.3, tb + 0.45), (ac + 0.55, 9.3, tb + 1.15), 0.2, sides=16, **GOVERNOR)
    kit.block((ac + 0.65, 9.4, tb - 0.75), (0.5, 0.6, 0.3), chamfer=0.02, **CABINET)
    # Ropes, hook block with sheaves, hook.
    for x in (-0.16, 0.16):
        for z in (-0.28, 0.28):
            kit.cylinder(
                (ac + da + x, hook + 0.55, tb + z), (ac + da + x, 9.15, tb + z), 0.012, sides=5, **DARK
            )
    kit.block((ac + da, hook + 0.25, tb), (0.3, 0.6, 0.8), chamfer=0.03, **CRANE)
    for z in (-0.2, 0.2):
        kit.cylinder(
            (ac + da - 0.17, hook + 0.42, tb + z),
            (ac + da + 0.17, hook + 0.42, tb + z),
            0.24,
            sides=20,
            **CRANE,
        )
    kit.cylinder((ac + da, hook - 0.05, tb), (ac + da, hook - 0.3, tb), 0.06, sides=10, **STEEL)
    outline = [
        (-0.05, 0.0),
        (0.05, 0.0),
        (0.05, -0.15),
        (0.16, -0.25),
        (0.2, -0.38),
        (0.15, -0.5),
        (0.02, -0.56),
        (-0.12, -0.52),
        (-0.2, -0.42),
        (-0.2, -0.32),
        (-0.12, -0.32),
        (-0.12, -0.4),
        (-0.04, -0.46),
        (0.07, -0.44),
        (0.11, -0.37),
        (0.08, -0.28),
        (-0.05, -0.17),
    ]
    kit.prism([(tb + p, hook - 0.3 + q) for p, q in outline], "a", ac + da - 0.04, 0.08, **STEEL)
    # Pendant control hanging from the girder.
    pa, pz = ac - 0.8, 2.6
    kit.cylinder((pa, 7.77, pz), (pa, 1.45, pz), 0.008, sides=5, **DARK)
    kit.block((pa, 1.25, pz), (0.12, 0.4, 0.1), chamfer=0.015, **CRANE)
    for k in range(4):
        kit.cylinder(
            (pa, 1.38 - 0.08 * k, pz - 0.05), (pa, 1.38 - 0.08 * k, pz - 0.07), 0.018, sides=8, **DARK
        )
    kit.emit()


def roof(g: Gltf, L: float, W: float, columns: list[float], eave: float, pitch: float) -> None:
    """Steel trusses on the interior column lines, purlins under the roof sheet, high-bay lamps."""
    kit = Indoor(g, "Çatı makasları", (0.0, 0.0), 0.0, ground=-100.0)
    t = math.tan(pitch)

    def under(b: float) -> float:  # underside of the roof sheet
        return eave + 0.02 + (W / 2 + 0.6 - abs(b)) * t - 0.05

    heel, bottom = W / 2 - 0.45, eave - 0.75
    panels = 8
    bs = [-heel + 2 * heel * k / panels for k in range(panels + 1)]
    for a in columns[1:-1]:
        chord = [(a, under(b) - 0.26, b) for b in bs]
        kit.beam((a, bottom, -heel), (a, bottom, heel), 0.14, 0.16, **STEEL)
        for p, q in zip(chord, chord[1:], strict=False):
            kit.beam(p, q, 0.14, 0.18, **STEEL)
        for k, b in enumerate(bs):
            kit.beam((a, bottom, b), chord[k], 0.1, 0.1, up=(0.0, 0.0, 1.0), **STEEL)
            if k < panels:
                nxt = k + 1
                lo, hi = (k, nxt) if b < 0 else (nxt, k)
                kit.beam((a, bottom, bs[lo]), chord[hi], 0.09, 0.09, up=(1.0, 0.0, 0.0), **STEEL)
        for b in (-W / 4, W / 4):  # high-bay lamps
            kit.cylinder((a, bottom - 0.08, b), (a, bottom - 0.4, b), 0.1, radius1=0.32, sides=20, **STEEL)
            kit.cylinder((a, bottom - 0.4, b), (a, bottom - 0.41, b), 0.3, sides=20, material="lamp")
    for b in np.linspace(-heel + 0.3, heel - 0.3, 10):
        kit.block((0, under(b) - 0.09, b), (L - 0.6, 0.16, 0.08), chamfer=0.005, **STEEL)
    kit.emit()


def _gaps(start: float, end: float, doors: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The pieces of [start, end] between the door spans."""
    pieces, cursor = [], start
    for d0, d1 in sorted(doors):
        if d0 > cursor:
            pieces.append((cursor, d0))
        cursor = max(cursor, d1)
    if end > cursor:
        pieces.append((cursor, end))
    return pieces


def furnishings(
    g: Gltf,
    L: float,
    W: float,
    columns: list[float],
    erection: float,
    runner: tuple,
    door: tuple[float, float],
    gable_doors: list[tuple[float, float]],
) -> None:
    """Floor marking, cable tray, cooling water main, fire extinguishers, the spare runner on its
    stand in the erection bay, a tool cabinet and a workbench."""
    kit = Indoor(g, "Salon donanımı", (0.0, 0.0), 0.0, ground=-100.0)
    wall = W / 2 - 0.3
    line = dict(chamfer=0.0, **YELLOW)
    e0, e1, eb = erection, L / 2 - 0.4, wall - 0.3
    for b in (-eb, eb):
        kit.block(((e0 + e1) / 2, 0.003, b), (e1 - e0, 0.006, 0.1), **line)
    kit.block((e0, 0.003, 0), (0.1, 0.006, 2 * eb), **line)
    kit.block(((-L / 2 + 0.6 + e0) / 2, 0.003, -wall + 2.8), (e0 + L / 2 - 0.6, 0.006, 0.1), **line)
    # Painted base of the walls, broken at the doors.
    inner_side, inner_end = W / 2 - 0.3, L / 2 - 0.3
    for side, doors in ((-1, []), (1, [door])):
        for a0, a1 in _gaps(-inner_end, inner_end, doors):
            kit.block(
                ((a0 + a1) / 2, 0.8, side * (inner_side - 0.006)), (a1 - a0, 1.6, 0.012), chamfer=0.0, **DADO
            )
    for end, doors in ((-1, []), (1, gable_doors)):
        for b0, b1 in _gaps(-inner_side, inner_side, doors):
            kit.block(
                (end * (inner_end - 0.006), 0.8, (b0 + b1) / 2), (0.012, 1.6, b1 - b0), chamfer=0.0, **DADO
            )
    # Cable tray brackets on the uphill wall (the tray is in `details`), cooling water main on the river wall.
    for a in columns[1:-1]:
        kit.block((a, 4.3, wall - 0.4), (0.06, 0.06, 0.6), chamfer=0.0, **GALVANISED)
    kit.cylinder(
        (-L / 2 + 0.6, 2.8, -wall + 0.3), (L / 2 - 0.6, 2.8, -wall + 0.3), 0.1, sides=14, **WATER_PIPE
    )
    for a in columns[1:-1]:
        kit.block((a, 2.8, -wall + 0.22), (0.08, 0.3, 0.22), chamfer=0.0, **STEEL)
    # Fire extinguishers with their signs on the uphill columns.
    face = W / 2 - 0.45  # inner face of the wall columns
    for a in columns[2:-1]:
        b = face - 0.12
        kit.cylinder((a, 0.25, b), (a, 0.85, b), 0.09, sides=14, **RED)
        kit.cylinder((a, 0.85, b), (a, 0.95, b), 0.04, sides=10, **DARK)
        kit.block((a, 1.75, face - 0.006), (0.3, 0.3, 0.01), chamfer=0.0, **RED)
    # Spare runner on a stand.
    ra, rb = runner
    for x in (-0.5, 0.5):
        for z in (-0.5, 0.5):
            kit.block((ra + x, 0.3, rb + z), (0.08, 0.6, 0.08), chamfer=0.005, **STEEL)
    kit.block((ra, 0.62, rb), (1.1, 0.06, 1.1), chamfer=0.005, **STEEL)
    y0 = 0.65
    kit.cylinder((ra, y0, rb), (ra, y0 + 0.14, rb), 0.38, radius1=0.46, sides=40, **STAINLESS)  # band
    for k in range(13):
        t = 2 * math.pi * k / 13
        rot = yaw(t) @ np.array(
            [[1, 0, 0], [0, math.cos(0.6), -math.sin(0.6)], [0, math.sin(0.6), math.cos(0.6)]]
        )
        kit.block(
            (ra + 0.36 * math.cos(t), y0 + 0.27, rb + 0.36 * math.sin(t)),
            (0.24, 0.2, 0.02),
            rot=rot,
            chamfer=0.0,
            **STAINLESS,
        )
    kit.cylinder((ra, y0 + 0.38, rb), (ra, y0 + 0.46, rb), 0.56, sides=40, **STAINLESS)  # crown
    kit.cylinder((ra, y0 + 0.46, rb), (ra, y0 + 0.66, rb), 0.22, radius1=0.13, sides=24, **STAINLESS)
    # Tool cabinet and workbench by the uphill wall of the erection bay.
    kit.block((e0 + 0.8, 0.55, wall - 0.35), (1.0, 1.0, 0.5), chamfer=0.02, **RED)
    for k in range(5):
        kit.block((e0 + 0.8, 0.2 + 0.18 * k, wall - 0.605), (0.9, 0.008, 0.01), chamfer=0.0, **DARK)
    kit.block((e0 + 2.4, 0.88, wall - 0.5), (1.8, 0.05, 0.8), chamfer=0.005, **TREAD)
    for x in (-0.82, 0.82):
        for z in (-0.32, 0.32):
            kit.block((e0 + 2.4 + x, 0.43, wall - 0.5 + z), (0.06, 0.86, 0.06), chamfer=0.0, **STEEL)
    kit.block((e0 + 1.8, 0.98, wall - 0.75), (0.16, 0.14, 0.2), chamfer=0.01, **GOVERNOR)  # vice
    # Lit emergency exit signs over the personnel doors.
    kit.block(
        ((door[0] + door[1]) / 2, 2.55, inner_side - 0.05),
        (0.42, 0.16, 0.05),
        chamfer=0.0,
        material="exit-sign",
    )
    for b0, b1 in gable_doors:
        if b1 - b0 < 2.0:
            kit.block(
                (inner_end - 0.05, 2.55, (b0 + b1) / 2), (0.05, 0.16, 0.42), chamfer=0.0, material="exit-sign"
            )
    # Fire hose reel cabinets on the uphill wall, between columns and clear of the door.
    for c0, c1 in zip(columns[1:-2], columns[2:-1], strict=False):
        a = (c0 + c1) / 2
        if abs(a - (door[0] + door[1]) / 2) < 2.0 or a > e0 - 1.0:
            continue
        kit.block((a, 1.35, inner_side - 0.14), (0.75, 0.9, 0.26), chamfer=0.01, **RED)
        kit.block((a, 1.4, inner_side - 0.275), (0.55, 0.6, 0.01), chamfer=0.0, material="glass")
        kit.block((a, 2.0, inner_side - 0.01), (0.3, 0.3, 0.01), chamfer=0.0, **RED)  # sign
    # Wall lights on the columns of both long walls, under the crane runway.
    for a in columns[1:-1]:
        for side in (-1, 1):
            b = side * (face - 0.14)
            kit.block((a, 5.2, b), (0.4, 0.18, 0.26), chamfer=0.01, **DARK)
            kit.block((a, 5.1, b), (0.34, 0.01, 0.2), chamfer=0.0, material="lamp")
    kit.emit()


# -- signs, fittings, wear --------------------------------------------------------------------
CORK = dict(surface="paint", tint=paint((0.55, 0.40, 0.25)), rough=0.9)
WHITE, BLACK = parts.SIGN_WHITE, parts.SIGN_BLACK


def _mandatory(kit, axis, plane, out, u, y, kind, r=0.15) -> None:
    """Blue mandatory sign with a white pictogram: hard hat or ear protection."""
    parts.sign_layer(kit, axis, plane, out, 0, parts.circle(u, y, r), SIGN_BLUE)
    if kind == "helmet":
        dome = [(u + 0.075 * math.cos(t), y - 0.02 + 0.07 * math.sin(t)) for t in np.linspace(0, math.pi, 12)]
        parts.sign_layer(kit, axis, plane, out, 1, dome, WHITE)
        parts.sign_layer(
            kit,
            axis,
            plane,
            out,
            1,
            [(u - 0.1, y - 0.045), (u + 0.1, y - 0.045), (u + 0.1, y - 0.02), (u - 0.1, y - 0.02)],
            WHITE,
        )
    else:  # ear defenders: two cups on a headband
        for s in (-1, 1):
            parts.sign_layer(kit, axis, plane, out, 1, parts.circle(u + s * 0.07, y - 0.03, 0.035, 12), WHITE)
        band = [(u + 0.07 * math.cos(t), y - 0.03 + 0.09 * math.sin(t)) for t in np.linspace(0, math.pi, 12)]
        inner = [(u + 0.05 * math.cos(t), y - 0.03 + 0.07 * math.sin(t)) for t in np.linspace(math.pi, 0, 12)]
        parts.sign_layer(kit, axis, plane, out, 1, band + inner, WHITE)


def details(
    g: Gltf,
    L: float,
    W: float,
    columns: list[float],
    erection: float,
    units_at: list[float],
    radius: float,
    door: tuple[float, float],
) -> None:
    """What makes the hall a working one: a ladder cable tray with its cables, the ventilation duct
    and louvre, junction boxes and conduits on the columns, safety signs (warning on each
    generator, PPE signs at the door, first aid, notice board, a clock), the erection-bay hatch
    to the turbine floor, and oil and water stains on the floor by the oil units."""
    kit = Indoor(g, "Salon ayrıntıları", (0.0, 0.0), 0.0, ground=-100.0)
    wall = W / 2 - 0.3
    face = W / 2 - 0.45  # inner face of the wall columns

    # Ladder cable tray on the uphill wall (the brackets are in `furnishings`): rails, rungs, cables.
    tb, a0, a1 = wall - 0.4, -L / 2 + 0.55, L / 2 - 0.55
    for s in (-1, 1):
        kit.block((0, 4.42, tb + s * 0.215), (a1 - a0, 0.1, 0.02), chamfer=0.0, **GALVANISED)
    for a in np.arange(a0 + 0.15, a1, 0.3):
        kit.block((a, 4.38, tb), (0.03, 0.02, 0.43), chamfer=0.0, **GALVANISED)
    for k, b in enumerate(np.linspace(tb - 0.17, tb + 0.17, 7)):
        r = 0.018 + 0.006 * (k % 3)
        kit.cylinder((a0 + 0.05, 4.39 + r, b), (a1 - 0.05, 4.39 + r, b), r, sides=6, **DARK)

    # Ventilation: a round duct along the river wall with grilles, a louvre high in the upstream gable.
    db, dy, dr = -(wall - 0.5), 4.75, 0.28
    kit.cylinder((a0, dy, db), (a1, dy, db), dr, sides=20, **GALVANISED)
    for a in columns[1:-1]:
        kit.block((a, dy, db - dr / 2 - 0.12), (0.05, 0.05, 0.46), chamfer=0.0, **GALVANISED)
        kit.cylinder((a - 0.06, dy, db), (a + 0.06, dy, db), dr + 0.012, sides=20, **GALVANISED)  # joint band
    for a in np.arange(a0 + 2.0, a1 - 1.0, 4.0):
        kit.block((a, dy, db + dr - 0.01), (0.5, 0.22, 0.03), chamfer=0.0, **DARK)  # supply grille
        for k in range(4):
            kit.block(
                (a, dy - 0.075 + 0.05 * k, db + dr + 0.006), (0.48, 0.008, 0.01), chamfer=0.0, **GALVANISED
            )
    gable = -L / 2 + 0.3
    kit.block((gable + 0.04, 6.0, W / 4), (0.08, 0.9, 1.4), chamfer=0.01, **GALVANISED)
    for k in range(7):
        kit.block((gable + 0.09, 5.64 + 0.12 * k, W / 4), (0.04, 0.03, 1.3), chamfer=0.0, **DARK)

    # Junction boxes on the river-side columns with conduit up to the duct level.
    for a in columns[1:-1]:
        b = -(face - 0.09)
        kit.block((a, 1.3, b), (0.3, 0.38, 0.14), chamfer=0.01, **CABINET)
        kit.block((a, 1.3, b + 0.072), (0.26, 0.02, 0.005), chamfer=0.0, **DARK)  # label strip
        kit.cylinder((a + 0.08, 1.49, b), (a + 0.08, 4.3, b), 0.016, sides=8, **GALVANISED)
        parts.warning_sign(kit, "b", b + 0.07, 1, a, 1.75, size=0.16)

    # Signs: a warning on each generator housing, PPE signs beside the personnel door, first aid
    # cabinet and notice board on the uphill wall, a clock on the upstream gable.
    for ux in units_at:
        parts.warning_sign(kit, "b", -radius - 0.01, -1, ux, 1.75)
    inner = W / 2 - 0.3
    d0, d1 = door
    for k, kind in enumerate(("helmet", "ears")):
        _mandatory(kit, "b", inner, -1, d1 + 0.35 + 0.38 * k, 1.65, kind)
    fa = d0 - 1.1
    kit.block((fa, 1.45, inner - 0.11), (0.5, 0.6, 0.22), chamfer=0.01, **WHITE)
    for size in ((0.24, 0.07), (0.07, 0.24)):
        parts.sign_layer(
            kit,
            "b",
            inner - 0.22,
            -1,
            0,
            [
                (fa - size[0] / 2, 1.5 - size[1] / 2),
                (fa + size[0] / 2, 1.5 - size[1] / 2),
                (fa + size[0] / 2, 1.5 + size[1] / 2),
                (fa - size[0] / 2, 1.5 + size[1] / 2),
            ],
            SIGN_GREEN,
        )
    nb = d0 - 2.6
    kit.block((nb, 1.6, inner - 0.02), (1.2, 0.8, 0.03), chamfer=0.005, **CORK)
    kit.block((nb, 1.6, inner - 0.01), (1.26, 0.86, 0.02), chamfer=0.0, **GALVANISED)
    for k, (du, dv, w, h) in enumerate(
        (
            (-0.35, 0.12, 0.21, 0.3),
            (-0.08, 0.15, 0.21, 0.3),
            (0.25, 0.08, 0.3, 0.21),
            (-0.2, -0.22, 0.3, 0.21),
            (0.22, -0.2, 0.21, 0.28),
        )
    ):
        style = WHITE if k != 2 else SIGN_YELLOW
        kit.block((nb + du, 1.6 + dv, inner - 0.04), (w, h, 0.004), chamfer=0.0, **style)
    cy, cb = 4.1, -W / 4
    kit.cylinder((gable, cy, cb), (gable + 0.06, cy, cb), 0.24, sides=32, **BLACK)
    kit.cylinder((gable + 0.06, cy, cb), (gable + 0.065, cy, cb), 0.21, sides=32, **WHITE)
    for k in range(12):
        t = 2 * math.pi * k / 12
        kit.block(
            (gable + 0.068, cy + 0.18 * math.sin(t), cb + 0.18 * math.cos(t)),
            (0.004, 0.03, 0.012),
            chamfer=0.0,
            **BLACK,
        )
    kit.block(
        (gable + 0.07, cy + 0.05, cb + 0.02), (0.004, 0.11, 0.014), rot=_rot_a(-0.4), chamfer=0.0, **BLACK
    )
    kit.block(
        (gable + 0.072, cy + 0.02, cb - 0.06), (0.004, 0.012, 0.15), rot=_rot_a(0.5), chamfer=0.0, **BLACK
    )

    # Erection-bay hatch to the turbine floor: checker plates in a galvanised frame, lifting eyes.
    ha, hb, hl, hw = (erection + L / 2) / 2 + 0.6, -3.0, 3.0, 2.4
    kit.block((ha, 0.006, hb), (hl, 0.012, hw), chamfer=0.0, **TREAD)
    for s in (-1, 1):
        kit.block((ha, 0.008, hb + s * hw / 2), (hl + 0.1, 0.016, 0.05), chamfer=0.0, **GALVANISED)
        kit.block((ha + s * hl / 2, 0.008, hb), (0.05, 0.016, hw + 0.1), chamfer=0.0, **GALVANISED)
    for k in (-1, 0, 1):
        kit.block(
            (ha + k * hl / 3 + (0.5 if k < 1 else 0), 0.009, hb), (0.01, 0.014, hw), chamfer=0.0, **GALVANISED
        )
    for x in (-1, 1):
        for z in (-1, 1):
            kit.cylinder(
                (ha + x * (hl / 2 - 0.25), 0.012, hb + z * (hw / 2 - 0.25)),
                (ha + x * (hl / 2 - 0.25), 0.016, hb + z * (hw / 2 - 0.25)),
                0.04,
                sides=12,
                **DARK,
            )
    for k in range(int(hl / 0.3)):  # hazard band along the hatch edge facing the hall
        a = ha - hl / 2 + 0.15 + 0.3 * k
        kit.block(
            (a, 0.004, hb + hw / 2 + 0.17), (0.15, 0.008, 0.2), chamfer=0.0, **(YELLOW if k % 2 else BLACK)
        )

    # Wear: oil under the governor and valve oil units, water under the stairs, tyre marks in the bay.
    rng = np.random.default_rng(7)
    spots = []
    for ux in units_at:
        spots += [
            (ux + 3.3 + 0.7, -3.4 - 0.4, 0.5),
            (ux + 3.3 - 0.6, 5.9 - 0.5, 0.35),
            (ux - radius - 0.4, -0.8, 0.3),
        ]
    spots.append((erection + 2.4, wall - 1.2, 0.45))  # by the workbench
    for x, z, r in spots:
        for _ in range(3):
            c = (x + rng.uniform(-r, r) * 0.6, z + rng.uniform(-r, r) * 0.6)
            rr = r * rng.uniform(0.35, 0.8)
            kit.cylinder((c[0], 0.007, c[1]), (c[0], 0.009, c[1]), rr, sides=18, material="stain")
    for s in (-1, 1):  # forklift / pallet truck tracks from the shutter into the bay
        kit.block(
            ((erection + L / 2) / 2, 0.0075, -W / 4 + s * 0.55),
            (L / 2 - erection - 0.8, 0.002, 0.2),
            chamfer=0.0,
            material="track",
        )
    kit.emit()


def _rot_a(t: float) -> np.ndarray:
    """A turn by `t` about the hall's a axis (for parts lying in a gable plane)."""
    c, s = math.cos(t), math.sin(t)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def lamp_points(L: float, W: float, columns: list[float], eave: float) -> list[list[float]]:
    """Where the high-bay lamps under the trusses shine from (see `roof`)."""
    y = eave - 0.75 - 0.45
    return [[round(a, 2), round(y, 2), round(b, 2)] for a in columns[1:-1] for b in (-W / 4, W / 4)]


def openings(lay: Layout, units_at: list[float]) -> dict:
    """Where the floor is open: inlet-valve pits and the stair well."""
    L, W, _ = lay.powerhouse_size
    wall = W / 2 - 0.3
    pits = [(ux - 2.4, ux + 2.4, 2.9, wall) for ux in units_at]
    stair = (L / 2 - 4.9, L / 2 - 0.45, 5.0, 6.6)
    return {"pits": pits, "stair": stair}


def stair(g: Gltf, hole: tuple[float, float, float, float]) -> None:
    """Concrete flight down to the turbine floor, landing, railings round the well."""
    kit = Indoor(g, "Merdiven", (0.0, 0.0), 0.0, ground=BASEMENT)
    a0, a1, b0, b1 = hole
    across = (b0 + b1) / 2
    end = parts.stairs(kit, "a", a0 + 0.1, 0.0, -3.2, 1.4, across, 1.0, going=0.24, surface="formed_concrete")
    kit.block(
        ((end + a1) / 2 + 0.2, -3.35, across), (a1 - end + 0.4, 0.3, b1 - b0 + 0.6), chamfer=0.0, **CONCRETE
    )
    for b in (b0, b1):
        parts.railing(kit, [(a0, 0.0, b), (a1, 0.0, b)], style=YELLOW)
        parts.railing(
            kit,
            [
                (a0 + 0.1, 0.0, b + (0.08 if b == b0 else -0.08)),
                (end, -3.2, b + (0.08 if b == b0 else -0.08)),
            ],
            style=YELLOW,
            toe=False,
        )
    kit.emit()


def pit_railings(g: Gltf, pits) -> None:
    kit = Indoor(g, "Vana çukuru korkulukları", (0.0, 0.0), 0.0, ground=-100.0)
    for a0, a1, b0, b1 in pits:
        parts.railing(kit, [(a0, 0.0, b1), (a0, 0.0, b0), (a1, 0.0, b0), (a1, 0.0, b1)], style=YELLOW)
    kit.emit()


def board_start(ux: float, columns: list[float], width: float = 4.8) -> float:
    """Where a row of boards `width` long starts: in a bay between wall columns, nearest `ux`."""
    options = []
    for c0, c1 in zip(columns, columns[1:], strict=False):
        lo, hi = c0 + 0.35, c1 - 0.35 - width
        if hi >= lo:
            options.append(min(hi, max(lo, ux - width / 2)))
    return min(options, key=lambda start: abs(start + width / 2 - ux))

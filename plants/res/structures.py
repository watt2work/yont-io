"""RES substation and overhead lines: OSM positions, generic Turkish 154 / 380 kV practice.

Built with the structure kit (`plants.core.kit`, `plants.core.parts`) like the HES structures.

Reference card (3D standard, part 4)
- Turguttepe RES TM, OSM way 182824675 (operator TEİAŞ, 154 kV): position and orientation from
  OSM. The mapped outline (about 25 x 10 m) is smaller than any outdoor 154 kV bay, so the yard
  size is an ASSUMPTION (`Layout.substation_size`). Equipment (ASSUMPTION, the usual minimum
  for one wind farm on one line): a 34.5/154 kV step-up transformer, its 154 kV bay
  (arresters, current transformers, breaker, disconnector), the line bay (capacitive voltage
  transformers, line disconnector with earthing switch), the line gantry and lightning masts;
  the control building holds the 34.5 kV switchgear, where the turbines' cables come in
  underground.
- Lines: OSM ways "Turguttepe RES TM EİH" (154 kV) and "Germencik TM - Yeniköy TES TM EİH"
  (380 kV, three cables), towers at the mapped nodes. Tower shapes and heights, insulator
  strings and the three-conductor bundles of the 380 kV line are generic (ASSUMPTION); sag
  from a catenary constant of 1500 m (span^2 / 12000).
- Appearance only: no operator marks. Live signals: the transformer and the control building
  carry `equipmentId` meter-1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core import parts
from ..core.kit import Kit
from ..core.parts import ALUMINIUM, GALVANISED, Opening, paint

RENDER = (0.93, 0.90, 0.82)  # cream render; tint on the neutral plaster layer
EQUIPMENT_GREY = paint((0.52, 0.54, 0.55))
CATENARY = 1500.0  # m, horizontal tension over conductor weight


def _world(origin, heading, p) -> tuple[float, float, float]:
    c, s = math.cos(heading), math.sin(heading)
    return (origin[0] + p[0] * c - p[2] * s, float(p[1]), origin[1] + p[0] * s + p[2] * c)


def _building(kit: Kit, floor: float, a0: float, a1: float, b0: float, b1: float, group: str) -> None:
    """Single-storey control building: rendered walls on a plinth, windows, two steel doors with a
    canopy, a flat roof behind a parapet, outdoor air-conditioning units."""
    base, eave, t = floor + 0.45, floor + 4.2, 0.3
    style = dict(tint=RENDER, group=group)
    kit.block(((a0 + a1) / 2, floor + 0.22, (b0 + b1) / 2), (a1 - a0 + 0.3, 0.45, b1 - b0 + 0.3), "formed_concrete",
              chamfer=0.02, group=group)  # fmt: skip
    yard_side = [Opening(a0 + 4.0, 1.8, base, base + 2.2), Opening(a1 - 2.5, 1.0, base, base + 2.1)]
    yard_windows = [Opening((a0 + a1) / 2 + k * 2.4, 1.4, base + 0.9, base + 2.3) for k in (-1, 0, 1)]
    back_windows = [
        Opening(a0 + 2.0 + k * (a1 - a0 - 4.0) / 3, 1.4, base + 0.9, base + 2.3) for k in range(4)
    ]
    end_window = [Opening((b0 + b1) / 2, 1.2, base + 0.9, base + 2.3)]
    parts.wall(kit, "a", a0, a1, b0 + t / 2, t, base, eave, yard_side + yard_windows, **style)
    parts.wall(kit, "a", a0, a1, b1 - t / 2, t, base, eave, back_windows, **style)
    for a, out in ((a0 + t / 2, -1), (a1 - t / 2, 1)):
        parts.wall(kit, "b", b0 + t, b1 - t, a, t, base, eave, end_window, **style)
        parts.window(kit, "b", end_window[0], a, t, out)
    for o in yard_windows:
        parts.window(kit, "a", o, b0 + t / 2, t, -1)
    for o in back_windows:
        parts.window(kit, "a", o, b1 - t / 2, t, 1)
    for o in yard_side:
        parts.door(kit, "a", o, b0 + t / 2, t, -1)
        kit.block((o.at, o.top + 0.5, b0 - 0.55), (o.width + 1.0, 0.12, 1.2), "formed_concrete", chamfer=0.02,
                  group=group)  # fmt: skip
        kit.block(
            (o.at, floor + 0.3, b0 - 0.6),
            (o.width + 0.8, 0.3, 1.0),
            "formed_concrete",
            chamfer=0.02,
            group=group,
        )
    # Roof slab, parapet with its coping.
    kit.block(((a0 + a1) / 2, eave + 0.12, (b0 + b1) / 2), (a1 - a0, 0.25, b1 - b0), "formed_concrete", chamfer=0.02,
              group=group)  # fmt: skip
    for b in (b0 + 0.1, b1 - 0.1):
        kit.block(
            ((a0 + a1) / 2, eave + 0.55, b),
            (a1 - a0 + 0.05, 0.65, 0.2),
            "plaster",
            group=group,
            **{"tint": RENDER},
        )
    for a in (a0 + 0.1, a1 - 0.1):
        kit.block(
            (a, eave + 0.55, (b0 + b1) / 2), (0.2, 0.65, b1 - b0), "plaster", group=group, **{"tint": RENDER}
        )
    kit.block(
        ((a0 + a1) / 2, eave + 0.9, b0 + 0.1),
        (a1 - a0 + 0.1, 0.06, 0.3),
        "formed_concrete",
        chamfer=0.01,
        group=group,
    )
    kit.block(
        ((a0 + a1) / 2, eave + 0.9, b1 - 0.1),
        (a1 - a0 + 0.1, 0.06, 0.3),
        "formed_concrete",
        chamfer=0.01,
        group=group,
    )
    for k in range(2):  # split air-conditioning outdoor units on brackets, back wall
        a = a0 + 3.5 + k * 5.0
        kit.block((a, base + 0.6, b1 + 0.25), (0.85, 0.6, 0.32), "paint", tint=paint((0.80, 0.80, 0.78)), chamfer=0.02,
                  group=group)  # fmt: skip
        kit.cylinder((a, base + 0.6, b1 + 0.405), (a, base + 0.6, b1 + 0.42), 0.22, "paint",
                     tint=paint((0.15, 0.15, 0.15)), sides=16, group=group)  # fmt: skip
        for da in (-0.3, 0.3):  # wall brackets: arm under the unit, strut back to the wall
            kit.block(
                (a + da, base + 0.28, b1 + 0.22), (0.05, 0.05, 0.44), **GALVANISED, chamfer=0.0, group=group
            )
            kit.beam((a + da, base - 0.05, b1 + 0.02), (a + da, base + 0.27, b1 + 0.4), 0.04, 0.04, **GALVANISED,
                     group=group)  # fmt: skip


def _pedestal(kit: Kit, a: float, b: float, floor: float, top: float = 3.0) -> np.ndarray:
    """Concrete footing and a galvanised steel support up to `top` above the yard."""
    kit.block((a, floor + 0.35, b), (0.9, 0.7, 0.9), "formed_concrete", chamfer=0.03)
    kit.beam((a, floor + 0.7, b), (a, floor + top, b), 0.28, 0.28, **GALVANISED)
    return np.array([a, floor + top, b])


def substation(g, origin, heading, floor: float, size: tuple[float, float], meter: dict) -> list[tuple]:
    """The 154 kV yard. `origin` is its centre (x, z); the line leaves towards -a, the gate is on
    the +a side. Returns the gantry's three phase attachment points (scene x, y, z)."""
    kit = Kit(g, "Trafo merkezi", origin, heading, ground=floor)
    grp = kit.group("meter", meter)
    la, lb = size
    kit.block(
        (0, floor + 0.04, 0), (la, 0.12, lb), "slab", tint=(0.95, 0.95, 0.92), chamfer=0.0
    )  # gravel bed
    for side in (-1, 1):
        kit.block(
            (0, floor + 0.12, side * (lb / 2 + 0.1)), (la + 0.4, 0.3, 0.2), "formed_concrete", chamfer=0.02
        )
        kit.block((side * (la / 2 + 0.1), floor + 0.12, 0), (0.2, 0.3, lb), "formed_concrete", chamfer=0.02)
    corners = [(-la / 2, -lb / 2), (la / 2, -lb / 2), (la / 2, lb / 2), (-la / 2, lb / 2)]
    parts.fence(kit, corners, floor + 0.25, gate=(1, lb / 2, 5.0))  # gate mid-way on the +a side
    # Paved road from the gate past the transformer, cable trench covers to the building.
    kit.block((la / 4, floor + 0.12, 0), (la / 2, 0.1, 4.0), "slab", chamfer=0.0)

    # Step-up transformer on its bund, HV bushings towards the bay (-a).
    phases = (-lb / 2 + 5.0, -lb / 2 + 8.0, -lb / 2 + 11.0)
    bay = phases[1]
    ta = la / 2 - 11.0
    kit.block((ta, floor + 0.3, bay), (8.0, 0.6, 6.0), "board_concrete", chamfer=0.03)
    kit.block((ta, floor + 0.62, bay), (7.4, 0.06, 5.4), "slab", tint=(0.8, 0.8, 0.78), chamfer=0.0)
    for db in (-0.9, 0.9):
        kit.block((ta, floor + 0.85, bay + db), (5.6, 0.5, 0.45), "formed_concrete", chamfer=0.02)
    hv = parts.transformer(kit, (ta, floor + 1.1, bay), length=6.0, width=3.0, height=3.4, group=grp)
    # Mounting frame of the control box on the tank end (the box stands 0.1 m off the tank).
    kit.block((ta + 3.05, floor + 2.3, bay + 1.0), (0.12, 1.0, 0.5), surface="enamel",
              tint=paint((0.17, 0.20, 0.18)), rough=0.55, chamfer=0.01, group=grp)  # fmt: skip
    kit.block((ta + 3.6, floor + 0.1, (bay + lb / 2 - 9.5) / 2), (1.0, 0.1, lb / 2 - 9.5 - bay), "formed_concrete",
              chamfer=0.01)  # fmt: skip

    # 154 kV bays, per phase: arrester, CT, breaker, disconnector, CVT, line disconnector.
    rows = {"arrester": ta - 5.0, "ct": ta - 8.5, "breaker": ta - 12.0, "disconnector": ta - 16.0, "cvt": ta - 20.0,
            "line": ta - 23.5}  # fmt: skip
    heads = {}
    for b in phases:
        for name, a in rows.items():
            foot = _pedestal(kit, a, b, floor)
            if name == "arrester":
                heads[(name, b)] = parts.insulator(kit, foot, 1.6, radius=0.11)
            elif name == "ct":
                top = parts.insulator(kit, foot, 1.4, radius=0.14)
                kit.cylinder(top, top + (0, 0.7, 0), 0.32, "paint", tint=EQUIPMENT_GREY, sides=14)
                heads[(name, b)] = top + (0, 0.7, 0)
            elif name == "breaker":
                top = parts.insulator(kit, foot, 1.8, radius=0.16)
                kit.cylinder(
                    top - (0.5, 0, 0), top + (0.5, 0, 0), 0.2, "paint", tint=EQUIPMENT_GREY, sides=14
                )
                kit.block(  # operating mechanism, bolted to the support
                    (a, floor + 1.6, b + 0.34), (0.6, 1.0, 0.4), "paint", tint=EQUIPMENT_GREY, chamfer=0.02
                )
                heads[(name, b)] = top
            elif name == "cvt":
                kit.block(foot + (0, 0.35, 0), (0.7, 0.7, 0.7), "paint", tint=EQUIPMENT_GREY, chamfer=0.02)
                heads[(name, b)] = parts.insulator(kit, foot + (0, 0.7, 0), 2.0, radius=0.15)
            else:  # disconnectors: base frame, two posts and the blade; the line one with its earthing switch
                kit.block((a, foot[1] - 0.07, b + 0.08), (1.9, 0.14, 0.46), **GALVANISED, chamfer=0.01)
                for da in (-0.7, 0.7):
                    parts.insulator(kit, (a + da, foot[1], b), 1.5, radius=0.11)
                # Blade resting on the post caps (posts end at floor + 4.5).
                kit.beam((a - 0.7, floor + 4.53, b), (a + 0.7, floor + 4.53, b), 0.08, 0.06, **ALUMINIUM)
                if name == "line":
                    kit.beam(  # earthing switch blade, hinged on the base frame, open
                        (a - 0.7, floor + 3.0, b + 0.27),
                        (a - 0.7, floor + 4.3, b + 0.27),
                        0.05,
                        0.05,
                        **ALUMINIUM,
                    )
                heads[(name, b)] = np.array([a - 0.7, floor + 4.53, b])
    order = list(rows)
    for k, b in enumerate(phases):
        parts.conductor(kit, hv[k], heads[("arrester", b)], radius=0.04, segments=1)
        for first, second in zip(order, order[1:], strict=False):
            parts.conductor(kit, heads[(first, b)], heads[(second, b)], radius=0.04, segments=1)

    # Line gantry, lightning masts on it and one beside the transformer.
    ga = rows["line"] - 4.5
    for b in (bay - 6.5, bay + 6.5):
        kit.block((ga, floor + 0.3, b), (1.4, 0.6, 1.4), "formed_concrete", chamfer=0.03)
        parts.lattice_column(kit, (ga, floor + 0.6, b), 12.4, 0.9, 0.6)
        kit.cylinder((ga, floor + 13.0, b), (ga, floor + 18.0, b), 0.08, radius1=0.03, **GALVANISED)
    parts.lattice_beam(
        kit, (ga, floor + 12.6, bay - 6.8), (ga, floor + 12.6, bay + 6.8), depth=0.9, width=0.9
    )
    tips = []
    for b in phases:
        hang = parts.insulator(kit, (ga - 0.3, floor + 12.15, b), 1.6, radius=0.12, down=True)
        parts.conductor(kit, heads[("line", b)], hang, sag=0.3)
        tips.append(hang)
    mast = (ta + 2.0, -lb / 2 + 1.2)
    kit.block((mast[0], floor + 0.3, mast[1]), (1.2, 0.6, 1.2), "formed_concrete", chamfer=0.03)
    kit.cylinder(
        (mast[0], floor + 0.6, mast[1]), (mast[0], floor + 20.0, mast[1]), 0.2, radius1=0.05, **GALVANISED
    )

    # Control building on the +b side by the gate; station service transformer beside it.
    _building(kit, floor, -2.0, la / 2 - 3.0, lb / 2 - 11.0, lb / 2 - 2.0, grp)
    kit.block((-5.0, floor + 0.15, lb / 2 - 4.0), (1.8, 0.3, 2.0), "formed_concrete", chamfer=0.02)
    kit.block((-5.0, floor + 1.0, lb / 2 - 4.0), (1.4, 1.4, 1.6), "paint", tint=paint((0.17, 0.20, 0.18)),
              chamfer=0.03, group=grp)  # fmt: skip
    for a, b in (
        (-la / 2 + 0.8, -lb / 2 + 0.8),
        (-la / 2 + 0.8, lb / 2 - 0.8),
        (la / 2 - 0.8, -lb / 2 + 0.8),
    ):
        kit.cylinder((a, floor, b), (a, floor + 10.0, b), 0.1, **GALVANISED, radius1=0.06)  # floodlight masts
        kit.block((a, floor + 10.1, b), (0.55, 0.25, 0.4), **GALVANISED, chamfer=0.02)
    kit.emit()
    return [_world(origin, heading, p) for p in tips]


# -- overhead lines ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TowerType:
    height: float  # m to the peak
    arms: tuple[tuple[float, float], ...]  # (height, half span) of the cross-arms
    spread: float  # m between the legs at the ground
    waist: float
    string: float  # m, suspension insulator string
    bundle: int  # conductors per phase
    radius: float  # conductor radius, m


TOWERS = {
    154: TowerType(30.0, ((20.0, 4.2), (24.5, 3.6)), 5.6, 1.4, 1.6, 1, 0.014),
    380: TowerType(44.0, ((31.0, 9.0), (38.0, 6.6)), 8.0, 2.2, 3.8, 3, 0.015),
}
BUNDLE = {1: [(0.0, 0.0)], 3: [(0.0, 0.26), (-0.225, -0.13), (0.225, -0.13)]}  # (across, up), m


def _body_width(spec: TowerType, h: float) -> float:
    """Width between the leg centre lines of `parts.lattice_tower`'s body at height `h`."""
    top0 = 0.72 * spec.height  # the waist; the peak tapers to 0.3 m above it
    if h <= top0:
        return spec.spread + (spec.waist - spec.spread) * h / top0
    return spec.waist + (0.3 - spec.waist) * (h - top0) / (spec.height - top0)


def _arm(kit: Kit, spec: TowerType, base, h: float, span: float, side: int) -> np.ndarray:
    """A cross-arm whose four chords start on the body's legs at their real height."""
    tip = base + (0.0, h, side * span)
    for lift, size in ((0.0, 0.08), (1.4, 0.06)):
        w = _body_width(spec, h + lift)
        for da in (-w / 2, w / 2):
            kit.beam(base + (da, h + lift, side * w / 2), tip, size, size, **GALVANISED, chamfer=0.0)
    return tip


def _span(kit: Kit, a, b, sag: float, radius: float, bundle: int) -> None:
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    across = np.array([-d[2], 0.0, d[0]])
    across /= np.linalg.norm(across) or 1.0
    for da, du in BUNDLE[bundle]:
        off = across * da + np.array([0.0, du, 0.0])
        parts.conductor(kit, a + off, b + off, sag=sag, radius=radius, segments=14)


def line(
    g, name: str, kv: int, towers: list[tuple[float, float, float, float]], start: list | None = None
) -> None:
    """Lattice towers at (x, z, ground y, heading of the line) and the phases and earth wire
    between them; `start` = the gantry's attachment points, if the line leaves a substation."""
    spec = TOWERS[kv]
    previous, previous_peak = start, None
    for x, z, ground, heading in towers:
        kit = Kit(g, name, (x, z), heading, ground=ground)
        half = spec.spread / 2
        for sa in (-1, 1):
            for sb in (-1, 1):
                kit.block((sa * half, ground + 0.15, sb * half), (1.3, 0.7, 1.3), "formed_concrete", chamfer=0.03,
                          ground=ground - 0.3)  # fmt: skip
        # Delta arrangement: two phases on the lower cross-arm, the third on a single upper arm.
        base = np.array([0.0, ground + 0.4, 0.0])
        parts.lattice_tower(kit, base, spec.height, arms=[], spread=spec.spread, waist=spec.waist)
        (h1, span1), (h2, span2) = spec.arms
        tips = [_arm(kit, spec, base, h1, span1, -1), _arm(kit, spec, base, h1, span1, 1),
                _arm(kit, spec, base, h2, span2, 1)]  # fmt: skip
        ends = [
            parts.insulator(kit, tip, spec.string, radius=0.12 if kv < 300 else 0.15, down=True)
            for tip in tips
        ]
        kit.emit()
        attach = [_world((x, z), heading, p) for p in ends]
        peak = _world((x, z), heading, (0.0, ground + 0.4 + spec.height + 0.1, 0.0))
        c, s = math.cos(heading), math.sin(heading)

        def across(p, c=c, s=s, x=x, z=z):  # position across the line, in the tower's frame
            return -(p[0] - x) * s + (p[2] - z) * c

        wire = Kit(g, f"{name} iletken", (0.0, 0.0), 0.0, ground=ground)
        if previous is not None:
            for a, b in zip(
                sorted(previous, key=lambda p: across(p)), sorted(attach, key=across), strict=True
            ):
                length = math.dist(a, b)
                _span(wire, a, b, length * length / (8 * CATENARY), spec.radius, spec.bundle)
        if previous_peak is not None:
            length = math.dist(previous_peak, peak)
            _span(wire, previous_peak, peak, 0.85 * length * length / (8 * CATENARY), 0.008, 1)
        wire.emit()
        previous, previous_peak = attach, peak


def tower_headings(points: np.ndarray) -> list[float]:
    """Heading of the line at each node (radians, +x towards +z): the bisector of its spans."""
    out = []
    for k in range(len(points)):
        d = np.zeros(2)
        for i, j in ((k - 1, k), (k, k + 1)):
            if 0 <= i and j < len(points):
                v = points[j] - points[i]
                d += v / (np.linalg.norm(v) or 1.0)
        out.append(math.atan2(d[1], d[0]))
    return out

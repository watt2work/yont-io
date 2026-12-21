"""HES structures from the layout: weir and intake, tunnel portals, forebay, penstock, powerhouse
with its control annex and tailrace, switchyard, line.

Sizes come from `plants.hes.layout` (units, spacing, building size, levels); the architecture is a
generic Turkish run-of-river plant of reinforced concrete: exposed frame, rendered infill, a
clerestory window band at crane level, a shallow corrugated-sheet roof. Nothing is copied from
the reference plant's photos (ASSUMPTION: appearance), only its numbers are used.

Reference card (3D standard, part 4) for each structure: dimensions from `Layout`, live signals
on the nodes the scene adds (`equipmentId`, `bind`), appearance generic.
"""

from __future__ import annotations

import math

import numpy as np

from ..core import parts
from ..core.kit import Kit, axes, yaw
from ..core.parts import GALVANISED, Opening, paint

RENDER = (0.93, 0.88, 0.78)  # cream render of the hall; tint on the neutral plaster layer
RENDER_ANNEX = (0.96, 0.95, 0.91)
ROOF = paint((0.36, 0.38, 0.39))
PITCH = math.radians(11.0)
# Control annex at the upstream gable: length along a, width across, roof height, upper floor
# level above the plinth top (two storeys).
ANNEX = dict(length=9.0, width=12.0, height=7.6, upper=4.25)


def annex_stairwell(L: float) -> tuple[float, float, float, float]:
    """The hole for the annex stair in the upper floor (a0, a1, b0, b1): along the side wall
    away from the hall entrance, the top of the flight at the hall gable end."""
    inner = ANNEX["width"] / 2 - 0.3
    return (-L / 2 - 7.2, -L / 2 - 1.35, -inner, -inner + 1.4)


GATE = dict(surface="paint", tint=paint((0.20, 0.27, 0.32)), metal=0.3, rough=0.6)  # gate leaves
RACK = dict(surface="paint", tint=paint((0.20, 0.21, 0.22)), metal=0.6, rough=0.5)  # trash rack bars
MACHINE = dict(surface="paint", tint=paint((0.80, 0.55, 0.10)), metal=0.2, rough=0.55)  # hoists, rack cleaner
PIPE = dict(
    surface="paint", tint=paint((0.10, 0.13, 0.12)), metal=0.2, rough=0.6
)  # penstock, dark green-grey
STRAP = dict(surface="paint", tint=paint((0.12, 0.13, 0.14)), metal=0.4, rough=0.6)  # saddles, flanges
RED_PAINT = dict(surface="enamel", tint=paint((0.70, 0.06, 0.04)), rough=0.4)  # gauge metre marks
BUOY = dict(surface="enamel", tint=paint((0.95, 0.32, 0.04)), rough=0.5)  # life buoys
MOTOR_BLUE = dict(surface="paint", tint=paint((0.12, 0.25, 0.45)), metal=0.3, rough=0.5)  # hoist motors
STAINLESS_BOX = dict(
    surface="enamel", tint=paint((0.62, 0.63, 0.64)), metal=0.8, rough=0.35
)  # outdoor panels
DARK_BOX = dict(surface="paint", tint=paint((0.06, 0.065, 0.07)), rough=0.6)
GENSET = dict(surface="paint", tint=paint((0.16, 0.30, 0.20)), metal=0.2, rough=0.55)  # generator canopy


def powerhouse(
    g, origin, heading, lay, floor: float, tail: float, units_at: list[float], interior: bool = False
) -> dict:
    """The generator hall on the river bank, its control annex and the tailrace.

    `origin` is the building centre (x, z), +a downstream, +b away from the river; `floor` and
    `tail` are the generator floor and tailwater in scene y; `units_at` the unit axes along a.
    `interior` leaves out the solid substructure, paving and tailrace: the machine hall scene
    (`plants.hes.hall`) builds its own floors inside the same shell.
    Returns key points for the scene (switchyard side, doors, the penstock wall).
    """
    length, width, height = lay.powerhouse_size
    L, W, H = length, width, height
    kit = Kit(g, "Santral binası", origin, heading, ground=floor - 0.2, water=tail)
    hall = kit.group("hall", {"scene": "powerhouse"})
    base = floor + 0.5  # plinth top, inside floor level at the doors
    eave = floor + H
    t = 0.3  # infill wall thickness

    # Substructure: the concrete box that holds the units, down to the tailrace.
    if not interior:
        kit.block((0, floor - 4.75, 0), (L + 0.5, 10.5, W + 0.5), "formed_concrete", chamfer=0.05, group=hall)

    # Frame: columns on the long walls and gables, ring beam, crane-level band.
    bays = max(3, round(L / 6.2))
    bay = L / bays
    columns = [-L / 2 + k * bay for k in range(bays + 1)]
    for side in (-1, 1):
        for a in columns:
            kit.block(
                (a, (base + eave) / 2, side * (W / 2 - 0.15)),
                (0.5, eave - base, 0.6),
                "formed_concrete",
                group=hall,
            )
        kit.block((0, eave - 0.5, side * (W / 2 - 0.12)), (L + 0.5, 1.0, 0.66), "formed_concrete", group=hall)
        kit.block((0, floor + 7.5, side * (W / 2 - 0.15)), (L, 0.6, 0.5), "formed_concrete", group=hall)
    for end in (-1, 1):
        for b in (-W / 2, 0.0, W / 2):
            kit.block(
                (end * (L / 2 - 0.15), (base + eave) / 2, b),
                (0.6, eave - base, 0.5),
                "formed_concrete",
                group=hall,
            )
        kit.block((end * (L / 2 - 0.12), eave - 0.5, 0), (0.66, 1.0, W + 0.5), "formed_concrete", group=hall)

    # Long walls: rendered infill per bay, clerestory windows above the crane band; on the
    # uphill side a personnel door in the second bay.
    sill, head = floor + 7.8, floor + 11.2
    for side in (-1, 1):
        plane = side * (W / 2 - 0.15)
        for k in range(bays):
            a0, a1 = columns[k] + 0.25, columns[k + 1] - 0.25
            mid, clear = (a0 + a1) / 2, a1 - a0
            win = Opening(mid, clear - 1.1, sill, head)
            low = []
            if side > 0 and k == 1:
                low.append(Opening(mid - 1.0, 1.0, base, base + 2.1))
            parts.wall(kit, "a", a0, a1, plane, t, base, floor + 7.2, low, tint=RENDER, group=hall)
            parts.wall(kit, "a", a0, a1, plane, t, floor + 7.8, eave - 1.0, [win], tint=RENDER, group=hall)
            parts.window(kit, "a", win, plane, t, side, sill=False)
            for o in low:
                parts.door(kit, "a", o, plane, t, side)
                kit.block(
                    (o.at, o.top + 0.45, plane + side * 0.75),
                    (1.8, 0.14, 1.2),
                    "formed_concrete",
                    chamfer=0.02,
                    group=hall,
                )

    # Gables: the downstream one has the erection-bay door to the switchyard road, the upstream
    # one meets the annex. Each gable triangle sits on the ring beam.
    rise = (W / 2 + 0.6) * math.tan(PITCH)
    for end in (-1, 1):
        plane = end * (L / 2 - 0.15)
        cols = [-W / 2 + 0.25, -0.25, 0.25, W / 2 - 0.25]
        if end > 0:
            big = Opening(-W / 4, 5.0, base, base + 6.0)
            small = Opening(W / 4 + 0.4, 1.0, base, base + 2.1)
            parts.wall(
                kit,
                "b",
                cols[0],
                cols[1],
                plane,
                t,
                base,
                eave - 1.0,
                [big, Opening(-W / 4, 2.4, sill + 1.2, head)],
                tint=RENDER,
                group=hall,
            )
            parts.wall(
                kit,
                "b",
                cols[2],
                cols[3],
                plane,
                t,
                base,
                eave - 1.0,
                [small, Opening(W / 4, 2.4, sill, head)],
                tint=RENDER,
                group=hall,
            )
            parts.door(kit, "b", big, plane, t, end, shutter=True)
            parts.door(kit, "b", small, plane, t, end)
            parts.window(kit, "b", Opening(W / 4, 2.4, sill, head), plane, t, end, sill=False)
            parts.window(kit, "b", Opening(-W / 4, 2.4, sill + 1.2, head), plane, t, end, sill=False)
        else:
            for c0, c1 in ((cols[0], cols[1]), (cols[2], cols[3])):
                o = Opening((c0 + c1) / 2, 2.4, sill + 1.2, head)
                parts.wall(kit, "b", c0, c1, plane, t, base, eave - 1.0, [o], tint=RENDER, group=hall)
                parts.window(kit, "b", o, plane, t, end, sill=False)
        gable = [(-W / 2 - 0.25, eave), (W / 2 + 0.25, eave), (0.0, eave + rise - 0.1)]
        kit.prism(gable, "a", plane - 0.15, 0.3, surface="plaster", tint=RENDER, group=hall)
        for b in (-2.2, 2.2):  # ventilation louvres high in the gable
            kit.block(
                (plane + end * 0.17, eave + 0.55, b),
                (0.06, 0.6, 1.0),
                "sheet",
                tint=ROOF,
                chamfer=0.01,
                group=hall,
            )

    # Roof: two corrugated planes from eaves to ridge, ridge cap, fascia, gutters, downpipes.
    for side in (-1, 1):
        e = np.array([0.0, eave + 0.02, side * (W / 2 + 0.6)])
        r = np.array([0.0, eave + rise + 0.02, 0.0])
        kit.beam(e, r, L + 0.8, 0.1, "sheet", tint=ROOF, metal=0.35, rough=0.85, chamfer=0.01, group=hall)
        kit.block(
            (0, eave - 0.12, side * (W / 2 + 0.62)),
            (L + 0.8, 0.3, 0.05),
            "paint",
            tint=ROOF,
            chamfer=0.005,
            group=hall,
        )
        kit.cylinder(
            (-L / 2 - 0.4, eave - 0.2, side * (W / 2 + 0.72)),
            (L / 2 + 0.4, eave - 0.2, side * (W / 2 + 0.72)),
            0.09,
            "paint",
            tint=ROOF,
            sides=10,
            group=hall,
        )
        for a in (-L / 2 + 0.6, L / 2 - 0.6):
            kit.cylinder(
                (a, eave - 0.2, side * (W / 2 + 0.72)),
                (a, floor - 0.1, side * (W / 2 + 0.72)),
                0.055,
                "paint",
                tint=ROOF,
                sides=8,
                group=hall,
            )
    kit.cylinder(
        (-L / 2 - 0.4, eave + rise + 0.08, 0),
        (L / 2 + 0.4, eave + rise + 0.08, 0),
        0.16,
        "sheet",
        tint=ROOF,
        sides=8,
        group=hall,
    )

    # Control annex at the upstream end: two storeys, flat roof with parapet, entrance with
    # steps and canopy towards the access road.
    al, aw, ah = ANNEX["length"], ANNEX["width"], ANNEX["height"]
    a_out = -L / 2 - al
    annex_mid = -L / 2 - al / 2
    kit.block((annex_mid, floor - 0.25, 0), (al + 0.3, 1.5, aw + 0.3), "formed_concrete", chamfer=0.04)
    storeys = (base, floor + ANNEX["upper"])
    for side in (-1, 1):
        windows = [Opening(a_out + 1.9 + k * 2.6, 1.4, s + 0.9, s + 2.4) for k in range(3) for s in storeys]
        parts.wall(
            kit, "a", a_out, -L / 2, side * (aw / 2 - 0.15), t, base, base + ah, windows, tint=RENDER_ANNEX
        )
        for o in windows:
            parts.window(kit, "a", o, side * (aw / 2 - 0.15), t, side)
    door_o = Opening(-1.6, 1.0, base, base + 2.1)
    front = (
        [door_o]
        + [Opening(b, 1.4, s + 0.9, s + 2.4) for b in (1.9, 4.2) for s in storeys]
        + [Opening(-1.6, 1.4, storeys[1] + 0.9, storeys[1] + 2.4)]
    )
    front += [Opening(-4.2, 1.4, s + 0.9, s + 2.4) for s in storeys]
    parts.wall(kit, "b", -aw / 2, aw / 2, a_out + 0.15, t, base, base + ah, front, tint=RENDER_ANNEX)
    for o in front[1:]:
        parts.window(kit, "b", o, a_out + 0.15, t, -1)
    parts.door(kit, "b", door_o, a_out + 0.15, t, -1, tint=(0.10, 0.14, 0.20))
    kit.block(
        (a_out - 0.6, base + 2.5, door_o.at), (1.4, 0.16, 2.4), "formed_concrete", chamfer=0.02
    )  # canopy
    kit.block(
        (a_out - 0.03, base + 2.25, door_o.at), (0.06, 0.12, 0.25), **parts.ALUMINIUM, chamfer=0.01
    )  # lamp
    foot = parts.stairs(
        kit, "a", a_out, base, floor - 0.15, 2.0, door_o.at, -1.0, landing=1.2, surface="formed_concrete"
    )
    for db in (-1.0, 1.0):
        parts.railing(
            kit,
            [
                (a_out - 0.05, base, door_o.at + db),
                (a_out - 1.2, base, door_o.at + db),
                (foot, floor - 0.15, door_o.at + db),
            ],
            spacing=1.0,
            toe=False,
        )
    for s in storeys[1:]:  # upper floor slab; indoors with the stairwell open
        if interior:
            h0, h1, w0, w1 = annex_stairwell(L)
            x0, x1, z0, z1 = a_out - 0.05, -L / 2 + 0.05, -aw / 2 - 0.05, aw / 2 + 0.05
            for c0, c1, d0, d1 in ((x0, x1, w1, z1), (x0, h0, z0, w1), (h1, x1, z0, w1), (h0, h1, z0, w0)):
                kit.block(
                    ((c0 + c1) / 2, s - 0.1, (d0 + d1) / 2),
                    (c1 - c0, 0.3, d1 - d0),
                    "formed_concrete",
                    chamfer=0.0,
                )
        else:
            kit.block((annex_mid, s - 0.1, 0), (al + 0.1, 0.3, aw + 0.1), "formed_concrete", chamfer=0.02)
    roof_top = base + ah
    kit.block((annex_mid, roof_top - 0.15, 0), (al - 0.2, 0.3, aw - 0.2), "slab", chamfer=0.0)
    for side in (-1, 1):  # parapet with coping
        kit.block(
            (annex_mid, roof_top + 0.35, side * (aw / 2 - 0.15)),
            (al + 0.1, 0.7, 0.3),
            "plaster",
            tint=RENDER_ANNEX,
        )
        kit.block(
            (annex_mid, roof_top + 0.74, side * (aw / 2 - 0.15)),
            (al + 0.2, 0.08, 0.4),
            "formed_concrete",
            chamfer=0.01,
        )
    kit.block((a_out + 0.15, roof_top + 0.35, 0), (0.3, 0.7, aw), "plaster", tint=RENDER_ANNEX)
    kit.block((a_out + 0.15, roof_top + 0.74, 0), (0.4, 0.08, aw + 0.1), "formed_concrete", chamfer=0.01)
    for b in (-3.0, -1.2):  # condensing units and a vent on the roof
        kit.block(
            (annex_mid + 1.5, roof_top + 0.45, b),
            (0.9, 0.7, 1.1),
            "paint",
            tint=paint((0.55, 0.56, 0.55)),
            chamfer=0.03,
        )
    kit.cylinder(
        (annex_mid - 2.0, roof_top, 3.0),
        (annex_mid - 2.0, roof_top + 1.2, 3.0),
        0.18,
        "paint",
        tint=ROOF,
        sides=10,
    )

    if interior:
        kit.emit()
        return {"annex_door": (a_out, door_o.at)}

    # Paving: walkway round the hall, the yard in front of the erection-bay door.
    kit.block((0, floor + 0.05, W / 2 + 1.0), (L + 1.0, 0.3, 1.6), "slab", chamfer=0.02)
    kit.block((L / 2 + 3.0, floor + 0.05, 0), (6.0, 0.3, W + 4.0), "slab", chamfer=0.02)
    kit.block((a_out - 4.0, floor - 0.275, door_o.at), (8.0, 0.25, 6.0), "slab", chamfer=0.02)

    # Tailrace: draft-tube outlets in the river wall of the substructure, the channel walls and
    # floor down to the river, stoplog grooves and a railing along the top.
    river = -W / 2 - 0.25
    reach = -lay.powerhouse_offset + 6.0  # channel end, short of the river axis
    span = units_at[-1] - units_at[0] + 3.0 + 2.0  # inner width: the outlets and a metre beside each
    centre = (units_at[0] + units_at[-1]) / 2
    for a in units_at:
        kit.block((a, tail - 0.6, river - 0.01), (3.0, 2.6, 0.04), material="void", chamfer=0.0)
        kit.block((a, tail + 0.85, river - 0.12), (3.6, 0.35, 0.24), "board_concrete", chamfer=0.02)
        for side in (-1, 1):
            kit.block(
                (a + side * 1.65, tail - 0.5, river - 0.12), (0.3, 3.0, 0.24), "board_concrete", chamfer=0.02
            )
            kit.block(
                (a + side * 1.62, floor - 0.5, river - 0.1),
                (0.12, floor - tail + 3.0, 0.12),
                "rust",
                metal=0.6,
                chamfer=0.0,
            )
    kit.block(
        (centre, tail - 2.5, (river + reach) / 2),
        (span + 1.2, 0.6, river - reach),
        "board_concrete",
        chamfer=0.0,
        ground=tail - 2.2,
    )
    for side in (-1, 1):
        a = centre + side * (span / 2 + 0.3)
        kit.block(
            (a, (tail - 2.5 + floor) / 2, (river + reach) / 2),
            (0.6, floor - tail + 2.5, river - reach),
            "board_concrete",
            ground=tail - 2.2,
        )
        parts.railing(kit, [(a, floor, river), (a, floor, reach + 0.3)])
    parts.railing(kit, [(centre - span / 2, floor, river - 0.2), (centre + span / 2, floor, river - 0.2)])
    kit.emit()
    _tail_water(g, kit, centre, span + 0.6, river, reach, tail)
    return {
        "yard": (L / 2 + 6.0, 0.0),
        "annex_door": (a_out, door_o.at),
        "tail_centre": centre,
        "tail_reach": reach,
    }


def _tail_water(g, kit: Kit, centre: float, width: float, start: float, end: float, level: float) -> int:
    """The flowing water leaving the draft tubes: a ribbon from the outlets to the river (UV u
    across, v metres along the flow, as the viewer's water expects), white where it boils out."""
    positions, normals, uvs, indices = [], [], [], []
    steps = max(2, int(abs(start - end) / 2.0))
    for k in range(steps + 1):
        b = start + (end - start) * k / steps
        for u, a in ((0.0, centre - width / 2), (1.0, centre + width / 2)):
            x, z = kit.world(a, b)
            positions += [x, level, z]
            normals += [0.0, 1.0, 0.0]
            uvs += [u, abs(b - start)]
        if k:
            i = 2 * (k - 1)
            indices += [i, i + 2, i + 1, i + 1, i + 2, i + 3]
    mesh = g.mesh("Kuyruk suyu", positions, normals, indices, g.materials["water"], uvs=uvs)
    return g.node(
        "Kuyruk suyu", mesh, extras={"water": {"width": width, "flowing": True, "foam": 1.0, "speed": 1.4}}
    )


def compound(g, origin, heading, floor: float, rect, gate=None, gaps=(), parking=None, lamps=()) -> None:
    """The plant's compound round the powerhouse platform: a mesh fence with a sliding gate where
    the access road comes in, the guard booth inside it, yard lights and a car park.

    In the hall's frame (`origin`, `heading`, +a downstream, +b away from the river): `rect` =
    (a0, b0, a1, b1) the fence line; sides are numbered 0 (b0, a0 to a1), 1 (a1, b0 to b1),
    2 (b1, a1 to a0), 3 (a0, b1 to b0) and positions along a side are metres from its start.
    `gate` = (side, centre); `gaps` = [(side, s0, s1)] left open where the tailrace or the
    penstock passes; `parking` = (a0, a1, b) a row of bays with their backs on the line b,
    facing -b; `lamps` = [(a, b)] yard lights. Layout generic (ASSUMPTION).
    """
    kit = Kit(g, "Santral sahası", origin, heading, ground=floor)
    a0, b0, a1, b1 = rect
    corners = [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]

    def point(side, s):
        (pa, pb), (qa, qb) = corners[side], corners[(side + 1) % 4]
        length = math.hypot(qa - pa, qb - pb)
        return pa + (qa - pa) * s / length, pb + (qb - pb) * s / length

    width = 7.0  # gate opening
    holes = [list(gap) for gap in gaps]
    if gate is not None:
        holes.append([gate[0], gate[1] - width / 2, gate[1] + width / 2])
    for side in range(4):
        (pa, pb), (qa, qb) = corners[side], corners[(side + 1) % 4]
        length = math.hypot(qa - pa, qb - pb)
        runs = [(0.0, length)]
        for k, s0, s1 in holes:
            if k != side:
                continue
            runs = [r for r0, r1 in runs for r in ((r0, min(r1, s0)), (max(r0, s1), r1)) if r[1] - r[0] > 0.5]
        for s0, s1 in runs:
            parts.fence(kit, [point(side, s0), point(side, s1)], floor, closed=False)

    if gate is not None:
        side, centre = gate
        (pa, pb), (qa, qb) = corners[side], corners[(side + 1) % 4]
        length = math.hypot(qa - pa, qb - pb)
        da, db = (qa - pa) / length, (qb - pb) / length  # along the fence
        na, nb = -db, da  # across it, into the compound (the corners run anticlockwise)
        for end in (-1, 1):  # gate posts
            pa_, pb_ = point(side, centre + end * (width / 2 + 0.15))
            kit.block((pa_, floor + 0.15, pb_), (0.7, 0.3, 0.7), "formed_concrete", chamfer=0.02)
            kit.block((pa_, floor + 1.55, pb_), (0.22, 2.5, 0.22), **GATE, chamfer=0.01)
        # Sliding leaf, run back behind the fence (open): frame, mesh infill, guide rail.
        s_leaf = centre + width / 2 + 0.4 + width / 2
        la, lb = point(side, s_leaf)
        la, lb = la + na * 0.35, lb + nb * 0.35
        rot = np.array([[da, 0.0, -db], [0.0, 1.0, 0.0], [db, 0.0, da]])
        for h, size in ((floor + 0.2, (width, 0.12, 0.08)), (floor + 2.1, (width, 0.08, 0.08))):
            kit.block((la, h, lb), size, **GATE, rot=rot, chamfer=0.0)
        for end in (-1, 0, 1):
            off = end * (width / 2 - 0.04)
            kit.block(
                (la + da * off, floor + 1.15, lb + db * off), (0.08, 1.9, 0.08), **GATE, rot=rot, chamfer=0.0
            )
        kit.block((la, floor + 1.15, lb), (width, 1.85, 0.01), material="fence-mesh", rot=rot, chamfer=0.0)
        ra, rb = point(side, centre)
        kit.block(
            ((ra + la) / 2 + na * 0.17, floor + 0.03, (rb + lb) / 2 + nb * 0.17),
            (width * 2 + 1.0, 0.06, 0.1),
            **GALVANISED,
            rot=rot,
            chamfer=0.0,
        )
        # Guard booth beside the gate, on the other side from the leaf.
        ga, gb = point(side, centre - width / 2 - 3.2)
        ga, gb = ga + na * 2.4, gb + nb * 2.4
        kit.block((ga, floor + 0.1, gb), (3.2, 0.2, 3.2), "formed_concrete", rot=rot, chamfer=0.02)
        kit.block((ga, floor + 1.4, gb), (2.6, 2.4, 2.6), "plaster", tint=RENDER_ANNEX, rot=rot, chamfer=0.02)
        kit.block((ga, floor + 2.68, gb), (3.2, 0.16, 3.2), "formed_concrete", rot=rot, chamfer=0.02)
        for u, v in ((0.0, -1.0), (1.0, 0.0), (-1.0, 0.0)):  # glazing to the gate side
            ca = ga + (da * u + na * v) * 1.31
            cb = gb + (db * u + nb * v) * 1.31
            size = (1.8, 1.0, 0.04) if u == 0 else (0.04, 1.0, 1.6)
            kit.block((ca, floor + 1.65, cb), size, material="glass", rot=rot, chamfer=0.0)
            kit.block(
                (ca, floor + 1.12, cb),
                (size[0] + 0.1, 0.06, size[2] + 0.1),
                **parts.DARK_FRAME,
                rot=rot,
                chamfer=0.0,
            )
        ca, cb = ga + na * 1.31, gb + nb * 1.31  # door into the compound
        kit.block((ca, floor + 1.25, cb), (0.9, 2.1, 0.05), **GATE, rot=rot, chamfer=0.0)

    if parking is not None:
        pa0, pa1, pb = parking
        depth, bay = 5.0, 2.6
        kit.block(
            ((pa0 + pa1) / 2, floor + 0.03, pb - depth / 2 - 1.5),
            (pa1 - pa0, 0.08, depth + 3.0),
            "slab",
            tint=(0.45, 0.45, 0.46),
            chamfer=0.0,
        )
        count = int((pa1 - pa0) // bay)
        start = (pa0 + pa1) / 2 - count * bay / 2
        for k in range(count + 1):
            kit.block(
                (start + k * bay, floor + 0.075, pb - depth / 2),
                (0.1, 0.01, depth - 0.3),
                material="road-paint",
                chamfer=0.0,
            )
        for k in range(count):  # wheel stops
            kit.block(
                (start + (k + 0.5) * bay, floor + 0.15, pb - 0.6),
                (1.6, 0.15, 0.2),
                "formed_concrete",
                chamfer=0.02,
            )

    for la, lb in lamps:  # yard lights: a tapered pole, an arm, the lantern
        kit.block((la, floor + 0.2, lb), (0.6, 0.4, 0.6), "formed_concrete", chamfer=0.03)
        kit.cylinder((la, floor + 0.4, lb), (la, floor + 8.0, lb), 0.09, **GALVANISED, radius1=0.055)
        kit.cylinder((la, floor + 7.9, lb), (la + 0.9, floor + 8.1, lb), 0.04, **GALVANISED)
        kit.block((la + 1.1, floor + 8.05, lb), (0.6, 0.12, 0.28), **parts.DARK_FRAME, chamfer=0.02)
    kit.emit()


def switchyard(g, origin, heading, floor: float, line_bearing: float = 0.0, meter: dict | None = None):
    """An outdoor 154 kV bay: step-up transformer, arresters, breaker, disconnector, line gantry,
    the meter kiosk, mesh fence. `origin` is the yard centre (x, z), +a away from the hall.
    Returns the gantry's line attachment points (scene x, y, z) for the line to the substation.
    """
    kit = Kit(g, "Şalt sahası", origin, heading, ground=floor)
    meter_group = kit.group(
        "meter",
        {
            "part": "Yükseltici güç trafosu",
            "info": "Jeneratör gerilimini 154 kV iletim gerilimine yükselten yağlı trafo; santral sayacı bu çıkışı ölçer.",
            **(meter or {}),
        },
    )
    la, lb = 24.0, 18.0
    kit.block((0, floor + 0.04, 0), (la, 0.2, lb), "slab", tint=(0.95, 0.95, 0.92), chamfer=0.0)  # gravel bed
    for side in (-1, 1):
        kit.block(
            (0, floor + 0.12, side * (lb / 2 + 0.1)), (la + 0.4, 0.3, 0.2), "formed_concrete", chamfer=0.02
        )
        kit.block((side * (la / 2 + 0.1), floor + 0.12, 0), (0.2, 0.3, lb), "formed_concrete", chamfer=0.02)
    parts.fence(
        kit,
        [(-la / 2, -lb / 2), (la / 2, -lb / 2), (la / 2, lb / 2), (-la / 2, lb / 2)],
        floor + 0.25,
        gate=(3, lb / 2 - 4.0, 4.0),
    )

    # Transformer on its bund: curb round a gravel pit, two rails, the unit.
    ta = -6.5
    kit.block((ta, floor + 0.3, 0), (6.4, 0.6, 5.2), "board_concrete", chamfer=0.03)
    kit.block((ta, floor + 0.62, 0), (5.8, 0.06, 4.6), "slab", tint=(0.8, 0.8, 0.78), chamfer=0.0)
    for db in (-0.8, 0.8):
        kit.block((ta, floor + 0.85, db), (4.6, 0.5, 0.45), "formed_concrete", chamfer=0.02)
    hv = parts.transformer(kit, (ta, floor + 1.1, 0), group=meter_group)

    # Bay equipment per phase: arresters, current transformers, breaker, disconnector.
    phases = (-3.0, 0.0, 3.0)
    rows = {"arrester": -1.8, "ct": 0.4, "breaker": 2.6, "disconnector": 5.0}
    heads = {}
    for b in phases:
        for name, a in rows.items():
            kit.block((a, floor + 0.35, b), (0.9, 0.7, 0.9), "formed_concrete", chamfer=0.03)
            kit.beam((a, floor + 0.7, b), (a, floor + 3.0, b), 0.28, 0.28, **GALVANISED)
            if name == "arrester":
                heads[(name, b)] = parts.insulator(kit, (a, floor + 3.0, b), 1.6, radius=0.11)
            elif name == "ct":
                top = parts.insulator(kit, (a, floor + 3.0, b), 1.4, radius=0.14)
                kit.cylinder(top, top + (0, 0.7, 0), 0.32, "paint", tint=paint((0.52, 0.54, 0.55)), sides=14)
                heads[(name, b)] = top + (0, 0.7, 0)
            elif name == "breaker":
                top = parts.insulator(kit, (a, floor + 3.0, b), 1.8, radius=0.16)
                kit.cylinder(
                    top - (0.5, 0, 0),
                    top + (0.5, 0, 0),
                    0.2,
                    "paint",
                    tint=paint((0.52, 0.54, 0.55)),
                    sides=14,
                )
                kit.block(
                    (a, floor + 1.6, b + 0.5),
                    (0.6, 1.0, 0.4),
                    "paint",
                    tint=paint((0.52, 0.54, 0.55)),
                    chamfer=0.02,
                )
                heads[(name, b)] = top
            else:
                for da in (-0.7, 0.7):
                    parts.insulator(kit, (a + da, floor + 3.0, b), 1.5, radius=0.11)
                kit.beam((a - 0.7, floor + 4.6, b), (a + 0.7, floor + 4.6, b), 0.08, 0.06, **parts.ALUMINIUM)
                heads[(name, b)] = np.array([a + 0.7, floor + 4.6, b])
    for k, b in enumerate(phases):  # tubular bus from the bushings through the bay
        parts.conductor(kit, hv[k], heads[("arrester", b)], radius=0.04, segments=1)
        for first, second in (("arrester", "ct"), ("ct", "breaker"), ("breaker", "disconnector")):
            parts.conductor(kit, heads[(first, b)], heads[(second, b)], radius=0.04, segments=1)

    # Line gantry: two lattice columns and a truss beam; strain strings to each phase. The
    # lattice has a see-through silhouette for the distance (`lattice_lod`).
    ga = 9.5
    near, far = lattice_lod(kit, 0.07)
    for b in (-6.0, 6.0):
        kit.block((ga, floor + 0.3, b), (1.4, 0.6, 1.4), "formed_concrete", chamfer=0.03)
        parts.lattice_column(kit, (ga, floor + 0.6, b), 11.4, 0.9, 0.6, group=near, far=far)
    parts.lattice_beam(
        kit, (ga, floor + 11.6, -6.3), (ga, floor + 11.6, 6.3), depth=0.9, width=0.9, group=near, far=far
    )
    tips = []
    for b in phases:
        hang = parts.insulator(kit, (ga + 0.3, floor + 11.15, b), 1.4, radius=0.12, down=True)
        parts.conductor(kit, heads[("disconnector", b)], hang, sag=0.3)
        tips.append(hang)

    # Meter kiosk by the gate.
    ka, kb = -9.5, 6.0
    kit.block((ka, floor + 0.15, kb), (3.4, 0.3, 2.8), "formed_concrete", chamfer=0.02)
    kit.block(
        (ka, floor + 1.6, kb), (3.0, 2.6, 2.4), "plaster", tint=RENDER_ANNEX, chamfer=0.02, group=meter_group
    )
    kit.block((ka, floor + 2.98, kb), (3.3, 0.16, 2.7), "formed_concrete", chamfer=0.02, group=meter_group)
    parts.door(kit, "a", Opening(ka, 0.9, floor + 0.3, floor + 2.4), kb - 1.2 + 0.02, 0.3, -1)
    for b in (-lb / 2 + 0.8, lb / 2 - 0.8):  # floodlight masts
        kit.cylinder(
            (la / 2 - 0.8, floor, b), (la / 2 - 0.8, floor + 9.0, b), 0.09, **GALVANISED, radius1=0.06
        )
        kit.block((la / 2 - 0.8, floor + 9.1, b), (0.5, 0.25, 0.35), **GALVANISED, chamfer=0.02)
    # Danger signs on the fence, facing out.
    for a in (-6.0, 0.0, 6.0):
        parts.warning_sign(kit, "b", -lb / 2 - 0.03, -1, a, floor + 1.55, size=0.4)
    for b in (-4.0, 4.0):
        parts.warning_sign(kit, "a", la / 2 + 0.03, 1, b, floor + 1.55, size=0.4)
    # Earth-wire peaks on the gantry and the shield wire between them.
    for b in (-6.0, 6.0):
        kit.cylinder((ga, floor + 12.0, b), (ga, floor + 14.0, b), 0.09, radius1=0.035, sides=8, **GALVANISED)
    parts.conductor(kit, (ga, floor + 13.95, -6.0), (ga, floor + 13.95, 6.0), sag=0.12, radius=0.008)
    # Cable trench from the kiosk into the bay: precast covers flush above the gravel.
    for p, q in (((ka + 1.8, 7.6), (6.0, 7.6)), ((1.5, 7.25), (1.5, -4.0))):
        p, q = np.asarray(p, float), np.asarray(q, float)
        length = float(np.linalg.norm(q - p))
        n = max(1, round(length))
        d = (q - p) / length
        for k in range(n):
            c = p + d * (k + 0.5) * length / n
            size = (length / n - 0.02, 0.1, 0.7) if abs(d[0]) > 0.5 else (0.7, 0.1, length / n - 0.02)
            kit.block((c[0], floor + 0.19, c[1]), size, "formed_concrete", chamfer=0.01)
    kit.emit()
    c, s = math.cos(heading), math.sin(heading)
    return [(origin[0] + p[0] * c - p[2] * s, float(p[1]), origin[1] + p[0] * s + p[2] * c) for p in tips]


def lattice_lod(kit: Kit, member: float) -> tuple[str, str]:
    """Groups for lattice steel in two levels of detail: the members (`lod` near) and their
    see-through silhouette (`lod` far). The viewer shows the members while `lodSize` (the main
    member, m) still draws a pixel and a half wide, else the silhouette: thinner members break up
    into dashes that crawl as the camera moves."""
    return (
        kit.group("lattice", {"lod": "near", "lodSize": member}),
        kit.group("lattice-far", {"lod": "far", "lodSize": member}),
    )


def line(g, gantry: list, towers: list[tuple[float, float, float, float]]):
    """The 154 kV line leaving the gantry: lattice towers at (x, z, ground y, heading) and the
    three phase conductors hanging between them."""
    previous = gantry
    for x, z, ground, heading in towers:
        kit = Kit(g, "Enerji nakil hattı direği", (x, z), heading, ground=ground)
        kit.block((0, ground + 0.2, 0), (7.0, 0.6, 7.0), "formed_concrete", chamfer=0.04, ground=ground - 0.3)
        near, far = lattice_lod(kit, 0.12)
        tips = parts.lattice_tower(
            kit, (0, ground + 0.4, 0), 30.0, arms=[(20.0, 4.2), (24.5, 3.6)], spread=5.6, group=near, far=far
        )
        kit.emit()
        c, s = math.cos(heading), math.sin(heading)
        world = [(x + p[0] * c - p[2] * s, float(p[1]) - 1.6, z + p[0] * s + p[2] * c) for p in tips]
        attach = [world[0], world[1], world[3]]  # lower arm both sides, upper arm one side: three phases

        def across(p, c=c, s=s):  # position across the line, in the tower's frame
            return -p[0] * s + p[2] * c

        wire = Kit(g, "İletken", (0.0, 0.0), 0.0, ground=ground)
        for a, b in zip(sorted(previous, key=across), sorted(attach, key=across), strict=True):
            span = math.dist(a, b)
            # Parabolic sag w L^2 / 8T, catenary constant T/w ~1500 m (as on the RES line).
            parts.conductor(wire, a, b, sag=span * span / (8 * 1500.0), radius=0.014, segments=12)
        wire.emit()
        previous = attach


# -- Waterway: weir and intake, tunnel portals, forebay, spill chute, penstock -----------------


def _hoist(kit: Kit, a: float, b: float, deck: float, span: float, along: str = "b", group: str = ""):
    """A gate hoist on a deck: two posts `span` apart (along `along`), a cross beam, the gearbox
    with its motor, handwheel and limit-switch box, the spindle and its rising cover tube."""

    def at(offset, h, side=0.0):
        return (a + side, h, b + offset) if along == "b" else (a + offset, h, b + side)

    for s in (-1, 1):
        kit.beam(at(s * span / 2, deck), at(s * span / 2, deck + 2.0), 0.22, 0.22, **GALVANISED, group=group)
    kit.beam(
        at(-span / 2 - 0.15, deck + 2.1), at(span / 2 + 0.15, deck + 2.1), 0.3, 0.3, **GALVANISED, group=group
    )
    kit.block(at(0.0, deck + 2.5), (0.55, 0.5, 0.55), **MACHINE, chamfer=0.03, group=group)  # gearbox
    kit.cylinder(at(0.28, deck + 2.5), at(0.75, deck + 2.5), 0.16, **MOTOR_BLUE, sides=16, group=group)
    kit.cylinder(at(0.75, deck + 2.5), at(0.82, deck + 2.5), 0.12, **GALVANISED, sides=12, group=group)
    kit.block(
        at(0.5, deck + 2.72), (0.14, 0.1, 0.12), **MOTOR_BLUE, chamfer=0.01, group=group
    )  # terminal box
    kit.cylinder(at(-0.28, deck + 2.5), at(-0.45, deck + 2.5), 0.025, **GALVANISED, sides=8, group=group)
    hub = np.array(at(-0.47, deck + 2.5))
    d = np.array(at(-1.0, deck + 2.5)) - np.array(at(0.0, deck + 2.5))
    d /= np.linalg.norm(d)
    e1 = np.array([0.0, 1.0, 0.0])
    e2 = np.cross(d, e1)
    ring = [hub + 0.22 * (math.cos(t) * e1 + math.sin(t) * e2) for t in np.linspace(0, 2 * math.pi, 25)]
    kit.tube(ring, 0.018, sides=8, caps=(False, False), **RED_PAINT, group=group)
    for k in range(3):
        t = 2 * math.pi * k / 3
        kit.cylinder(
            hub, hub + 0.21 * (math.cos(t) * e1 + math.sin(t) * e2), 0.012, sides=6, **RED_PAINT, group=group
        )
    kit.block(
        at(0.0, deck + 2.5, 0.34), (0.16, 0.2, 0.1), **parts.ALUMINIUM, chamfer=0.01, group=group
    )  # limits
    kit.cylinder(at(0.0, deck + 2.75), at(0.0, deck + 3.9), 0.07, **GALVANISED, sides=12, group=group)
    kit.cylinder(at(0.0, deck + 3.9), at(0.0, deck + 3.95), 0.08, **GALVANISED, sides=12, group=group)
    kit.cylinder(at(0.0, deck + 0.05), at(0.0, deck + 2.25), 0.06, **GALVANISED, sides=8, group=group)


def _screen_bind(kit: Kit, normal: tuple[float, float], bind: dict) -> dict:
    """A `display` bind whose face is drawn the right way round for a screen facing `normal`
    (a, b in the kit's frame) once the kit's heading turns it into the scene."""
    c, s = math.cos(kit.heading), math.sin(kit.heading)
    nx, nz = normal[0] * c - normal[1] * s, normal[0] * s + normal[1] * c
    if abs(nz) >= abs(nx):
        return {**bind, "flip": nz < 0}
    return {**bind, "across": "z", "flip": nx > 0}


def _weir_details(
    kit: Kit, half: float, crest: float, wall_top: float, bench: float, ca: float, cb: float, cw: float
):
    """What the operator meets at the weir: railings and a ladder on the right abutment, the staff
    gauge and a radar level sensor over the pond, the local control panel with its live screen,
    the danger board, life buoys, lighting and CCTV masts, spare stoplogs and the standby diesel
    generator by the control building. Positions are those of a typical small weir (ASSUMPTION)."""
    river = half  # river face of the right abutment (+b is the bank)
    top_b = half + 0.6
    parts.railing(kit, [(-11.8, wall_top, river + 0.08), (2.9, wall_top, river + 0.08)], spacing=1.6)
    # Staff gauge on the river face, in the pond upstream of the crest.
    ga, g0, g1 = -6.0, crest - 1.5, wall_top - 0.15
    kit.block((ga, (g0 + g1) / 2, river - 0.012), (0.16, g1 - g0, 0.024), **parts.SIGN_WHITE, chamfer=0.0)
    for k in range(int((g1 - g0) / 0.1)):
        y = g0 + 0.05 + 0.1 * k
        if k % 10 == 0:
            kit.block((ga, y, river - 0.026), (0.16, 0.04, 0.006), **RED_PAINT, chamfer=0.0)
        elif k % 2 == 0:
            kit.block((ga - 0.04, y, river - 0.026), (0.08, 0.05, 0.006), **parts.SIGN_BLACK, chamfer=0.0)
    # Ladder on the river face below the crest, from the apron to the top.
    for s in (-0.22, 0.22):
        kit.cylinder(
            (1.4 + s, crest - 2.0, river - 0.18),
            (1.4 + s, wall_top + 1.0, river - 0.18),
            0.025,
            sides=8,
            **GALVANISED,
        )
        for y in (crest - 1.0, wall_top - 0.3):
            kit.block((1.4 + s, y, river - 0.09), (0.04, 0.04, 0.18), **GALVANISED, chamfer=0.0)
    for y in np.arange(crest - 1.8, wall_top, 0.3):
        kit.cylinder((1.18, y, river - 0.18), (1.62, y, river - 0.18), 0.016, sides=6, **GALVANISED)
    # Radar level sensor on an arm over the pond, its junction box on the post.
    pa = -8.5
    kit.cylinder((pa, wall_top, top_b), (pa, wall_top + 2.0, top_b), 0.05, sides=10, **GALVANISED)
    kit.beam((pa, wall_top + 1.9, top_b), (pa, wall_top + 1.9, river - 1.3), 0.06, 0.06, **GALVANISED)
    kit.cylinder(
        (pa, wall_top + 1.87, river - 1.25),
        (pa, wall_top + 1.62, river - 1.25),
        0.09,
        radius1=0.06,
        sides=14,
        **parts.ALUMINIUM,
    )
    kit.block((pa, wall_top + 1.1, top_b - 0.08), (0.25, 0.3, 0.12), **parts.SIGN_WHITE, chamfer=0.01)
    # Local control panel on the bench, facing downstream (towards the control building and the
    # access): stainless cabinet on a plinth under a canopy, live screen, lamps, emergency stop.
    pa, pb = 1.6, half + 3.4
    fa = pa + 0.226  # front face
    kit.block((pa, bench + 0.1, pb), (0.7, 0.2, 1.1), "formed_concrete", chamfer=0.02)
    kit.block((pa, bench + 1.1, pb), (0.45, 1.8, 1.0), **STAINLESS_BOX, chamfer=0.01)
    screen = kit.group(
        "weir-panel",
        {
            "equipmentId": "intake-1",
            "part": "Regülatör yerel kumanda panosu",
            "bind": _screen_bind(
                kit,
                (1.0, 0.0),
                {
                    "effect": "display",
                    "title": "REGÜLATÖR",
                    "rows": [
                        ["intake-1", "water_level", "Su seviyesi", "m", 2],
                        ["intake-1", "river_flow", "Nehir debisi", "m³/s", 2],
                        ["intake-1", "environmental_flow", "Can suyu", "m³/s", 2],
                        ["intake-1", "spill_flow", "Savaktan aşan", "m³/s", 2],
                        ["intake-1", "rack_differential", "Izgara kaybı", "cm", 1],
                    ],
                },
            ),
        },
    )
    kit.block((fa + 0.004, bench + 1.45, pb + 0.15), (0.008, 0.34, 0.44), **DARK_BOX, chamfer=0.0)
    kit.block(
        (fa + 0.01, bench + 1.45, pb + 0.15), (0.002, 0.3, 0.4), material="screen", chamfer=0.0, group=screen
    )
    for k, mat in enumerate((RED_PAINT, parts.SIGN_GREEN, parts.SIGN_YELLOW)):
        y = bench + 1.55 - 0.12 * k
        kit.cylinder((fa, y, pb - 0.25), (fa + 0.03, y, pb - 0.25), 0.025, sides=12, **mat)
    kit.block((fa + 0.02, bench + 1.12, pb - 0.25), (0.04, 0.1, 0.1), **parts.SIGN_YELLOW, chamfer=0.005)
    kit.cylinder(
        (fa + 0.04, bench + 1.12, pb - 0.25),
        (fa + 0.07, bench + 1.12, pb - 0.25),
        0.035,
        sides=12,
        **RED_PAINT,
    )
    kit.block((fa + 0.02, bench + 1.0, pb - 0.42), (0.03, 0.16, 0.03), **DARK_BOX, chamfer=0.003)
    kit.block(
        (pa - 0.1, bench + 2.12, pb),
        (0.9, 0.06, 1.3),
        "sheet",
        tint=ROOF,
        metal=0.35,
        rough=0.8,
        chamfer=0.005,
    )
    for s in (-1, 1):
        kit.cylinder(
            (pa - 0.3, bench + 0.2, pb + s * 0.6),
            (pa - 0.3, bench + 2.1, pb + s * 0.6),
            0.035,
            sides=8,
            **GALVANISED,
        )
    kit.cylinder((pa - 0.2, bench + 0.2, pb), (pa - 0.2, bench - 0.3, pb), 0.05, sides=8, **GALVANISED)
    # Danger board at the bank, facing those who come from the bench: sudden water rise.
    da, db = 4.2, half + 1.6
    for s in (-1, 1):
        kit.cylinder(
            (da + s * 0.55, bench, db), (da + s * 0.55, bench + 2.3, db), 0.04, sides=8, **GALVANISED
        )
    kit.block((da, bench + 1.75, db + 0.03), (1.3, 0.95, 0.02), **parts.SIGN_WHITE, chamfer=0.0)
    parts.warning_sign(kit, "b", db + 0.04, 1, da, bench + 1.97, size=0.42)
    for k, w in enumerate((1.05, 0.9, 1.0)):
        kit.block(
            (da, bench + 1.62 - 0.11 * k, db + 0.045),
            (w, 0.05, 0.004),
            **(RED_PAINT if k == 0 else parts.SIGN_BLACK),
            chamfer=0.0,
        )
    # Life buoys on posts by the abutment and the sand-trap inlet.
    for ba, bb, h in ((-3.5, half + 1.0, wall_top), (9.0, half + 3.0, bench)):
        kit.cylinder((ba, h, bb), (ba, h + 1.6, bb), 0.04, sides=8, **GALVANISED)
        kit.block((ba, h + 1.3, bb - 0.05), (0.75, 0.75, 0.02), **parts.SIGN_WHITE, chamfer=0.0)
        ring = [
            (ba + 0.3 * math.cos(t), h + 1.3 + 0.3 * math.sin(t), bb - 0.11)
            for t in np.linspace(0, 2 * math.pi, 33)
        ]
        kit.tube(ring, 0.055, sides=10, caps=(False, False), **BUOY)
    # Lighting masts (LED heads on an arm) and a CCTV camera on the one by the panel.
    for ma, mb, h, cctv in (
        (-10.0, half + 0.9, wall_top, False),
        (2.8, half + 2.2, bench, True),
        (13.0, half + 2.6, bench, False),
    ):
        kit.cylinder((ma, h, mb), (ma, h + 6.5, mb), 0.07, radius1=0.05, sides=10, **GALVANISED)
        kit.cylinder((ma, h, mb), (ma, h + 0.4, mb), 0.12, sides=10, **GALVANISED)
        kit.beam((ma, h + 6.4, mb), (ma, h + 6.6, mb - 1.2), 0.05, 0.05, **GALVANISED)
        kit.block((ma, h + 6.62, mb - 1.25), (0.3, 0.08, 0.55), **DARK_BOX, chamfer=0.01)
        kit.block((ma, h + 6.575, mb - 1.25), (0.24, 0.01, 0.45), material="luminaire", chamfer=0.0)
        if cctv:
            kit.block((ma, h + 5.2, mb - 0.15), (0.12, 0.08, 0.2), **GALVANISED, chamfer=0.0)
            kit.block((ma - 0.05, h + 5.12, mb - 0.35), (0.32, 0.14, 0.14), **parts.SIGN_WHITE, chamfer=0.02)
            kit.block((ma - 0.22, h + 5.12, mb - 0.35), (0.02, 0.1, 0.1), material="void", chamfer=0.0)
    # Spare stoplogs for the flushing bay on sleepers.
    sa, sb = 4.0, half + 6.5
    for s in (-1, 1):
        kit.block((sa + s * 1.0, bench + 0.06, sb), (0.15, 0.12, 1.4), "formed_concrete", chamfer=0.01)
    for k in range(4):
        kit.block(
            (sa, bench + 0.27 + 0.3 * (k // 2), sb - 0.3 + 0.6 * (k % 2)),
            (2.9, 0.28, 0.24),
            **GATE,
            chamfer=0.01,
        )
    # Standby diesel generator in its canopy beside the control building, with the exhaust.
    ga, gb = ca + 1.0, cb + cw / 2 + 1.4
    kit.block((ga, bench + 0.1, gb), (2.8, 0.2, 1.4), "formed_concrete", chamfer=0.02)
    kit.block((ga, bench + 0.9, gb), (2.5, 1.4, 1.1), **GENSET, chamfer=0.03)
    for k in range(6):
        kit.block((ga + 0.6 + 0.1 * k, bench + 1.0, gb - 0.56), (0.05, 0.8, 0.02), **DARK_BOX, chamfer=0.0)
    kit.block((ga - 0.6, bench + 1.0, gb - 0.56), (0.8, 0.9, 0.012), **GENSET, chamfer=0.005)
    kit.block((ga - 0.3, bench + 1.0, gb - 0.575), (0.03, 0.14, 0.03), **DARK_BOX, chamfer=0.003)
    kit.cylinder(
        (ga - 1.0, bench + 1.6, gb + 0.3), (ga - 1.0, bench + 2.3, gb + 0.3), 0.06, sides=10, **DARK_BOX
    )
    kit.cylinder(
        (ga - 1.0, bench + 2.3, gb + 0.3), (ga - 1.2, bench + 2.45, gb + 0.3), 0.06, sides=10, **DARK_BOX
    )


def _rack(kit: Kit, p0, p1, span: float, pitch: float, along: str, group: str = ""):
    """Trash-rack bars from the line through p0 to the line through p1, `span` wide across, with the
    two cross bars that hold them. p0, p1 are (a, h, b) at the middle of the rack."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    across = np.array([0.0, 0.0, 1.0]) if along == "b" else np.array([1.0, 0.0, 0.0])
    count = int(span / pitch)
    for k in range(count + 1):
        o = across * (-span / 2 + k * span / count)
        kit.beam(p0 + o, p1 + o, 0.025, 0.1, **RACK, chamfer=0.0, group=group)
    for p in (p0, p1):
        kit.beam(p - across * span / 2, p + across * span / 2, 0.14, 0.14, **RACK, chamfer=0.0, group=group)


def intake(
    g,
    origin,
    heading,
    lay,
    crest: float,
    base: float,
    apron: float,
    bench: float,
    st: tuple[float, float],
    extras: dict,
    rack_bind: dict,
    spill_bind: dict,
) -> dict:
    """The Tyrolean weir and the intake works on the right bank.

    Frame of the weir: +a downstream, +b to the right bank (the headrace side); levels in scene y.
    The weir: an ogee body with the bottom rack in its crest, a stilling apron with baffle blocks
    and an end sill, a flushing bay with a slide gate on the left, a pool-and-slot fish pass on the
    left bank. The water caught by the rack runs in a buried conduit to the twin-chamber sand trap
    on the right-bank bench (`bench`, centre `st`), then over its outlet weir into the outlet basin.
    A small control building stands on the bench by the weir.
    Returns the outlet basin's exit (a, b) on the hill side and the channel invert (scene y).
    """
    half = lay.weir_length / 2
    st_len, st_wid, st_dep = lay.sand_trap
    kit = Kit(g, "Regülatör", origin, heading, ground=apron, water=apron + 0.4, extras=extras)
    if "screen" not in g.materials:  # the local panel's screen and the mast lights
        g.material("screen", (0.02, 0.05, 0.08), 0.0, 0.2, emissive=(0.10, 0.32, 0.52))
    if "luminaire" not in g.materials:
        g.material("luminaire", (0.80, 0.82, 0.83), 0.0, 0.15)
    rack = kit.group("rack", rack_bind)
    spill = kit.group("spill", spill_bind)
    wall_top = crest + 2.5

    # Weir body, flushing bay sill and the pier between them.
    pier = -half + 3.2
    body = [
        (-3.0, base),
        (9.0, base),
        (9.0, apron + 0.5),
        (8.5, apron + 0.5),
        (8.2, apron),
        (2.6, apron),
        (1.1, crest - 0.35),
        (-1.1, crest),
        (-3.0, crest),
    ]
    kit.prism(body, "b", pier + 0.4, half - pier - 0.4, surface="board_concrete")
    sill = [(-3.0, base), (9.0, base), (9.0, apron + 0.5), (8.5, apron + 0.5), (8.2, apron), (-3.0, apron)]
    kit.prism(sill, "b", -half, pier - 0.4 + half, surface="board_concrete")
    kit.block(
        (1.25, (base + wall_top) / 2, pier), (9.5, wall_top - base, 0.8), "board_concrete", chamfer=0.08
    )
    kit.cylinder((-3.5, base, pier), (-3.5, wall_top, pier), 0.4, "board_concrete", sides=12)  # pier nose
    for b in np.arange(pier + 1.6, half - 0.6, 2.0):  # baffle blocks on the apron
        kit.block((5.0, apron + 0.3, b), (0.7, 0.6, 0.7), "board_concrete", chamfer=0.05)

    # Abutments: training walls on both banks, stepping down past the apron.
    side = [(-12.0, base), (10.0, base), (10.0, crest + 0.8), (3.0, wall_top), (-12.0, wall_top)]
    for at in (half, -half - 1.2):
        kit.prism(side, "b", at, 1.2, surface="board_concrete")

    # Bottom rack in the crest, over the collection gallery (dark between the bars).
    rz = half - lay.rack_length / 2 - 0.5
    slope = 0.35 / 2.2
    a0, a1 = -lay.rack_width / 2, lay.rack_width / 2
    h0, h1 = crest - (a0 + 1.1) * slope, crest - (a1 + 1.1) * slope
    kit.beam((a0, h0 + 0.01, rz), (a1, h1 + 0.01, rz), lay.rack_length, 0.01, material="void", chamfer=0.0)
    _rack(kit, (a0 - 0.05, h0 + 0.06, rz), (a1 + 0.05, h1 + 0.06, rz), lay.rack_length, 0.1, "b", group=rack)

    # Water spilling over the crest and down the face (opacity follows the spill flow).
    sheet = [
        (-3.0, crest + 0.28),
        (1.1, crest - 0.23),
        (2.6, apron + 0.14),
        (3.6, apron + 0.14),
        (3.6, apron + 0.05),
        (2.6, apron + 0.05),
        (1.1, crest - 0.32),
        (-3.0, crest + 0.03),
    ]
    kit.prism(sheet, "b", pier + 0.4, half - pier - 0.4, material="water-spill", group=spill)

    # Flushing gate: leaf in its slot, the bridge from the abutment to the pier, the hoist.
    bay = (-half + pier - 0.4) / 2
    kit.block(
        (-1.6, (apron + crest + 0.4) / 2, bay),
        (0.25, crest + 0.4 - apron, pier - 0.4 + half + 0.2),
        **GATE,
        chamfer=0.02,
    )
    deck_b0, deck_b1 = -half - 1.2, pier + 0.4
    kit.block(
        (-1.6, wall_top - 0.25, (deck_b0 + deck_b1) / 2),
        (2.2, 0.5, deck_b1 - deck_b0),
        "formed_concrete",
        chamfer=0.03,
    )
    _hoist(kit, -1.6, bay, wall_top, 2.4)
    for a in (-2.6, -0.6):
        parts.railing(kit, [(a, wall_top, deck_b0 + 0.1), (a, wall_top, deck_b1 - 0.1)], spacing=1.2)

    # Fish pass: stepped pools with a vertical slot in each cross wall, left bank.
    pools, length, step = 8, 3.6, 0.22
    b_in, b_out = -half - 1.2, -half - 3.4
    mid_b = (b_in + b_out) / 2
    for k in range(pools):
        a_lo = -8.0 + k * length
        w = crest - 0.2 - k * step
        floor = w - 0.9
        mid = a_lo + length / 2
        kit.block(
            (mid, floor - 0.3, mid_b),
            (length + 0.02, 0.6, b_in - b_out + 0.8),
            "board_concrete",
            chamfer=0.02,
            water=w,
        )
        for bw in (b_in + 0.2, b_out - 0.2):
            kit.block(
                (mid, (floor - 0.6 + w + 0.6) / 2, bw),
                (length + 0.02, w + 1.2 - floor, 0.4),
                "board_concrete",
                chamfer=0.03,
                water=w,
            )
        if k < pools - 1:
            end_a = a_lo + length
            kit.block(
                (end_a, (floor + w + 0.3) / 2, b_out + 0.25),
                (0.25, w + 0.3 - floor, 0.5),
                "board_concrete",
                chamfer=0.02,
                water=w,
            )
            kit.block(
                (end_a, (floor + w + 0.3) / 2, (b_out + 0.85 + b_in) / 2),
                (0.25, w + 0.3 - floor, b_in - b_out - 0.85),
                "board_concrete",
                chamfer=0.02,
                water=w,
            )
        kit.block((mid, w, mid_b), (length, 0.02, b_in - b_out), material="water", chamfer=0.0)

    # Collection conduit, buried under the bench: its cover strip and manholes.
    st_a, st_b = st
    a_in = st_a - st_len / 2
    c0, c1 = np.array([0.8, bench + 0.06, half + 1.2]), np.array([a_in - 4.0, bench + 0.06, st_b - 2.0])
    kit.beam(c0, c1, 2.4, 0.16, "slab", chamfer=0.02)
    for t in (0.3, 0.75):
        p = c0 + (c1 - c0) * t
        kit.cylinder(p + (0, 0.08, 0), p + (0, 0.12, 0), 0.35, "tread", metal=0.6, sides=16)

    # Inlet chamber (covered) with a handwheel gate per sand-trap chamber.
    kit.block((a_in - 2.0, bench - 0.35, st_b), (4.0, 1.3, st_wid + 1.0), "formed_concrete", chamfer=0.04)
    for b in (st_b - st_wid / 4, st_b + st_wid / 4):
        kit.cylinder((a_in - 2.0, bench + 0.3, b), (a_in - 2.0, bench + 1.1, b), 0.08, **GALVANISED, sides=8)
        kit.cylinder((a_in - 2.0, bench + 1.1, b), (a_in - 2.0, bench + 1.15, b), 0.35, **MACHINE, sides=16)

    # Sand trap: two chambers, outlet weir, outlet basin, walkways.
    s_floor = bench - st_dep
    water = bench - 0.6
    a_out = st_a + st_len / 2
    a_end = a_out + 6.5
    b0, b1 = st_b - st_wid / 2, st_b + st_wid / 2
    top = bench + 0.3
    invert = s_floor + 1.0
    trap = dict(surface="board_concrete", chamfer=0.03, water=water)
    kit.block(((a_in + a_end) / 2, s_floor - 0.3, st_b), (a_end - a_in + 1.0, 0.6, st_wid + 1.0), **trap)
    kit.block(
        ((a_out + a_end) / 2, (s_floor + invert) / 2, st_b), (a_end - a_out, invert - s_floor, st_wid), **trap
    )
    parts.wall(kit, "a", a_in - 0.5, a_end + 0.5, b0 - 0.25, 0.5, s_floor - 0.6, top, **trap)
    parts.wall(
        kit, "a", a_in - 0.5, a_out + 0.25, b1 + 0.25, 0.5, s_floor - 0.6, top, **trap
    )  # open at the basin
    for a in (a_in - 0.25, a_end + 0.25):
        parts.wall(kit, "b", b0 - 0.5, b1 + 0.5, a, 0.5, s_floor - 0.6, top, **trap)
    parts.wall(kit, "a", a_in, a_out, st_b, 0.4, s_floor, top, **trap)  # divide wall
    parts.wall(kit, "b", b0, b1, a_out, 0.5, s_floor, water - 0.15, **trap)  # outlet weir
    kit.block(
        ((a_in + a_out) / 2, top + 0.03, st_b), (a_out - a_in, 0.06, 1.0), "tread", metal=0.6, chamfer=0.0
    )
    for db in (-0.5, 0.5):
        parts.railing(kit, [(a_in, top + 0.06, st_b + db), (a_out - 1.5, top + 0.06, st_b + db)], toe=False)
    kit.block((a_out - 0.9, top + 0.03, st_b), (1.4, 0.06, st_wid), "tread", metal=0.6, chamfer=0.0)  # bridge
    for b in (st_b - st_wid / 4, st_b + st_wid / 4):  # flushing gates of the chambers
        _hoist(kit, a_out - 0.9, b, top + 0.06, 1.2, along="a")
    parts.railing(
        kit,
        [
            (a_in - 4.0, top, b0 - 0.35),
            (a_end + 0.3, top, b0 - 0.35),
            (a_end + 0.3, top, b1 + 0.35),
            (a_end - 0.2, top, b1 + 0.35),
        ],
    )
    parts.railing(kit, [(a_out + 0.4, top, b1 + 0.35), (a_in - 4.0, top, b1 + 0.35)])
    for (m0, m1), (n0, n1) in (
        ((a_in - 4.0, a_end + 2.5), (b0 - 2.5, b0 - 0.5)),
        ((a_in, a_out + 0.5), (b1 + 0.5, b1 + 2.5)),
        ((a_end + 0.5, a_end + 2.5), (b0 - 0.5, b1 + 0.5)),
    ):  # paved margin at bench level
        kit.block(((m0 + m1) / 2, bench - 0.1, (n0 + n1) / 2), (m1 - m0, 0.3, n1 - n0), "slab", chamfer=0.02)
    kit.block(((a_in + a_out) / 2, water, st_b), (st_len, 0.02, st_wid), material="water", chamfer=0.0)
    kit.block(
        ((a_out + a_end) / 2, invert + 1.6, st_b),
        (a_end - a_out - 0.25, 0.02, st_wid),
        material="water",
        chamfer=0.0,
    )

    # Control building by the weir: rendered walls, windows to the river, a pitched sheet roof.
    ca, cb, cl, cw = 6.5, st_b + 4.3, 7.0, 6.0
    floor_c = bench + 0.3
    eave = floor_c + 3.3
    kit.block((ca, bench + 0.05, cb), (cl + 0.5, 0.5, cw + 0.5), "formed_concrete", chamfer=0.03)
    river_windows = [
        Opening(ca - 1.7, 1.4, floor_c + 0.9, floor_c + 2.2),
        Opening(ca + 1.5, 1.4, floor_c + 0.9, floor_c + 2.2),
    ]
    for plane, out, windows in (
        (cb - cw / 2 + 0.15, -1, river_windows),
        (cb + cw / 2 - 0.15, 1, [Opening(ca, 1.2, floor_c + 0.9, floor_c + 2.2)]),
    ):
        parts.wall(kit, "a", ca - cl / 2, ca + cl / 2, plane, 0.3, floor_c, eave, windows, tint=RENDER_ANNEX)
        for o in windows:
            parts.window(kit, "a", o, plane, 0.3, out)
    door_o = Opening(cb - 1.0, 1.0, floor_c, floor_c + 2.1)
    end_windows = {
        1: [door_o, Opening(cb + 1.3, 1.2, floor_c + 0.9, floor_c + 2.2)],
        -1: [Opening(cb, 1.2, floor_c + 0.9, floor_c + 2.2)],
    }
    for out, openings in end_windows.items():
        plane = ca + out * (cl / 2 - 0.15)
        parts.wall(
            kit,
            "b",
            cb - cw / 2 + 0.3,
            cb + cw / 2 - 0.3,
            plane,
            0.3,
            floor_c,
            eave,
            openings,
            tint=RENDER_ANNEX,
        )
        for o in openings:
            if o is door_o:
                parts.door(kit, "b", o, plane, 0.3, out)
            else:
                parts.window(kit, "b", o, plane, 0.3, out)
    kit.block(
        (ca + cl / 2 + 0.5, floor_c + 2.45, door_o.at), (1.0, 0.12, 1.8), "formed_concrete", chamfer=0.02
    )  # canopy
    rise = (cw / 2 + 0.4) * math.tan(math.radians(17.0))
    for s in (-1, 1):
        kit.beam(
            (ca, eave + 0.02, cb + s * (cw / 2 + 0.4)),
            (ca, eave + rise + 0.02, cb),
            cl + 0.8,
            0.1,
            "sheet",
            tint=ROOF,
            metal=0.35,
            rough=0.85,
            chamfer=0.01,
        )
    gable = [(cb - cw / 2, eave), (cb + cw / 2, eave), (cb, eave + rise - 0.1)]
    for at in (ca - cl / 2, ca + cl / 2 - 0.3):
        kit.prism(gable, "a", at, 0.3, surface="plaster", tint=RENDER_ANNEX)
    kit.cylinder(
        (ca - cl / 2 - 0.4, eave + rise + 0.07, cb),
        (ca + cl / 2 + 0.4, eave + rise + 0.07, cb),
        0.12,
        "sheet",
        tint=ROOF,
        sides=8,
    )
    _weir_details(kit, half, crest, wall_top, bench, ca, cb, cw)
    kit.emit()
    return {"exit": ((a_out + a_end) / 2, b1 + 0.25), "invert": invert}


def portal(
    g,
    name: str,
    origin,
    heading: float,
    invert: float,
    diameter: float,
    ground: float,
    approach: float,
    hill: float,
    extras: dict | None = None,
    water: float | None = None,
) -> tuple[float, float, float]:
    """A tunnel portal: the headwall round a horseshoe opening, dark inside, and the approach
    channel whose walls rise to the headwall as wing walls.

    Frame: +a into the hill along the tunnel, b across; `invert`, `ground` (the level beside
    the channel) and `hill` (the slope just behind the headwall) in scene y; the channel runs
    `approach` m out of the portal. The headwall rises to meet the slope, within reason.
    Returns the tunnel axis point 4 m inside the portal (scene x, y, z), where the tunnel
    alignment starts.
    """
    kit = Kit(
        g, name, origin, heading, ground=ground, water=invert + 1.6 if water is None else water, extras=extras
    )
    r = diameter / 2
    top = max(invert + diameter + 2.0, min(hill - 0.3, invert + diameter + 6.0))
    wide = r + 2.6
    arc = [(r * math.cos(t), invert + r + r * math.sin(t)) for t in np.linspace(math.pi, 0.0, 13)]
    headwall = [
        (-wide, invert - 0.5),
        (-r, invert - 0.5),
        *arc,
        (r, invert - 0.5),
        (wide, invert - 0.5),
        (wide, top),
        (-wide, top),
    ]
    kit.prism(headwall, "a", 0.0, 1.0, surface="board_concrete")
    kit.block((0.5, top + 0.12, 0.0), (1.4, 0.24, 2 * wide + 0.2), "formed_concrete", chamfer=0.02)
    kit.prism(
        [(-r, invert), *arc, (r, invert)], "a", 0.9, 0.1, material="void"
    )  # the tunnel, dark behind the face
    kit.block(
        ((1.0 - approach) / 2, invert - 0.3, 0.0),
        (approach + 1.0, 0.6, diameter + 1.0),
        "board_concrete",
        chamfer=0.0,
    )
    slope_end = -min(4.0, approach - 0.5)
    for at in (r, -r - 0.5):
        wing = [
            (-approach, invert - 0.6),
            (0.0, invert - 0.6),
            (0.0, top),
            (slope_end, ground + 0.3),
            (-approach, ground + 0.3),
        ]
        kit.prism(wing, "b", at, 0.5, surface="board_concrete")
    for s in (-1, 1):
        parts.railing(
            kit,
            [(-approach + 0.3, ground + 0.3, s * (r + 0.25)), (slope_end, ground + 0.3, s * (r + 0.25))],
            toe=False,
        )
    if water is not None:
        kit.block(
            ((0.9 - approach) / 2, water, 0.0),
            (approach + 0.9, 0.02, diameter),
            material="water",
            chamfer=0.0,
        )
    kit.emit()
    x, z = kit.world(4.0, 0.0)
    return (x, invert + r, z)


def forebay(
    g,
    origin,
    heading: float,
    end: float,
    lay,
    floor: float,
    top: float,
    level: float,
    spill_crest: float,
    spill_length: float,
    inlet_invert: float,
    inlet_width: float,
    extras: dict,
    spill_bind: dict,
):
    """The forebay basin and the penstock intake.

    Frame: +a along the contour, +b uphill; the penstock leaves at the `end` (+1 or -1) side of a,
    the headrace channel comes in at the other. Levels in scene y: `floor`, wall `top`, normal
    `level`, side `spill_crest`. Parts: basin walls with the side spillway notch and its trough
    on the downhill side, the intake chamber (inclined trash rack with a rack cleaner, slide gate
    and hoist, air vent) and railings. Returns the trough outlet (scene x, y, z) for the chute.
    """
    fl, fw = lay.forebay_size
    kit = Kit(g, "Yükleme havuzu", origin, heading, ground=top + 0.2, water=level, extras=extras)
    spill = kit.group("spill", spill_bind)
    hyd = dict(surface="board_concrete", chamfer=0.03)
    T = top + 0.4

    def A(u):  # signed position along the basin: u > 0 towards the penstock end
        return end * u

    def span(u0, u1):
        return min(A(u0), A(u1)), max(A(u0), A(u1))

    # Floor, long walls (spill notch downhill), the inlet end wall with the channel opening.
    kit.block((A((6.3 - 0.6) / 2), floor - 0.3, 0.0), (fl + 6.9, 0.6, fw + 1.2), **hyd)
    a0, a1 = span(-fl / 2 - 0.6, fl / 2 + 0.6)
    parts.wall(kit, "a", a0, a1, fw / 2 + 0.3, 0.6, floor - 0.6, T, **hyd)
    parts.wall(
        kit,
        "a",
        a0,
        a1,
        -fw / 2 - 0.3,
        0.6,
        floor - 0.6,
        T,
        [Opening(0.0, spill_length, spill_crest, T + 1.0)],
        **hyd,
    )
    parts.wall(
        kit,
        "b",
        -fw / 2 - 0.6,
        fw / 2 + 0.6,
        A(-fl / 2 - 0.3),
        0.6,
        floor - 0.6,
        T,
        [Opening(0.0, inlet_width, inlet_invert, T + 1.0)],
        **hyd,
    )
    # Spill trough outside the notch, its outlet to the chute in the middle.
    trough = -fw / 2 - 2.1
    kit.block((0.0, spill_crest - 1.3, trough), (spill_length + 1.5, 0.6, 3.0), **hyd)
    parts.wall(
        kit,
        "a",
        -spill_length / 2 - 1.0,
        spill_length / 2 + 1.0,
        -fw / 2 - 3.85,
        0.5,
        spill_crest - 1.6,
        spill_crest + 0.4,
        [Opening(0.0, 2.0, spill_crest - 1.0, spill_crest + 1.0)],
        **hyd,
    )
    for s in (-1, 1):
        parts.wall(
            kit,
            "b",
            -fw / 2 - 4.1,
            -fw / 2 - 0.6,
            s * (spill_length / 2 + 0.75),
            0.5,
            spill_crest - 1.6,
            spill_crest + 0.4,
            **hyd,
        )
    kit.block(
        (0.0, spill_crest - 0.75, trough),
        (spill_length + 1.0, 0.04, 2.9),
        material="water-spill",
        chamfer=0.0,
        group=spill,
    )

    # Intake chamber: transition wall, side and end walls, inclined rack, deck with gate and cleaner.
    parts.wall(
        kit,
        "b",
        -fw / 2 - 0.6,
        fw / 2 + 0.6,
        A(fl / 2 + 0.3),
        0.6,
        floor - 0.6,
        T,
        [Opening(0.0, 7.0, floor, T + 1.0)],
        **hyd,
    )
    c0, c1 = span(fl / 2 + 0.6, fl / 2 + 6.3)
    for s in (-1, 1):
        parts.wall(kit, "a", c0, c1, s * 3.8, 0.6, floor - 0.6, T, **hyd)
    parts.wall(kit, "b", -4.1, 4.1, A(fl / 2 + 6.0), 0.6, floor - 0.6, T, **hyd)
    _rack(kit, (A(fl / 2 + 0.7), floor + 0.1, 0.0), (A(fl / 2 + 1.9), T - 0.35, 0.0), 6.9, 0.12, "b")
    d0, d1 = span(fl / 2 + 1.9, fl / 2 + 6.3)
    kit.block(((d0 + d1) / 2, T - 0.2, 0.0), (d1 - d0, 0.4, 8.2), "formed_concrete", chamfer=0.03)
    _hoist(kit, A(fl / 2 + 3.6), 0.0, T, 3.4)
    kit.block((A(fl / 2 + 3.6), T + 0.3, 0.0), (0.3, 0.6, 3.2), **GATE, chamfer=0.02)  # gate leaf, raised
    vent = np.array([A(fl / 2 + 5.3), T, -2.6])
    kit.cylinder(vent, vent + (0, 3.0, 0), 0.3, **PIPE, sides=14)
    kit.cylinder(vent + (0, 3.0, 0), vent + (0, 3.3, 0), 0.5, **PIPE, sides=14)
    for u in (fl / 2 + 2.1, fl / 2 + 3.0):  # rack cleaner rails along the deck
        kit.beam((A(u), T + 0.04, -3.9), (A(u), T + 0.04, 3.9), 0.1, 0.08, **parts.DARK_FRAME, chamfer=0.0)
    kit.block((A(fl / 2 + 2.55), T + 1.0, 1.8), (1.5, 1.8, 1.8), **MACHINE, chamfer=0.05)
    kit.beam((A(fl / 2 + 2.3), T + 1.7, 1.8), (A(fl / 2 + 1.1), T - 0.9, 1.8), 0.25, 0.3, **MACHINE)
    kit.block((A(fl / 2 + 1.05), T - 1.05, 1.8), (0.3, 0.4, 2.2), **MACHINE, chamfer=0.02)  # rake
    # Paved margin round the walls at bench level (also hides where the ground meets them).
    margins = [
        ((-fl / 2 - 2.6, fl / 2 + 0.6), (fw / 2 + 0.6, fw / 2 + 2.6)),
        ((-fl / 2 - 2.6, -spill_length / 2 - 1.25), (-fw / 2 - 2.6, -fw / 2 - 0.6)),
        ((spill_length / 2 + 1.25, fl / 2 + 0.6), (-fw / 2 - 2.6, -fw / 2 - 0.6)),
        ((fl / 2 + 0.6, fl / 2 + 8.3), (4.1, 6.1)),
        ((fl / 2 + 0.6, fl / 2 + 8.3), (-6.1, -4.1)),
        ((fl / 2 + 6.3, fl / 2 + 8.3), (-4.1, 4.1)),
    ]
    margins += [
        ((-fl / 2 - 2.6, -fl / 2 - 0.6), (s * (inlet_width / 2 + 0.5), s * (fw / 2 + 0.6))) for s in (-1, 1)
    ]
    for (u0, u1), (b0, b1) in margins:
        m0, m1 = span(u0, u1)
        kit.block(
            ((m0 + m1) / 2, top + 0.1, (b0 + b1) / 2), (m1 - m0, 0.3, abs(b1 - b0)), "slab", chamfer=0.02
        )
    # Staff gauge on the uphill wall by the intake, life buoys and a danger sign on the rim.
    ga = A(fl / 2 - 2.0)
    kit.block(
        (ga, (floor + T) / 2, fw / 2 - 0.012), (0.16, T - floor, 0.024), **parts.SIGN_WHITE, chamfer=0.0
    )
    for k in range(int((T - floor) / 0.1)):
        y = floor + 0.05 + 0.1 * k
        metre = k % 10 == 0
        style = parts.SIGN_BLACK if k % 2 == 0 else parts.SIGN_WHITE
        if metre:
            kit.block((ga, y, fw / 2 - 0.026), (0.16, 0.04, 0.006), **dict(RED_PAINT), chamfer=0.0)
        elif k % 2 == 0:
            kit.block((ga - 0.04, y, fw / 2 - 0.026), (0.08, 0.05, 0.006), **style, chamfer=0.0)
    for u in (-fl / 4, fl / 4):
        ring = [
            (A(u) + 0.3 * math.cos(t), T + 0.72 + 0.3 * math.sin(t), fw / 2 + 0.38)
            for t in np.linspace(0.0, 2 * math.pi, 33)
        ]
        kit.tube(ring, 0.055, sides=10, caps=(False, False), **BUOY)
        kit.block((A(u), T + 1.05, fw / 2 + 0.33), (0.08, 0.06, 0.06), **GALVANISED, chamfer=0.0)  # hook
    post = (A(-fl / 2 + 1.0), fw / 2 + 0.9)
    kit.cylinder((post[0], T, post[1]), (post[0], T + 2.1, post[1]), 0.04, sides=8, **GALVANISED)
    kit.block((post[0], T + 1.75, post[1] + 0.045), (0.5, 0.5, 0.01), **GALVANISED, chamfer=0.0)
    parts.warning_sign(kit, "b", post[1] + 0.05, 1, post[0], T + 1.72, size=0.45)
    # Railings: basin rim (not over the notch or the openings), deck edges.
    for b in (fw / 2 + 0.3,):
        parts.railing(kit, [(a0 + 0.3, T, b), (a1 - 0.3, T, b)])
    for a_lo, a_hi in ((a0 + 0.3, -spill_length / 2 - 0.3), (spill_length / 2 + 0.3, a1 - 0.3)):
        parts.railing(kit, [(a_lo, T, -fw / 2 - 0.3), (a_hi, T, -fw / 2 - 0.3)])
    parts.railing(kit, [(A(fl / 2 + 6.2), T, -4.0), (A(fl / 2 + 6.2), T, 4.0)])
    for s in (-1, 1):
        parts.railing(kit, [(A(fl / 2 + 1.95), T, s * 4.0), (A(fl / 2 + 6.2), T, s * 4.0)])
        parts.railing(
            kit,
            [(A(-fl / 2 - 0.3), T, s * (inlet_width / 2 + 0.4)), (A(-fl / 2 - 0.3), T, s * (fw / 2 + 0.3))],
        )
    kit.emit()
    x, z = kit.world(0.0, -fw / 2 - 4.2)
    return (x, spill_crest - 1.0, z)


def chute(g, points, width: float, extras: dict, water_bind: dict):
    """The spillway chute: an open concrete channel through `points` (floor level, scene x, y, z)
    and the spilled water in it (opacity follows the spill flow)."""
    kit = Kit(g, "Savak kanalı", (0.0, 0.0), 0.0, ground=points[-1][1], extras=extras)
    flow = kit.group("water", water_bind)
    pts = [np.asarray(p, float) for p in points]
    for p, q in zip(pts, pts[1:], strict=False):
        d = (q - p) / np.linalg.norm(q - p)
        frame = axes(d)
        ey, ez = frame[:, 1], frame[:, 2]
        p0, p1 = p - d * 0.25, q + d * 0.25
        low = min(p[1], q[1]) - 0.3
        kit.beam(p0 - ey * 0.2, p1 - ey * 0.2, width + 0.6, 0.4, "board_concrete", ground=low)
        for s in (-1, 1):
            off = ez * s * (width / 2 + 0.15) + ey * 0.4
            kit.beam(p0 + off, p1 + off, 0.3, 1.2, "board_concrete", ground=low)
        kit.beam(
            p0 + ey * 0.15, p1 + ey * 0.15, width - 0.05, 0.1, material="water-spill", chamfer=0.0, group=flow
        )
    d = pts[-1] - pts[-2]
    turn = yaw(math.atan2(d[2], d[0]))
    kit.block(
        pts[-1] + turn @ np.array([1.5, -0.1, 0.0]),
        (3.0, 0.8, width + 1.6),
        "board_concrete",
        rot=turn,
        chamfer=0.05,
    )
    kit.emit()


def cut_walls(g, name: str, rows, direction, offset: float, thick: float = 0.5) -> None:
    """Concrete retaining walls lining both sides of a cut. `rows` are (x, z, floor, top) in
    scene units, a metre apart along `direction` (unit x, z); the walls stand `offset` m either
    side of the axis, from the cut floor to just above the ground beside it."""
    ux, uz = direction
    kit = Kit(g, name, (0.0, 0.0), 0.0, ground=min(r[2] for r in rows))
    turn = yaw(math.atan2(uz, ux))
    for x, z, floor, top in rows:
        for s in (-1, 1):
            kit.block(
                (x - s * offset * uz, (floor + top) / 2, z + s * offset * ux),
                (1.02, top - floor, thick),
                "board_concrete",
                rot=turn,
                chamfer=0.0,
                ground=floor,
            )
    kit.emit()


def bridge(g, points, width: float) -> None:
    """A road bridge along `points` (scene x, y, z of the road surface): a concrete deck with
    kerbs and parapets on a steel guard rail, abutments at both ends."""
    pts = np.asarray(points, float)
    kit = Kit(g, "Köprü", (0.0, 0.0), 0.0, ground=float(pts[:, 1].min()) - 8.0)
    for a, b in zip(pts[:-1], pts[1:], strict=False):
        mid, run = (a + b) / 2, float(np.hypot(b[0] - a[0], b[2] - a[2]))
        if run < 0.1:
            continue
        turn = yaw(math.atan2(b[2] - a[2], b[0] - a[0]))
        side = np.array([-(b[2] - a[2]), 0.0, b[0] - a[0]]) / run
        kit.block(mid - (0, 0.45, 0), (run + 0.05, 0.9, width + 1.2), "board_concrete", rot=turn, chamfer=0.0)
        kit.block(
            mid - (0, 0.04, 0),
            (run + 0.05, 0.08, width),
            "slab",
            tint=(0.32, 0.32, 0.33),
            rot=turn,
            chamfer=0.0,
        )
        for s_ in (-1, 1):
            edge = mid + side * s_ * (width / 2 + 0.35)
            kit.block(edge + (0, 0.12, 0), (run + 0.05, 0.32, 0.7), "formed_concrete", rot=turn, chamfer=0.01)
            kit.block(
                edge + (0, 0.75, 0),
                (run + 0.05, 0.08, 0.06),
                "paint",
                tint=(0.55, 0.57, 0.58),
                rot=turn,
                chamfer=0.0,
            )
            kit.cylinder(
                edge + (0, 0.28, 0),
                edge + (0, 0.78, 0),
                0.03,
                sides=6,
                surface="paint",
                tint=(0.55, 0.57, 0.58),
            )
    for end, other in ((pts[0], pts[1]), (pts[-1], pts[-2])):
        run = float(np.hypot(other[0] - end[0], other[2] - end[2])) or 1.0
        turn = yaw(math.atan2(other[2] - end[2], other[0] - end[0]))
        kit.block(end - (0, 3.0, 0), (1.5, 5.2, width + 2.0), "board_concrete", rot=turn, chamfer=0.02)
    kit.emit()


def penstock(g, points, diameter: float, ground) -> None:
    """The steel penstock along `points` (axis, scene x, y, z): pipe with stiffener rings, concrete
    saddle piers every 10 m, an anchor block at every bend and at the foot, an expansion joint
    below each anchor. `ground(x, z)` is the finished ground in scene y."""
    kit = Kit(g, "Cebri boru", (0.0, 0.0), 0.0, ground=points[-1][1])
    r = diameter / 2
    pts = [np.asarray(p, float) for p in points]
    for p, q in zip(pts, pts[1:], strict=False):
        seg = q - p
        length = float(np.linalg.norm(seg))
        d = seg / length
        flat = math.hypot(d[0], d[2])
        turn = yaw(math.atan2(d[2], d[0]))
        low = min(ground(p[0], p[2]), ground(q[0], q[2]))
        kit.cylinder(p, q, r, **PIPE, sides=28, caps=False, ground=low)
        for s in np.arange(3.0, length - 1.0, 6.0):  # stiffener rings
            c = p + d * s
            kit.cylinder(c - d * 0.06, c + d * 0.06, r + 0.05, **PIPE, sides=28, ground=low)
        up = np.array([0.0, 1.0, 0.0]) - d * d[1]
        up /= np.linalg.norm(up)
        side = np.cross(d, up)
        for s in np.arange(25.0, length - 10.0, 60.0):  # manholes on top: neck, bolted cover
            c = p + d * s + up * (r - 0.05)
            kit.cylinder(c, c + up * 0.3, 0.33, **PIPE, sides=20, ground=low)
            kit.cylinder(c + up * 0.3, c + up * 0.36, 0.42, **STRAP, sides=20, ground=low)
            for k in range(12):
                t = 2 * math.pi * k / 12
                q0 = c + up * 0.36 + 0.37 * (math.cos(t) * d + math.sin(t) * side)
                kit.cylinder(q0, q0 + up * 0.035, 0.02, sides=6, **STRAP, ground=low)
        for s in np.arange(10.0, length - 5.0, 10.0):  # saddle piers
            c = p + d * s
            g0 = ground(c[0], c[2])
            head = c[1] - r / max(flat, 0.3) + 0.35
            foot = min(g0, head - 0.4) - 0.6
            kit.block(
                (c[0], (head + foot) / 2, c[2]),
                (0.9, head - foot, 1.5 * r),
                "board_concrete",
                rot=turn,
                chamfer=0.04,
                ground=g0,
            )
            kit.cylinder(c - d * 0.2, c + d * 0.2, r + 0.03, **STRAP, sides=28, ground=g0)
    for k in range(1, len(pts)):
        c = pts[k]
        d_in = pts[k] - pts[k - 1]
        d_out = pts[k + 1] - pts[k] if k + 1 < len(pts) else d_in
        h_in, h_out = (
            d_in[[0, 2]] / np.linalg.norm(d_in[[0, 2]]),
            d_out[[0, 2]] / np.linalg.norm(d_out[[0, 2]]),
        )
        mean = h_in + h_out
        turn = yaw(math.atan2(mean[1], mean[0]))
        g0 = ground(c[0], c[2])
        head, foot = c[1] + r + 0.9, min(g0, c[1] - r) - 1.0
        kit.block(
            (c[0], (head + foot) / 2, c[2]),
            (5.0, head - foot, 2 * r + 2.6),
            "board_concrete",
            rot=turn,
            chamfer=0.15,
            ground=g0,
        )
        if k + 1 < len(pts):  # expansion joint below the anchor
            dd = d_out / np.linalg.norm(d_out)
            j = c + dd * 3.6
            kit.cylinder(j - dd * 0.45, j + dd * 0.45, r + 0.09, **PIPE, sides=28, ground=g0)
            for s in (-0.45, 0.45):
                kit.cylinder(j + dd * (s - 0.05), j + dd * (s + 0.05), r + 0.17, **STRAP, sides=28, ground=g0)
    kit.emit()


def manifold(g, start, end, diameter: float, branches) -> None:
    """The collector along the powerhouse wall and one branch per unit: (p0, p1, diameter, extras)."""
    kit = Kit(g, "Kollektör", (0.0, 0.0), 0.0, ground=min(start[1], end[1]))
    kit.cylinder(start, end, diameter / 2, **PIPE, sides=24)
    for k, (p0, p1, d, extras) in enumerate(branches):
        group = kit.group(f"unit-{k + 1}", extras)
        kit.cylinder(p0, p1, d / 2, **PIPE, sides=20, group=group)
    kit.emit()

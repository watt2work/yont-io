"""The control annex of the HES plant seen from inside: the electrical room on the ground floor.

Same frame as the machine hall (`plants.hes.hall`): local metres, plinth top (the annex ground
floor) at y = 0, +a along the hall towards the erection bay, +b across towards the penstock. The
annex stands against the upstream gable, from `a_out` to -L/2; the shell (walls, windows, slabs,
roof) is the site scene's building (`structures.powerhouse`).

Ground floor: lobby with the stair to the upper floor; behind a partition the electrical room with
the generator-voltage switchgear line-up, the station-service (auxiliary) transformer in its
enclosure, the LV station-service board, the DC board with chargers and UPS, the station battery.
The stair leads to the upper floor (stairwell landing behind a partition); the control room up
there is not modelled: the plant is run from the machine hall's unit boards and from yont.io.

Screens carry `display` binds the viewer draws from live samples (see `plants.hes.scene`). The
arrangement, cell count and furniture are a generic small-hydro control building (ASSUMPTION);
nothing is copied from the reference plant.
"""

from __future__ import annotations

import numpy as np

from ..core import parts
from ..core.gltf import Gltf
from ..core.parts import GALVANISED, Opening, paint
from . import structures
from .hall import CABINET, DARK, RED, STAINLESS, STEEL, TREAD, YELLOW, Indoor

UPPER = structures.ANNEX["upper"] - 0.5 + 0.05  # upper slab top above the plinth top (3.8)
SOFFIT = UPPER - 0.3  # ground-floor ceiling (underside of the upper slab)
RAISED = 0.15  # control-room raised floor
ROOF_SOFFIT = structures.ANNEX["height"] - 0.3  # underside of the roof slab

# Plain materials (no library texture): the paint layer's mottling reads as dirt indoors.
WALL = dict(material="wall-paint", chamfer=0.0)
TILE = dict(material="floor-tile")  # raised floor
WHITE = dict(surface="enamel", tint=paint((0.86, 0.87, 0.86)), rough=0.6)
BATTERY = dict(surface="paint", tint=paint((0.13, 0.13, 0.14)), rough=0.6)
RESIN = dict(surface="paint", tint=paint((0.38, 0.40, 0.41)), rough=0.35)  # cast-resin coils
EPOXY_GREY = dict(surface="paint", tint=paint((0.42, 0.43, 0.43)), rough=0.45)
RUBBER = dict(surface="paint", tint=paint((0.03, 0.03, 0.03)), rough=0.9)


def materials(g: Gltf) -> None:
    g.material("mesh", (0.10, 0.11, 0.11), 0.4, 0.6, alpha=0.55)  # expanded-metal guard panels
    g.material("wall-paint", (0.74, 0.74, 0.71), 0.0, 0.9)
    g.material("floor-tile", (0.36, 0.37, 0.37), 0.0, 0.55)


def bounds(L: float) -> tuple[float, float, float]:
    """The inside of the annex: (a0, a1, half width); a1 is the lining on the hall gable, which
    hides the gable columns standing 0.15 m proud of it."""
    a_out = -L / 2 - structures.ANNEX["length"]
    return a_out + 0.3, -L / 2 - 0.17, structures.ANNEX["width"] / 2 - 0.3


def _lamp_batten(kit, a, y, b, length=1.5) -> None:
    kit.block((a, y + 0.04, b), (length, 0.06, 0.16), chamfer=0.005, **WHITE)
    kit.block((a, y, b), (length - 0.06, 0.02, 0.1), chamfer=0.0, material="lamp")


def lamp_points(L: float) -> list[list[float]]:
    """Ceiling lights of the electrical room, for the viewer's point lights."""
    a0, a1, half = bounds(L)
    return [[a0 + x, SOFFIT - 0.25, b] for x in (2.0, 6.0) for b in (1.2, 4.2)]


# -- shared ------------------------------------------------------------------------------------
def stair_and_partitions(g: Gltf, L: float) -> None:
    """The stair from the lobby to the upper landing, its handrails, the railing round the
    stairwell, the partitions of both floors with their doors, floor finishes and skirtings."""
    kit = Indoor(g, "Kumanda binası iç yapı", (0.0, 0.0), 0.0, ground=-100.0)
    a0, a1, half = bounds(L)
    # Painted lining on the shell walls, open at the shell's windows and entrance door
    # (`structures.powerhouse`: three windows per storey on the long sides, the door and four
    # windows per storey in the front).
    a_out = a0 - 0.3
    storeys = (0.0, structures.ANNEX["upper"] - 0.5)
    side = [Opening(a_out + 1.9 + k * 2.6, 1.4, s + 0.9, s + 2.4) for k in range(3) for s in storeys]
    front = [Opening(-1.6, 1.0, 0.0, 2.1), Opening(-1.6, 1.4, storeys[1] + 0.9, storeys[1] + 2.4)]
    front += [Opening(b, 1.4, s + 0.9, s + 2.4) for b in (-4.2, 1.9, 4.2) for s in storeys]
    for sign in (-1, 1):
        parts.wall(kit, "a", a0, a1, sign * (half - 0.011), 0.02, 0.0, ROOF_SOFFIT, side, **WALL)
    parts.wall(kit, "b", -half, half, a0 + 0.011, 0.02, 0.0, ROOF_SOFFIT, front, **WALL)
    parts.wall(kit, "b", -half, half, a1 + 0.01, 0.02, 0.0, ROOF_SOFFIT, [], **WALL)
    h0, h1, w0, w1 = structures.annex_stairwell(L)
    across = w0 + 0.65
    end = parts.stairs(kit, "a", h1, UPPER, 0.0, 1.2, across, -1.0, going=0.27, surface="formed_concrete")
    for b in (across + 0.62, w0 + 0.06):
        parts.railing(kit, [(h1, UPPER, b), (end, 0.0, b)], style=STAINLESS, toe=False, spacing=1.2)
    parts.railing(kit, [(h0, UPPER, w0), (h0, UPPER, w1), (h1 - 0.1, UPPER, w1)], style=STAINLESS)
    # Ground floor: partition between the lobby and the electrical room.
    door = Opening(a0 + 0.9, 1.0, 0.0, 2.1)
    parts.wall(kit, "a", a0, a1, -0.6, 0.2, 0.0, SOFFIT, [door], **WALL)
    parts.door(kit, "a", door, -0.6, 0.2, -1, tint=(0.45, 0.47, 0.48))
    kit.block(((a0 + a1) / 2, 0.003, 0.0), (a1 - a0, 0.006, 2 * half), chamfer=0.0, **EPOXY_GREY)
    # Upper floor: partition between the stair landing and the control room.
    up_door = Opening(a1 - 0.7, 0.9, UPPER + RAISED, UPPER + RAISED + 2.1)
    parts.wall(kit, "a", a0, a1, -3.45, 0.15, UPPER, ROOF_SOFFIT, [up_door], **WALL)
    parts.door(kit, "a", up_door, -3.45, 0.15, -1, tint=(0.55, 0.50, 0.42))
    kit.block(
        (up_door.at, UPPER + RAISED / 2, -3.45 - 0.225), (1.1, RAISED, 0.3), chamfer=0.01, **TILE
    )  # step up to the raised floor
    # Skirtings.
    for y0 in (0.0, UPPER + RAISED):
        b_lo = -0.5 if y0 == 0.0 else -3.375
        for b in (b_lo + 0.006, half - 0.006):
            kit.block(((a0 + a1) / 2, y0 + 0.05, b), (a1 - a0, 0.1, 0.012), chamfer=0.0, **DARK)
        for a in (a0 + 0.006, a1 - 0.006):
            kit.block((a, y0 + 0.05, (b_lo + half) / 2), (0.012, 0.1, half - b_lo), chamfer=0.0, **DARK)
    kit.emit()


# -- ground floor --------------------------------------------------------------------------------
def electrical_room(g: Gltf, L: float, units: int, rated_mw: float) -> dict:
    """Switchgear line-up (a feeder cell per generator, metering, station service, outgoing to the
    step-up transformer, a spare), auxiliary transformer, LV board, DC board, battery. Returns
    label points."""
    kit = Indoor(g, "Elektrik odası", (0.0, 0.0), 0.0, ground=-100.0)
    a0, a1, half = bounds(L)
    w, d, h = 0.75, 1.3, 2.25
    front, back = 1.8, 1.8 + d
    names = [f"G{n}" for n in range(1, units + 1)] + ["ÖLÇÜ", "İÇ İHTİYAÇ", "ÇIKIŞ", "YEDEK"]
    c0 = a0 + 1.6
    kit.block(
        (c0 + len(names) * w / 2, 0.05, (front + back) / 2), (len(names) * w, 0.1, d), chamfer=0.0, **DARK
    )
    # Busbar chamber band along the top and the mimic line across the fronts.
    kit.block(
        (c0 + len(names) * w / 2, 0.1 + h + 0.15, front + 0.35),
        (len(names) * w, 0.3, 0.7),
        chamfer=0.01,
        **CABINET,
    )
    kit.block(
        (c0 + len(names) * w / 2, 1.66, front - 0.007),
        (len(names) * w - 0.1, 0.02, 0.004),
        chamfer=0.0,
        **RED,
    )
    for k, name in enumerate(names):
        a = c0 + (k + 0.5) * w
        kit.block((a, 0.1 + h / 2, (front + back) / 2), (w - 0.01, h, d), chamfer=0.006, **CABINET)
        f = front - 0.004
        for y0, y1 in ((0.15, 0.75), (0.8, 1.55), (1.75, 2.3)):  # cable, breaker and LV compartments
            kit.block((a, (y0 + y1) / 2, f), (w - 0.06, y1 - y0, 0.006), chamfer=0.002, **CABINET)
            kit.block(
                (a + w / 2 - 0.08, (y0 + y1) / 2, f - 0.012), (0.025, 0.12, 0.02), chamfer=0.003, **DARK
            )
        kit.block((a, 2.36, f - 0.005), (0.4, 0.06, 0.004), chamfer=0.0, material="gauge")  # cell name plate
        kit.block(
            (a - 0.05, 1.22, f - 0.005), (0.24, 0.2, 0.006), chamfer=0.0, material="glass"
        )  # viewing window
        kit.block((a - 0.05, 1.22, f - 0.002), (0.22, 0.18, 0.002), chamfer=0.0, **DARK)
        kit.cylinder((a, 0.95, f - 0.004), (a, 0.95, f - 0.012), 0.018, sides=8, **DARK)  # racking hole
        kit.block(
            (a - 0.2, 1.66, f - 0.01),
            (0.06, 0.06, 0.006),
            chamfer=0.0,
            material="led-green" if name != "YEDEK" else "led-red",
        )
        kit.block((a + 0.1, 1.66, f - 0.01), (0.02, 0.1, 0.006), chamfer=0.0, **RED)  # mimic drop
        for i in range(3):  # voltage presence lamps
            kit.cylinder(
                (a - 0.25 + 0.05 * i, 1.48, f),
                (a - 0.25 + 0.05 * i, 1.48, f - 0.01),
                0.01,
                sides=8,
                material="led-amber" if name != "YEDEK" else "led-off",
            )
        # Protection relay with its small display and LEDs in the LV compartment.
        kit.block((a - 0.12, 2.02, f - 0.02), (0.2, 0.26, 0.03), chamfer=0.004, **DARK)
        kit.block((a - 0.12, 2.07, f - 0.036), (0.13, 0.08, 0.002), chamfer=0.0, material="screen")
        for i in range(4):
            kit.cylinder(
                (a - 0.18 + 0.04 * i, 1.95, f - 0.035),
                (a - 0.18 + 0.04 * i, 1.95, f - 0.04),
                0.006,
                sides=6,
                material="led-green" if i < 2 else "led-off",
            )
        # Live multifunction meter on the feeders that carry a signal.
        signal = None
        if name.startswith("G"):
            n = int(name[1:])
            signal = [f"generator-{n}", "active_power", "Aktif güç", "MW", 2]
            state = [f"generator-{n}", "unit_state"]
        elif name == "ÇIKIŞ":
            signal = ["meter-1", "active_power", "Şebekeye", "MW", 2]
            state = None
        kit.block((a + 0.17, 2.02, f - 0.015), (0.2, 0.2, 0.02), chamfer=0.003, **DARK)
        if signal:
            bind = {"effect": "display", "flip": True, "title": name, "rows": [signal]}
            if state:
                bind["state"] = state
            meter = kit.group(f"mv-meter-{name}", {"equipmentId": signal[0], "bind": bind})
            kit.block(
                (a + 0.17, 2.02, f - 0.026), (0.17, 0.15, 0.002), chamfer=0.0, material="screen", group=meter
            )
        else:
            kit.block((a + 0.17, 2.04, f - 0.026), (0.15, 0.06, 0.002), chamfer=0.0, material="screen")
        if k % 2 == 0:
            parts.warning_sign(kit, "b", back + 0.002, 1, a, 1.7, size=0.2)
    # Insulating mat in front, trench covers behind, the operating truck and earthing set.
    lineup = len(names) * w
    kit.block((c0 + lineup / 2, 0.012, front - 0.6), (lineup + 0.4, 0.012, 1.0), chamfer=0.0, **RUBBER)
    for k in range(int(lineup / 0.6)):
        kit.block((c0 + 0.3 + 0.6 * k, 0.01, back + 0.35), (0.58, 0.012, 0.6), chamfer=0.0, **TREAD)
    kit.block((c0 - 0.6, 0.45, front - 0.3), (0.5, 0.06, 0.5), chamfer=0.01, **YELLOW)  # operating truck
    for s in (-1, 1):
        kit.cylinder(
            (c0 - 0.6 + s * 0.2, 0.0, front - 0.3),
            (c0 - 0.6 + s * 0.2, 0.45, front - 0.3),
            0.02,
            sides=8,
            **STEEL,
        )
    kit.cylinder((c0 - 0.6, 0.48, front - 0.3), (c0 - 0.6, 1.1, front - 0.12), 0.015, sides=8, **STEEL)

    # Station-service transformer (cast resin) in a mesh enclosure by the gable.
    ta, tb = a1 - 0.95, 4.45
    kit.block((ta, 0.08, tb), (1.4, 0.16, 1.5), chamfer=0.0, **DARK)
    for i in range(3):
        b = tb - 0.42 + 0.42 * i
        kit.cylinder((ta, 0.3, b), (ta, 1.45, b), 0.17, sides=20, **RESIN)
        for y in (0.4, 1.35):
            kit.cylinder((ta, y, b), (ta, y + 0.05, b), 0.19, sides=20, **DARK)
    for y in (0.25, 1.55):  # core yokes
        kit.block((ta, y, tb), (0.22, 0.12, 1.2), chamfer=0.0, material="lamination")
    for side in (-1, 1):
        kit.block((ta, 0.9, tb + side * 0.6), (0.22, 1.3, 0.1), chamfer=0.0, material="lamination")
    kit.block((ta - 0.2, 1.75, tb), (0.08, 0.08, 1.0), chamfer=0.0, material="copper")
    ea0, ea1, eb0, eb1, eh = a1 - 1.9, a1 - 0.05, 3.5, half - 0.05, 2.2
    for a, b in ((ea0, eb0), (ea0, eb1), (ea1, eb0), (ea1, eb1)):
        kit.block((a, eh / 2, b), (0.05, eh, 0.05), chamfer=0.0, **DARK)
    kit.block((ea0, eh / 2, (eb0 + eb1) / 2), (0.01, eh, eb1 - eb0), chamfer=0.0, material="mesh")
    kit.block(((ea0 + ea1) / 2, eh / 2, eb0), (ea1 - ea0, eh, 0.01), chamfer=0.0, material="mesh")
    kit.block(((ea0 + ea1) / 2, eh, (eb0 + eb1) / 2), (ea1 - ea0, 0.04, eb1 - eb0), chamfer=0.0, **DARK)
    parts.warning_sign(kit, "b", eb0 - 0.01, -1, (ea0 + ea1) / 2, 1.6, size=0.3)
    kit.block(((ea0 + ea1) / 2, 1.2, eb0 - 0.012), (0.3, 0.08, 0.004), chamfer=0.0, material="gauge")

    # LV station-service board along the gable, facing the room (-a).
    lv_front = a1 - 0.6
    for k in range(4):
        b = -0.35 + 0.4 + 0.8 * k
        kit.block((a1 - 0.3, 1.1, b), (0.6, 2.0, 0.79), chamfer=0.006, **CABINET)
        for row in range(5):
            y = 0.45 + 0.3 * row
            kit.block((lv_front - 0.01, y, b), (0.02, 0.2, 0.6), chamfer=0.002, **CABINET)
            kit.block(
                (lv_front - 0.035, y, b - 0.15), (0.03, 0.1, 0.1), chamfer=0.004, **DARK
            )  # breaker handle
            kit.cylinder(
                (lv_front - 0.02, y + 0.05, b + 0.2),
                (lv_front - 0.03, y + 0.05, b + 0.2),
                0.008,
                sides=6,
                material="led-green" if (row + k) % 4 else "led-off",
            )
        kit.cylinder(
            (lv_front - 0.01, 1.85, b - 0.15),
            (lv_front - 0.02, 1.85, b - 0.15),
            0.06,
            sides=16,
            material="gauge",
        )
        kit.cylinder(
            (lv_front - 0.01, 1.85, b + 0.15),
            (lv_front - 0.02, 1.85, b + 0.15),
            0.06,
            sides=16,
            material="gauge",
        )
    kit.block((a1 - 0.3, 2.15, 1.55), (0.6, 0.1, 3.2), chamfer=0.005, **DARK)

    # DC board, two chargers and the UPS against the partition (facing +b).
    for k, kind in enumerate(("dc", "charger", "charger", "ups")):
        a = a0 + 2.4 + 0.8 * k
        f = -0.5 + 0.5
        kit.block((a, 1.05, -0.25), (0.79, 1.9, 0.5), chamfer=0.006, **CABINET)
        kit.block((a + 0.3, 1.0, f + 0.012), (0.03, 0.16, 0.03), chamfer=0.003, **DARK)
        if kind == "dc":
            for row in range(6):
                kit.block((a - 0.05, 0.5 + 0.2 * row, f + 0.01), (0.5, 0.04, 0.02), chamfer=0.0, **DARK)
                for c in range(6):
                    kit.block(
                        (a - 0.25 + 0.08 * c, 0.5 + 0.2 * row + 0.05, f + 0.02),
                        (0.025, 0.06, 0.02),
                        chamfer=0.0,
                        **DARK,
                    )
        else:
            kit.block(
                (a, 1.55, f + 0.006),
                (0.22 if kind == "charger" else 0.3, 0.13, 0.012),
                chamfer=0.0,
                material="screen",
            )
            for i, mat in enumerate(("led-green", "led-green", "led-amber" if kind == "ups" else "led-off")):
                kit.cylinder(
                    (a - 0.08 + 0.08 * i, 1.35, f),
                    (a - 0.08 + 0.08 * i, 1.35, f + 0.012),
                    0.01,
                    sides=8,
                    material=mat,
                )
            for y in (0.4, 0.65):
                kit.block((a, y, f + 0.005), (0.55, 0.16, 0.01), chamfer=0.0, **DARK)  # louvres
        kit.block((a, 1.88, f + 0.004), (0.3, 0.05, 0.006), chamfer=0.0, material="gauge")

    # Station battery: two-tier racks of monoblocs along the window wall.
    r0, r1, rb = a0 + 0.5, a0 + 5.6, half - 0.25
    for y in (0.08, 0.5):
        kit.block(((r0 + r1) / 2, y, rb), (r1 - r0, 0.04, 0.42), chamfer=0.0, **GALVANISED)
        n = int((r1 - r0) / 0.19)
        for k in range(n):
            a = r0 + 0.1 + 0.19 * k
            kit.block((a, y + 0.13, rb), (0.17, 0.22, 0.34), chamfer=0.01, **BATTERY)
            for s, mat in ((-0.09, "lamp-red"), (0.09, "led-off")):
                kit.cylinder((a, y + 0.24, rb + s), (a, y + 0.27, rb + s), 0.015, sides=8, material=mat)
            if k:
                kit.block(
                    (a - 0.095, y + 0.265, rb + (0.09 if k % 2 else -0.09)),
                    (0.19, 0.012, 0.03),
                    chamfer=0.0,
                    material="copper",
                )
    for a in np.linspace(r0, r1, 6):
        kit.block((a, 0.4, rb), (0.04, 0.8, 0.42), chamfer=0.0, **GALVANISED)
    parts.warning_sign(kit, "b", half - 0.005, -1, a0 + 5.5, 1.5, size=0.3)

    # Front wall: single-line diagram, safety board (gloves, earthing stick, voltage detector).
    kit.block((a0 + 0.012, 1.6, 0.35), (0.02, 0.7, 1.1), chamfer=0.0, **WHITE)
    for k in range(5):
        kit.block((a0 + 0.024, 1.75, 0.0 + 0.18 * k), (0.004, 0.25, 0.012), chamfer=0.0, **DARK)
    kit.block((a0 + 0.024, 1.88, 0.35), (0.004, 0.012, 0.85), chamfer=0.0, **RED)
    kit.block((a0 + 0.024, 1.48, 0.35), (0.004, 0.012, 0.85), chamfer=0.0, **DARK)
    kit.block((a0 + 0.012, 1.5, 3.05), (0.02, 1.0, 0.7), chamfer=0.0, **WHITE)
    kit.cylinder((a0 + 0.05, 0.4, 2.85), (a0 + 0.05, 1.95, 2.85), 0.018, sides=8, **YELLOW)  # earthing stick
    kit.cylinder((a0 + 0.05, 1.0, 3.2), (a0 + 0.05, 1.6, 3.2), 0.025, sides=8, **RED)  # voltage detector
    for b in (3.05, 3.3):
        kit.block((a0 + 0.06, 1.75, b), (0.04, 0.3, 0.12), chamfer=0.02, **YELLOW)  # insulating gloves
    # Fire extinguisher by the door, exit sign over it, battens and a cable tray under the slab.
    kit.cylinder((a0 + 1.7, 0.1, -0.35), (a0 + 1.7, 0.75, -0.35), 0.1, sides=14, **RED)
    kit.cylinder((a0 + 1.7, 0.75, -0.35), (a0 + 1.7, 0.85, -0.35), 0.04, sides=8, **DARK)
    kit.block((a0 + 0.9, 2.35, -0.48), (0.35, 0.15, 0.03), chamfer=0.0, material="exit-sign")
    for p in lamp_points(L):
        _lamp_batten(kit, p[0], SOFFIT - 0.12, p[2])
    tray_b = back - 0.4
    kit.block(
        (c0 + lineup / 2 + 0.8, SOFFIT - 0.35, tray_b), (lineup + 1.6, 0.08, 0.4), chamfer=0.0, **GALVANISED
    )
    for k in range(6):
        kit.cylinder(
            (c0 - 0.0, SOFFIT - 0.3, tray_b - 0.15 + 0.06 * k),
            (c0 + lineup + 1.6, SOFFIT - 0.3, tray_b - 0.15 + 0.06 * k),
            0.022,
            sides=6,
            **DARK,
        )
    kit.emit()
    return {
        "switchgear": [c0 + lineup / 2, 2.8, front],
        "transformer": [ta, 2.5, tb],
        "lv": [a1 - 0.3, 2.5, 1.55],
        "dc": [a0 + 3.6, 2.2, -0.25],
        "battery": [(r0 + r1) / 2, 1.2, rb],
    }

"""The inside of a V90-2.0 class tower foot: a scene of its own (`<site>-base.glb`).

Local metres in the tower frame of `plants.res.turbine`: y up from the foundation top, x towards
the tower door (the tower node's +x), z across. One walks in through the door onto the entrance
platform; the service lift and the ladder go up to the nacelle.

Reference card (3D standard, part 4)
- Source: Vestas, General Specification V90-1.8/2.0 MW 50 Hz VCS, document 0004-6207 V14
  (2013-09-24), public. Taken from it: the step-up transformer stands in the nacelle, so the
  medium-voltage cable runs down the tower to the switchgear at the tower foot, where the
  collection cables of the string come in (no kiosk outside); conical tubular steel tower in
  flanged sections; RAL 7035 light grey.
- From this model's own layout (`plants.res.layout`): tower Ø4.15 m at the base, the door
  0.85 x 2.05 m with its sill 0.95 m above the foundation top, the first flange at 21 m; the
  nacelle's MV cable (`plants.res.nacelle`, four-core rubber, 3 x 70/70 mm2).
- ASSUMPTION (the usual arrangement in geared 2 MW turbines with the transformer up top; not in
  the specification): the entrance platform at the door sill over a 0.95 m cable cellar with a
  hatch; a three-panel SF6 ring main unit (two cable panels and a circuit-breaker panel for the
  nacelle transformer), 1.5 x 0.85 x 2.25 m, against the wall across from the door; the ground
  controller cabinet with a service screen; a wall-mounted LV distribution board; a two-person
  rack-less service lift on guide wires (cabin 0.65 x 0.75 x 2.2 m) beside an aluminium ladder
  with a fall-arrest rail; the cable tray carrying the nacelle's cables down the wall; three
  conduits through the foundation for the string's cables and the earth; the tower's bottom
  T-flange bolted onto the anchor cage (96 bolts inside the wall); a rest platform under the
  21 m flange. Places, sizes and colours are first sizes chosen to fit the 4.1 m tower.
- Appearance only: no manufacturer marks. Every part carries `equipmentId` wtg-n, `assembly`,
  `path`, `info` and an `explode` offset, as the nacelle's.

Live signals (wtg-n): the green lamp on the ground controller follows `unit_state`; its screen
shows the turbine's values; the switchgear's breaker panel carries `active_power`.
"""

from __future__ import annotations

import math

import numpy as np

from ..core import parts
from ..core.gltf import Gltf
from ..core.kit import axes
from ..core.parts import ALUMINIUM, GALVANISED, paint
from .layout import Layout, TurbineSize
from .nacelle import (
    CABINET,
    CABLE,
    DARK,
    NO_GROUND,
    RED,
    RUBBER,
    STEEL,
    TREAD,
    YELLOW,
    Inside,
    Parts,
    _style,
    materials,
)
from .turbine import _loft

WALL = 0.03  # m, tower wall at the foot, ASSUMPTION
CELLAR = 0.0  # foundation top
REST = 19.8  # m, rest platform under the first flange, ASSUMPTION
CAP = 21.4  # m, where the drawn shell ends (the tower goes on up, dark)
RMU = dict(front=-1.0, back=-1.84, half=0.75, body=1.9, lv=0.35)  # ring main unit against the far wall
CONTROLLER = dict(x0=-0.5, x1=0.3, front=1.42, back=1.92, height=2.0)
LIFT = dict(angle=math.radians(235.0), radius=1.58, depth=0.75, width=0.65, height=2.2)
LADDER = dict(angle=math.radians(270.0), off=0.18, half=0.22)
HATCH = dict(x0=-1.3, x1=-0.65, z0=0.85, z1=1.45)
TRAY_ANGLE = math.radians(150.0)
CAN = 3.0  # m, height of one rolled can of the tower section (plate width), ASSUMPTION
SEAMS = (math.radians(118.0), math.radians(212.0))  # the cans' long seams, staggered can by can, ASSUMPTION


def wall_materials(g: Gltf) -> None:
    """The inside of the tower is not the outer gloss coating: a matt two-coat epoxy over the plate, worn and
    scuffed (the structure library's `paint`), dusty and kicked darker near the floor and in the cellar, the
    welds a shade darker."""
    for name, colour, rough in (
        ("tower-inner", (0.56, 0.57, 0.54), 0.62),
        ("tower-inner-low", (0.40, 0.39, 0.36), 0.75),
        ("tower-weld", (0.42, 0.43, 0.41), 0.5),
    ):
        g.material(name, paint(colour), 0.08, rough, extras={"surface": "paint"})


SWITCH_GREY = _style((0.50, 0.53, 0.52), 0.1, 0.5)  # RAL 7035-like switchgear enclosure


def inner_radius(t: TurbineSize, h: float) -> float:
    return (
        t.tower_base_diameter + (t.tower_top_diameter - t.tower_base_diameter) * h / t.tower_height
    ) / 2 - WALL


def _polar(angle: float, r: float, y: float = 0.0) -> np.ndarray:
    return np.array([r * math.cos(angle), y, r * math.sin(angle)])


def _arc(r: float, a0: float, a1: float, n: int) -> list[tuple[float, float]]:
    return [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(a0, a1, n)]


def shell(kit: Inside, part: Parts, t: TurbineSize) -> None:
    """The tower wall seen from inside, with the door opening; the bottom T-flange and its bolts, the
    21 m flange pair, the rest platform under it and a dark cap where the drawing stops."""
    wall = part(
        "tower-wall", "Kule gövdesi", "Konik çelik kule, iç yüzü boyalı; ilk flanş 21 m'de.", shell=True
    )
    half = math.asin((t.door_width / 2) / inner_radius(t, t.door_sill))
    # One ring, in order round the tower: across the door in six steps, then the rest of the way.
    angles = [*np.linspace(-half, half, 7), *np.linspace(half, 2 * math.pi - half, 91)[1:-1]]
    top = t.door_sill + t.door_height
    heights = sorted(
        {0.0, t.door_sill, top, *np.arange(4.5, CAP, 1.5).tolist(), REST, t.tower_flanges[0], CAP}
    )
    rings = [
        [(inner_radius(t, h) * math.cos(a), h, inner_radius(t, h) * math.sin(a)) for a in angles]
        for h in heights
    ]

    def door(c):
        return abs(math.atan2(c[2], c[0])) < half and t.door_sill < c[1] < top

    # Dusty and kicked darker up to knee height over the platform (and in the cellar), clean paint above.
    band = t.door_sill + 0.45
    low = [r for r, h in zip(rings, heights, strict=True) if h <= band] + [
        [(inner_radius(t, band) * math.cos(a), band, inner_radius(t, band) * math.sin(a)) for a in angles]
    ]
    high = [low[-1]] + [r for r, h in zip(rings, heights, strict=True) if h > band]
    _loft(kit, low, "tower-inner-low", group=wall, inward=True, skip=door)
    _loft(kit, high, "tower-inner", group=wall, inward=True, skip=door)
    # Welds: round each can (the cans are rolled plates CAN high) and one long seam per can, staggered.
    for y in np.arange(CAN, CAP, CAN):
        if abs(y - t.tower_flanges[0]) > 0.3:
            ry = inner_radius(t, y)
            _loft(kit, [[((ry - d) * math.cos(a), y + dy, (ry - d) * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 120, endpoint=False)]
                        for d, dy in ((0.0, -0.011), (0.004, -0.004), (0.004, 0.004), (0.0, 0.011))], "tower-weld", group=wall)  # fmt: skip
    for k, y0 in enumerate(np.arange(0.0, CAP - 0.1, CAN)):
        a, y1 = SEAMS[k % 2], min(y0 + CAN, CAP)
        p0 = _polar(a, inner_radius(t, y0) - 0.002, y0)
        p1 = _polar(a, inner_radius(t, y1) - 0.002, y1)
        kit.beam(
            p0, p1, 0.02, 0.006, up=tuple(-_polar(a, 1.0)), material="tower-weld", chamfer=0.002, group=wall
        )
    rc = inner_radius(t, CAP)  # a dark lid facing down: the tower goes on up out of the light
    kit.polygon([(rc * math.cos(a), CAP, rc * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)],
                material="opening", group=wall)  # fmt: skip
    # Bottom T-flange: the inner leg on the foundation, the anchor cage's nuts on it.
    flange = part(
        "base-flange",
        "Kule taban flanşı",
        "Kulenin T-flanşı: içerideki ayak temeldeki ankraj kafesinin cıvatalarıyla bağlanır; altı harç dolgulu.",
        explode=(0, 0.3, 0),
    )
    r0 = inner_radius(t, 0.0)
    _loft(kit, [[(r * math.cos(a), y, r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 96, endpoint=False)]
                for r, y in ((r0, 0.1), (r0 - 0.24, 0.1), (r0 - 0.24, 0.0))], "steel-dark", group=flange)  # fmt: skip
    bolts = part(
        "anchor-bolts",
        "Ankraj cıvataları",
        "Temele gömülü ankraj kafesinin öngerilmeli cıvataları; somunlar flanşın üstünde, koruyucu başlıklı.",
        explode=(0, 0.4, 0),
    )
    for k in range(96):
        a = 2 * math.pi * (k + 0.5) / 96
        p = _polar(a, r0 - 0.12, 0.1)
        kit.cylinder(p, p + (0, 0.05, 0), 0.04, sides=6, group=bolts, **STEEL)
        kit.cylinder(
            p + (0, 0.05, 0), p + (0, 0.17, 0), 0.026, sides=10, group=bolts, material="rubber"
        )  # caps
    # The 21 m flange pair: two L-flanges bolted through, inside the wall.
    pair = part(
        "flange-21",
        "21 m flanşı",
        "Alt ve orta kule bölümlerini birleştiren L-flanş çifti; cıvatalar içeriden sıkılır.",
    )
    hf = t.tower_flanges[0]
    rf = inner_radius(t, hf)
    for y0, y1 in ((hf - 0.09, hf - 0.005), (hf + 0.005, hf + 0.09)):
        _loft(kit, [[(r * math.cos(a), y, r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 96, endpoint=False)]
                    for r, y in ((rf, y0), (rf - 0.16, y0), (rf - 0.16, y1), (rf, y1))], "steel-dark", group=pair)  # fmt: skip
    for k in range(80):
        p = _polar(2 * math.pi * k / 80, rf - 0.08, hf)
        kit.cylinder(p - (0, 0.16, 0), p + (0, 0.16, 0), 0.016, sides=6, group=pair, **STEEL)
    # Rest platform under the flange, open where the ladder and the lift wires pass.
    rest = part(
        "rest-platform",
        "Dinlenme platformu",
        "21 m flanşının altındaki platform: cıvata bakımı ve tırmanışta mola; merdiven ve asansör halatları açıklıktan geçer.",
    )
    rr = inner_radius(t, REST) - 0.01
    gap = math.asin(0.55 / rr)
    outline = [*_arc(rr, LADDER["angle"] + gap - 2 * math.pi, LIFT["angle"] - gap, 40)]
    lift_in = rr - 1.3
    outline += [
        (lift_in * math.cos(LIFT["angle"] - gap * 0.6), lift_in * math.sin(LIFT["angle"] - gap * 0.6)),
        (lift_in * math.cos(LADDER["angle"] + gap * 0.6), lift_in * math.sin(LADDER["angle"] + gap * 0.6)),
    ]
    kit.prism(outline, "h", REST - 0.05, 0.05, group=rest, **TREAD)
    for z in (-0.9, 0.0, 0.9):  # beams under it
        x = math.sqrt(rr**2 - z**2) - 0.02
        kit.beam((-x, REST - 0.13, z), (x, REST - 0.13, z), 0.1, 0.16, group=rest, **GALVANISED)


def door(kit: Inside, part: Parts, t: TurbineSize) -> None:
    """The door from inside: frame collar, leaf, lever, closer; the exit sign and lamp over it; an
    extinguisher beside it."""
    leaf = part(
        "door",
        "Kule kapısı",
        "Çelik kapı, içeriden kollu; kapandığında rüzgâr ve toz dışarıda kalır.",
        explode=(0.6, 0, 0),
    )
    r = inner_radius(t, t.door_sill + 1)
    xd = math.sqrt(r**2 - (t.door_width / 2) ** 2)
    s0, s1, hw = t.door_sill, t.door_sill + t.door_height, t.door_width / 2
    kit.block(
        (xd + 0.05, (s0 + s1) / 2, 0),
        (0.05, s1 - s0, 2 * hw),
        material="turbine-door",
        chamfer=0.008,
        group=leaf,
    )
    for sign in (-1, 1):  # jambs of the welded collar
        kit.block(
            (xd - 0.03, (s0 + s1) / 2, sign * (hw + 0.06)),
            (0.16, s1 - s0 + 0.24, 0.12),
            material="tower-inner",
            chamfer=0.015,
            group=leaf,
        )
    for y in (s0 - 0.06, s1 + 0.06):
        kit.block(
            (xd - 0.03, y, 0), (0.16, 0.12, 2 * hw + 0.24), material="tower-inner", chamfer=0.015, group=leaf
        )
    kit.block((xd + 0.0, s0 + 1.05, -hw + 0.1), (0.04, 0.04, 0.05), chamfer=0.005, group=leaf, **DARK)
    kit.beam(
        (xd - 0.02, s0 + 1.05, -hw + 0.1),
        (xd - 0.02, s0 + 1.05, -hw + 0.24),
        0.025,
        0.025,
        group=leaf,
        **STEEL,
    )
    kit.block((xd - 0.02, s1 - 0.1, hw - 0.2), (0.06, 0.06, 0.32), chamfer=0.01, group=leaf, **DARK)  # closer
    sign = part("exit-sign", "Çıkış levhası", "Yeşil, aydınlatmalı acil çıkış levhası.")
    kit.block((xd - 0.08, s1 + 0.3, 0), (0.03, 0.2, 0.42), chamfer=0.004, group=sign, **parts.SIGN_GREEN)
    kit.block(
        (xd - 0.097, s1 + 0.3, 0.07), (0.004, 0.13, 0.08), chamfer=0.0, group=sign, **parts.SIGN_WHITE
    )  # door
    kit.block(
        (xd - 0.097, s1 + 0.3, -0.08), (0.004, 0.03, 0.16), chamfer=0.0, group=sign, **parts.SIGN_WHITE
    )  # arrow
    ext = part("extinguisher", "Yangın söndürücü", "CO₂ söndürücü, kapının yanında duvar askısında.")
    p = _polar(math.radians(28), inner_radius(t, 1.5) - 0.12, s0 + 0.15)
    kit.cylinder(p, p + (0, 0.62, 0), 0.08, sides=20, group=ext, **RED)
    kit.cylinder(p + (0, 0.62, 0), p + (0, 0.72, 0), 0.03, sides=10, group=ext, **DARK)
    kit.beam(p + (0, 0.72, 0), p + (0.0, 0.72, 0.16), 0.02, 0.02, group=ext, **DARK)


def floors(kit: Inside, part: Parts, t: TurbineSize) -> None:
    """Entrance platform at the door sill over the cable cellar, with the open cellar hatch."""
    plat = part(
        "entrance-platform",
        "Giriş platformu",
        "Kapı eşiği seviyesindeki baklavalı sac platform; altında 0,95 m kablo bodrumu.",
        explode=(0, 0.5, 0),
    )
    y = t.door_sill
    r = inner_radius(t, y) - 0.01
    zc = (HATCH["z0"] + HATCH["z1"]) / 2
    x0, x1, z0, z1 = HATCH["x0"], HATCH["x1"], HATCH["z0"], HATCH["z1"]
    # Two simple outlines either side of the line z = zc, each with half the hatch cut out.
    a = math.asin(zc / r)
    upper = [*_arc(r, a, math.pi - a, 60), (x0, zc), (x0, z1), (x1, z1), (x1, zc)]
    lower = [*_arc(r, math.pi - a, 2 * math.pi + a, 120), (x1, zc), (x1, z0), (x0, z0), (x0, zc)]
    for outline in (upper, lower):
        kit.prism(outline, "h", y - 0.008, 0.008, group=plat, **TREAD)
    for z in (-1.2, -0.4, 0.4):  # floor beams and their posts down to the foundation
        x = math.sqrt(r**2 - z**2) - 0.03
        kit.beam((-x, y - 0.09, z), (x, y - 0.09, z), 0.08, 0.16, group=plat, **GALVANISED)
        for xp in (-x * 0.5, x * 0.5):
            kit.cylinder((xp, 0.1, z), (xp, y - 0.17, z), 0.04, sides=8, group=plat, **GALVANISED)
    kit.beam(
        (x0 - 0.05, y - 0.09, z1 + 0.05),
        (x1 + 0.05, y - 0.09, z1 + 0.05),
        0.06,
        0.16,
        group=plat,
        **GALVANISED,
    )
    kit.beam(
        (x0 - 0.05, y - 0.09, z0 - 0.05),
        (x1 + 0.05, y - 0.09, z0 - 0.05),
        0.06,
        0.16,
        group=plat,
        **GALVANISED,
    )
    hatch = part(
        "cellar-hatch",
        "Bodrum kapağı",
        "Kablo bodrumunun kapağı; açıkken kenarı sarı-siyah, kapak duvara dayalı.",
        explode=(0, 0.4, 0),
    )
    kit.block(
        (x0 - 0.03, y + 0.33, (z0 + z1) / 2), (0.02, 0.66, z1 - z0), chamfer=0.004, group=hatch, **TREAD
    )
    for k in range(6):  # hazard edge
        style = YELLOW if k % 2 == 0 else DARK
        f0, f1 = k / 6, (k + 1) / 6
        kit.block(
            (x1 + 0.005, y + 0.002, z0 + (z1 - z0) * (f0 + f1) / 2),
            (0.01, 0.004, (z1 - z0) / 6),
            chamfer=0.0,
            group=hatch,
            **style,
        )
        kit.block(
            (x0 + (x1 - x0) * (f0 + f1) / 2, y + 0.002, z0 - 0.005),
            ((x1 - x0) / 6, 0.004, 0.01),
            chamfer=0.0,
            group=hatch,
            **style,
        )
    conc = part(
        "foundation-top",
        "Temel üstü",
        "Betonarme temelin kule içindeki üst yüzü; kablo boruları buradan çıkar.",
    )
    kit.cylinder(
        (0, -0.3, 0), (0, 0.0, 0), inner_radius(t, 0) - 0.25, "formed_concrete", sides=64, group=conc
    )


def switchgear(kit: Inside, part: Parts) -> None:
    """Three-panel ring main unit against the far wall, facing the door: two cable panels (the string's
    cable in and out) and the circuit-breaker panel feeding the nacelle transformer."""
    fx, bx, hz = RMU["front"], RMU["back"], RMU["half"]
    y0 = 0.95
    names = [
        (
            "rmu-cable-in",
            "Giriş kablo hücresi",
            "Dizideki önceki türbinden gelen 34,5 kV kablonun yük ayırıcılı hücresi.",
        ),
        (
            "rmu-cable-out",
            "Çıkış kablo hücresi",
            "Dizideki sonraki türbine ya da trafo merkezine giden kablonun yük ayırıcılı hücresi.",
        ),
        (
            "rmu-breaker",
            "Trafo kesici hücresi",
            "Nasel trafosunu besleyen vakum kesicili hücre; koruma rölesi trafo arızasında açar.",
        ),
    ]
    width = 2 * hz / 3
    for k, (key, name, info) in enumerate(names):
        cz = -hz + width * (k + 0.5)
        g = part(key, name, info, explode=(0.5, 0, 0), sub=["OG hücresi"])
        kit.block(
            ((fx + bx) / 2, y0 + RMU["body"] / 2, cz),
            (fx - bx, RMU["body"], width - 0.01),
            chamfer=0.01,
            group=g,
            **SWITCH_GREY,
        )
        kit.block(
            ((fx + bx) / 2 + 0.05, y0 + RMU["body"] + RMU["lv"] / 2, cz),
            (fx - bx - 0.1, RMU["lv"], width - 0.02),
            chamfer=0.01,
            group=g,
            **SWITCH_GREY,
        )
        face = fx + 0.004
        kit.block(
            (face, y0 + 0.42, cz), (0.01, 0.66, width - 0.08), chamfer=0.004, group=g, **SWITCH_GREY
        )  # cable compartment door
        for dz in (-1, 1):
            for dy in (0.15, 0.69):
                kit.cylinder((face + 0.005, y0 + dy, cz + dz * (width / 2 - 0.07)), (face + 0.015, y0 + dy, cz + dz * (width / 2 - 0.07)),
                             0.012, sides=8, group=g, **STEEL)  # fmt: skip
        kit.block(
            (face + 0.004, y0 + 0.5, cz), (0.006, 0.12, 0.2), chamfer=0.0, group=g, material="glass"
        )  # inspection window
        parts.warning_sign(kit, "a", face + 0.01, 1, cz, y0 + 0.92, size=0.14)
        # Mimic: bus bar across, the panel's line down, the switch symbol.
        kit.block((face + 0.006, y0 + 1.62, cz), (0.004, 0.025, width), chamfer=0.0, group=g, **DARK)
        kit.block((face + 0.006, y0 + 1.42, cz), (0.004, 0.4, 0.025), chamfer=0.0, group=g, **DARK)
        kit.block(
            (face + 0.007, y0 + 1.42, cz),
            (0.004, 0.07, 0.07),
            chamfer=0.0,
            group=g,
            **(RED if key == "rmu-breaker" else YELLOW),
        )
        for j, dy in enumerate((1.22, 1.08)):  # operating sockets: switch and earthing
            kit.cylinder(
                (face, y0 + dy, cz - 0.08 + 0.16 * j),
                (face + 0.03, y0 + dy, cz - 0.08 + 0.16 * j),
                0.022,
                sides=12,
                group=g,
                **DARK,
            )
        for j in range(3):  # voltage presence lamps
            kit.cylinder((face, y0 + 1.8, cz - 0.05 + 0.05 * j), (face + 0.012, y0 + 1.8, cz - 0.05 + 0.05 * j), 0.01, sides=8, group=g,
                         material="lamp-green")  # fmt: skip
        if key == "rmu-breaker":  # protection relay and SF6 gauge
            kit.block(
                (fx + 0.06, y0 + RMU["body"] + RMU["lv"] / 2, cz),
                (0.01, 0.2, 0.16),
                chamfer=0.0,
                group=g,
                material="screen",
            )
            kit.cylinder(
                (face, y0 + 1.95 - 0.12, cz + 0.12),
                (face + 0.03, y0 + 1.95 - 0.12, cz + 0.12),
                0.045,
                sides=20,
                group=g,
                **STEEL,
            )
            kit.cylinder(
                (face + 0.03, y0 + 1.83, cz + 0.12),
                (face + 0.032, y0 + 1.83, cz + 0.12),
                0.038,
                sides=20,
                group=g,
                **parts.SIGN_WHITE,
            )
    plinth = part(
        "rmu-plinth",
        "Hücre kaidesi",
        "Hücreleri platformda tutan çelik kaide; kablolar altından bodruma iner.",
        sub=["OG hücresi"],
    )
    kit.block(
        ((fx + bx) / 2, y0 - 0.04, 0),
        (fx - bx + 0.04, 0.08, 2 * hz + 0.04),
        chamfer=0.005,
        group=plinth,
        **DARK,
    )


def controls(kit: Inside, part: Parts, eq: str) -> None:
    """Ground controller with its screen, lamp and stop; the LV distribution board; the earthing bar."""
    c = CONTROLLER
    y0, cx = 0.95, (c["x0"] + c["x1"]) / 2
    cz = (c["front"] + c["back"]) / 2
    ctl = part(
        "ground-controller",
        "Zemin kontrol panosu",
        "Kule dibi kontrol panosu: türbin kontrol sisteminin zemin birimi, şebeke ölçümü, haberleşme ve UPS.",
        explode=(0, 0, -0.6),
    )
    kit.block(
        (cx, y0 + c["height"] / 2, cz),
        (c["x1"] - c["x0"], c["height"], c["back"] - c["front"]),
        chamfer=0.01,
        group=ctl,
        **CABINET,
    )
    face = c["front"] - 0.004
    kit.block(
        (cx, y0 + c["height"] / 2, face),
        (0.004, c["height"] - 0.1, 0.004),
        chamfer=0.0,
        group=ctl,
        material="steel-dark",
    )
    kit.block((c["x1"] - 0.08, y0 + 1.1, face - 0.02), (0.03, 0.2, 0.03), chamfer=0.005, group=ctl, **DARK)
    kit.cylinder(
        (c["x0"] + 0.12, y0 + 1.5, face),
        (c["x0"] + 0.12, y0 + 1.5, face - 0.05),
        0.04,
        sides=16,
        group=ctl,
        **RED,
    )
    kit.cylinder(
        (c["x0"] + 0.12, y0 + 1.5, face),
        (c["x0"] + 0.12, y0 + 1.5, face - 0.005),
        0.06,
        sides=16,
        group=ctl,
        **YELLOW,
    )
    for j in range(4):
        kit.block(
            (cx, y0 + 0.2 + 0.05 * j, face), (0.5, 0.015, 0.01), chamfer=0.0, group=ctl, material="opening"
        )
    parts.warning_sign(kit, "b", face - 0.005, -1, c["x1"] - 0.15, y0 + 1.7, size=0.16)
    screen = part("ground-hmi", "Servis ekranı", "Zemin panosundaki dokunmatik ekran: türbinin anlık değerleri, durdurma ve servis modu.", explode=(0, 0, -0.6),
                  bind={"effect": "display", "title": f"{eq.upper()} · zemin kontrolörü", "state": [eq, "unit_state"], "bar": [eq, "active_power", 2.0],
                        "rows": [[eq, "wind_speed", "Rüzgâr", "m/s", 1], [eq, "rotor_speed", "Rotor", "rpm", 1], [eq, "active_power", "Güç", "MW", 2]], "flip": True})  # fmt: skip
    kit.block(
        (cx - 0.05, y0 + 1.35, face - 0.006), (0.36, 0.28, 0.01), chamfer=0.0, group=screen, material="screen"
    )
    lamp = part(
        "ground-status-lamp",
        "Durum lambası",
        "Türbin üretimdeyken yanar.",
        bind={"signal": "unit_state", "effect": "opacity", "full": 2.0},
    )
    kit.cylinder(
        (c["x0"] + 0.12, y0 + 1.75, face),
        (c["x0"] + 0.12, y0 + 1.75, face - 0.05),
        0.035,
        sides=12,
        group=lamp,
        material="lamp-green",
    )
    lv = part(
        "lv-board",
        "AG dağıtım panosu",
        "Kule aydınlatması, asansör, prizler ve ısıtıcıların sigortaları; servis prizleri altta.",
        explode=(0, 0, 0.4),
    )
    a = math.radians(312.0)
    p = _polar(a, 1.86, y0 + 1.45)
    rot = axes(-_polar(a, 1.0), (0, 1, 0))
    kit.block(p, (0.22, 0.8, 0.6), rot=rot, chamfer=0.01, group=lv, **CABINET)
    for j in range(3):  # service sockets along the board's lower edge
        q = _polar(a, 1.745, y0 + 1.15) + np.array([math.sin(a), 0, -math.cos(a)]) * (0.15 * (j - 1))
        kit.block(q, (0.05, 0.08, 0.1), rot=rot, chamfer=0.005, group=lv, **parts.SIGN_BLUE)  # sockets
    earth = part(
        "earth-bar",
        "Topraklama barası",
        "Bakır topraklama barası: hücre, pano, kule ve temel topraklaması burada birleşir.",
    )
    for j in range(2):
        q = _polar(math.radians(336.0 + 10 * j), 1.96, y0 + 0.35)
        kit.cylinder(q, q * np.array([0.95, 1, 0.95]), 0.02, sides=8, group=earth, **DARK)
    q0, q1 = _polar(math.radians(334.0), 1.9, y0 + 0.35), _polar(math.radians(348.0), 1.9, y0 + 0.35)
    kit.beam(q0, q1, 0.006, 0.05, group=earth, material="copper")


def lift_and_ladder(kit: Inside, part: Parts, t: TurbineSize) -> None:
    """Service lift at the bottom landing, its wires up the tower; the ladder with its fall-arrest rail."""
    L = LIFT
    a = L["angle"]
    centre = _polar(a, L["radius"], 0.95)
    inward = -_polar(a, 1.0)
    rot = axes(inward, (0, 1, 0))  # the cabin's x faces the tower axis: its door side
    car = part(
        "service-lift",
        "Servis asansörü",
        "İki kişilik servis asansörü: kabin halatlara asılı, kılavuz halatlar boyunca nasele çıkar; kapı içeriden kilitli.",
        explode=(0, 0.8, 0),
    )
    d, w, h = L["depth"], L["width"], L["height"]

    def at(x, y, z):
        return centre + rot @ np.array([x, y, z])

    kit.block(at(0, 0.04, 0), (d, 0.08, w), rot=rot, chamfer=0.01, group=car, **ALUMINIUM)
    kit.block(at(0, h - 0.04, 0), (d, 0.08, w), rot=rot, chamfer=0.01, group=car, **ALUMINIUM)
    for sx in (-1, 1):
        for sz in (-1, 1):
            kit.block(
                at(sx * (d / 2 - 0.02), h / 2, sz * (w / 2 - 0.02)),
                (0.04, h - 0.1, 0.04),
                rot=rot,
                chamfer=0.006,
                group=car,
                **ALUMINIUM,
            )
    for sz in (-1, 1):  # mesh side walls, a solid back
        kit.block(
            at(0, h / 2, sz * (w / 2 - 0.01)),
            (d - 0.06, h - 0.2, 0.01),
            rot=rot,
            chamfer=0.0,
            group=car,
            material="opening",
        )
    kit.block(
        at(-d / 2 + 0.01, h / 2, 0), (0.01, h - 0.2, w - 0.06), rot=rot, chamfer=0.0, group=car, **ALUMINIUM
    )
    kit.block(
        at(d / 2 - 0.01, h / 2 + 0.1, 0),
        (0.012, h - 0.4, w - 0.08),
        rot=rot,
        chamfer=0.0,
        group=car,
        material="glass",
    )  # door, mesh glazed
    kit.block(
        at(d / 2 + 0.02, 1.25, -w / 2 + 0.1), (0.05, 0.22, 0.12), rot=rot, chamfer=0.01, group=car, **YELLOW
    )  # control box
    kit.cylinder(
        at(d / 2 + 0.05, 1.3, -w / 2 + 0.1),
        at(d / 2 + 0.07, 1.3, -w / 2 + 0.1),
        0.02,
        sides=12,
        group=car,
        **RED,
    )
    wires = part(
        "lift-wires",
        "Asansör halatları",
        "Taşıyıcı ve emniyet halatı kabinin üstünden, iki kılavuz halat kabinin yanlarından tavana kadar gerili.",
    )
    for z in (-0.06, 0.06):  # traction and safety wire from the cabin roof
        kit.cylinder(at(0, h, z), at(0, REST - 0.2 - 0.95, z), 0.005, sides=6, group=wires, **STEEL)
    for sz in (-1, 1):  # guide wires, anchored at the platform
        kit.cylinder(
            at(0, 0.0, sz * (w / 2 + 0.07)),
            at(0, REST - 0.95, sz * (w / 2 + 0.07)),
            0.006,
            sides=6,
            group=wires,
            **STEEL,
        )
        kit.block(
            at(0, 0.03, sz * (w / 2 + 0.07)), (0.12, 0.06, 0.06), rot=rot, chamfer=0.008, group=wires, **DARK
        )
    ladder = part(
        "ladder",
        "Merdiven",
        "Alüminyum kule merdiveni; ortasındaki düşüş durdurucu raya emniyet kemeriyle bağlanılır.",
        explode=(0, 0, 0),
    )
    b = LADDER["angle"]
    out = _polar(b, 1.0)
    side = np.array([-math.sin(b), 0, math.cos(b)])
    y0, y1 = 0.95, REST + 1.1

    def at_wall(y: float, inset: float = LADDER["off"]) -> np.ndarray:  # the ladder follows the tower's taper
        return out * (inner_radius(t, y) - inset) + (0, y, 0)

    for s in (-1, 1):
        kit.beam(
            at_wall(y0) + side * s * LADDER["half"],
            at_wall(y1) + side * s * LADDER["half"],
            0.025,
            0.065,
            up=tuple(out),
            group=ladder,
            **ALUMINIUM,
        )
    rung = 0.28
    for k in range(int((y1 - y0 - 0.2) / rung)):
        q = at_wall(y0 + 0.28 + k * rung)
        kit.cylinder(
            q - side * LADDER["half"], q + side * LADDER["half"], 0.014, sides=8, group=ladder, **ALUMINIUM
        )
    kit.beam(
        at_wall(y0 + 0.3, LADDER["off"] - 0.04),
        at_wall(y1, LADDER["off"] - 0.04),
        0.03,
        0.03,
        up=tuple(out),
        group=ladder,
        **GALVANISED,
    )  # fall-arrest rail
    for y in np.arange(y0 + 1.0, y1, 1.6):  # wall brackets
        for s in (-1, 1):
            q = at_wall(y) + side * s * LADDER["half"]
            kit.beam(q, q + out * (LADDER["off"] - 0.01), 0.03, 0.03, group=ladder, **GALVANISED)


def cables(kit: Inside, part: Parts, t: TurbineSize) -> None:
    """The nacelle's MV cable down the wall on its tray into the cellar and up into the breaker panel;
    the string's cables up out of their conduits into the cable panels."""
    a = TRAY_ANGLE
    out, side = _polar(a, 1.0), np.array([-math.sin(a), 0, math.cos(a)])
    tray = part(
        "tower-cable-tray",
        "Kule kablo tavası",
        "Naselden inen OG, kontrol ve fiber kablolarını taşıyan düşey galvaniz tava; kablolar her metrede kelepçeli.",
        explode=(0, 0, 0),
    )

    def wall(y: float, inset: float) -> np.ndarray:  # on the tray, following the tower's taper
        return out * (inner_radius(t, y) - inset) + (0, y, 0)

    for s in (-1, 1):
        kit.beam(
            wall(0.95, 0.1) + side * s * 0.15,
            wall(REST, 0.1) + side * s * 0.15,
            0.02,
            0.06,
            up=tuple(out),
            group=tray,
            **GALVANISED,
        )
    for y in np.arange(1.3, REST, 0.4):
        kit.beam(
            wall(y, 0.12) - side * 0.15,
            wall(y, 0.12) + side * 0.15,
            0.03,
            0.012,
            up=tuple(out),
            group=tray,
            **GALVANISED,
        )
    hv = part(
        "hv-cable-down",
        "OG kablosu (naselden)",
        "Nasel trafosundan inen dört damarlı kauçuk OG kablosu (3 × 70/70 mm²); bodrumdan trafo kesici hücresine girer.",
        explode=(0, 0, 0),
    )
    fx, breaker = RMU["back"] + 0.3, RMU["half"] * 2 / 3
    kit.tube([wall(REST, 0.17), wall(1.2, 0.17), wall(0.7, 0.22), (fx + 0.2, 0.35, 0.55), (fx, 0.3, breaker), (fx, 0.95, breaker)],
             0.03, group=hv, **RUBBER)  # fmt: skip
    for j, dz in enumerate((-0.09, 0.09)):  # control and fibre cables beside it, into the ground controller
        x = CONTROLLER["x0"] + 0.25 + 0.08 * j
        kit.tube([wall(REST, 0.15) + side * dz, wall(1.2, 0.15) + side * dz, wall(0.65, 0.19) + side * dz, (-0.4 + 0.05 * j, 0.55, 1.4),
                  (x, 0.6, 1.62), (x, 0.95, 1.62)], 0.012, group=hv, **(CABLE if j == 0 else DARK))  # fmt: skip
    ducts = part(
        "cable-ducts",
        "Kablo boruları",
        "Temelden geçen PE borular: dizinin giriş ve çıkış kabloları ile topraklama iletkeni bodruma buradan girer.",
        explode=(0, -0.3, 0),
    )
    feeds = []
    for z in (0.55, 0.95, 1.3):
        p = np.array([-0.95, 0.0, z])
        kit.cylinder(
            p - (0, 0.05, 0),
            p + (0, 0.18, 0),
            0.08,
            sides=20,
            group=ducts,
            **_style((0.62, 0.15, 0.05), 0.0, 0.55),
        )
        kit.cylinder(p + (0, 0.16, 0), p + (0, 0.18, 0), 0.084, sides=20, group=ducts, **DARK)  # sealing
        feeds.append(p)
    string = part(
        "string-cables",
        "Dizi kabloları",
        "34,5 kV tek damarlı XLPE kablolar: önceki türbinden giriş, sonrakine ya da trafo merkezine çıkış; hücrelerin altına bağlanır.",
        explode=(0, 0, 0),
    )
    width = 2 * RMU["half"] / 3
    for k, p in enumerate(feeds[:2]):
        cz = -RMU["half"] + width * (k + 0.5)
        for dz in (-0.05, 0.0, 0.05):
            kit.tube([p + (dz, 0.15, dz), p + (dz, 0.5, dz), (-1.35, 0.55, cz + dz * 2), (-1.55, 0.6, cz + dz * 2), (-1.55, 0.95, cz + dz * 2)],
                     0.018, group=string, **RUBBER)  # fmt: skip
    earth = part(
        "earth-conductor",
        "Topraklama iletkeni",
        "Temel topraklama ağından gelen bakır örgülü iletken; topraklama barasına çıkar.",
    )
    p = feeds[2]
    bar = _polar(math.radians(341.0), 1.9, 1.25)
    kit.tube([p + (0, 0.15, 0), p + (0, 0.45, 0), (0.6, 0.5, -0.2), (bar[0] - 0.05, 0.55, bar[2]), (bar[0] - 0.05, 0.95, bar[2]), bar - (0.03, 0, 0)],
             0.008, group=earth, material="copper")  # fmt: skip


def lights(kit: Inside, part: Parts, t: TurbineSize) -> list[list[float]]:
    """Bulkhead lamps on the wall over the platform and up the ladder; returns the lamp points."""
    lamp = part(
        "tower-lights",
        "Kule aydınlatması",
        "Duvardaki etanj armatürler; kapı yanındaki anahtarla ve asansörden yakılır.",
    )
    points = []
    for deg, y in ((60, 3.45), (135, 3.45), (205, 3.6), (300, 3.45), (270, 8.0), (270, 13.5), (270, 18.8)):
        a = math.radians(deg if y < 5 else deg + 22)
        p = _polar(a, inner_radius(t, y) - 0.05, y)
        inward = -_polar(a, 1.0)
        rot = axes(inward, (0, 1, 0))
        kit.block(p, (0.1, 0.12, 0.34), rot=rot, chamfer=0.02, group=lamp, **DARK)
        kit.block(p + inward * 0.052, (0.01, 0.08, 0.28), rot=rot, chamfer=0.0, group=lamp, material="lamp")
        points.append([round(float(v), 2) for v in (p + inward * 0.4)])
    return points


def scene(site_id: str, lay: Layout, eq: str = "wtg-1") -> bytes:
    """The tower-foot scene of turbine `eq`."""
    t = lay.turbine
    g = Gltf("yont.io plants RES tower foot")
    materials(g)
    wall_materials(g)
    kit = Inside(g, "Kule dibi", (0.0, 0.0), 0.0, NO_GROUND)
    part = Parts(kit, eq, f"{eq}-base", ["Kule dibi"])
    shell(kit, part, t)
    door(kit, part, t)
    floors(kit, part, t)
    switchgear(kit, part)
    controls(kit, part, eq)
    lift_and_ladder(kit, part, t)
    cables(kit, part, t)
    lamps = lights(kit, part, t)
    kit.emit()

    y = t.door_sill
    lift_front = _polar(LIFT["angle"], LIFT["radius"] - LIFT["depth"] / 2 - 0.5, y)
    # The tower is 4.1 m across: every view stands by the wall across from what it shows.
    viewpoints = {
        "overview": {"at": [1.75, y + 2.25, 0.0], "look": [-1.0, y + 0.75, -0.1]},
        "switchgear": {"at": [1.6, y + 1.75, -0.5], "look": [-1.4, y + 1.05, 0.0]},
        "controller": {"at": [0.6, y + 1.75, -1.45], "look": [-0.1, y + 1.05, 1.65]},
        "lift": {
            "at": [1.25, y + 1.85, 1.0],
            "look": [float(lift_front[0]) - 0.4, y + 1.05, float(lift_front[2]) - 0.5],
        },
        "cellar": {"at": [0.45, y + 1.95, 0.25], "look": [-1.0, 0.4, 1.15]},
        "up": {"at": [1.2, y + 0.65, 0.6], "look": [-0.2, 14.0, -1.2]},
    }
    labels = [
        {"text": "OG hücresi", "at": [-1.45, y + 2.6, 0.0], "equipmentId": eq},
        {"text": "Zemin kontrol panosu", "at": [-0.1, y + 2.35, 1.65], "equipmentId": eq},
        {
            "text": "AG dağıtım panosu",
            "at": _polar(math.radians(312), 1.8, y + 2.05).tolist(),
            "equipmentId": eq,
        },
        {
            "text": "Servis asansörü",
            "at": _polar(LIFT["angle"], LIFT["radius"], y + 2.55).tolist(),
            "equipmentId": eq,
        },
        {"text": "Kablo girişi", "at": [-0.95, y + 0.5, 1.15], "equipmentId": eq},
        {"text": "Merdiven", "at": _polar(LADDER["angle"], 1.85, y + 2.7).tolist(), "equipmentId": eq},
    ]
    for item in [*labels, *viewpoints.values()]:
        for key in ("at", "look"):
            if key in item:
                item[key] = [round(float(v), 2) for v in item[key]]
    n = eq.split("-")[-1]
    r = inner_radius(t, y)
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "base",
        "title": "Kule dibi",
        "revision": "res-base-r1",
        "datum": 0.0,
        "axes": "metres; foundation top at y = 0; x towards the tower door, z across",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Kule dibi",
            "switchgear": "OG hücresi",
            "controller": "Zemin kontrol panosu",
            "lift": "Servis asansörü",
            "cellar": "Kablo bodrumu",
            "up": "Kule içi, yukarı",
        },
        "names": {eq: f"WTG-{n} · kule dibi"},
        "labels": labels,
        "stateNames": {"1": "Rüzgâr bekliyor"},
        "camera": {
            "minDistance": 0.3,
            "maxDistance": 6.0,
            "near": 0.03,
            "look": "around",
            "box": [-r + 0.2, 0.25, -r + 0.2, r - 0.2, REST - 0.5, r - 0.2],
        },
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.4,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.45],
            "lamps": {"at": lamps, "colour": "#eef2f2", "intensity": 4.5, "distance": 6.0},
        },
        "layout": {
            "floor": y,
            "inner_radius": round(r, 3),
            "door": {"sill": y, "width": t.door_width, "height": t.door_height},
            "lift": {
                "at": [round(float(v), 3) for v in _polar(LIFT["angle"], LIFT["radius"], y)],
                "front": [round(float(v), 3) for v in lift_front],
            },
            "rmu": RMU,
            "controller": CONTROLLER,
            "hatch": HATCH,
            "ladder": {
                "at": [round(float(v), 3) for v in _polar(LADDER["angle"], 2.035 - LADDER["off"], y)],
                "half": LADDER["half"],
            },
            "rest": REST,
        },
    }
    return g.to_glb()

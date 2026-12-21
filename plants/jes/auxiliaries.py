"""The JES auxiliary systems: the fire water tank and its pump house, the electrical building
with its station-service transformer, the emergency diesel generator, the instrument air
compressors, the n-pentane vapour recovery skid with its nitrogen bottles, and fire hydrants;
as the site's utility yard along the south fence and as a scene of their own
(`<site>-auxiliaries.glb`, the enclosures opened onto the machines inside).

Yard frame (the site's plant frame): (a, h, b), y absolute, the slab at `gy`.

Reference card (3D standard, part 4)
- Fire water: Casa Diablo IV (2 x 21 MW Ormat OEC) keeps ~340,000 gal (~1,290 m3) of fire water
  and a ~400 bhp diesel fire pump; the 10 MW Ormat-built Dominica plant needs >500 m3, a fire
  pump room and pumps (CDB ESIA addendum 2024); McGinness Hills and Heber run 300-311 hp diesel
  fire pump engines (NDEP, ICAPCD permits). CD4 protects its electrical buildings with FM-200.
- Electrical: the OEC's power and control cabinets hold the PLC, 24 V DC, the generator
  protection and the MCC; an electrical room in the building (Tuscarora EA-1849); Dominica
  lists an electrical building, an air-compression room, a security building and an oil-water
  separator. Emergency diesel generators: 567 kW (McGinness Hills), 545 bhp (Dogwood), 685 hp
  (Heber), 800 bhp (CD4).
- Pentane recovery: Heber's vapour recovery unit is a 20 hp vacuum skid (inlet filter, vacuum
  pump, discharge separator, knock-out drum, chiller, activated carbon, >95 % capture); zones are
  evacuated to the storage tank, then nitrogen-purged below 20 % LEL before they are opened.
- ASSUMPTION (not public for Mis-1): a 630 m3 welded steel fire water tank (Ø10 x 8 m); a
  230 kW diesel fire pump (a horizontal split-case pump, ~2,000 gpm) and an electric jockey pump
  in a 7 x 5 m pump house; a 16 x 6 m electrical building (MCC, fan and pump drives, LV
  switchboard, UPS and batteries, FM-200) on a raised floor; a 2.5 MVA 13.8/0.69 kV
  station-service transformer in an oil bund; a 500 kW containerised diesel generator; two
  screw compressors, a desiccant dryer and a 2 m3 air receiver under a canopy; the vapour
  recovery skid and a 12-bottle nitrogen rack by the pentane store; pillar hydrants round the
  plant on a buried ring main.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; walls and roofs are shells, the machines inside `enclosed`
  (drawn only in the scene).
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import GALVANISED, paint, railing, transformer
from ..res.nacelle import NO_GROUND, Inside, Parts, _ring
from . import exchangers as ex
from .feedpumps import CAST
from .machine import DARK, GUARD, MOTOR, RED, VALVE, Maker, X, Y, Z, _pipe, _style
from .pentane import YELLOW

TANK_D, TANK_H = 10.0, 8.0  # m, fire water tank
WALL = dict(surface="sheet", tint=paint((0.80, 0.80, 0.77)), rough=0.6)
ROOF = dict(surface="sheet", tint=paint((0.45, 0.47, 0.48)), rough=0.6)
PANEL = _style((0.72, 0.73, 0.71), 0.2, 0.5)  # electrical cabinets
FIRE_RED = _style((0.70, 0.06, 0.04), 0.1, 0.45)
WATER = dict(surface="paint", tint=paint((0.20, 0.42, 0.55)), rough=0.05)
TANK_GREEN = dict(surface="paint", tint=paint((0.34, 0.45, 0.36)), rough=0.55)
GENSET = _style((0.85, 0.62, 0.10), 0.2, 0.5)
LOUVRE = _style((0.35, 0.37, 0.38), 0.3, 0.6)

# Offsets of each unit's centre from the yard origin (the fire water tank), along a and b.
UNITS = {
    "fire-water-tank": (0.0, 0.0),
    "fire-pump-house": (12.0, 0.0),
    "electrical-building": (30.0, 2.0),
    "aux-transformer": (30.0, -6.0),
    "diesel-generator": (46.0, 0.0),
    "air-compressors": (58.0, 0.0),
}
FOOTPRINTS = {  # m (a, b, height) for the site's keep-outs
    "fire-water-tank": (TANK_D + 1.0, TANK_D + 1.0, TANK_H + 1.8),
    "fire-pump-house": (7.6, 5.6, 5.0),
    "electrical-building": (17.0, 8.6, 4.8),
    "aux-transformer": (5.4, 4.4, 3.6),
    "diesel-generator": (7.0, 3.0, 4.2),
    "air-compressors": (7.4, 5.4, 3.6),
}


def tank_volume() -> float:
    return math.pi * (TANK_D / 2) ** 2 * TANK_H


def _louvre(kit, centre, along, width, height, group):
    """A louvred grille on a wall facing along -Z x `along`... drawn as frame and slats."""
    c = np.asarray(centre, float)
    out = np.cross(Y, along)
    kit.block(
        tuple(c), tuple(np.abs(along * width + Y * height + out * 0.04)), chamfer=0.0, group=group, **LOUVRE
    )
    for k in range(int(height / 0.12)):
        y = -height / 2 + 0.06 + k * 0.12
        kit.block(tuple(c + Y * y + out * 0.03), tuple(np.abs(along * (width - 0.06) + Y * 0.03 + out * 0.05)),
                  chamfer=0.0, group=group, **DARK)  # fmt: skip


def _house(kit, a0, b0, gy, la, lb, eave, floor, shell, base, doors=(), louvres=()):
    """A steel-clad single-storey enclosure centred at (a0, b0): plinth `floor` high, walls to
    `eave`, a roof falling towards +b. `doors`: (side, along, width, height) with side one of
    '-a', '+a', '-b', '+b'; `louvres` the same with (side, along, width, height, sill)."""
    kit.block((a0, gy + floor / 2, b0), (la + 0.3, floor, lb + 0.3), chamfer=0.02, group=base, **ex.CONCRETE)
    f, t = gy + floor, 0.08
    h = eave - floor
    for sgn in (-1, 1):
        kit.block((a0 + sgn * (la / 2 - t / 2), f + h / 2, b0), (t, h, lb), chamfer=0.0, group=shell, **WALL)
        kit.block(
            (a0, f + h / 2, b0 + sgn * (lb / 2 - t / 2)), (la - 2 * t, h, t), chamfer=0.0, group=shell, **WALL
        )
    for k in range(int(la / 0.5) + 1):  # corrugation ribs on the long walls
        a = a0 - la / 2 + 0.25 + k * 0.5
        if a > a0 + la / 2 - 0.2:
            break
        for sgn in (-1, 1):
            kit.block(
                (a, f + h / 2, b0 + sgn * (lb / 2 + 0.01)), (0.05, h, 0.03), chamfer=0.0, group=shell, **WALL
            )
    fall = 0.25
    roof = np.array([a0, f + h + 0.1 + fall / 2, b0])
    tilt = math.atan2(fall, lb)
    rot = np.array([[1, 0, 0], [0, math.cos(tilt), -math.sin(tilt)], [0, math.sin(tilt), math.cos(tilt)]])
    kit.block(tuple(roof), (la + 0.5, 0.12, lb + 0.5), rot=rot, chamfer=0.0, group=shell, **ROOF)
    kit.block(
        (a0, f + h + 0.08, b0), (la + 0.1, 0.16, lb + 0.1), chamfer=0.0, group=shell, **ROOF
    )  # eave beam

    def face(side, along):
        if side in ("-a", "+a"):
            s = 1 if side == "+a" else -1
            return np.array([a0 + s * (la / 2 + 0.03), 0.0, b0 + along]), Z, X * s
        s = 1 if side == "+b" else -1
        return np.array([a0 + along, 0.0, b0 + s * (lb / 2 + 0.03)]), X, Z * s

    for side, along, w, dh in doors:
        p, alongv, out = face(side, along)
        kit.block(
            tuple(p + Y * (f + dh / 2)),
            tuple(np.abs(alongv * (w + 0.12) + Y * (dh + 0.06) + out * 0.06)),
            chamfer=0.0,
            group=shell,
            **DARK,
        )  # fmt: skip  frame
        kit.block(
            tuple(p + Y * (f + dh / 2) + out * 0.02),
            tuple(np.abs(alongv * w + Y * dh + out * 0.06)),
            chamfer=0.01,
            group=shell,
            **ROOF,
        )  # fmt: skip  leaf
        kit.block(
            tuple(p + Y * (f + 1.05) + out * 0.07 + alongv * (w / 2 - 0.12)),
            (0.04, 0.04, 0.04),
            chamfer=0.0,
            group=shell,
            **GALVANISED,
        )  # fmt: skip  handle
        kit.block(
            tuple(p + Y * (f + dh + 0.25) + out * 0.25),
            tuple(np.abs(alongv * (w + 0.4) + Y * 0.06 + out * 0.5)),
            chamfer=0.0,
            group=shell,
            **ROOF,
        )  # fmt: skip  canopy
    for side, along, w, dh, sill in louvres:
        p, alongv, _out = face(side, along)
        _louvre(kit, p + Y * (f + sill + dh / 2), alongv * (1 if side in ("+a", "-b") else -1), w, dh, shell)


def fire_water(make: Maker, base, inside: bool) -> list[Kit]:
    """The fire water tank centred at `base` (a, slab top, b) and its pump house at +a."""
    a0, gy, b0 = (float(v) for v in base)
    kits = []
    r = TANK_D / 2

    # -- the tank
    kit = make("Yangın suyu tankı")
    ex.materials(kit.g)
    part = Parts(kit, "fire-water-tank", "fire-water-tank", ["Yardımcı sistemler", "Yangın suyu"])
    c = np.array([a0, gy, b0])
    fd = part("foundation", "Halka temel", "Betonarme halka temel ve kumlu dolgu; tank tabanı bunun üstüne kaynaklı.",
              sub=["Temel"])  # fmt: skip
    kit.cylinder(c, c + Y * 0.4, r + 0.5, sides=48, group=fd, **ex.CONCRETE)
    sh = part("shell", "Tank gövdesi ve çatı",
              f"Kaynaklı çelik tank, Ø{TANK_D:.0f} x {TANK_H:.0f} m, ~{tank_volume():.0f} m³ yangın suyu; konik çatı, "
              "havalandırma, taşma borusu.", sub=["Tank"], shell=True)  # fmt: skip
    kit.cylinder(c + Y * 0.4, c + Y * (0.4 + TANK_H), r, sides=56, caps=False, group=sh, **TANK_GREEN)
    for k in range(1, 4):  # plate courses
        _ring(kit, c + Y * (0.4 + k * TANK_H / 4), Y, r, r + 0.015, 0.03, n=56, group=sh, **TANK_GREEN)
    top = c + Y * (0.4 + TANK_H)
    kit.cylinder(top, top + Y * 0.9, r + 0.1, radius1=0.4, sides=56, group=sh, **TANK_GREEN)  # cone roof
    kit.cylinder(top + Y * 0.9, top + Y * 1.2, 0.3, sides=16, group=sh, **TANK_GREEN)  # roof vent
    kit.cylinder(top + Y * 1.2, top + Y * 1.3, 0.45, radius1=0.2, sides=16, group=sh, **TANK_GREEN)
    of = c + X * r + Y * (0.4 + TANK_H - 0.3)
    _pipe(kit, [of - X * 0.1, of + X * 0.4, c + X * (r + 0.4) + Y * 0.6], 0.08, TANK_GREEN, sh)  # overflow
    kit.cylinder(
        c + Z * r + Y * 1.2, c + Z * (r + 0.25) + Y * 1.2, 0.35, sides=20, group=sh, **TANK_GREEN
    )  # manway
    ac = part(
        "access",
        "Merdiven, çatı korkuluğu, seviye göstergesi",
        "Kafesli merdiven ve çatı kenarı korkuluğu; şamandıralı seviye göstergesi panosu.",
        sub=["Erişim"],
    )
    lad = c - Z * (r + 0.35) + X * 1.2
    ex._ladder(kit, lad, top[1] + 0.05, -Z, ac)
    rim = [(a0 + (r - 0.3) * math.cos(t), top[1] + 0.12, b0 + (r - 0.3) * math.sin(t))
           for t in np.linspace(-math.pi * 0.75, -math.pi * 0.25, 7)]  # fmt: skip
    railing(kit, rim, style=dict(GALVANISED, group=ac))
    gb = c - X * (r + 0.12)
    kit.block(
        tuple(gb + Y * (0.4 + TANK_H / 2)), (0.04, TANK_H - 0.6, 0.3), chamfer=0.0, group=ac, **ex.MACHINED
    )
    kit.block(
        tuple(gb + Y * (0.4 + TANK_H * 0.82) - X * 0.03), (0.06, 0.12, 0.34), chamfer=0.0, group=ac, **RED
    )
    if inside:
        cut = part("tank_cut", "Kesit: su", "Kesitte: tankın uzak yarısı ve su (%85 dolu).", sub=["Tank"],
                   enclosed=True)  # fmt: skip
        outer = [(a0 + r * math.cos(t), b0 + r * math.sin(t)) for t in np.linspace(0.0, -math.pi, 28)]
        inner = [
            (a0 + (r - 0.02) * math.cos(t), b0 + (r - 0.02) * math.sin(t))
            for t in np.linspace(-math.pi, 0.0, 28)
        ]
        kit.prism(outer + inner, "h", gy + 0.4, TANK_H, group=cut, **TANK_GREEN)
        water = [
            (a0 + (r - 0.02) * math.cos(t), b0 + (r - 0.02) * math.sin(t))
            for t in np.linspace(0.0, -math.pi, 28)
        ]
        kit.prism(water[::-1], "h", gy + 0.42, TANK_H * 0.85, group=cut, **WATER)
    kits.append(kit)

    # -- the pump house, its suction from the tank, the ring main going under ground
    hk = make("Yangın pompa binası")
    ex.materials(hk.g)
    hp = Parts(hk, "fire-pump-house", "fire-pump-house", ["Yardımcı sistemler", "Yangın suyu"])
    ha, hb = a0 + 12.0, b0
    la, lb, eave = 7.0, 5.0, 3.8
    base_g = hp("slab", "Döşeme", "Beton döşeme.", sub=["Bina"])
    shell = hp("house", "Pompa binası",
               "Çelik kaplı pompa odası: kapı, havalandırma panjurları, çatıdan dizel egzozu.", sub=["Bina"],
               shell=True)  # fmt: skip
    _house(hk, ha, hb, gy, la, lb, eave, 0.2, shell, base_g, doors=[("+b", 1.8, 1.8, 2.3)],
           louvres=[("-b", -1.5, 1.4, 1.0, 1.4), ("+a", 0.0, 1.6, 1.2, 1.4)])  # fmt: skip
    ext = hp("exhaust", "Dizel egzozu ve yakıt", "Çatıdan çıkan egzoz susturucusu; dışarıda yakıt doldurma ağzı.",
             sub=["Dizel"])  # fmt: skip
    ex_root = np.array([ha + 1.2, gy + eave + 0.2, hb - 0.8])
    hk.cylinder(ex_root, ex_root + Y * 0.8, 0.12, sides=12, group=ext, **ex.MACHINED)
    hk.cylinder(ex_root + Y * 0.8, ex_root + Y * 2.0, 0.22, sides=16, group=ext, **ex.MACHINED)  # silencer
    hk.cylinder(ex_root + Y * 2.0, ex_root + Y * 2.6, 0.1, sides=12, group=ext, **ex.MACHINED)
    hk.block(
        tuple(ex_root + Y * 2.62 + X * 0.06), (0.24, 0.02, 0.22), chamfer=0.0, group=ext, **DARK
    )  # rain flap
    hk.block((ha - la / 2 - 0.2, gy + 1.0, hb + 1.5), (0.25, 0.3, 0.25), chamfer=0.01, group=ext, **YELLOW)
    sc = hp("suction", "Tank emişi ve ring hattı",
            "Tanktan pompa binasına emiş hattı (sürgülü vana); pompa çıkışı toprak altındaki yangın ring hattına iner.",
            sub=["Boru"])  # fmt: skip
    s0 = np.array([a0 + r, gy + 0.9, b0 - 1.0])
    s1 = np.array([ha - la / 2, gy + 0.9, b0 - 1.0])
    _pipe(hk, [s0 - X * 0.05, s1 + X * 0.1], 0.15, FIRE_RED, sc)
    ex._valve(hk, s0 + X * 1.2, X, 0.15, sc)
    for k in range(2):  # pipe supports
        p = s0 + X * (2.5 + k * 1.6)
        hk.block(
            tuple(np.array([p[0], gy + 0.35, p[2]])), (0.25, 0.7, 0.4), chamfer=0.01, group=sc, **ex.CONCRETE
        )
    d0 = np.array([ha + la / 2, gy + 0.9, hb + 1.0])
    _pipe(hk, [d0 - X * 0.1, d0 + X * 1.0, d0 + X * 1.0 - Y * 1.2], 0.12, FIRE_RED, sc)
    hk.block(
        tuple(d0 + X * 1.0 - Y * 0.86), (0.6, 0.06, 0.6), chamfer=0.0, group=sc, **ex.CONCRETE
    )  # valve pit lid
    _hydrant(hk, d0 + X * 2.4 - Y * 0.9 - Z * 0.6, sc)
    if inside:
        pm = hp("pumps", "Yangın pompaları",
                "Dizel yangın pompası (~230 kW motor, yatay ayrık gövdeli pompa) ve basıncı tutan elektrikli jokey "
                "pompası; kumanda panoları; günlük yakıt tankı.", sub=["Pompa"], enclosed=True)  # fmt: skip
        f = gy + 0.2
        eng = np.array([ha + 0.9, f, hb - 0.8])
        hk.block(tuple(eng + Y * 0.15), (3.2, 0.3, 1.1), chamfer=0.01, group=pm, **ex.SADDLE)  # base frame
        hk.block(
            tuple(eng + Y * 0.85 + X * 0.6), (1.6, 1.1, 0.9), chamfer=0.05, group=pm, **FIRE_RED
        )  # engine
        hk.block(
            tuple(eng + Y * 1.0 + X * 1.55), (0.25, 1.3, 1.0), chamfer=0.02, group=pm, **DARK
        )  # radiator
        hk.cylinder(
            eng + Y * 0.8 - X * 0.3, eng + Y * 0.8 - X * 0.7, 0.18, sides=16, group=pm, **GUARD
        )  # shaft guard
        pump = eng + Y * 0.8 - X * 1.2
        hk.cylinder(pump - X * 0.35, pump + X * 0.35, 0.38, sides=24, group=pm, **FIRE_RED)  # split case
        hk.block(tuple(pump + Y * 0.0), (0.72, 0.06, 0.9), chamfer=0.0, group=pm, **FIRE_RED)  # split flange
        _pipe(hk, [pump - Z * 0.4, np.array([pump[0], f + 0.7, hb - 1.0]), np.array([ha - la / 2, f + 0.7, hb - 1.0])],
              0.13, FIRE_RED, pm)  # fmt: skip
        _pipe(
            hk,
            [  # up over the engine, across, down to the wall at the ring main's height
                pump + Y * 0.38,
                pump + Y * 1.3,
                np.array([ha + la / 2 - 0.4, f + 2.1, pump[2]]),
                np.array([ha + la / 2 - 0.4, f + 2.1, hb + 1.0]),
                np.array([ha + la / 2 - 0.4, f + 0.7, hb + 1.0]),
                np.array([ha + la / 2, f + 0.7, hb + 1.0]),
            ],
            0.11,
            FIRE_RED,
            pm,
        )
        jp = np.array([ha - 2.4, f, hb + 1.2])
        hk.block(tuple(jp + Y * 0.12), (1.0, 0.24, 0.5), chamfer=0.01, group=pm, **ex.SADDLE)
        hk.cylinder(jp + Y * 0.45 - X * 0.3, jp + Y * 0.45 + X * 0.1, 0.16, sides=16, group=pm, **MOTOR)
        hk.cylinder(jp + Y * 0.45 + X * 0.1, jp + Y * 0.45 + X * 0.35, 0.12, sides=16, group=pm, **FIRE_RED)
        for k, w in enumerate((0.8, 0.6)):
            hk.block(
                (ha - la / 2 + 0.35, f + 1.0, hb + 0.2 + k * 1.0),
                (0.4, 1.6, w),
                chamfer=0.01,
                group=pm,
                **FIRE_RED,
            )  # fmt: skip  controllers
        hk.cylinder(
            np.array([ha + 2.6, f + 0.3, hb + 1.4]),
            np.array([ha + 2.6, f + 1.5, hb + 1.4]),
            0.45,
            sides=20,
            group=pm,
            **YELLOW,
        )  # fmt: skip  day tank
    kits.append(hk)
    return kits


def _hydrant(kit, at, group):
    """A pillar hydrant: barrel, two hose outlets with caps, the operating nut."""
    p = np.asarray(at, float)
    kit.cylinder(p, p + Y * 0.85, 0.09, sides=14, group=group, **FIRE_RED)
    kit.cylinder(p + Y * 0.85, p + Y * 0.95, 0.11, radius1=0.04, sides=14, group=group, **FIRE_RED)
    kit.block(tuple(p + Y * 0.97), (0.05, 0.05, 0.05), chamfer=0.0, group=group, **ex.MACHINED)
    for sgn in (-1, 1):
        q = p + Y * 0.6 + X * sgn * 0.09
        kit.cylinder(q, q + X * sgn * 0.12, 0.045, sides=10, group=group, **FIRE_RED)
        kit.cylinder(q + X * sgn * 0.12, q + X * sgn * 0.15, 0.055, sides=10, group=group, **ex.MACHINED)
    kit.cylinder(p - Y * 0.05, p + Y * 0.05, 0.16, sides=14, group=group, **ex.CONCRETE)


def hydrants(make: Maker, points, gy_at) -> Kit:
    """Pillar hydrants at (a, b) points; `gy_at(a, b)` the ground's height there."""
    kit = make("Yangın hidrantları")
    ex.materials(kit.g)
    part = Parts(kit, "fire-hydrants", "fire-hydrants", ["Yardımcı sistemler", "Yangın suyu"])
    g = part(
        "hydrants",
        "Yangın hidrantları",
        "Toprak altındaki ring hattına bağlı sütun hidrantlar; her birinde iki hortum ağzı.",
        sub=["Hidrant"],
    )
    for a, b in points:
        _hydrant(kit, (a, gy_at(a, b), b), g)
    return kit


def electrical(make: Maker, base, inside: bool) -> list[Kit]:
    """The electrical building centred at `base` (a, slab top, b) and its transformer at -b."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make("Elektrik binası")
    ex.materials(kit.g)
    part = Parts(kit, "electrical-building", "electrical-building", ["Yardımcı sistemler", "Elektrik"])
    la, lb, floor, eave = 16.0, 6.0, 0.8, 4.4
    base_g = part("plinth", "Kaide ve kablo bodrumu",
                  "Yükseltilmiş döşeme: kablolar alttan, kablo kanallarından girer.", sub=["Bina"])  # fmt: skip
    shell = part("house", "Elektrik binası",
                 "Çelik kaplı elektrik binası: MCC, fan ve pompa sürücüleri, AG pano, UPS ve aküler; FM-200 gazlı "
                 "söndürme; klimalar.", sub=["Bina"], shell=True)  # fmt: skip
    _house(kit, a0, b0, gy, la, lb, eave, floor, shell, base_g,
           doors=[("-b", -5.5, 1.8, 2.3), ("-b", 5.5, 1.2, 2.2), ("-a", 0.0, 1.2, 2.2)],
           louvres=[("+a", 0.0, 1.0, 0.8, 1.6)])  # fmt: skip
    st = part(
        "access", "Merdivenler ve sahanlıklar", "Kapılara basamak ve korkuluklu sahanlık.", sub=["Erişim"]
    )
    for da in (-5.5, 5.5):
        land = np.array([a0 + da, gy + floor, b0 - lb / 2 - 0.75])
        kit.block(tuple(land - Y * 0.04), (2.2, 0.08, 1.4), chamfer=0.0, group=st, **GALVANISED)
        for k in range(3):
            kit.block(tuple(land + X * 1.6 - Y * (floor * (k + 1) / 4) + Z * 0.0), (0.3, 0.05, 1.0), chamfer=0.0,
                      group=st, **GALVANISED)  # fmt: skip
        railing(kit, [tuple(land + X * -1.1 - Z * 0.7), tuple(land + X * 1.1 - Z * 0.7)],
                style=dict(GALVANISED, group=st))  # fmt: skip
    ac = part(
        "hvac", "Klima dış üniteleri", "Pano odasını soğutan split klimaların dış üniteleri.", sub=["Bina"]
    )
    for k in range(3):
        p = np.array([a0 - 4.0 + k * 3.0, gy + floor + 0.6, b0 + lb / 2 + 0.45])
        kit.block(tuple(p), (1.0, 0.8, 0.4), chamfer=0.02, group=ac, **PANEL)
        kit.cylinder(p - Z * 0.2, p - Z * 0.22, 0.28, sides=16, group=ac, **DARK)
    ct = part("trench", "Kablo kanalları", "Türbin-jeneratör ve sahaya giden kablo kanalları, beton kapaklı.",
              sub=["Bina"])  # fmt: skip
    for da in (-7.0, 7.0):
        kit.block(
            (a0 + da, gy + 0.06, b0 + lb / 2 + 3.5), (0.9, 0.12, 6.0), chamfer=0.01, group=ct, **ex.CONCRETE
        )
    if inside:
        pn = part("panels", "MCC, sürücüler, AG pano, UPS",
                  "Kesitte: motor kontrol merkezi, kondenser fanlarının ve pompaların hız sürücüleri, AG dağıtım panosu, "
                  "UPS ve akü rafı, FM-200 tüpleri.", sub=["Pano"], enclosed=True)  # fmt: skip
        f = gy + floor
        for k in range(18):
            a = a0 - la / 2 + 0.8 + k * 0.8
            tint = PANEL if k % 6 else DARK
            kit.block((a, f + 1.1, b0 + lb / 2 - 0.55), (0.78, 2.2, 0.6), chamfer=0.01, group=pn, **tint)
            kit.block(
                (a, f + 1.6, b0 + lb / 2 - 0.86), (0.2, 0.12, 0.02), chamfer=0.0, group=pn, **ex.MACHINED
            )
        for k in range(6):
            a = a0 - la / 2 + 1.5 + k * 1.0
            kit.block((a, f + 1.0, b0 - lb / 2 + 0.55), (0.95, 2.0, 0.6), chamfer=0.01, group=pn, **PANEL)
        for k in range(4):  # battery racks
            kit.block((a0 + 3.0 + k * 0.9, f + 0.7, b0 - lb / 2 + 0.5), (0.8, 1.4, 0.5), chamfer=0.01, group=pn,
                      **DARK)  # fmt: skip
        for k in range(3):  # FM-200 cylinders
            p = np.array([a0 + la / 2 - 0.5, f, b0 - 1.5 + k * 0.45])
            kit.cylinder(p, p + Y * 1.4, 0.17, sides=14, group=pn, **FIRE_RED)
            kit.cylinder(p + Y * 1.4, p + Y * 1.55, 0.06, sides=10, group=pn, **ex.MACHINED)
    tk = make("İç ihtiyaç trafosu")
    ex.materials(tk.g)
    tp = Parts(tk, "aux-transformer", "aux-transformer", ["Yardımcı sistemler", "Elektrik"])
    ta, tb = a0, b0 - 8.0
    bund = tp("bund", "Yağ havuzu", "Trafo altında çakıllı yağ toplama havuzu ve kenar seti.", sub=["Trafo"])
    tk.block((ta, gy + 0.05, tb), (5.0, 0.1, 4.0), chamfer=0.0, group=bund, **ex.CONCRETE)
    for sgn in (-1, 1):
        tk.block((ta, gy + 0.25, tb + sgn * 1.95), (5.0, 0.4, 0.1), chamfer=0.0, group=bund, **ex.CONCRETE)
        tk.block((ta + sgn * 2.45, gy + 0.25, tb), (0.1, 0.4, 3.8), chamfer=0.0, group=bund, **ex.CONCRETE)
    tk.block(
        (ta, gy + 0.2, tb),
        (4.8, 0.06, 3.8),
        chamfer=0.0,
        group=bund,
        surface="slab",
        tint=paint((0.42, 0.41, 0.39)),
    )  # gravel
    tk.block((ta, gy + 0.4, tb), (2.6, 0.5, 1.6), chamfer=0.02, group=bund, **ex.CONCRETE)  # plinth
    tr = tp("transformer", "İç ihtiyaç trafosu",
            "2,5 MVA, 13,8/0,69 kV yağlı trafo: jeneratör barasından santralin fan, pompa ve yardımcılarını besler.",
            sub=["Trafo"])  # fmt: skip
    transformer(tk, (ta, gy + 0.65, tb), length=2.4, width=1.4, height=1.9, group=tr)
    tk.extras[""] = tk.extras[tr]  # its bushings are drawn without a group: same part
    return [kit, tk]


def diesel(make: Maker, base, inside: bool) -> list[Kit]:
    """The containerised emergency diesel generator centred at `base`."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make("Acil durum dizel jeneratörü")
    ex.materials(kit.g)
    part = Parts(kit, "diesel-generator", "diesel-generator", ["Yardımcı sistemler", "Elektrik"])
    la, lb, h = 6.06, 2.44, 2.9
    fd = part("base", "Kaide ve yakıt tankı", "Beton kaide; konteynerin altında çift cidarlı ana yakıt tankı.",
              sub=["Temel"])  # fmt: skip
    kit.block((a0, gy + 0.15, b0), (la + 0.6, 0.3, lb + 0.6), chamfer=0.02, group=fd, **ex.CONCRETE)
    kit.block((a0, gy + 0.55, b0), (la, 0.5, lb), chamfer=0.02, group=fd, **ex.SADDLE)
    sh = part("container", "Ses yalıtımlı konteyner",
              "~500 kW acil durum dizel jeneratörü, ses yalıtımlı konteynerde: şebeke kesilince türbin yağlama, "
              "kontrol ve aydınlatmayı besler, santrali güvenle durdurur.", sub=["Konteyner"], shell=True)  # fmt: skip
    f = gy + 0.8
    kit.block((a0, f + h / 2, b0), (la, h, lb), chamfer=0.03, group=sh, **GENSET)
    for k in range(int(la / 0.3)):
        a = a0 - la / 2 + 0.15 + k * 0.3
        for sgn in (-1, 1):
            kit.block((a, f + h / 2, b0 + sgn * (lb / 2 + 0.01)), (0.06, h - 0.2, 0.03), chamfer=0.0, group=sh,
                      **GENSET)  # fmt: skip
    _louvre(kit, np.array([a0 + la / 2 + 0.03, f + 1.4, b0]), Z, 2.0, 2.2, sh)
    _louvre(kit, np.array([a0 - la / 2 - 0.03, f + 1.4, b0]), -Z, 2.0, 2.2, sh)
    for da in (-1.6, 0.6):
        kit.block((a0 + da, f + 1.15, b0 - lb / 2 - 0.02), (0.9, 2.1, 0.04), chamfer=0.0, group=sh, **GENSET)
        kit.block(
            (a0 + da + 0.35, f + 1.1, b0 - lb / 2 - 0.05), (0.04, 0.2, 0.04), chamfer=0.0, group=sh, **DARK
        )
    exh = part(
        "exhaust",
        "Egzoz susturucusu",
        "Konteyner üstünde yağmur kapaklı egzoz susturucusu.",
        sub=["Konteyner"],
    )
    sil = np.array([a0 - 1.0, f + h + 0.45, b0])
    kit.cylinder(sil - X * 1.0, sil + X * 1.0, 0.3, sides=18, group=exh, **ex.MACHINED)
    for sgn in (-1, 1):
        kit.block(tuple(sil + X * sgn * 0.7 - Y * 0.3), (0.1, 0.3, 0.5), chamfer=0.0, group=exh, **DARK)
    kit.cylinder(sil + X * 1.0, sil + X * 1.0 + Y * 1.0, 0.12, sides=12, group=exh, **ex.MACHINED)
    kit.block(tuple(sil + X * 1.06 + Y * 1.02), (0.25, 0.02, 0.24), chamfer=0.0, group=exh, **DARK)
    if inside:
        gs = part(
            "genset",
            "Motor ve alternatör",
            "Kesitte: dizel motor, alternatör ve radyatör ortak şasede.",
            sub=["Konteyner"],
            enclosed=True,
        )
        kit.block((a0 - 0.2, f + 0.7, b0), (2.2, 1.1, 1.1), chamfer=0.05, group=gs, **GENSET)  # engine
        kit.cylinder(
            np.array([a0 + 0.9, f + 0.75, b0]),
            np.array([a0 + 2.0, f + 0.75, b0]),
            0.5,
            sides=24,
            group=gs,
            **MOTOR,
        )  # fmt: skip  alternator
        kit.block((a0 - 1.9, f + 1.0, b0), (0.3, 1.6, 1.6), chamfer=0.02, group=gs, **DARK)  # radiator
        kit.block(
            (a0 + 2.6, f + 1.2, b0 + 0.6), (0.4, 1.2, 0.6), chamfer=0.02, group=gs, **PANEL
        )  # control panel
    return [kit]


def air(make: Maker, base, inside: bool) -> list[Kit]:
    """The instrument air compressors under their canopy, centred at `base`."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make("Enstrüman havası")
    ex.materials(kit.g)
    part = Parts(kit, "air-compressors", "air-compressors", ["Yardımcı sistemler", "Basınçlı hava"])
    la, lb, h = 7.0, 5.0, 3.2
    cn = part("canopy", "Sundurma", "Beton döşeme, çelik dikmeler ve hafif çatı.", sub=["Bina"])
    kit.block((a0, gy + 0.1, b0), (la, 0.2, lb), chamfer=0.01, group=cn, **ex.CONCRETE)
    for da in (-la / 2 + 0.2, la / 2 - 0.2):
        for db in (-lb / 2 + 0.2, lb / 2 - 0.2):
            kit.block(
                (a0 + da, gy + 0.2 + h / 2, b0 + db), (0.15, h, 0.15), chamfer=0.0, group=cn, **ex.SADDLE
            )
    kit.block((a0, gy + h + 0.3, b0), (la + 0.4, 0.12, lb + 0.4), chamfer=0.0, group=cn, **ROOF)
    for db in (-lb / 2 + 0.2, lb / 2 - 0.2):
        kit.beam((a0 - la / 2, gy + h + 0.15, b0 + db), (a0 + la / 2, gy + h + 0.15, b0 + db), 0.12, 0.2,
                 group=cn, **ex.SADDLE)  # fmt: skip
    cp = part("compressors", "Vidalı kompresörler",
              "İki paket vidalı kompresör (biri çalışır biri yedek): vanaların aktüatörleri ve kontrol için kuru, "
              "yağsız hava.", sub=["Kompresör"])  # fmt: skip
    for k in range(2):
        p = np.array([a0 - 2.3 + k * 1.8, gy + 0.2, b0 + 1.2])
        kit.block(tuple(p + Y * 0.8), (1.5, 1.6, 1.0), chamfer=0.04, group=cp, **PANEL)
        _louvre(kit, p + Y * 0.9 - Z * 0.52, -X, 1.0, 0.9, cp)
        kit.block(tuple(p + Y * 1.3 - Z * 0.51 + X * 0.45), (0.25, 0.18, 0.02), chamfer=0.0, group=cp, **DARK)
    dr = part("dryer", "Kurutucu ve hava tankı",
              "İki kuleli adsorpsiyonlu kurutucu (biri kurutur, öbürü rejenere olur), filtreler ve 2 m³ dikey hava "
              "tankı; emniyet ventili.", sub=["Kurutucu"])  # fmt: skip
    for k in range(2):
        p = np.array([a0 + 0.9 + k * 0.6, gy + 0.2, b0 + 1.4])
        kit.cylinder(p + Y * 0.2, p + Y * 1.9, 0.2, sides=16, group=dr, **ex.MACHINED)
    kit.block((a0 + 1.2, gy + 0.35, b0 + 1.4), (1.4, 0.3, 0.6), chamfer=0.01, group=dr, **ex.SADDLE)
    rv = np.array([a0 + 2.6, gy + 0.2, b0 - 1.0])
    kit.cylinder(rv + Y * 0.3, rv + Y * 2.5, 0.5, sides=24, group=dr, **CAST)
    for sgn in (-1, 1):
        kit.cylinder(rv + Y * (1.4 + sgn * 1.1), rv + Y * (1.4 + sgn * 1.25), 0.5, radius1=0.25, sides=24, group=dr,
                     **CAST)  # fmt: skip
    for t in (0.0, 2.1, 4.2):
        kit.cylinder(rv + Y * 0.0 + (X * math.cos(t) + Z * math.sin(t)) * 0.4, rv + Y * 0.5 + (X * math.cos(t) + Z * math.sin(t)) * 0.4,
                     0.04, sides=6, group=dr, **ex.SADDLE)  # fmt: skip
    kit.block(tuple(rv + Y * 2.7), (0.1, 0.18, 0.1), chamfer=0.0, group=dr, **VALVE)
    hd = part("header", "Hava hattı", "Kompresörlerden tanka, tanktan kablo-boru kanalına inen hava hattı.",
              sub=["Boru"])  # fmt: skip
    yh = gy + 2.3
    _pipe(kit, [np.array([a0 - 2.3, gy + 1.8, b0 + 1.2]), np.array([a0 - 2.3, yh, b0 + 1.2]),
                np.array([a0 + 2.6, yh, b0 + 1.2]), np.array([a0 + 2.6, yh, b0 - 0.55])], 0.03, ex.MACHINED, hd)  # fmt: skip
    _pipe(kit, [np.array([a0 + 2.6, gy + 1.0, b0 - 1.5]), np.array([a0 + 2.6, gy + 1.0, b0 - 2.4]),
                np.array([a0 + 2.6, gy + 0.1, b0 - 2.4])], 0.03, ex.MACHINED, hd)  # fmt: skip
    kit.block(
        (a0 + 2.6, gy + 0.06, b0 - 3.4), (0.9, 0.12, 2.2), chamfer=0.01, group=hd, **ex.CONCRETE
    )  # trench lid
    _ = inside
    return [kit]


def recovery(make: Maker, base, inside: bool) -> list[Kit]:
    """The n-pentane vapour recovery skid at `base` and its nitrogen bottle rack at -b."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make("Pentan buhar geri kazanım ünitesi")
    ex.materials(kit.g)
    part = Parts(kit, "vapour-recovery", "vapour-recovery", ["Yardımcı sistemler", "Pentan geri kazanım"])
    sk = part("skid", "Vakum skidi",
              "Bakımda açılacak bölüm önce depoya boşaltılır; kalan pentan buharını vakum pompası çeker, "
              "ayırıcı ve soğutucu yoğuşturup depoya döndürür, aktif karbon kalanı tutar (%95'ten fazla). Ardından "
              "bölüm azotla %20 LEL altına süpürülür.", sub=["Skid"])  # fmt: skip
    kit.block((a0, gy + 0.1, b0), (3.6, 0.2, 2.0), chamfer=0.01, group=sk, **ex.CONCRETE)
    kit.block((a0, gy + 0.3, b0), (3.2, 0.2, 1.6), chamfer=0.01, group=sk, **ex.SADDLE)
    f = gy + 0.4
    kit.cylinder(
        np.array([a0 - 1.1, f + 0.3, b0 - 0.3]),
        np.array([a0 - 0.5, f + 0.3, b0 - 0.3]),
        0.22,
        sides=18,
        group=sk,
        **MOTOR,
    )  # fmt: skip  motor
    kit.block((a0 - 0.1, f + 0.32, b0 - 0.3), (0.7, 0.55, 0.5), chamfer=0.04, group=sk, **CAST)  # vacuum pump
    kd = np.array([a0 + 0.9, f, b0 - 0.35])
    kit.cylinder(kd, kd + Y * 1.3, 0.25, sides=18, group=sk, **ex.STAINLESS)  # knock-out drum
    kit.block((a0 + 0.9, f + 0.5, b0 + 0.45), (1.0, 1.0, 0.7), chamfer=0.03, group=sk, **PANEL)  # chiller
    kit.cylinder(np.array([a0 + 0.9, f + 1.0, b0 + 0.45]), np.array([a0 + 0.9, f + 1.02, b0 + 0.45]), 0.3, sides=16,
                 group=sk, **DARK)  # fmt: skip
    for k in range(2):  # carbon beds
        p = np.array([a0 - 1.0 + k * 0.6, f, b0 + 0.45])
        kit.cylinder(p, p + Y * 1.1, 0.24, sides=16, group=sk, **DARK)
    kit.block((a0 + 1.6, f + 0.9, b0 - 0.75), (0.5, 0.8, 0.25), chamfer=0.01, group=sk, **PANEL)  # panel
    _pipe(kit, [np.array([a0 - 0.1, f + 0.6, b0 - 0.3]), np.array([a0 - 0.1, f + 1.5, b0 - 0.3]),
                np.array([a0 + 0.9, f + 1.5, b0 - 0.35]), kd + Y * 1.3], 0.04, ex.STAINLESS, sk)  # fmt: skip
    n2 = part("nitrogen", "Azot tüpleri", "Süpürme için 12 azot tüpü, ortak manifold ve regülatör; kafesli raf.",
              sub=["Azot"])  # fmt: skip
    nb = b0 - 6.0
    kit.block((a0, gy + 0.1, nb), (2.6, 0.2, 1.2), chamfer=0.01, group=n2, **ex.CONCRETE)
    for k in range(12):
        p = np.array([a0 - 1.0 + (k % 6) * 0.4, gy + 0.2, nb - 0.2 + (k // 6) * 0.4])
        kit.cylinder(p, p + Y * 1.45, 0.115, sides=12, group=n2, **_style((0.12, 0.13, 0.13), 0.2, 0.5))
        kit.cylinder(p + Y * 1.45, p + Y * 1.6, 0.04, sides=8, group=n2, **ex.MACHINED)
    _pipe(
        kit,
        [np.array([a0 - 1.1, gy + 1.75, nb]), np.array([a0 + 1.2, gy + 1.75, nb])],
        0.025,
        ex.MACHINED,
        n2,
    )
    for da in (-1.25, 1.25):
        for db in (-0.55, 0.55):
            kit.cylinder(np.array([a0 + da, gy + 0.2, nb + db]), np.array([a0 + da, gy + 1.9, nb + db]), 0.03, sides=6,
                         group=n2, **GALVANISED)  # fmt: skip
    kit.block((a0, gy + 1.92, nb), (2.6, 0.04, 1.2), chamfer=0.0, group=n2, **GALVANISED)
    _ = inside
    return [kit]


def yard(make: Maker, origin, gy: float, inside: bool) -> list[Kit]:
    """The utility yard with the fire water tank at `origin` (a, b)."""
    a0, b0 = origin
    kits = []
    kits += fire_water(make, (a0, gy, b0), inside)
    da, db = UNITS["electrical-building"]
    kits += electrical(make, (a0 + da, gy, b0 + db), inside)
    da, db = UNITS["diesel-generator"]
    kits += diesel(make, (a0 + da, gy, b0 + db), inside)
    da, db = UNITS["air-compressors"]
    kits += air(make, (a0 + da, gy, b0 + db), inside)
    return kits


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """The utility yard, the vapour recovery skid and a hydrant on a slab; enclosures opened."""
    g = Gltf("yont.io plants JES auxiliaries")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    slab = make("Zemin")
    slab.block((32.0, -0.1, -2.0), (90.0, 0.2, 26.0), "slab", chamfer=0.02)
    slab.emit()
    kits = yard(make, (0.0, 0.0), 0.0, True)
    kits += recovery(make, (72.0, 0.0, 2.0), True)
    kits.append(hydrants(make, [(-8.0, -8.0)], lambda a, b: 0.0))
    for kt in kits:
        kt.emit()
    viewpoints = {
        "overview": {"at": [30.0, 26.0, -40.0], "look": [32.0, 2.0, 0.0]},
        "firewater": {"at": [-10.0, 9.0, -20.0], "look": [4.0, 3.5, 0.0]},
        "pumphouse": {"at": [12.0, 7.5, -7.0], "look": [12.0, 1.0, 0.0]},
        "electrical": {"at": [30.0, 8.5, -8.0], "look": [30.0, 1.6, 2.0]},
        "diesel": {"at": [42.0, 5.0, -7.0], "look": [46.0, 1.8, 0.0]},
        "air": {"at": [54.0, 4.5, -7.5], "look": [58.0, 1.2, 0.0]},
        "recovery": {"at": [68.0, 3.5, -7.0], "look": [72.0, 0.8, -1.0]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "auxiliaries",
        "title": "Yardımcı sistemler",
        "revision": "jes-auxiliaries-r1",
        "datum": 0.0,
        "axes": "metres; slab at y = 0; x along the yard (the site's a), z across (the plant at +z)",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Yardımcı saha",
            "firewater": "Yangın suyu",
            "pumphouse": "Yangın pompaları",
            "electrical": "Elektrik binası",
            "diesel": "Dizel jeneratör",
            "air": "Basınçlı hava",
            "recovery": "Pentan geri kazanım",
        },  # fmt: skip
        "names": {
            "fire-water-tank": "Yangın suyu tankı",
            "fire-pump-house": "Yangın pompa binası",
            "fire-hydrants": "Yangın hidrantları",
            "electrical-building": "Elektrik binası",
            "aux-transformer": "İç ihtiyaç trafosu",
            "diesel-generator": "Acil durum dizel jeneratörü",
            "air-compressors": "Enstrüman havası",
            "vapour-recovery": "Pentan buhar geri kazanım ünitesi",
        },
        "labels": [
            {"text": "Yangın suyu tankı", "at": [0.0, TANK_H + 3.0, 0.0], "equipmentId": "fire-water-tank"},
            {"text": "Yangın pompaları", "at": [12.0, 5.5, 0.0], "equipmentId": "fire-pump-house"},
            {"text": "Elektrik binası", "at": [30.0, 6.0, 2.0], "equipmentId": "electrical-building"},
            {"text": "İç ihtiyaç trafosu", "at": [30.0, 3.8, -6.0], "equipmentId": "aux-transformer"},
            {"text": "Dizel jeneratör", "at": [46.0, 5.5, 0.0], "equipmentId": "diesel-generator"},
            {"text": "Basınçlı hava", "at": [58.0, 4.5, 0.0], "equipmentId": "air-compressors"},
            {"text": "Pentan geri kazanım", "at": [72.0, 3.0, 2.0], "equipmentId": "vapour-recovery"},
        ],
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.3,
            "maxDistance": 110.0,
            "near": 0.05,
            "box": [-30.0, -1.0, -40.0, 95.0, 40.0, 30.0],
            "targetBox": [-8.0, 0.0, -12.0, 78.0, 12.0, 10.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-14.0, -1.0, -14.0, 80.0, 14.0, 10.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the auxiliaries scene: python -m plants.jes.auxiliaries --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-auxiliaries.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

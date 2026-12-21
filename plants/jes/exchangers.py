"""The JES heat exchangers: the vaporizer and the preheaters of each ORC level, as a scene of
their own (`<site>-exchangers.glb`) and as the outside of the trains in the site scene.

Local metres of one shell: x along its axis (the site's +a, the way the brine flows), y up
(absolute: the slab top is the base's y), z across (the site's +b, where the pentane lines
are). Every shell stands on two saddles with its bottom SADDLE_H over the slab.

Reference card (3D standard, part 4)
- Plant: Mis-1 JES (Ormat Energy Converter, two levels, n-pentane; see machine.py). The state
  table (Şimşek & Güngör Çelik 2025, Processes 13(10):3063, Case I) gives every exchanger's
  inlet and outlet; it is checked against the paper's exergy table (Table 4: the fuel of each
  exchanger is the brine's exergy drop between those points, e.g. vaporizer I 9675 kW = 7843
  kW of brine + 1832 kW of separator steam). It names the level I preheater "IA-IB": two
  shells in series; level II has one. Duties (pentane side): vaporizer I 33.9 MW, vaporizer
  II 21.0 MW, preheater I 8.3 MW, preheater II 5.4 MW.
- Brine series: vaporizer I -> vaporizer II -> the two preheaters in parallel (139.8 / 69.9
  kg/s); brine in the tubes, pentane on the shell side of all of them, the two pentane loops
  independent (DOE/EA-1849, Ormat Tuscarora, pp. 9-10). Horizontal shell-and-tube units,
  stainless tubes in tubesheets, carbon-steel shells (Ormat OEC at Ngāwhā). Scale forms in the
  tubes and needs mechanical cleaning (Nalco on OEC units; Solenis on a Turkish binary plant's
  stibnite in preheaters and vaporizer): channels with removable covers at both ends.
- Size class: Ormat vaporizers of larger units are long, uniform shells (McGinness Hills:
  21.6 m x 3.7 m with saddles, 149 t; Ngāwhā OEC4, 32 MW: 21.5 m, 130 t).
- ASSUMPTION (not public): every dimension. Areas from the duties at U = 0.9 kW/m2 K (pentane
  boiling) and 0.65 (liquid), with mean temperature differences from the state table (15, 12,
  7.5 and 18.4 K; the vaporizers' pinch near the boiling point is tight); 3/4 in tubes on a
  1.25 triangular pitch; one tube pass, straight tubes in fixed tubesheets, a bellows
  expansion joint in the shell, flat bolted covers with davits (TEMA A channels); the
  vaporizers oversized for a vapour space over the bundle with a mesh demister under the vapour
  nozzle, two pentane relief valves discharging upwards, a level bridle and a top platform;
  mineral wool under aluminium cladding; IA and IB in line rather than stacked.
- Appearance only: no manufacturer shapes or marks. Every part carries the `equipmentId` of
  its yont.io asset, `assembly`, `path`, `info` and an `explode` offset; parts inside a shell are
  `enclosed`, shells and channels are `shell`. Tubes are drawn one for many (counts in `info`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import ALUMINIUM, GALVANISED, paint, railing
from ..res.nacelle import NO_GROUND, Inside, Parts, _ring, _studs
from .machine import DARK, RED, VALVE, Maker, X, Y, Z, _flange, _pipe, _shell, _style, _transmitter
from .machine import materials as machine_materials

TUBE_OD = 0.01905  # m, 3/4 in
PITCH = 1.25 * TUBE_OD
SADDLE_H = 0.9  # m, shell bottom over the slab (as the site's other vessels)
TUBESHEET = 0.10
COVER = 0.10
INSUL = 0.09  # m of mineral wool and cladding over the shell steel
WALL = 0.022  # m, shell steel
DRAWN_TUBES = 240  # tubes drawn per bundle at most; each stands for tubes / drawn
NOZZLE_R = 0.30  # m, brine nozzles (DN600, the 24 in brine line)

CLAD = ALUMINIUM
WOOL = _style((0.80, 0.72, 0.42), 0.0, 0.9)  # mineral wool in a cut
CARBON = _style((0.36, 0.38, 0.40), 0.5, 0.5)  # shell steel in a cut
PAINTED = _style((0.62, 0.64, 0.63), 0.25, 0.5)  # channel covers and flanges, light grey
SADDLE = _style((0.28, 0.30, 0.32), 0.2, 0.65)
PENTANE = _style((0.55, 0.47, 0.12), 0.1, 0.55)  # working-fluid lines (as the site)
ORANGE = _style((0.92, 0.42, 0.06), 0.0, 0.45)  # level gauge flag
MESH = _style((0.45, 0.47, 0.48), 0.6, 0.85)
PTFE = _style((0.92, 0.92, 0.90), 0.0, 0.4)
STAINLESS = dict(material="stainless")
MACHINED = dict(material="machined")
CONCRETE = dict(surface="formed_concrete")


def materials(g: Gltf) -> None:
    machine_materials(g)
    g.material("stainless", paint((0.70, 0.71, 0.72)), 0.85, 0.3, extras={"surface": "paint"})


@dataclass(frozen=True)
class Shell:
    """One exchanger shell: its sizes and the state-table points it works between."""

    key: str  # assembly: vaporizer-1, preheater-1a, ...
    eq: str  # yont.io equipment
    name: str
    level: int
    vaporizer: bool
    diameter: float  # m, over the cladding
    tube_length: float  # m, between the tubesheets
    area: float  # m2, outside tube area
    duty_kw: float
    brine: str
    pentane: str
    branch: tuple[str, ...]  # path of the equipment (and the shell, for a pair)

    @property
    def tubes(self) -> int:
        return round(self.area / (math.pi * TUBE_OD * self.tube_length))

    @property
    def bundle(self) -> float:  # m, bundle diameter (88 % of the circle filled)
        return math.sqrt(self.tubes * 0.866 * PITCH**2 / 0.88 * 4 / math.pi) + 0.03

    @property
    def r(self) -> float:  # over the cladding
        return self.diameter / 2

    @property
    def rs(self) -> float:  # shell steel, outside
        return self.r - INSUL

    @property
    def rc(self) -> float:  # channel steel, outside: a vaporizer's channels fit the bundle
        return self.bundle / 2 + 0.07 + WALL if self.vaporizer else self.rs

    @property
    def cone(self) -> float:  # length of a vaporizer's transition from the shell to a channel
        return (self.rs - self.rc) * 1.6

    @property
    def channel(self) -> float:
        return round(0.55 + 0.3 * self.rc, 2)

    @property
    def end(self) -> float:  # half the overall length: tube length, tubesheet, channel, cover
        return self.tube_length / 2 + TUBESHEET + self.channel + COVER + 0.04

    @property
    def length(self) -> float:
        return 2 * self.end

    @property
    def roman(self) -> str:
        return "I" if self.level == 1 else "II"


def _spec(key, eq, name, level, vaporizer, d, lt, duty, u, dt, brine, pentane, branch) -> Shell:
    return Shell(key, eq, name, level, vaporizer, d, lt, round(duty / (u * dt)), duty, brine, pentane, branch)


VAPORIZER_1 = _spec("vaporizer-1", "vaporizer-1", "Buharlaştırıcı I", 1, True, 2.6, 14.0, 33946.0, 0.9, 15.0,
                      "154,9 -> 125,3 °C, 681 kPa, 209,7 kg/s (+ ayırıcı buharı 3,6 kg/s)",
                      "101,1 -> 131,8 °C, 1141 kPa, 98,7 kg/s", ("Buharlaştırıcı I",))  # fmt: skip
VAPORIZER_2 = _spec("vaporizer-2", "vaporizer-2", "Buharlaştırıcı II", 2, True, 2.4, 12.0, 20994.0, 0.9, 12.0,
                      "125,3 -> 103,5 °C, 670 kPa, 209,7 kg/s; gaz ve buhar çıkışı tahliye bacasına",
                      "86,9 -> 101,9 °C, 626 kPa, 62,6 kg/s", ("Buharlaştırıcı II",))  # fmt: skip
PREHEATER_1A = _spec("preheater-1a", "preheater-1", "Ön ısıtıcı IA", 1, False, 1.36, 9.0, 4125.0, 0.65, 7.5,
                       "103,5 -> 94,7 °C, 590 kPa, 139,8 kg/s", "85,0 -> 101,1 °C, 1305 kPa, 98,7 kg/s",
                       ("Ön ısıtıcı I", "Ön ısıtıcı IA"))  # fmt: skip
PREHEATER_1B = _spec("preheater-1b", "preheater-1", "Ön ısıtıcı IB", 1, False, 1.36, 9.0, 4125.0, 0.65, 7.5,
                       "94,7 -> 85,9 °C, 540 kPa, 139,8 kg/s", "68,8 -> 85,0 °C, 1305 kPa, 98,7 kg/s",
                       ("Ön ısıtıcı I", "Ön ısıtıcı IB"))  # fmt: skip
PREHEATER_2 = _spec("preheater-2", "preheater-2", "Ön ısıtıcı II", 2, False, 1.18, 7.0, 5397.0, 0.65, 18.4,
                      "99,1 -> 78,8 °C, 610 kPa, 69,9 kg/s", "52,2 -> 86,9 °C, 745 kPa, 62,6 kg/s",
                      ("Ön ısıtıcı II",))  # fmt: skip
# Each level's train along +a, brine order: vaporizer, then the preheater shell(s).
TRAINS = ((VAPORIZER_1, PREHEATER_1A, PREHEATER_1B), (VAPORIZER_2, PREHEATER_2))
GAP = 3.0  # m between the shells of a train
PAIR_GAP = 2.2  # m between IA and IB (the interconnecting lines)


def train_length(shells) -> float:
    gaps = [PAIR_GAP if a.eq == b.eq else GAP for a, b in zip(shells, shells[1:], strict=False)]
    return sum(s.length for s in shells) + sum(gaps)


# -- small shapes ---------------------------------------------------------------------------------
def _walls(kit, base, x0, x1, r0, r1, inside, group, outer=CLAD) -> None:
    """A clad (tapered) shell wall round x from (x0, r0) to (x1, r1), radii over the cladding:
    in a cut the steel, the wool and the cladding show; outside only the cladding is drawn."""
    if not inside:
        kit.cylinder(np.add(base, X * x0), np.add(base, X * x1), r0, radius1=r1, sides=40, caps=False, group=group,
                     **outer)  # fmt: skip
        return
    _shell(kit, base, x0, x1, r0, r1, 0.004, 48, group, outer)
    _shell(kit, base, x0, x1, r0 - 0.004, r1 - 0.004, INSUL - 0.004 - WALL, 48, group, WOOL)
    _shell(kit, base, x0, x1, r0 - INSUL + WALL, r1 - INSUL + WALL, WALL, 48, group, CARBON)


def _segment(kit, x, axis_h, bz, radius, cut, top, thick, group, style) -> None:
    """A baffle or support plate across x: a circle of `radius` less a segment of height `cut`
    at its top (or bottom)."""
    c = math.acos(max(-1.0, min(1.0, (radius - cut) / radius)))
    angles = np.linspace(c, 2 * math.pi - c, 28)
    sign = 1.0 if top else -1.0
    profile = [(bz + radius * math.sin(t), axis_h + sign * radius * math.cos(t)) for t in angles]
    kit.prism(profile, "a", x - thick / 2, thick, group=group, **STAINLESS)


def _valve(kit, at, axis, r, group) -> None:
    """A small gate or ball valve in a line along `axis`: body and handwheel."""
    a = np.asarray(axis, float)
    at = np.asarray(at, float)
    kit.cylinder(at - a * r * 1.6, at + a * r * 1.6, r * 1.5, sides=12, group=group, **VALVE)
    up = Y if abs(a @ Y) < 0.9 else X
    kit.cylinder(at, at + up * (r * 1.5 + 0.12), 0.012, sides=6, group=group, **MACHINED)
    kit.cylinder(
        at + up * (r * 1.5 + 0.12), at + up * (r * 1.5 + 0.14), r * 2.2 + 0.04, sides=16, group=group, **RED
    )


def _nozzle(kit, root, tip, r, group, style=PAINTED, bolts=12) -> None:
    """A nozzle neck from inside the wall (`root`) out to its flange face (`tip`)."""
    root, tip = np.asarray(root, float), np.asarray(tip, float)
    d = (tip - root) / np.linalg.norm(tip - root)
    kit.cylinder(root, tip - d * 0.06, r, sides=20, group=group, **style)
    _flange(kit, tip - d * 0.03, d, r * 0.85, r + 0.10, 0.06, bolts, group, style)


def _psv(kit, at, r, tail, group) -> None:
    """A spring-loaded relief valve on a top nozzle at `at`, discharging sideways (+z) into a
    tailpipe that rises `tail` m and ends under a rain cap."""
    at = np.asarray(at, float)
    neck = at + Y * 0.30
    _nozzle(kit, at, neck, r, group, VALVE, 8)
    body = neck + Y * (r + 0.10)
    kit.block(body, (2.4 * r + 0.08, 2.2 * r + 0.12, 2.4 * r + 0.08), chamfer=0.02, group=group, **VALVE)
    kit.cylinder(
        body + Y * (r + 0.06),
        body + Y * (r + 0.06 + 6 * r + 0.15),
        r * 0.75 + 0.03,
        radius1=r * 0.55 + 0.02,
        sides=16,
        group=group,
        **VALVE,
    )  # fmt: skip  spring bonnet
    kit.cylinder(
        body + Y * (7 * r + 0.21), body + Y * (7 * r + 0.30), 0.03, sides=8, group=group, **RED
    )  # cap/lever
    out = body + Z * (r + 0.30)
    kit.cylinder(body, out, r * 1.1, sides=14, group=group, **VALVE)
    pipe = [out, out + Z * 0.25, out + Z * 0.25 + Y * tail]
    _pipe(kit, pipe, r * 1.1, MACHINED, group)
    kit.cylinder(pipe[-1] + Y * 0.12, pipe[-1] + Y * 0.20, r * 2.4, radius1=r * 0.4, sides=14, group=group,
                 **MACHINED)  # fmt: skip


def _ladder(kit, foot, top, out, group, cage_from=2.2) -> None:
    """A fixed ladder from `foot` (y of the slab) up to `top`, rails along x, stepping off
    towards -`out` (the deck); a cage above `cage_from` m."""
    foot, out = np.asarray(foot, float), np.asarray(out, float)
    height = top - foot[1]
    style = dict(GALVANISED, group=group)
    for s in (-0.22, 0.22):
        p = foot + X * s
        kit.cylinder(p, p + Y * (height + 1.1), 0.025, sides=8, **style)
    for k in range(1, int(height / 0.28) + 1):
        y = foot + Y * k * 0.28
        kit.cylinder(y - X * 0.22, y + X * 0.22, 0.014, sides=6, **style)
    for k in range(int((height + 1.1 - cage_from) / 0.9) + 1):
        c = foot + Y * (cage_from + k * 0.9) + out * 0.38
        _ring(kit, c, Y, 0.34, 0.36, 0.05, n=16, group=group, **GALVANISED)
    for t in np.linspace(-1.2, 1.2, 5):
        e = out * math.cos(t) + X * math.sin(t)
        p0 = foot + Y * cage_from + out * 0.38 + e * 0.35
        kit.cylinder(p0, p0 + Y * (height + 1.1 - cage_from), 0.012, sides=6, **style)


# -- one shell -----------------------------------------------------------------------------------------
def shell_parts(make: Maker, base, s: Shell, inside: bool) -> tuple[list[Kit], dict]:
    """One exchanger shell at `base` (its centre along x, the slab top, its axis across z):
    returns its kit and the open ends of its process nozzles (a, h, b)."""
    base = np.asarray(base, float)
    bx, gy, bz = base
    axis = gy + SADDLE_H + s.r
    c = np.array([bx, axis, bz])  # the axis point at the shell centre
    lt, r, rs, rc = s.tube_length / 2, s.r, s.rs, s.rc
    rco = rc + INSUL  # channel over its cladding
    kit = make(s.name)
    part = Parts(kit, s.eq, s.key, list(s.branch))
    hot = s.vaporizer
    ports: dict[str, tuple] = {}

    # Shell: barrel, (vaporizer) transitions to the channels, the expansion joint.
    joint = 0.12 * s.tube_length
    shell = part("shell", "Gövde",
                 f"Karbon çelik gövde, Ø{2 * rs:.2f} m, taş yünü ve alüminyum kaplama altında; pentan bu tarafta "
                 f"{'kaynar' if hot else 'ısınır'}. Pentan: {s.pentane}. Sabit ayna plakaları ısıl uzamayı gövdedeki "
                 "körük genleşme parçasına bırakır.", sub=["Gövde"], shell=True)  # fmt: skip
    x_barrel = lt - s.cone
    for x0, x1 in ((-x_barrel, joint - 0.28), (joint + 0.28, x_barrel)):
        _walls(kit, c, x0, x1, r, r, inside, shell)
    if s.cone > 0.01:
        for sgn in (-1, 1):
            _walls(kit, c, sgn * x_barrel, sgn * lt, r, rco, inside, shell)
    kit.cylinder(
        c + X * (joint - 0.28), c + X * (joint + 0.28), rs, sides=40, caps=not inside, group=shell, **CARBON
    )
    for k in range(3):  # bellows convolutions
        _ring(
            kit,
            c + X * (joint - 0.12 + 0.12 * k),
            X,
            rs - 0.01,
            rs + 0.10,
            0.07,
            n=48,
            group=shell,
            **PAINTED,
        )
    for sgn in (-1, 1):  # joint end rings, tie rods across it
        _ring(kit, c + X * (joint + sgn * 0.25), X, rs - 0.01, rs + 0.13, 0.04, n=48, group=shell, **PAINTED)
    for t in (0.6, 2.2, 3.8, 5.4):
        e = Y * math.cos(t) + Z * math.sin(t)
        kit.cylinder(c + X * (joint - 0.27) + e * (rs + 0.11), c + X * (joint + 0.27) + e * (rs + 0.11), 0.016,
                     sides=6, group=shell, **MACHINED)  # fmt: skip

    # Tubesheets, channels, covers (brine enters at -x, leaves at +x).
    sheets = part("tubesheets", "Ayna plakaları",
                  f"Boruların mandrinlendiği iki sabit ayna plakası; dış kenarları gövde ile kanal flanşları arasında "
                  f"görünür. {s.tubes} boru, Ø19,05 mm paslanmaz çelik.", sub=["Boru demeti"])  # fmt: skip
    for sgn in (-1, 1):
        kit.cylinder(
            c + X * sgn * lt, c + X * sgn * (lt + TUBESHEET), rc + 0.07, sides=48, group=sheets, **MACHINED
        )
    for sgn, end, name in ((-1, "front", "Giriş kanalı"), (1, "rear", "Çıkış kanalı")):
        ch = part(f"channel-{end}", name,
                  f"Brine {'giriş' if sgn < 0 else 'çıkış'} kanalı (TEMA A tipi): flanşlı gövde ve üstte brine nozulu. "
                  "Kapak sökülünce boru ağızları temizlik için açığa çıkar.", explode=(sgn * 0.8, 0.0, 0.0),
                  sub=["Kanallar"], shell=True)  # fmt: skip
        x0, x1 = sgn * (lt + TUBESHEET), sgn * (lt + TUBESHEET + s.channel)
        _walls(kit, c, x0, x1, rco, rco, inside, ch)
        for xf in (x0 + sgn * 0.05, x1 - sgn * 0.05):  # girth flanges, bolted
            _flange(kit, c + X * xf, X, rc - 0.02, rco + 0.08, 0.10, 36, ch, PAINTED)
        xn = (x0 + x1) / 2
        tip = c + X * xn + Y * (rco + 0.50)
        _nozzle(kit, c + X * xn + Y * rc * 0.8, tip, NOZZLE_R, ch, CLAD, 20)
        ports["brine_in" if sgn < 0 else "brine_out"] = tuple(float(v) for v in tip)
        _transmitter(kit, c + X * (xn + sgn * 0.2) + Y * (rco + 0.22) + Z * (NOZZLE_R + 0.02), Z, ch)
        kit.cylinder(
            c + X * (xn - sgn * 0.25) + Y * rco,
            c + X * (xn - sgn * 0.25) + Y * (rco + 0.18),
            0.03,
            sides=8,
            group=ch,
            **MACHINED,
        )  # fmt: skip  vent
        drain = c + X * (xn - sgn * 0.2) - Y * (rco + 0.25)
        kit.cylinder(c + X * (xn - sgn * 0.2) - Y * rc, drain, 0.035, sides=8, group=ch, **MACHINED)
        _valve(kit, drain - Y * 0.06, Y, 0.035, ch)
        cv = part(f"cover-{end}", "Kanal kapağı" + (" (giriş)" if sgn < 0 else " (çıkış)"),
                  "Cıvatalı düz kapak; mafsallı askı kolu (davit) kapağı sökümde taşır.", explode=(sgn * 2.0, 0.0, 0.0),
                  sub=["Kanallar"])  # fmt: skip
        xc = x1 + sgn * COVER / 2
        kit.cylinder(
            c + X * (x1 - sgn * 0.0), c + X * (x1 + sgn * COVER), rco + 0.08, sides=48, group=cv, **PAINTED
        )
        _studs(kit, c + X * (x1 + sgn * COVER), X * sgn, rco + 0.01, 36, r=0.022, length=0.05, group=cv)
        kit.block(
            c + X * (xc + sgn * 0.09) + Y * 0.25, (0.08, 0.10, 0.04), chamfer=0.01, group=cv, **PAINTED
        )  # lug
        # Davit: a post on the channel's -z side, its arm over the cover's lifting lug.
        post = c + X * (x0 + x1) / 2 - Z * (rco + 0.12)
        kit.cylinder(post - Y * 0.3, post + Y * (rco + 0.55), 0.05, sides=12, group=cv, **PAINTED)
        arm = post + Y * (rco + 0.55)
        hook = c + X * (xc + sgn * 0.12) + Y * (rco + 0.55)
        _pipe(kit, [arm, arm + Z * (rco + 0.12), hook], 0.04, PAINTED, cv)
        kit.cylinder(hook, hook - Y * (rco + 0.2), 0.008, sides=6, group=cv, **MACHINED)

    # Inside: the tube bundle, baffles or support plates, tie rods, (vaporizer) distributor and demister.
    if inside:
        bundle = part("bundle", "Boru demeti",
                      f"{s.tubes} düz paslanmaz boru, tek geçiş, {s.tube_length:.0f} m; ısı yüzeyi ~{s.area} m². "
                      f"Brine boruların içinden geçer: {s.brine}. Görünen her boru {max(1, s.tubes // DRAWN_TUBES)} "
                      "boruyu temsil eder.", explode=(0.0, 2 * r + 0.8, 0.0), sub=["Boru demeti"],
                      enclosed=True)  # fmt: skip
        rb = s.bundle / 2
        step = PITCH * math.sqrt(max(1.0, s.tubes / DRAWN_TUBES))
        tube_r = min(0.35 * step, 0.022)
        n = int(rb / step) + 1
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                z, y = (i + 0.5 * (j % 2)) * step, j * step * 0.866
                if math.hypot(z, y) > rb - step * 0.5:
                    continue
                p = c + Y * y + Z * z
                kit.cylinder(p - X * lt, p + X * lt, tube_r, sides=6, caps=False, group=bundle, **STAINLESS)
        plate_r = rb + 0.04
        count = int(s.tube_length / (1.4 if hot else max(0.55, 0.5 * s.bundle)))
        for k in range(1, count):
            x = -lt + s.tube_length * k / count
            if hot:  # full support plates, a segment cut at the top for the boiling flow
                _segment(kit, bx + x, axis, bz, plate_r, 0.22 * plate_r, True, 0.012, bundle, STAINLESS)
            else:  # segmental baffles, 25 % cut, alternating
                _segment(kit, bx + x, axis, bz, rs - WALL - 0.008, 0.5 * (rs - WALL), k % 2 == 0, 0.010, bundle,
                         STAINLESS)  # fmt: skip
        for t in np.linspace(0.3, 2 * math.pi + 0.3, 6, endpoint=False):
            e = Y * math.cos(t) + Z * math.sin(t)
            kit.cylinder(
                c - X * lt + e * rb * 0.86,
                c + X * lt + e * rb * 0.86,
                0.008,
                sides=6,
                group=bundle,
                **MACHINED,
            )
        if hot:
            internals = part("internals", "Dağıtıcı ve damla tutucu",
                             "Pentan girişi demetin altındaki delikli dağıtıcı boruya beslenir; buhar, nozulun altındaki "
                             "tel örgü damla tutucudan sıvı damlacıklarını bırakarak çıkar.", sub=["İç donanım"],
                             enclosed=True)  # fmt: skip
            yd = -rb - 0.14
            kit.cylinder(c + X * (0.38 * s.tube_length) + Y * yd, c - X * (0.38 * s.tube_length) + Y * yd, 0.08,
                         sides=12, group=internals, **STAINLESS)  # fmt: skip
            feed = (
                c
                + X * (0.38 * s.tube_length)
                - Y * 0.45 * rs
                + Z * math.sqrt(rs**2 - (0.45 * rs) ** 2) * 0.85
            )
            kit.cylinder(
                feed, c + X * (0.38 * s.tube_length) + Y * yd, 0.08, sides=12, group=internals, **STAINLESS
            )
            ym = rs * 0.70
            kit.block(c + Y * ym, (1.8, 0.15, 2 * math.sqrt(max(0.1, (rs - WALL) ** 2 - ym**2)) - 0.04), chamfer=0.0,
                      group=internals, **MESH)  # fmt: skip
            for sx in (-0.9, 0.9):
                kit.block(
                    c + X * sx + Y * (ym - 0.1), (0.06, 0.06, 1.6), chamfer=0.0, group=internals, **STAINLESS
                )
        else:
            internals = part("internals", "Çarpma plakası",
                             "Pentan girişinin altındaki çarpma plakası, giren sıvının boruları aşındırmasını önler.",
                             sub=["İç donanım"], enclosed=True)  # fmt: skip
            kit.block(c + X * (0.38 * s.tube_length) - Y * (rs * 0.5) + Z * (rs * 0.55), (0.5, 0.012, 0.4),
                      chamfer=0.0, group=internals, **STAINLESS)  # fmt: skip

    # Shell nozzles: pentane in at the brine-out end (counterflow), out (or vapour) at the other.
    nz = part("nozzles", "Pentan nozulları",
              "Pentan giriş ve çıkış nozulları" + (", üstte buhar çıkışı (DN500)" if hot else "") + "; basınç "
              "transmitterleri, alttan drenaj.", sub=["Nozullar"])  # fmt: skip
    xi = 0.38 * s.tube_length
    zi = r + 0.6
    hi_ = axis - 0.45 * rs
    root = c + X * xi - Y * 0.45 * rs + Z * math.sqrt(rs**2 - (0.45 * rs) ** 2) * 0.9
    _nozzle(kit, root, (bx + xi, hi_, bz + zi), 0.2, nz, CLAD, 16)
    ports["wf_in"] = (bx + xi, hi_, bz + zi)
    if hot:
        tip = c + Y * (r + 0.45)
        _nozzle(kit, c + Y * rs * 0.9, tip, 0.25, nz, CLAD, 20)
        ports["vapour"] = tuple(float(v) for v in tip)
        _transmitter(kit, c + X * 0.7 + Y * r, Y, nz)
        _transmitter(kit, c + X * 0.95 + Y * r, Y, nz)
        if s.level == 2:  # gas and flash steam released from the brine after vaporizer II
            vx = 0.15 * s.length
            tip = c + X * vx + Y * (r + 0.5)
            kit.cylinder(c + X * vx + Y * rs * 0.9, tip, 0.12, sides=12, group=nz, **CLAD)
            _flange(kit, tip - Y * 0.03, Y, 0.1, 0.2, 0.06, 8, nz, PAINTED)
            ports["vent"] = tuple(float(v) for v in tip)
            # The separators' steam comes in apart from the brine (DN250) and leaves, with its gas,
            # by the vent (the paper: "the liquid and vapor phases pass through without mixing").
            sx_ = 0.3 * s.length
            tip = c + X * sx_ + Y * (r + 0.5)
            _nozzle(kit, c + X * sx_ + Y * rs * 0.9, tip, 0.14, nz, CLAD, 12)
            ports["steam_in"] = tuple(float(v) for v in tip)
    else:
        ho = axis + 0.45 * rs
        root = c - X * xi + Y * 0.45 * rs + Z * math.sqrt(rs**2 - (0.45 * rs) ** 2) * 0.9
        _nozzle(kit, root, (bx - xi, ho, bz + zi), 0.2, nz, CLAD, 16)
        ports["wf_out"] = (bx - xi, ho, bz + zi)
        _transmitter(kit, c + Y * r, Y, nz)
    drain = c + X * (0.42 * s.tube_length) - Y * (r + 0.3)
    kit.cylinder(c + X * (0.42 * s.tube_length) - Y * rs * 0.95, drain, 0.04, sides=8, group=nz, **MACHINED)
    _valve(kit, drain - Y * 0.05, Y, 0.04, nz)

    # Relief valves: two on a vaporizer, a thermal relief valve on a liquid-full preheater.
    psv = part("relief", "Emniyet ventilleri",
               ("İki yay yüklü pentan emniyet ventili; çıkışları yukarı, güvenli yüksekliğe boşaltır (VARSAYIM)."
                if hot else "Sıvı dolu gövdenin ısıl genleşme emniyet ventili."), explode=(0.0, 1.2, 0.0),
               sub=["Emniyet"])  # fmt: skip
    if hot:
        for xv in (-0.30 * s.tube_length, -0.20 * s.tube_length):
            _psv(kit, c + X * xv + Y * rs * 0.95, 0.10, 2.8, psv)
    else:
        _psv(kit, c + X * 0.12 * s.tube_length + Y * rs * 0.95, 0.04, 0.8, psv)

    # Vaporizer: the level bridle on the -z side (liquid just over the bundle).
    if hot:
        lv = part("level", "Seviye köprüsü",
                  "Gövdedeki pentan seviyesini ölçen köprü: manyetik seviye göstergesi (turuncu bayrak) ve üstte "
                  "kılavuzlu dalga radar transmitteri.", explode=(0.0, 0.0, -1.0), sub=["Seviye"])  # fmt: skip
        xl = 0.25 * s.tube_length
        zl = -(r + 0.45)
        y0, y1 = axis - 0.25 * rs, axis + 0.80 * rs
        for y in (y0 + 0.15, y1 - 0.15):
            dz = math.sqrt(max(0.0, rs**2 - (y - axis) ** 2))
            kit.cylinder(
                (bx + xl, y, bz - dz * 0.95), (bx + xl, y, bz + zl), 0.045, sides=10, group=lv, **MACHINED
            )
            _valve(kit, (bx + xl, y, bz - (r + 0.2)), Z, 0.04, lv)
        kit.cylinder((bx + xl, y0, bz + zl), (bx + xl, y1, bz + zl), 0.07, sides=14, group=lv, **MACHINED)
        kit.cylinder((bx + xl + 0.17, y0 + 0.1, bz + zl), (bx + xl + 0.17, y1 - 0.1, bz + zl), 0.04, sides=10,
                     group=lv, **MACHINED)  # fmt: skip
        kit.block((bx + xl + 0.17, (y0 + y1) / 2, bz + zl - 0.045), (0.035, (y1 - y0) * 0.55, 0.01), chamfer=0.0,
                  group=lv, **ORANGE)  # fmt: skip
        kit.cylinder((bx + xl, y1, bz + zl), (bx + xl, y1 + 0.25, bz + zl), 0.09, sides=14, group=lv, **DARK)

    # Saddles on plinths: fixed at -x, sliding (PTFE pad, slotted holes) at +x.
    sd = part("saddles", "Mesnetler",
              "İki çelik semer: -x ucundaki sabit (ankrajlı), öbürü teflon altlıkla kayar; beton kaideler üstünde.",
              sub=["Mesnetler"])  # fmt: skip
    w = r * math.sin(math.radians(60))
    for sgn in (-1, 1):
        xs = bx + sgn * 0.3 * s.tube_length
        kit.block((xs, gy + 0.25, bz), (0.9, 0.5, 2 * w + 0.5), chamfer=0.03, group=sd, **CONCRETE)
        kit.block((xs, gy + 0.515, bz), (0.5, 0.03, 2 * w + 0.1), chamfer=0.0, group=sd, **SADDLE)
        if sgn > 0:
            kit.block((xs, gy + 0.505, bz), (0.52, 0.01, 2 * w + 0.12), chamfer=0.0, group=sd, **PTFE)
        top = [
            (bz + r * math.sin(t), axis - r * math.cos(t))
            for t in np.linspace(math.radians(60), math.radians(-60), 13)
        ]
        profile = [(bz - w, gy + 0.53), (bz + w, gy + 0.53), *top]
        for dx in (-0.14, 0.14):
            kit.prism(profile, "a", xs + dx - 0.012, 0.024, group=sd, **SADDLE)
        for t in np.linspace(math.radians(-62), math.radians(62), 13):  # wear plate
            e = -Y * math.cos(t) + Z * math.sin(t)
            p = c + X * (xs - bx) + e * (r + 0.008)
            rot = np.stack([X, np.cross(e, X), e], axis=1)
            kit.block(p, (0.42, 2 * r * math.sin(math.radians(5.2)) + 0.01, 0.016), rot=rot, chamfer=0.0, group=sd,
                      **SADDLE)  # fmt: skip
        for dz in (-w + 0.12, w - 0.12):
            _studs(kit, np.array([xs, gy + 0.53, bz + dz]), Y, 0.0, 1, r=0.03, length=0.08, group=sd)

    # Vaporizer: a platform on top (-z side) for the relief valves, its ladder at the -x end.
    if hot:
        pf = part("platform", "Üst platform",
                  "Emniyet ventillerine ve buhar nozuluna erişim platformu; korkuluklu, kafesli sabit merdiven.",
                  explode=(0.0, 0.0, -1.6), sub=["Platform"])  # fmt: skip
        x0, x1 = -0.42 * s.tube_length, -0.08 * s.tube_length
        z0, z1 = -(r + 0.95), -0.25
        yd = axis + r + 0.08
        style = dict(GALVANISED, group=pf)
        kit.block(c + X * (x0 + x1) / 2 + Y * (yd - axis) + Z * (z0 + z1) / 2, (x1 - x0, 0.04, z1 - z0), chamfer=0.0,
                  **style)  # fmt: skip
        for zz in (z0, z1):
            kit.beam((bx + x0, yd - 0.08, bz + zz), (bx + x1, yd - 0.08, bz + zz), 0.06, 0.12, **style)
        for xx in np.linspace(x0, x1, 4):
            kit.cylinder(
                (bx + xx, gy, bz + z0 + 0.05), (bx + xx, yd - 0.12, bz + z0 + 0.05), 0.06, sides=8, **style
            )
            zb = -0.8
            yb = axis + math.sqrt(max(0.0, r**2 - zb**2))
            kit.block(
                (bx + xx, (yb + yd) / 2 - 0.04, bz + zb), (0.08, yd - yb - 0.06, 0.08), chamfer=0.0, **style
            )
        railing(
            kit, [(bx + x0 + 0.6, yd, bz + z0), (bx + x1, yd, bz + z0), (bx + x1, yd, bz + z1)], style=style
        )
        railing(kit, [(bx + x0, yd, bz + z1), (bx + x0, yd, bz + z0 + 0.6)], style=style)
        _ladder(kit, (bx + x0 + 0.3, gy, bz + z0 - 0.15), yd, -Z, pf)

    kit.extras[""]["layout"] = {"tubes": s.tubes, "area": s.area, "duty_kw": s.duty_kw}
    return [kit], ports


def interconnect(make: Maker, a: dict, b: dict, eq: str, branch: list[str]) -> Kit:
    """IA -> IB: the brine over the gap (IA's outlet channel to IB's inlet channel) and the
    pentane back (IB's outlet to IA's inlet) beside the shells."""
    kit = make("Ön ısıtıcı I bağlantıları")
    part = Parts(kit, eq, "preheater-1", branch)
    grp = part("interconnect", "IA-IB bağlantı hatları",
               "Brine IA çıkış kanalından IB giriş kanalına üstten geçer; pentan ters yönde, IB'den IA'ya yandan "
               "akar (seri, karşı akış).", explode=(0.0, 1.0, 0.0), sub=["Bağlantılar"])  # fmt: skip
    p0, p1 = np.asarray(a["brine_out"]), np.asarray(b["brine_in"])
    up = max(p0[1], p1[1]) + 0.9
    _pipe(kit, [p0, (p0[0], up, p0[2]), (p1[0], up, p1[2]), p1], NOZZLE_R + INSUL * 0.8, CLAD, grp)
    q0, q1 = np.asarray(b["wf_out"]), np.asarray(a["wf_in"])
    zz = q0[2] + 0.5
    _pipe(kit, [q0, (q0[0], q0[1], zz), (q0[0] - 0.8, q0[1], zz), (q1[0] + 0.8, q1[1], zz), (q1[0], q1[1], zz), q1],
          0.2, PENTANE, grp)  # fmt: skip
    return kit


def train(make: Maker, start: float, ground: float, b: float, shells, inside: bool):
    """A level's shells along +a from `start`: their kits, each equipment's process ports and
    each shell's centre along a."""
    kits, ports, centres, by_shell = [], {}, {}, {}
    a = start
    for k, s in enumerate(shells):
        centre = a + s.length / 2
        ks, p = shell_parts(make, (centre, ground, b), s, inside)
        kits += ks
        by_shell[s.key], centres[s.key] = p, centre
        a = centre + s.end + (PAIR_GAP if k + 1 < len(shells) and shells[k + 1].eq == s.eq else GAP)
    for s in shells:
        pair = [t for t in shells if t.eq == s.eq]
        if len(pair) == 1:
            ports[s.eq] = by_shell[s.key]
        elif s is pair[0]:
            first, last = by_shell[pair[0].key], by_shell[pair[-1].key]
            ports[s.eq] = {"brine_in": first["brine_in"], "wf_out": first["wf_out"], "brine_out": last["brine_out"],
                           "wf_in": last["wf_in"]}  # fmt: skip
            kits.append(interconnect(make, first, last, s.eq, [s.branch[0]]))
    return kits, ports, centres


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """Both exchanger trains side by side on a slab, everything inside drawn."""
    g = Gltf("yont.io plants JES heat exchangers")
    materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    rows = ((TRAINS[0], 0.0), (TRAINS[1], -7.0))
    slab = make("Döşeme")
    width = max(train_length(t) for t, _ in rows) + 6.0
    slab.block((0.0, -0.15, -3.5), (width, 0.3, 15.0), chamfer=0.02, **CONCRETE)
    slab.emit()
    labels, viewpoints, names, centres = [], {}, {}, {}
    for shells, z in rows:
        kits, _, cs = train(make, -train_length(shells) / 2, 0.0, z, shells, inside=True)
        for kit in kits:
            kit.emit()
        for s in shells:
            x = cs[s.key]
            centres[s.key] = x
            labels.append({"text": s.name, "at": [x, SADDLE_H + s.diameter + 1.0, z], "equipmentId": s.eq})
            viewpoints[s.key] = {"at": [x + 0.45 * s.length, SADDLE_H + s.diameter + 3.0, z + 2.2 * s.diameter + 5.0],
                                 "look": [x, SADDLE_H + s.r, z]}  # fmt: skip
            names[s.key] = s.name
    v1 = VAPORIZER_1
    x1 = centres[v1.key]
    viewpoints["overview"] = {"at": [14.0, 13.0, 22.0], "look": [0.0, 1.5, -3.5]}
    viewpoints["channel"] = {"at": [x1 - v1.end - 3.2, SADDLE_H + v1.r + 1.2, 2.8],
                             "look": [x1 - v1.end + 0.6, SADDLE_H + v1.r, 0.0]}  # fmt: skip
    viewpoints["platform"] = {"at": [x1 - 1.0, SADDLE_H + v1.diameter + 3.4, -5.2],
                              "look": [x1 - 0.25 * v1.tube_length, SADDLE_H + v1.diameter, 0.0]}  # fmt: skip
    names = {"overview": "Eşanjörler", **names, "channel": "Kanal ve kapak", "platform": "Üst platform"}
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "exchangers",
        "title": "Eşanjörler",
        "revision": "jes-exchangers-r1",
        "datum": 0.0,
        "axes": "metres; slab top at y = 0; x along the shells (the brine flows +x), z across; level I at z = 0",
        "viewpoints": viewpoints,
        "viewpointNames": names,
        "names": {
            "vaporizer-1": "Buharlaştırıcı I",
            "vaporizer-2": "Buharlaştırıcı II",
            "preheater-1": "Ön ısıtıcı I",
            "preheater-2": "Ön ısıtıcı II",
        },  # fmt: skip
        "labels": labels,
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.6,
            "maxDistance": 80.0,
            "near": 0.05,
            "box": [-width / 2 - 12, -0.5, -22.0, width / 2 + 12, 22.0, 18.0],
            "targetBox": [-width / 2, -0.3, -10.0, width / 2, 6.0, 3.0],
        },
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.45,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.5],
            "shadowBox": [-width / 2, -0.4, -11.0, width / 2, 7.0, 4.0],
        },
        "layout": {
            s.key: {
                "centre": centres[s.key],
                "length": s.length,
                "diameter": s.diameter,
                "tubes": s.tubes,
                "area": s.area,
                "duty_kw": s.duty_kw,
            }  # fmt: skip
            for shells, _ in rows
            for s in shells
        },
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the heat-exchanger scene: python -m plants.jes.exchangers --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-exchangers.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

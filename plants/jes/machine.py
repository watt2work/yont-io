"""The JES turbine-generator: two ORC turbines on one generator, as a scene of its own
(`<site>-machine.glb`) and as the outside of the set in the site scene.

Local metres in the machine frame: x along the shaft line towards turbine II (the site's +a),
y up from the top of the concrete pedestal, z across (the site's +b). The shaft line stands
SHAFT_Y over the pedestal, as in the site scene.

Reference card (3D standard, part 4)
- Plant: Mis-1 JES (Alaşehir; Soyak Enerji, licensed 2018), 12.3 MW, one unit. Its supplier is
  Ormat, with an Ormat Energy Converter (OEC); the turbines and oil skids were made by Ormatürk
  (ThinkGeoEnergy, "Ormat commissions 29th geothermal plant in Turkey"). Two turbines on one
  shaft drive one generator, flows in opposite directions (Şimşek & Güngör Çelik 2025, Processes
  13(10):3063, which also gives the state table used for the sizes below).
- Ormat's two-level unit (Integrated Two-Level Unit, GRC papers on Dora I): level I and level II
  turbines coupled to the two ends of one generator, n-pentane, separate air-cooled condensers.
  Ormat turbines (GRC 1034599): axial impulse, overhung rotor (both bearings on the generator
  side of the wheels), radially split casing, direct drive at the 4-pole generator speed (no
  gearbox): 1500 rpm at 50 Hz; a third stage from 2002 for units up to 10 MW. Rolling bearings
  (US 10718236: a spherical roller / ball bearing and a cylindrical roller bearing) and a
  mechanical shaft seal (ThinkGeoEnergy on the standard Ormat turbine). Radial vapour inlet into
  a vapour chest, axial exhaust away from the generator. Separate lube-oil skid.
- Comparable 50 Hz OEC (Rotokawa, EGC 1999): 1500 rpm, two stages, overhung, generator 11 kV.
- Sizes from the state table (ideal-gas n-pentane, 85 % turbine efficiency; ASSUMPTION): level I
  98.7 kg/s, 3.4 -> 20.9 m3/s, 73 kJ/kg isentropic: three impulse stages at 1.40 m mean
  diameter (110 m/s blade speed); level II 62.6 kg/s, 3.7 -> 14.0 m3/s, 53 kJ/kg: two stages.
  Blade heights from the volume flow at ~60 m/s axial; inlet lines DN500 (~18 m/s); exhaust
  ducts DN1200 and DN1000 (~18 m/s, low-pressure vapour: small pressure drop).
- ASSUMPTION, all not public: every dimension of the casings, bearings, generator frame and
  oil skid (first sizes for a 15 MVA 4-pole air-cooled synchronous generator, ~1.12 m shaft
  height class, salient-pole rotor with brushless exciter; turbines as sized above), the trip
  and control valves in the vertical inlet, the turbine bypass to the exhaust, disc couplings
  with spacers, colours (generator blue-grey, turbines light grey, guards yellow, oil lines
  brown as DIN 2403), the oil skid place beside the generator.
- Appearance only: no manufacturer shapes or marks. Every part carries the `equipmentId` of
  its yont.io asset, `assembly`, `path`, `info` and an `explode` offset; parts inside a casing are
  `enclosed`, casings, frames and guards are `shell`.

Live signals: the shaft line (both turbine rotors, couplings, generator rotor, exciter) turns
with generator-1 `unit_state` (2 running = 1500 rpm, 1 starting = half speed; shown at 1/50);
the generator frame warms with `stator_temperature`, its bearings with `bearing_temperature`.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import ALUMINIUM, paint
from ..res.nacelle import NO_GROUND, Inside, Parts, _eye, _ring, _rollers, _studs

SHAFT_Y = 1.4  # m, shaft line over the pedestal top (the site scene's exhaust height)
RPM = 1500.0  # 4-pole generator at 50 Hz, direct drive
SHOWN = 1.0 / 50.0  # 1500 rpm would alias into a crawl on screen
PEDESTAL = 1.4  # m, the concrete pedestal over the slab (site layout `pedestal`)
PEDESTAL_SIZE = (19.0, 5.0)  # m (x, z), as in the site scene

# -- generator (x = 0 at the core centre) -------------------------------------------------------
FRAME = (2.1, 1.35, 0.30, 2.75)  # half length, half width, bottom, top of the welded frame
CORE = (1.30, 0.62, 1.02)  # half length, bore, outer radius of the stator core
ROTOR_R = 0.60  # pole face radius (air gap 20 mm)
GEN_BEARING = 2.45  # m, pedestal sleeve bearings either side of the frame
GEN_SHAFT_END = 2.95
COOLER = (1.80, 1.25, 1.10)  # half length, half width, height of the air-to-air cooler on top

# -- turbines (stations for turbine I at -x; turbine II mirrors them at +x) ---------------------
COUPLING = (2.95, 3.65)  # coupling hubs and spacer
HOUSING = (3.75, 5.00)  # bearing housing
BEARINGS = (3.95, 4.80)  # cylindrical roller (coupling side), spherical roller (wheel side)
SEAL = (5.00, 5.35)  # mechanical seal housing
CHEST = (5.35, 6.00)  # vapour chest; the radial split flange at its outer end
INLET_X = 5.68
INLET_R = 0.25  # DN500 vapour inlet
INLET_TOP = 4.6  # m, the inlet flange the vapour line comes down onto (site: ground + 6.2)
STAGE_PITCH = 0.30
MEAN_R = 0.70  # mean blade radius (1.40 m mean diameter)
CASING_R = 0.86
CHEST_R = 1.02


class Turbine:
    """One ORC turbine's sizes: level, stages and their blade heights, exhaust."""

    def __init__(self, level: int, blades: tuple[float, ...], exhaust_r: float, power_kw: float, inlet: str):
        self.level, self.blades, self.exhaust_r, self.power_kw, self.inlet = (
            level,
            blades,
            exhaust_r,
            power_kw,
            inlet,
        )
        self.sign = -1 if level == 1 else 1
        self.roman = "I" if level == 1 else "II"
        self.eq = f"turbine-{level}"

    @property
    def stages(self) -> int:
        return len(self.blades)

    @property
    def casing_end(self) -> float:
        return CHEST[1] + self.stages * STAGE_PITCH

    @property
    def flange(self) -> float:  # the exhaust flange (the duct starts here)
        return self.casing_end + 0.95

    @property
    def duct_end(self) -> float:  # the stub drawn in the machine scene; the site's exhaust port
        return self.flange + 0.40

    def x(self, s: float) -> float:
        """A station (distance from the generator centre) on this turbine's side."""
        return self.sign * s


TURBINES = (
    Turbine(1, (0.024, 0.044, 0.079), 0.60, 6160.0, "1141 kPa / 131.8 °C"),  # DN1200 exhaust
    Turbine(2, (0.027, 0.053), 0.50, 2830.0, "626 kPa / 101.9 °C"),  # DN1000 exhaust
)


def _style(rgb, metal=0.25, rough=0.5) -> dict:
    return dict(surface="paint", tint=paint(rgb), metal=metal, rough=rough)


GENERATOR = _style((0.16, 0.25, 0.33), 0.3, 0.45)  # blue-grey
CASING = _style((0.62, 0.64, 0.63), 0.3, 0.5)  # light grey turbine casings
BASE = _style((0.20, 0.21, 0.22), 0.2, 0.6)  # base frames
GUARD = _style((0.86, 0.62, 0.04), 0.1, 0.5)  # coupling guards
OIL = _style((0.40, 0.24, 0.10), 0.2, 0.5)  # DIN 2403 oil brown
VALVE = _style((0.10, 0.20, 0.42), 0.3, 0.45)  # valve bodies and actuators
RED = _style((0.62, 0.07, 0.05), 0.1, 0.45)
DARK = _style((0.07, 0.075, 0.08), 0.2, 0.6)
MOTOR = _style((0.04, 0.10, 0.27), 0.3, 0.45)
STEEL = dict(material="machined")
RUBBER_SEAL = dict(material="rubber")
COPPER = dict(material="copper")
LAMINATION = dict(material="lamination")
RESIN = _style((0.40, 0.18, 0.06), 0.0, 0.4)  # varnished field coils
CLAD = ALUMINIUM  # insulation cladding of the hot vapour lines
X = np.array([1.0, 0.0, 0.0])
Y = np.array([0.0, 1.0, 0.0])
Z = np.array([0.0, 0.0, 1.0])


def materials(g: Gltf) -> None:
    for name, colour, metal, rough, surface in (
        ("machined", (0.56, 0.57, 0.58), 0.9, 0.3, "paint"),
        ("rubber", (0.03, 0.03, 0.032), 0.0, 0.8, "paint"),
        ("copper", (0.62, 0.30, 0.13), 1.0, 0.35, "paint"),
        ("lamination", (0.30, 0.32, 0.34), 0.7, 0.45, "paint"),
    ):
        g.material(name, paint(colour), metal, rough, extras={"surface": surface})
    g.material("glass", (0.55, 0.62, 0.66), 0.0, 0.05, alpha=0.16)
    g.material("lamp-green", (0.10, 0.55, 0.20), 0.0, 0.3, alpha=0.95, emissive=(0.15, 1.0, 0.35))


# -- small shapes ---------------------------------------------------------------------------------
def _blades(kit, centre, radius, height, n, chord, twist, group) -> None:
    """A row of blades round the x axis at `radius` (mean), `height` long radially, each turned
    `twist` rad about its radial line (the impulse profile drawn as a thin canted plate)."""
    for k in range(n):
        t = 2 * math.pi * (k + 0.5) / n
        radial = np.array([0.0, math.cos(t), math.sin(t)])
        tang = np.cross(X, radial)
        face = math.cos(twist) * X + math.sin(twist) * tang
        rot = np.stack([radial, face, np.cross(radial, face)], axis=1)
        kit.block(np.asarray(centre) + radius * radial, (height, chord, 0.012), rot=rot, chamfer=0.0,
                  group=group, **STEEL)  # fmt: skip


def _shell(kit, base, x0, x1, r0, r1, wall, n, group, style) -> None:
    """A hollow (tapered) wall round the x axis through `base`, from (x0, r0) to (x1, r1), `wall`
    thick inwards, built from n closed blocks so a cut shows the wall and what is inside it
    (x0 == x1 gives a flat annular plate from r0 to r1)."""
    dx, dr = x1 - x0, r1 - r0
    lg = math.hypot(dx, dr)
    width = 2 * math.pi * max(r0, r1) / n * 1.05
    for k in range(n):
        t = 2 * math.pi * (k + 0.5) / n
        e = np.array([0.0, math.cos(t), math.sin(t)])
        g_ = (dx * X + dr * e) / lg
        nrm = (-dr * X + dx * e) / lg
        if dx < 0:
            nrm = -nrm
        if abs(dx) < 1e-9:
            nrm = X * (1.0 if x0 >= 0 else -1.0)
        mid = np.asarray(base, float) + X * (x0 + x1) / 2 + e * (r0 + r1) / 2 - nrm * wall / 2
        rot = np.stack([nrm, g_, np.cross(nrm, g_)], axis=1)
        kit.block(mid, (wall, lg, width), rot=rot, chamfer=0.0, group=group, **style)


def _flange(kit, at, axis, r_in, r_out, thick, bolts, group, style) -> None:
    a = np.asarray(axis, float)
    at = np.asarray(at, float)
    _ring(kit, at, a, r_in, r_out, thick, n=max(24, bolts), group=group, **style)
    _studs(kit, at + a * thick / 2, a, (r_in + r_out) / 2 + 0.01, bolts, r=0.016, length=0.035, group=group)
    _studs(kit, at - a * thick / 2, -a, (r_in + r_out) / 2 + 0.01, bolts, r=0.016, length=0.035, group=group)


def _butterfly(kit, at, axis, r, group, actuator_side=Z, hydraulic=False) -> None:
    """A wafer butterfly valve in a line along `axis`: body ring, disc, stem and actuator."""
    a = np.asarray(axis, float)
    at = np.asarray(at, float)
    side = np.asarray(actuator_side, float)
    kit.cylinder(at - a * 0.11, at + a * 0.11, r + 0.07, sides=32, group=group, **VALVE)
    _flange(kit, at - a * 0.15, a, r, r + 0.13, 0.05, 16, group, VALVE)
    _flange(kit, at + a * 0.15, a, r, r + 0.13, 0.05, 16, group, VALVE)
    stem0, stem1 = at + side * (r + 0.07), at + side * (r + 0.30)
    kit.cylinder(stem0, stem1, 0.05, sides=12, group=group, **STEEL)  # bonnet
    box = at + side * (r + 0.48)
    if hydraulic:  # spring-return hydraulic actuator: yoke, spring can, cylinder
        e1 = np.cross(side, a)
        kit.block(box, np.abs(side * 0.36 + a * 0.40 + e1 * 0.36) + 0.02, chamfer=0.02, group=group, **VALVE)
        kit.cylinder(box + e1 * 0.18, box + e1 * 0.80, 0.17, sides=20, group=group, **RED)  # spring can
        kit.cylinder(box - e1 * 0.18, box - e1 * 0.55, 0.09, sides=16, group=group, **STEEL)  # cylinder
        kit.cylinder(box - e1 * 0.55, box - e1 * 0.60, 0.11, sides=16, group=group, **VALVE)
    else:  # electro-hydraulic positioner box with a position indicator
        kit.block(box, np.abs(side * 0.36 + a * 0.32 + np.cross(side, a) * 0.42) + 0.02, chamfer=0.03,
                  group=group, **VALVE)  # fmt: skip
        kit.cylinder(box + side * 0.19, box + side * 0.24, 0.08, sides=16, group=group, material="glass")


def _transmitter(kit, at, out, group) -> None:
    """A pressure or temperature transmitter on a line: root stub, head, cable gland."""
    at, out = np.asarray(at, float), np.asarray(out, float)
    kit.cylinder(at, at + out * 0.12, 0.018, sides=8, group=group, **STEEL)
    kit.cylinder(at + out * 0.12, at + out * 0.22, 0.05, sides=14, group=group, **DARK)
    kit.cylinder(at + out * 0.22, at + out * 0.25, 0.035, sides=10, group=group, **STEEL)


def _pipe(kit, points, r, style, group) -> None:
    pts = [np.asarray(p, float) for p in points]
    kit.tube(_corners(pts, 2.0 * r), r, sides=20, group=group, **style)


def _corners(points, bend) -> list[np.ndarray]:
    """The polyline with each corner rounded by an arc of radius `bend` (elbows)."""
    out = [points[0]]
    for k in range(1, len(points) - 1):
        p0, p1, p2 = points[k - 1], points[k], points[k + 1]
        d0, d1 = p1 - p0, p2 - p1
        l0, l1 = np.linalg.norm(d0), np.linalg.norm(d1)
        u0, u1 = d0 / l0, d1 / l1
        turn = math.acos(float(np.clip(u0 @ u1, -1.0, 1.0)))
        if turn < 1e-3:
            out.append(p1)
            continue
        cut = min(bend * math.tan(turn / 2), 0.45 * l0, 0.45 * l1)
        a, b = p1 - u0 * cut, p1 + u1 * cut
        for t in np.linspace(0.0, 1.0, 7):  # quadratic Bezier through the corner: close to an arc
            out.append((1 - t) ** 2 * a + 2 * (1 - t) * t * p1 + t * t * b)
    out.append(points[-1])
    return out


# -- the fixed parts --------------------------------------------------------------------------
Maker = Callable[[str], Kit]


def generator_fixed(make: Maker, base, inside: bool) -> list[Kit]:
    """Frame, cooler, terminal box, pedestal bearings and base frame; with `inside`, the stator
    core and windings and the exciter stator."""
    B = np.asarray(base, float)
    kit = make("Jeneratör")
    part = Parts(kit, "generator-1", "generator", ["Jeneratör"])
    L, W, bottom, top = FRAME
    s = SHAFT_Y
    frame = part("frame", "Jeneratör gövdesi",
                 "Kaynaklı çelik gövde; statoru taşır, iç havayı üstteki soğutucuya yönlendirir. "
                 "Renk stator sargı sıcaklığını gösterir.",
                 explode=(0.0, 0.0, -2.6), sub=["Gövde"], shell=True,
                 bind={"signal": "stator_temperature", "effect": "heat", "low": 60.0, "high": 120.0})  # fmt: skip
    wall, h = 0.05, top - bottom  # hollow welded box: a cut shows the stator inside
    for y, size in ((top - wall / 2, (2 * L, wall, 2 * W)), (bottom + wall / 2, (2 * L, wall, 2 * W))):
        kit.block(B + (0, y, 0), size, chamfer=0.02, group=frame, **GENERATOR)
    for z in (-W + wall / 2, W - wall / 2):
        kit.block(B + (0, (bottom + top) / 2, z), (2 * L, h, wall), chamfer=0.02, group=frame, **GENERATOR)
    for x in (-L + wall / 2, L - wall / 2):
        kit.block(B + (x, (bottom + top) / 2, 0), (wall, h, 2 * W), chamfer=0.02, group=frame, **GENERATOR)
    for x in np.linspace(-L + 0.35, L - 0.35, 7):  # side ribs
        for z in (-W, W):
            kit.block(B + (x, (bottom + top) / 2, z * 1.012), (0.08, top - bottom - 0.2, 0.06), chamfer=0.01,
                      group=frame, **GENERATOR)  # fmt: skip
    for x in (-L, L):  # end walls: bolted end covers round the shaft
        sg = 1 if x > 0 else -1
        kit.cylinder(B + (x, s, 0), B + (x + sg * 0.06, s, 0), 0.75, sides=40, group=frame, **GENERATOR)
        _studs(kit, B + (x + sg * 0.06, s, 0), X * sg, 0.68, 16, length=0.02, group=frame)
    for x in (-L + 0.25, L - 0.25):
        for z in (-W + 0.25, W - 0.25):
            _eye(kit, B + (x, top, z), size=0.09, group=frame)
    kit.block(
        B + (0.6, 1.4, W + 0.005), (0.42, 0.28, 0.01), chamfer=0.0, group=frame, **STEEL
    )  # rating plate
    kit.block(
        B + (-L + 0.2, 0.45, W + 0.02), (0.12, 0.06, 0.04), chamfer=0.005, group=frame, material="copper"
    )  # earth pad

    cooler = part("cooler", "Hava-hava soğutucu",
                  "Gövdenin üstündeki borulu soğutucu: iç devre havası boruların dışından, dış hava içinden "
                  "geçer; iki fan dış havayı çeker. Kapalı devre (IC611 sınıfı, VARSAYIM).",
                  explode=(0.0, 2.0, 0.0), sub=["Soğutma"], shell=True)  # fmt: skip
    cl, cw, ch = COOLER
    kit.block(B + (0, top + ch / 2, 0), (2 * cl, ch, 2 * cw), chamfer=0.05, group=cooler, **GENERATOR)
    for z in np.linspace(-cw + 0.15, cw - 0.15, 9):  # tube-end grilles on both ends
        for x in (-cl, cl):
            kit.block(
                B + (x * 1.005, top + ch / 2, z), (0.02, ch - 0.2, 0.05), chamfer=0.0, group=cooler, **DARK
            )
    for sg in (-1, 1):  # fan cowls with motors at both ends
        c = B + (sg * (cl + 0.30), top + ch / 2, 0)
        kit.cylinder(c - X * sg * 0.30, c + X * sg * 0.05, 0.50, sides=32, group=cooler, **GENERATOR)
        kit.cylinder(c + X * sg * 0.05, c + X * sg * 0.10, 0.52, sides=32, group=cooler, **DARK)
        kit.cylinder(c + X * sg * 0.10, c + X * sg * 0.45, 0.17, sides=20, group=cooler, **MOTOR)
        kit.block(
            c + X * sg * 0.10 + (0, -0.42, 0), (0.12, 0.25, 0.4), chamfer=0.01, group=cooler, **GENERATOR
        )

    terminal = part("terminal-box", "Uç kutusu",
                    "11 kV faz uçları (VARSAYIM gerilim) ve akım trafoları; kablolar alttan kaide içindeki "
                    "kanaldan çıkar.", explode=(0.0, 0.0, 1.2), sub=["Bağlantılar"])  # fmt: skip
    kit.block(B + (0.4, 1.15, W + 0.32), (1.5, 1.0, 0.64), chamfer=0.03, group=terminal, **GENERATOR)
    for k in range(3):
        kit.cylinder(B + (0.0 + 0.4 * k, 0.65, W + 0.32), B + (0.0 + 0.4 * k, 0.0, W + 0.32), 0.05, sides=12,
                     group=terminal, **DARK)  # fmt: skip
    kit.block(
        B + (-1.1, 1.0, W + 0.18), (0.6, 0.6, 0.36), chamfer=0.02, group=terminal, **GENERATOR
    )  # neutral box

    pedestals = part("bearings", "Jeneratör yatakları",
                     "Gövde dışında iki ayaklı kaymalı yatak; basınçlı yağla beslenir. Renk yatak "
                     "sıcaklığını gösterir.", explode=(0.0, 1.0, 0.0), sub=["Yataklar"],
                     bind={"signal": "bearing_temperature", "effect": "heat", "low": 45.0, "high": 90.0})  # fmt: skip
    for sg in (-1, 1):
        x = sg * GEN_BEARING
        kit.block(B + (x, (bottom + s - 0.2) / 2, 0), (0.42, s - 0.2 - bottom, 0.9), chamfer=0.03, group=pedestals,
                  **GENERATOR)  # fmt: skip
        kit.cylinder(B + (x - 0.21, s, 0), B + (x + 0.21, s, 0), 0.36, sides=32, group=pedestals, **GENERATOR)
        kit.block(B + (x, s, 0), (0.44, 0.03, 0.80), chamfer=0.0, group=pedestals, **GENERATOR)  # split line
        for z in (-0.33, 0.33):
            kit.cylinder(B + (x, s - 0.02, z), B + (x, s + 0.06, z), 0.02, sides=6, group=pedestals, **STEEL)
        kit.cylinder(
            B + (x, s + 0.36, 0), B + (x, s + 0.46, 0), 0.03, sides=8, group=pedestals, **STEEL
        )  # RTD
        kit.block(B + (x, s + 0.49, 0), (0.08, 0.06, 0.08), chamfer=0.01, group=pedestals, **DARK)
        kit.cylinder(
            B + (x, s, 0.36), B + (x, s, 0.46), 0.025, sides=8, group=pedestals, **STEEL
        )  # vibration probe
        kit.cylinder(B + (x + sg * 0.21, s, 0), B + (x + sg * 0.25, s, 0), 0.26, sides=28, group=pedestals,
                     **RUBBER_SEAL)  # fmt: skip

    frame_base = part("base-frame", "Jeneratör taban şasesi",
                      "Kaideye ankrajlı çelik şase; gövdeyi ve yatak ayaklarını taşır, hizalama "
                      "pullarıyla ayarlanır.", sub=["Gövde"])  # fmt: skip
    kit.block(B + (0, bottom / 2, 0), (2 * GEN_BEARING + 0.6, bottom, 2 * W + 0.2), chamfer=0.02, group=frame_base,
              **BASE)  # fmt: skip
    for x in np.linspace(-GEN_BEARING, GEN_BEARING, 6):
        for z in (-W, W):
            kit.cylinder(
                B + (x, bottom, z), B + (x, bottom + 0.06, z), 0.03, sides=6, group=frame_base, **STEEL
            )

    if inside:
        core = part("stator", "Stator nüvesi ve sargısı",
                    "Silisli sac paketi ve iki katlı bakır sargı; sargı başları paketin iki ucunda. "
                    "Sıcaklık sensörleri oluklardadır.", explode=(0.0, 0.0, 2.6), sub=["Stator"],
                    enclosed=True)  # fmt: skip
        cl_, bore, r_out = CORE
        _ring(kit, B + (0, s, 0), X, bore + 0.03, r_out, 2 * cl_, n=56, group=core, **LAMINATION)
        for k in range(48):  # stator teeth facing the rotor (slots between them)
            t = 2 * math.pi * k / 48
            radial = np.array([0.0, math.cos(t), math.sin(t)])
            rot = np.stack([radial, X, np.cross(radial, X)], axis=1)
            kit.block(B + (0, s, 0) + (bore + 0.015) * radial, (0.03, 2 * cl_, 0.045), rot=rot, chamfer=0.0,
                      group=core, **LAMINATION)  # fmt: skip
        for sg in (-1, 1):  # end windings: copper overhang with bracing rings
            x0 = sg * cl_
            _ring(
                kit,
                B + (x0 + sg * 0.17, s, 0),
                X,
                bore + 0.06,
                r_out - 0.12,
                0.34,
                n=48,
                group=core,
                **COPPER,
            )
            for d in (0.10, 0.26):
                _ring(
                    kit,
                    B + (x0 + sg * d, s, 0),
                    X,
                    r_out - 0.13,
                    r_out - 0.08,
                    0.04,
                    n=40,
                    group=core,
                    **RESIN,
                )
        for x in np.linspace(-cl_ + 0.2, cl_ - 0.2, 6):  # core clamping bars on the back
            for k in range(8):
                t = 2 * math.pi * (k + 0.5) / 8
                p = B + (0, s, 0) + (r_out + 0.03) * np.array([0.0, math.cos(t), math.sin(t)])
                kit.block(p + (x, 0, 0), (0.30, 0.05, 0.05), chamfer=0.0, group=core, **BASE)
        exc = part("exciter-stator", "Uyartıcı statoru",
                   "Fırçasız uyartıcının sabit kutupları; AVR'den gelen küçük akımla uyarılır "
                   "(VARSAYIM: II tarafında, gövde içinde).", explode=(0.0, 0.0, 2.6), sub=["Uyarma"],
                   enclosed=True)  # fmt: skip
        _ring(kit, B + (1.88, s, 0), X, 0.33, 0.46, 0.22, n=36, group=exc, **GENERATOR)
        _ring(kit, B + (1.88, s, 0), X, 0.31, 0.33, 0.18, n=36, group=exc, **COPPER)
    return [kit]


def turbine_fixed(make: Maker, base, t: Turbine, inside: bool) -> list[Kit]:
    """Bearing housing, seal housing, vapour chest, casing, exhaust hood and duct stub, inlet
    valves and the bypass; with `inside`, the bearings' rolling elements, the seal faces, the
    nozzle diaphragms and the exhaust diffuser cone."""
    B = np.asarray(base, float)
    kit = make(f"Türbin {t.roman}")
    part = Parts(kit, t.eq, t.eq, [f"Türbin {t.roman}"])
    sg, s = t.sign, SHAFT_Y
    ax = X * sg  # along the turbine, away from the generator

    def at(x, y=0.0, z=0.0):
        return B + (t.x(x), y, z)

    out = (3.2 * sg, 0.0, 0.0)  # the casing slides off outwards along the shaft
    housing = part("bearing-housing", "Yatak gövdesi",
                   "İki rulmanlı yatağı taşıyan döküm gövde (rotor tek taraftan yataklanır, çarklar "
                   "dışarıda kalır); basınçlı yağla beslenir.", explode=(0.0, 1.2, 0.0), sub=["Yataklar"],
                   shell=True)  # fmt: skip
    on = B + (0, s, 0)  # on the shaft axis
    _shell(kit, on, t.x(HOUSING[0]), t.x(HOUSING[1]), 0.40, 0.40, 0.06, 40, housing, CASING)
    for x in HOUSING:  # end covers round the shaft
        _shell(kit, on, t.x(x), t.x(x), 0.16, 0.43, 0.05, 32, housing, CASING)
    mid = (HOUSING[0] + HOUSING[1]) / 2
    kit.block(at(mid, (0.30 + s - 0.36) / 2), (HOUSING[1] - HOUSING[0] - 0.2, s - 0.36 - 0.30, 0.62), chamfer=0.04,
              group=housing, **CASING)  # foot  # fmt: skip
    for z in (-0.29, 0.29):  # foot webs up to the barrel
        kit.block(at(mid, s - 0.25, z), (HOUSING[1] - HOUSING[0] - 0.2, 0.22, 0.05), chamfer=0.01, group=housing,
                  **CASING)  # fmt: skip
    for x in BEARINGS:  # vibration probes (x and y) and RTDs over each bearing
        kit.cylinder(at(x, s + 0.40), at(x, s + 0.52), 0.025, sides=8, group=housing, **STEEL)
        kit.block(at(x, s + 0.55), (0.08, 0.06, 0.08), chamfer=0.01, group=housing, **DARK)
        p = at(x, s) + np.array([0, 0.28, 0.28])
        kit.cylinder(p, p + np.array([0, 0.08, 0.08]), 0.022, sides=8, group=housing, **STEEL)
    _eye(kit, at(mid, s + 0.40), size=0.08, group=housing)

    seal = part("seal-housing", "Mekanik salmastra gövdesi",
                "Mil, gövdeden çıktığı yerde mekanik salmastrayla sızdırmaz tutulur; n-pentan dışarı "
                "kaçmaz, yağ içeri girmez. Yıkama ve kaçak boruları üstte.", explode=(0.0, 1.2, 0.0),
                sub=["Salmastra"], shell=True)  # fmt: skip
    _shell(kit, on, t.x(SEAL[0]), t.x(SEAL[1]), 0.34, 0.34, 0.08, 36, seal, CASING)
    _shell(kit, on, t.x(SEAL[1]), t.x(SEAL[1]), 0.16, 0.34, 0.04, 32, seal, CASING)
    _studs(kit, at(SEAL[0], s), -ax, 0.30, 12, length=0.03, group=seal)
    for z, y in ((0.12, 0.34), (-0.12, 0.34)):  # flush and leak-off connections
        p = at((SEAL[0] + SEAL[1]) / 2, s + y - 0.02, z)
        kit.cylinder(p, p + (0, 0.20, 0), 0.025, sides=10, group=seal, **STEEL)

    chest = part("vapour-chest", "Buhar sandığı",
                 f"Buhar girişin radyal ağzından bu halka hazneye dolar ve ilk nozul halkasına dağılır. "
                 f"Tasarım girişi {t.inlet} (durum tablosu).", explode=out, sub=["Gövde"], shell=True)  # fmt: skip
    _shell(kit, on, t.x(CHEST[0]), t.x(CHEST[1] - 0.05), CHEST_R, CHEST_R, 0.07, 56, chest, CASING)
    _shell(
        kit, on, t.x(CHEST[0]), t.x(CHEST[0]), 0.16, CHEST_R, 0.06, 48, chest, CASING
    )  # back wall to the seal
    _shell(
        kit, on, t.x(CHEST[1] - 0.05), t.x(CHEST[1] - 0.05), MEAN_R + 0.10, CHEST_R, 0.04, 48, chest, CASING
    )
    neck0, neck1 = at(INLET_X, s + CHEST_R - 0.05), at(INLET_X, s + CHEST_R + 0.40)
    kit.cylinder(neck0, neck1, INLET_R + 0.05, sides=28, group=chest, **CASING)
    _flange(kit, neck1 + (0, 0.03, 0), Y, INLET_R + 0.01, INLET_R + 0.16, 0.06, 16, chest, CASING)
    for z in (-1, 1):  # support paws at the shaft height (thermal growth stays centred)
        kit.block(at((CHEST[0] + CHEST[1]) / 2, s - 0.08, z * (CHEST_R + 0.12)), (0.42, 0.16, 0.26), chamfer=0.02,
                  group=chest, **CASING)  # fmt: skip
        kit.block(at((CHEST[0] + CHEST[1]) / 2, (s - 0.16 + 0.30) / 2, z * (CHEST_R + 0.12)), (0.36, s - 0.46, 0.30),
                  chamfer=0.02, group=chest, **BASE)  # fmt: skip
    _transmitter(kit, at(CHEST[0] + 0.25, s + 0.75, 0.68), np.array([0.0, 0.6, 0.8]), chest)

    casing = part("casing", "Kademe gövdesi",
                  f"{t.stages} kademeli eksenel impuls türbinin gövdesi; radyal bölünmüş: buhar sandığına "
                  f"cıvatalı flanşla bağlanır, bakımda eksen boyunca sökülür.", explode=out, sub=["Gövde"],
                  shell=True)  # fmt: skip
    _flange(kit, at(CHEST[1], s), ax, CASING_R - 0.05, CHEST_R + 0.10, 0.10, 32, casing, CASING)
    _shell(kit, on, t.x(CHEST[1] + 0.05), t.x(t.casing_end), CASING_R, CASING_R, 0.05, 56, casing, CASING)
    for k in range(t.stages):
        x = CHEST[1] + (k + 0.5) * STAGE_PITCH + 0.05
        _shell(
            kit, on, t.x(x - 0.03), t.x(x + 0.03), CASING_R + 0.05, CASING_R + 0.05, 0.06, 56, casing, CASING
        )
    kit.cylinder(at(t.casing_end, s + -CASING_R + 0.02), at(t.casing_end, s - CASING_R - 0.25), 0.03, sides=8,
                 group=casing, **STEEL)  # casing drain  # fmt: skip

    hood = part("exhaust-hood", "Egzoz konisi ve çıkış flanşı",
                f"Son kademeden çıkan buhar eksenel olarak bu koniden çıkış kanalına geçer (DN{round(t.exhaust_r * 2000, -2):.0f}); "
                "kanal " + ("reküperatöre" if t.level == 1 else "kondensere") + " gider.",
                explode=(4.2 * sg, 0.0, 0.0), sub=["Gövde"], shell=True)  # fmt: skip
    _flange(kit, at(t.casing_end, s), ax, CASING_R - 0.08, CASING_R + 0.06, 0.06, 28, hood, CASING)
    _shell(
        kit, on, t.x(t.casing_end + 0.03), t.x(t.flange), CASING_R, t.exhaust_r + 0.02, 0.04, 56, hood, CASING
    )
    _flange(kit, at(t.flange, s), ax, t.exhaust_r - 0.02, t.exhaust_r + 0.14, 0.06, 24, hood, CASING)
    _shell(kit, on, t.x(t.flange + 0.03), t.x(t.duct_end), t.exhaust_r + 0.01, t.exhaust_r + 0.01, 0.02, 48, hood,
           CASING)  # fmt: skip
    for z in (-1, 1):  # the hood's sliding support on the base frame
        kit.block(at(t.casing_end + 0.45, (0.30 + s - 0.5) / 2, z * 0.45), (0.18, s - 0.80, 0.14), chamfer=0.01,
                  group=hood, **BASE)  # fmt: skip
    _transmitter(kit, at(t.flange + 0.35, s + t.exhaust_r, 0.0), Y, hood)

    # Inlet: the vapour line comes down from the rack; trip valve (spring-closing, hydraulic) under
    # the control valve; the bypass leaves above them to the exhaust duct.
    valves = part("inlet-valves", "Giriş kesme ve ayar vanaları",
                  "Aşağıda hızlı kapanan acil kesme vanası (yaylı, hidrolik açılır), üstünde türbine giden "
                  "buharı ayarlayan kelebek ayar vanası. Giriş basınç ve sıcaklık vericileri aradaki boruda.",
                  explode=(0.0, 1.6, 0.0), sub=["Giriş hattı"])  # fmt: skip
    r = INLET_R
    y0 = s + CHEST_R + 0.40 + 0.06
    top_y = INLET_TOP
    trip_y = y0 + 0.42
    ctrl_y = trip_y + 0.60
    tee_y = ctrl_y + 0.45
    assert tee_y + 0.2 <= top_y, "the valve stack must fit under the inlet flange"
    kit.cylinder(at(INLET_X, y0), at(INLET_X, trip_y - 0.18), r, sides=24, group=valves, **STEEL)
    _butterfly(kit, at(INLET_X, trip_y), Y, r, valves, actuator_side=Z * -1, hydraulic=True)
    kit.cylinder(at(INLET_X, trip_y + 0.18), at(INLET_X, ctrl_y - 0.18), r, sides=24, group=valves, **STEEL)
    _butterfly(kit, at(INLET_X, ctrl_y), Y, r, valves, actuator_side=-ax, hydraulic=False)
    kit.cylinder(at(INLET_X, ctrl_y + 0.18), at(INLET_X, top_y), r + 0.10, sides=24, group=valves, **CLAD)
    _flange(kit, at(INLET_X, top_y + 0.03), Y, r, r + 0.15, 0.06, 16, valves, CASING)
    for y, out_ in ((trip_y + 0.36, Z), (trip_y + 0.36, -Z)):  # PT and TT between the valves
        _transmitter(kit, at(INLET_X, y) + out_ * r, out_, valves)

    bypass = part("bypass", "Türbin baypas hattı ve vanası",
                  "Devreye alma ve türbin açmasında buharı türbinin yanından doğrudan egzoz kanalına "
                  "verir; kademe basıncı korunur.", explode=(0.0, 1.6, 1.2), sub=["Giriş hattı"])  # fmt: skip
    rb = 0.15  # DN300
    xb = t.flange + 0.22  # the bypass joins the duct stub beyond the flange
    kit.cylinder(at(INLET_X, tee_y, 0.0) + (0, 0, 0), at(INLET_X, tee_y, r + 0.15), rb + 0.02, sides=20, group=bypass,
                 **STEEL)  # tee branch  # fmt: skip
    route = [at(INLET_X, tee_y, r + 0.10), at(INLET_X, tee_y, 1.35), at(xb, tee_y, 1.35), at(xb, s, 1.35),
             at(xb, s, t.exhaust_r - 0.05)]  # fmt: skip
    _pipe(kit, route, rb, CLAD, bypass)
    mid_x = (INLET_X + xb) / 2
    _butterfly(kit, at(mid_x, tee_y, 1.35), ax, rb, bypass, actuator_side=Y, hydraulic=False)
    kit.block(at(xb, (s - rb) / 2, 1.35), (0.12, s - rb, 0.12), chamfer=0.01, group=bypass, **BASE)

    frame_base = part("base-frame", "Türbin taban şasesi",
                      "Yatak gövdesini, gövde ayaklarını ve egzoz desteğini taşıyan, kaideye ankrajlı "
                      "çelik şase.", sub=["Gövde"])  # fmt: skip
    x0, x1 = HOUSING[0] - 0.1, t.casing_end + 0.7
    kit.block(at((x0 + x1) / 2, 0.15), (x1 - x0, 0.30, 2.5), chamfer=0.02, group=frame_base, **BASE)
    for x in np.linspace(x0 + 0.2, x1 - 0.2, 5):
        for z in (-1.15, 1.15):
            kit.cylinder(at(x, 0.30, z), at(x, 0.36, z), 0.03, sides=6, group=frame_base, **STEEL)

    if inside:
        bearings = part("bearings", "Rulmanlı yataklar",
                        "Kaplin tarafında silindirik makaralı, çark tarafında küresel makaralı rulman; organik "
                        "akışkanlı türbinlerde rulman tercih edilir (Ormat patenti US 10718236).",
                        explode=(0.0, 1.2, 0.0), sub=["Yataklar"], enclosed=True)  # fmt: skip
        for x, cant in ((BEARINGS[0], 0.0), (BEARINGS[1], 0.18)):
            _ring(kit, at(x, s), X, 0.26, 0.31, 0.16, n=36, group=bearings, **STEEL)
            _ring(kit, at(x, s), X, 0.15, 0.18, 0.16, n=30, group=bearings, **STEEL)
            for side in (0,) if cant == 0.0 else (-1, 1):
                _rollers(
                    kit, at(x + side * 0.04, s), X, 0.215, 20, 0.08, 0.026, cant=side * cant, group=bearings
                )
        faces = part("seal-faces", "Salmastra yüzeyleri",
                     "Biri milde dönen, biri gövdede duran iki karbon/silisyum karbür halka; aradaki ince yağ "
                     "filmi sızdırmazlığı sağlar.", explode=(0.0, 1.2, 0.0), sub=["Salmastra"],
                     enclosed=True)  # fmt: skip
        _ring(kit, at(SEAL[0] + 0.14, s), X, 0.16, 0.25, 0.05, n=32, group=faces, material="rubber")
        _ring(kit, at(SEAL[0] + 0.20, s), X, 0.15, 0.24, 0.04, n=32, group=faces, **STEEL)
        nozzles = part("diaphragms", "Nozul halkaları",
                       "Her kademenin önündeki sabit nozul halkası buharı hızlandırıp çark kanatlarına "
                       "yöneltir (impuls kademe).", explode=(1.6 * sg, 0.0, 0.0), sub=["Kademeler"],
                       enclosed=True)  # fmt: skip
        for k, h in enumerate(t.blades):
            x = CHEST[1] + k * STAGE_PITCH + 0.07
            _ring(
                kit, at(x, s), X, MEAN_R + h / 2 + 0.01, CASING_R - 0.01, 0.07, n=48, group=nozzles, **STEEL
            )
            _ring(kit, at(x, s), X, 0.18, MEAN_R - h / 2 - 0.01, 0.07, n=40, group=nozzles, **CASING)
            _blades(kit, at(x, s), MEAN_R, h + 0.01, 52, 0.06, sg * 1.15, nozzles)
        diffuser = part("diffuser", "Egzoz difüzörü göbeği",
                        "Son çarkın arkasındaki konik göbek; buharı yavaşlatıp basıncı geri kazanır.",
                        explode=(4.2 * sg, 0.0, 0.0), sub=["Gövde"], enclosed=True)  # fmt: skip
        kit.cylinder(at(t.casing_end + 0.02, s), at(t.casing_end + 0.75, s), 0.30, radius1=0.04, sides=28,
                     group=diffuser, **CASING)  # fmt: skip
        for k in range(4):  # struts holding the cone
            q = math.pi / 4 + k * math.pi / 2
            d = np.array([0.0, math.cos(q), math.sin(q)])
            kit.cylinder(at(t.casing_end + 0.25, s) + d * 0.2, at(t.casing_end + 0.25, s) + d * (CASING_R - 0.15),
                         0.025, sides=8, group=diffuser, **CASING)  # fmt: skip
    return [kit]


def coupling_guards(make: Maker, base) -> list[Kit]:
    B = np.asarray(base, float)
    kit = make("Kaplinler")
    part = Parts(kit, "generator-1", "coupling", ["Kaplinler"])
    for t in TURBINES:
        grp = part(f"guard-{t.level}", f"Kaplin muhafazası {t.roman}",
                   "Dönen kaplini örten sarı sac muhafaza; içinde devir algılayıcısı.", explode=(0.0, 1.0, 0.0),
                   shell=True)  # fmt: skip
        a, b = t.x(COUPLING[0] - 0.08), t.x(COUPLING[1] + 0.08)
        kit.cylinder(B + (a, SHAFT_Y, 0), B + (b, SHAFT_Y, 0), 0.42, sides=32, group=grp, **GUARD)
        kit.block(B + ((a + b) / 2, (0.30 + SHAFT_Y - 0.42) / 2, 0), (abs(b - a) - 0.1, SHAFT_Y - 0.72, 0.5),
                  chamfer=0.02, group=grp, **GUARD)  # fmt: skip
        kit.cylinder(B + ((a + b) / 2, SHAFT_Y + 0.42, 0), B + ((a + b) / 2, SHAFT_Y + 0.52, 0), 0.03, sides=8,
                     group=grp, **STEEL)  # speed pick-up  # fmt: skip
    return [kit]


def lube_oil(make: Maker, base) -> list[Kit]:
    """The lube-oil skid on the slab beside the generator, its supply and drain headers along the
    pedestal and a branch to each of the six bearings (ASSUMPTION: place and sizes)."""
    B = np.asarray(base, float)
    kit = make("Yağlama ünitesi")
    part = Parts(kit, "generator-1", "lube", ["Yağlama ünitesi"])
    floor = -PEDESTAL  # slab top in the machine frame
    z0 = -3.85  # skid centre line
    tank = part("tank", "Yağ tankı ve şase",
                "Yağlama yağının deposu (~3 m³, VARSAYIM); seviye göstergesi ve ısıtıcısı var. Yağ "
                "yataklardan buraya geri akar.", explode=(0.0, 0.0, -1.6), sub=["Tank"], shell=True)  # fmt: skip
    kit.block(B + (0, floor + 0.10, z0), (3.4, 0.20, 1.8), chamfer=0.02, group=tank, **BASE)
    kit.block(B + (0, floor + 0.20 + 0.55, z0), (2.8, 1.1, 1.4), chamfer=0.04, group=tank, **CASING)
    kit.block(
        B + (-1.1, floor + 0.75, z0 + 0.71), (0.05, 0.7, 0.02), chamfer=0.0, group=tank, material="glass"
    )
    pumps = part("pumps", "Yağ pompaları",
                 "İki AC ana pompa (biri yedek) ve acil durum için DC pompa; durmada yatakları korur.",
                 explode=(0.0, 1.2, 0.0), sub=["Pompalar"])  # fmt: skip
    top = floor + 1.30
    for x, r, h in ((-0.9, 0.17, 0.55), (-0.3, 0.17, 0.55), (0.35, 0.13, 0.42)):
        kit.cylinder(
            B + (x, top, z0 - 0.2), B + (x, top + 0.18, z0 - 0.2), 0.12, sides=16, group=pumps, **CASING
        )
        kit.cylinder(B + (x, top + 0.18, z0 - 0.2), B + (x, top + 0.18 + h, z0 - 0.2), r, sides=20, group=pumps,
                     **MOTOR)  # fmt: skip
        kit.cylinder(B + (x, top + 0.18 + h, z0 - 0.2), B + (x, top + 0.24 + h, z0 - 0.2), r * 0.7, sides=20,
                     group=pumps, **MOTOR)  # fmt: skip
    filters = part("filters", "Çift filtre ve soğutucu",
                   "Çalışırken değiştirilebilen çift filtre ve yağı sahadaki havayla soğutan fanlı yağ "
                   "soğutucusu; ardından basınç ayar vanası ve akümülatör.", explode=(0.0, 1.2, 0.0),
                   sub=["Filtre ve soğutucu"])  # fmt: skip
    for x in (0.85, 1.15):
        kit.cylinder(
            B + (x, top, z0 + 0.25), B + (x, top + 0.62, z0 + 0.25), 0.12, sides=18, group=filters, **CASING
        )
        kit.cylinder(B + (x, top + 0.62, z0 + 0.25), B + (x, top + 0.68, z0 + 0.25), 0.14, sides=18, group=filters,
                     **STEEL)  # fmt: skip
    kit.cylinder(B + (0.85, top + 0.30, z0 + 0.25), B + (1.15, top + 0.30, z0 + 0.25), 0.04, sides=10, group=filters,
                 **STEEL)  # changeover  # fmt: skip
    kit.block(
        B + (1.0, top + 0.42, z0 + 0.25), (0.06, 0.06, 0.32), chamfer=0.0, group=filters, **RED
    )  # lever
    kit.block(
        B + (1.95, floor + 0.95, z0), (0.30, 1.5, 1.3), chamfer=0.02, group=filters, **DARK
    )  # fin block
    kit.cylinder(B + (2.10, floor + 0.95, z0), B + (2.30, floor + 0.95, z0), 0.55, sides=28, group=filters,
                 **CASING)  # fan ring  # fmt: skip
    kit.cylinder(
        B + (2.30, floor + 0.95, z0), B + (2.55, floor + 0.95, z0), 0.14, sides=16, group=filters, **MOTOR
    )
    kit.cylinder(B + (-0.3, top, z0 + 0.45), B + (-0.3, top + 0.95, z0 + 0.45), 0.13, sides=18, group=filters,
                 **CASING)  # accumulator  # fmt: skip

    lines = part("headers", "Yağ besleme ve dönüş hatları",
                 "Besleme kolektörü kaide boyunca her yatağa bir kol verir; dönüş hattı eğimli, "
                 "yağı yerçekimiyle tanka geri getirir.", explode=(0.0, 0.6, -0.8), sub=["Hatlar"])  # fmt: skip
    zs, zd, ys, yd = -1.75, -2.05, 0.42, 0.12
    xs = [-t for t in (BEARINGS[1], BEARINGS[0])] + [-GEN_BEARING, GEN_BEARING] + list(BEARINGS)
    for x in np.linspace(min(xs) - 0.05, max(xs) + 0.05, 9):  # pipe stands on the pedestal
        kit.block(B + (x, (ys - 0.035) / 2, zs), (0.06, ys - 0.035, 0.06), chamfer=0.005, group=lines, **BASE)
        kit.block(B + (x, (yd - 0.06) / 2, zd), (0.06, yd - 0.06, 0.06), chamfer=0.005, group=lines, **BASE)
    _pipe(kit, [B + (0.6, top + 0.2, z0 - 0.2), B + (0.6, top + 0.2, -2.6), B + (0.6, ys, -2.6),
                B + (0.6, ys, zs)], 0.035, OIL, lines)  # fmt: skip
    kit.cylinder(B + (min(xs), ys, zs), B + (max(xs), ys, zs), 0.035, sides=12, group=lines, **OIL)
    _pipe(kit, [B + (-0.6, yd, zd), B + (-0.6, yd, -2.6), B + (-0.6, top - 0.2, -2.6),
                B + (-0.6, top - 0.2, z0 + 0.71)], 0.06, OIL, lines)  # fmt: skip
    kit.cylinder(B + (min(xs) - 0.1, yd + 0.04, zd), B + (max(xs) + 0.1, yd - 0.02, zd), 0.06, sides=14, group=lines,
                 **OIL)  # fmt: skip
    for x in xs:
        bearing_r = 0.36 if abs(abs(x) - GEN_BEARING) < 1e-6 else 0.42
        _pipe(kit, [B + (x, ys, zs), B + (x, ys, -0.85), B + (x, SHAFT_Y - 0.05, -0.85),
                    B + (x, SHAFT_Y - 0.05, -bearing_r + 0.02)], 0.02, OIL, lines)  # fmt: skip
        _pipe(kit, [B + (x + 0.12, SHAFT_Y - bearing_r + 0.04, -0.2), B + (x + 0.12, 0.45, -0.2),
                    B + (x + 0.12, 0.45, zd), B + (x + 0.12, yd + 0.04, zd)], 0.03, OIL, lines)  # fmt: skip
    return [kit]


def pedestal(make: Maker, base) -> list[Kit]:
    """The concrete pedestal and the slab round it (machine scene only: the site has its own)."""
    B = np.asarray(base, float)
    kit = make("Kaide")
    part = Parts(kit, "generator-1", "foundation", ["Kaide"])
    grp = part("pedestal", "Türbin-jeneratör kaidesi",
               "Betonarme kaide; şaseler ankraj cıvatalarıyla ve dolgu harcıyla bağlanır. Kablolar ve yağ "
               "dönüşü içindeki kanallardan geçer.", sub=[])  # fmt: skip
    L, W = PEDESTAL_SIZE
    kit.block(B + (0, -PEDESTAL / 2, 0), (L, PEDESTAL, W), "board_concrete", chamfer=0.04, group=grp)
    kit.block(B + (0, -PEDESTAL - 0.1, -1.5), (L + 8.0, 0.2, W + 9.0), "slab", chamfer=0.02, group=grp)
    return [kit]


# -- the shaft line (turns) ---------------------------------------------------------------------
def shaft_line(g: Gltf, inside: bool = True) -> Kit:
    """Everything that turns, in the shaft frame (x along it, origin on the axis at the generator
    centre): the generator rotor and exciter, couplings, both turbine rotors."""
    kit = Inside(g, "Mil hattı", (0.0, 0.0), 0.0, NO_GROUND)
    gen = Parts(kit, "generator-1", "rotor", ["Jeneratör"])
    rotor = gen("generator-rotor", "Jeneratör rotoru",
                "Dört çıkık kutuplu rotor (1500 dev/dk, 50 Hz); kutup sargıları fırçasız uyartıcıdan "
                "döner diyotlarla beslenir.", explode=(0.0, 0.0, 0.0), sub=["Rotor"],
                enclosed=True)  # fmt: skip
    kit.cylinder((-GEN_SHAFT_END, 0, 0), (GEN_SHAFT_END, 0, 0), 0.20, sides=28, group=rotor, **STEEL)
    cl = CORE[0]
    kit.cylinder(
        (-cl - 0.05, 0, 0), (cl + 0.05, 0, 0), 0.33, sides=32, group=rotor, **LAMINATION
    )  # rotor body
    for k in range(4):
        t = math.pi / 4 + k * math.pi / 2
        radial = np.array([0.0, math.cos(t), math.sin(t)])
        rot = np.stack([radial, X, np.cross(radial, X)], axis=1)
        kit.block(
            radial * 0.43, (0.24, 2 * cl, 0.40), rot=rot, chamfer=0.01, group=rotor, **LAMINATION
        )  # pole body
        kit.block(radial * (ROTOR_R - 0.04), (0.08, 2 * cl, 0.66), rot=rot, chamfer=0.01, group=rotor,
                  **LAMINATION)  # pole shoe  # fmt: skip
        kit.block(
            radial * 0.43, (0.18, 2 * cl + 0.16, 0.52), rot=rot, chamfer=0.02, group=rotor, **RESIN
        )  # coil
    for sg in (-1, 1):  # fans on the rotor ends (internal air circuit)
        _ring(kit, (sg * (cl + 0.22), 0, 0), X, 0.22, 0.58, 0.05, n=24, group=rotor, **STEEL)
    exc = gen("exciter-rotor", "Uyartıcı rotoru ve diyot tekerleği",
              "Uyartıcının döner sargısı ve yanındaki döner diyot tekerleği; fırçaya gerek bırakmaz.",
              explode=(0.0, 0.0, 0.0), sub=["Uyarma"], enclosed=True)  # fmt: skip
    _ring(kit, (1.88, 0, 0), X, 0.20, 0.30, 0.18, n=32, group=exc, **COPPER)
    kit.cylinder((1.68, 0, 0), (1.74, 0, 0), 0.40, sides=32, group=exc, **STEEL)
    for k in range(6):
        t = 2 * math.pi * k / 6
        p = np.array([1.655, 0.31 * math.cos(t), 0.31 * math.sin(t)])
        kit.block(p, (0.04, 0.06, 0.06), chamfer=0.005, group=exc, **DARK)

    cp = Parts(kit, "generator-1", "coupling-rotor", ["Kaplinler"])
    for t in TURBINES:
        grp = cp(f"coupling-{t.level}", f"Kaplin {t.roman}",
                 "Esnek disk paketli aralıklı kaplin; mil kaçıklıklarını ve ısıl uzamayı alır, türbin "
                 "torkunu jeneratöre iletir.", explode=(0.0, 1.0, 0.0), enclosed=True)  # fmt: skip
        a, b = t.x(COUPLING[0]), t.x(COUPLING[1])
        for x in (a, b):
            kit.cylinder((x - 0.09, 0, 0), (x + 0.09, 0, 0), 0.25, sides=28, group=grp, **STEEL)
        for x in (a + t.sign * 0.12, b - t.sign * 0.12):
            kit.cylinder((x - 0.02, 0, 0), (x + 0.02, 0, 0), 0.29, sides=28, group=grp, **DARK)  # disc packs
            _studs(kit, (x, 0, 0), X, 0.24, 8, r=0.02, length=0.05, group=grp)
        kit.cylinder((a, 0, 0), (b, 0, 0), 0.13, sides=24, group=grp, **STEEL)  # spacer

    for t in TURBINES:
        tp = Parts(kit, t.eq, f"{t.eq}-rotor", [f"Türbin {t.roman}"])
        shaft = tp(f"rotor-{t.level}", "Türbin rotoru",
                   f"Tek taraftan yataklanmış mil ve {t.stages} çark ({t.power_kw / 1000:.2f} MW tasarım işi); "
                   "jeneratörle aynı devirde (1500 dev/dk) döner.", explode=(2.4 * t.sign, 0.0, 0.0),
                   sub=["Kademeler"], enclosed=True)  # fmt: skip
        kit.cylinder((t.x(COUPLING[1]), 0, 0), (t.x(CHEST[1] + t.stages * STAGE_PITCH - 0.05), 0, 0), 0.13, sides=24,
                     group=shaft, **STEEL)  # fmt: skip
        for x in BEARINGS:  # journals
            kit.cylinder((t.x(x - 0.09), 0, 0), (t.x(x + 0.09), 0, 0), 0.15, sides=24, group=shaft, **STEEL)
        kit.cylinder(
            (t.x(SEAL[0] + 0.1), 0, 0), (t.x(SEAL[1]), 0, 0), 0.15, sides=24, group=shaft, **STEEL
        )  # sleeve
        if not inside:
            continue
        for k, h in enumerate(t.blades):
            x = CHEST[1] + k * STAGE_PITCH + 0.19
            kit.cylinder((t.x(x - 0.03), 0, 0), (t.x(x + 0.03), 0, 0), MEAN_R - h / 2 - 0.005, sides=48, group=shaft,
                         **STEEL)  # disc  # fmt: skip
            kit.cylinder(
                (t.x(x - 0.06), 0, 0), (t.x(x + 0.06), 0, 0), 0.22, sides=28, group=shaft, **STEEL
            )  # hub
            _blades(kit, (t.x(x), 0, 0), MEAN_R, h, 88, 0.05, -t.sign * 0.95, shaft)
            _ring(kit, (t.x(x), 0, 0), X, MEAN_R + h / 2, MEAN_R + h / 2 + 0.012, 0.055, n=64, group=shaft,
                  **STEEL)  # shroud band  # fmt: skip
    return kit


# -- scenes -------------------------------------------------------------------------------------
def fixed_parts(make: Maker, base, inside: bool) -> list[Kit]:
    kits = generator_fixed(make, base, inside)
    for t in TURBINES:
        kits += turbine_fixed(make, base, t, inside)
    kits += coupling_guards(make, base)
    kits += lube_oil(make, base)
    return kits


def scene(site_id: str, eq: str = "generator-1") -> bytes:
    """The turbine-generator scene: the set on its pedestal, the oil skid, everything inside."""
    g = Gltf("yont.io plants JES turbine-generator")
    materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    for kit in [*pedestal(make, (0, 0, 0)), *fixed_parts(make, (0, 0, 0), inside=True)]:
        kit.emit()
    shaft = g.node("Mil hattı", translation=(0.0, SHAFT_Y, 0.0), extras={
        "equipmentId": eq,
        "bind": {"signal": "unit_state", "effect": "rotor", "direction": 1, "ratio": RPM / 2, "visual": SHOWN},
    })  # fmt: skip
    for label, mesh, extras in shaft_line(g).meshes():
        g.node(label, mesh, extras=extras, parent=shaft)

    t1, t2 = TURBINES
    viewpoints = {
        "overview": {"at": [5.5, 5.2, 9.5], "look": [0.0, 1.4, 0.0]},
        "turbine-1": {"at": [-5.2, 2.9, 4.2], "look": [-6.0, 1.4, 0.0]},
        "turbine-2": {"at": [5.2, 2.9, 4.2], "look": [6.0, 1.4, 0.0]},
        "generator": {"at": [2.0, 3.6, 5.6], "look": [0.0, 1.6, 0.0]},
        "coupling": {"at": [-2.4, 2.2, 2.2], "look": [-3.3, 1.4, 0.0]},
        "lube": {"at": [3.2, 1.4, -7.8], "look": [0.0, -0.6, -3.8]},
        "valves": {"at": [-3.4, 5.2, 3.0], "look": [-5.7, 3.6, 0.0]},
    }
    labels = [
        {"text": "Türbin I", "at": [t1.x(6.2), 3.0, 0.0], "equipmentId": "turbine-1"},
        {"text": "Türbin II", "at": [t2.x(6.1), 3.0, 0.0], "equipmentId": "turbine-2"},
        {"text": "Jeneratör", "at": [0.0, FRAME[3] + COOLER[2] + 0.6, 0.0], "equipmentId": "generator-1"},
        {"text": "Yağlama ünitesi", "at": [0.0, 0.4, -3.85], "equipmentId": "generator-1"},
        {"text": "Giriş vanaları I", "at": [t1.x(INLET_X), INLET_TOP + 0.5, 0.0], "equipmentId": "turbine-1"},
        {
            "text": "Giriş vanaları II",
            "at": [t2.x(INLET_X), INLET_TOP + 0.5, 0.0],
            "equipmentId": "turbine-2",
        },
    ]
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "machine",
        "title": "Türbin-jeneratör",
        "revision": "jes-machine-r1",
        "datum": 0.0,
        "axes": "metres; pedestal top at y = 0; x along the shaft towards turbine II, z across",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Türbin-jeneratör",
            "turbine-1": "Türbin I",
            "turbine-2": "Türbin II",
            "generator": "Jeneratör",
            "coupling": "Kaplin I",
            "lube": "Yağlama ünitesi",
            "valves": "Giriş vanaları",
        },
        "names": {"generator-1": "Jeneratör", "turbine-1": "Türbin I", "turbine-2": "Türbin II"},
        "labels": labels,
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.6,
            "maxDistance": 30.0,
            "near": 0.05,
            "box": [-16.0, -1.2, -12.0, 16.0, 10.0, 12.0],
            "targetBox": [-10.0, -1.4, -5.2, 10.0, 4.6, 2.8],
        },
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.45,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.5],
            "shadowBox": [-11.0, -1.6, -6.0, 11.0, 5.0, 3.5],
        },  # fmt: skip
        "layout": {
            "rpm": RPM,
            "shaft_y": SHAFT_Y,
            "stages": [t.stages for t in TURBINES],
            "mean_diameter": 2 * MEAN_R,
            "exhaust_flange": [t.x(t.flange) for t in TURBINES],
            "duct_end": [t.x(t.duct_end) for t in TURBINES],
            "inlet": [[t.x(INLET_X), INLET_TOP, 0.0] for t in TURBINES],
        },
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the turbine-generator scene: python -m plants.jes.machine --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-machine.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""The JES feed pumps: vertical multistage can pumps that lift each level's condensate from its
tank to the preheater pressure, as the site's pumps and as a scene of their own
(`<site>-feedpumps.glb`, cut open below grade).

Pump frame (the site's plant frame): the shaft vertical at (a, b); suction nozzle towards +b,
discharge towards -b; y absolute, the slab at `gy`.

Reference card (3D standard, part 4)
- Ormat (DOE/EA-1849 Tuscarora: "cycle feed pumps are multistage centrifugal pumps", condenser
  -> preheaters per level; Casa Diablo IV SEIR 2021: vertical centrifugal pumps for the
  condensed motive fluid, dual mechanical seals on an unpressurised oil barrier (API 682 plan
  52) with level and pressure detection; no sealless pumps on the main cycle).
- Vendors' ORC feed pumps for pentane: API 610 VS6 vertical can pumps; the can sets the first
  stage below grade so the pump makes its own NPSH from saturated condensate (Sulzer, hydrocarbon
  feed pumps for geothermal plants). A published pentane can pump: 7 stages, 18 in can, 219 m3/h
  at 145 m, 1800 rpm (Graphalloy case study, Goulds 12RJHC).
- Duty from the state table (Şimşek & Güngör Çelik 2025, Case I): level I 98.69 kg/s from 187
  to 1370 kPa (~600 m3/h, ~204 m of pentane), 450 kW; level II 62.63 kg/s from 171 to 745 kPa
  (~380 m3/h, ~99 m), 140 kW. The hydraulic power is 198 and 61 kW: the table's shaft power
  implies ~44 % pump efficiency, where a VS6 of this size makes ~78 %; the calibration keeps
  the table's power (EPİAŞ net output is fitted with it).
- ASSUMPTION (not public for Mis-1): two pumps per level (duty and standby, 2 x 100 %), 1480
  rpm; stages, bowl and can sizes scaled from the published pentane pump by the affinity laws;
  motors 500 kW (6.3 kV) and 160 kW (400 V), vertical P-base; the can deep enough that the
  static height from the tank's low level to the first stage, less 1 m of suction losses,
  covers the NPSH a conservative first stage needs (6.5 and 5.2 m); the can 1.15 m out of the slab
  with the suction nozzle on it, the discharge head on top; a vent from the can top, gauges on
  both nozzles, the plan 52 seal pot on the motor stand.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the column, shaft, bowls and impellers inside the can are
  `enclosed` (drawn only in the scene, below grade).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import GALVANISED
from ..res.nacelle import NO_GROUND, Inside, Parts, _ring, _studs
from . import exchangers as ex
from .machine import DARK, GUARD, MOTOR, Maker, X, Y, Z, _pipe, _style, _transmitter

RHO = 590.0  # kg/m3, n-pentane at ~54 °C
G = 9.81
SUCTION_H = 1.1  # m over the slab: the suction nozzle on the can
DISCHARGE_H = 1.85  # m: the discharge nozzle on the head
CAN_TOP = 1.45  # m: the can's top flange (the head stands on it)
HEAD_H = 1.0  # m, the discharge head
STAND_H = 0.9  # m, the motor stand (the coupling in its windows)
SUCTION_R, DISCHARGE_R = 0.15, 0.12  # m, the nozzles (as the site's lines)
OFFSET = 0.9  # m, each nozzle face out from the shaft

CAST = _style((0.20, 0.33, 0.45), 0.3, 0.5)  # pump casing blue-grey (as the turbines)
BRONZE = _style((0.55, 0.40, 0.20), 0.6, 0.4)  # impellers
SOIL = dict(surface="formed_concrete", tint=(0.55, 0.45, 0.33))


@dataclass(frozen=True)
class Pump:
    level: int
    flow: float  # kg/s
    suction_kpa: float
    discharge_kpa: float
    shaft_kw: float  # state table
    motor_kw: float
    stages: int
    impeller_d: float  # m
    bowl_d: float
    can_od: float
    can_len: float  # m below the top flange
    column_r: float
    motor_d: float
    motor_h: float

    @property
    def m3h(self) -> float:
        return self.flow / RHO * 3600.0

    @property
    def head(self) -> float:  # m of pentane
        return (self.discharge_kpa - self.suction_kpa) * 1000.0 / (RHO * G)

    @property
    def hydraulic_kw(self) -> float:
        return self.flow / RHO * (self.discharge_kpa - self.suction_kpa)

    @property
    def stage_h(self) -> float:
        return 0.6 * self.bowl_d

    @property
    def first_stage(self) -> float:  # m over the slab (negative: below grade)
        return CAN_TOP - self.can_len + BELL

    @property
    def npsh_available(self) -> float:
        return RECEIVER_LOW - self.first_stage - SUCTION_LOSS

    @property
    def npsh_required(self) -> float:
        return (RPM * math.sqrt(self.flow / RHO) / S_SUCTION) ** (4 / 3)

    @property
    def roman(self) -> str:
        return "I" if self.level == 1 else "II"


PUMPS = {
    1: Pump(1, 98.69, 187.0, 1370.0, 450.0, 500.0, 7, 0.42, 0.46, 0.762, 6.5, 0.15, 0.95, 1.75),
    2: Pump(2, 62.63, 171.0, 745.0, 140.0, 160.0, 4, 0.36, 0.40, 0.610, 5.2, 0.125, 0.62, 1.15),
}
RPM = 1480.0
# NPSH: the condensate is saturated in its tank, so the pump's margin is the static height from
# the tank's low liquid level down to the first stage, less the suction line's losses.
RECEIVER_LOW = 1.55  # m over the slab, the condensate tank's low level (its axis is ~1.85 up)
SUCTION_LOSS = 1.0  # m of pentane, tank outlet, header, strainer and can entry (ASSUMPTION)
S_SUCTION = 200.0  # suction specific speed (rpm, m3/s, m): a conservative first stage
BELL = 0.7  # m from the can bottom to the first stage (suction bell and clearance)


def unit(make: Maker, base, p: Pump, eq: str, inside: bool) -> tuple[list[Kit], dict]:
    """Feed pump `eq` with its shaft at `base` (a, slab top, b); returns its kit and its nozzle
    faces (a, h, b). `inside` draws the can below grade with everything in it."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make(f"Besleme pompası {eq[-2:]}")
    ex.materials(kit.g)
    part = Parts(kit, eq, eq, [f"Kademe {p.roman}", f"Besleme pompası {eq[-2:]}"])
    rc = p.can_od / 2
    top = gy + CAN_TOP
    rh = rc + 0.04  # head at its base
    head_top = top + HEAD_H
    stand_top = head_top + STAND_H
    rm = p.motor_d / 2

    def up(h):  # the shaft line at height h
        return np.array([a0, h, b0])

    # Foundation: a block on the slab with the sole plate; inside, half of it (the cut).
    fd = part("foundation", "Temel ve taban plakası",
              "Beton kaide ve ankrajlı taban plakası; emme tankı (can) kaidenin içinden zemine iner.",
              sub=["Temel"])  # fmt: skip
    if inside:
        kit.block((a0, gy + 0.15, b0 - 0.425), (1.7, 0.3, 0.85), chamfer=0.02, group=fd, **ex.CONCRETE)
    else:
        kit.block((a0, gy + 0.15, b0), (1.7, 0.3, 1.7), chamfer=0.02, group=fd, **ex.CONCRETE)
    kit.block((a0, gy + 0.32, b0), (1.2, 0.04, 1.2), chamfer=0.005, group=fd, **ex.SADDLE)
    for da in (-0.5, 0.5):
        for db in (-0.5, 0.5):
            _studs(kit, np.array([a0 + da, gy + 0.34, b0 + db]), Y, 0.0, 1, r=0.025, length=0.06, group=fd)

    # The can: out of the slab to its top flange, below grade down to its dished bottom.
    cn = part("can", "Emme tankı (can)",
              f"Ø{p.can_od * 1000:.0f} mm, flanştan {p.can_len:.1f} m aşağı. Kondensat yandaki nozuldan girer, can "
              "boyunca dibe iner ve emme ağzından ilk kademeye girer: ilk kademe zeminin metrelerce altında olduğu "
              "için doymuş pentan buharlaşmadan pompaya ulaşır (NPSH).", sub=["Pompa"], shell=True)  # fmt: skip
    bottom = top - p.can_len
    low = bottom if inside else gy + 0.3
    kit.cylinder(
        up(low + (0.2 if inside else 0.0)), up(top - 0.05), rc, sides=32, caps=not inside, group=cn, **CAST
    )
    if inside:
        kit.cylinder(up(bottom + 0.2), up(bottom), rc, radius1=0.08, sides=32, group=cn, **CAST)
    kit.cylinder(up(gy + 0.34), up(gy + 0.38), rc + 0.14, sides=32, group=cn, **CAST)  # mounting flange
    kit.cylinder(up(top - 0.07), up(top), rc + 0.12, sides=32, group=cn, **CAST)
    _studs(kit, up(top), Y, rc + 0.07, 16, r=0.018, length=0.04, group=cn)

    # Nozzles: suction on the can (+b), discharge on the head (-b), gauges on both.
    nz = part("nozzles", "Emme ve basma nozulları",
              f"Emme DN{round(SUCTION_R * 2000, -1):.0f} canın yanında, basma DN{round(DISCHARGE_R * 2000, -1):.0f} "
              "gövde başlığında; ikisinde de manometre.", sub=["Pompa"])  # fmt: skip
    s_tip = np.array([a0, gy + SUCTION_H, b0 + OFFSET])
    ex._nozzle(
        kit, np.array([a0, gy + SUCTION_H, b0 + rc - 0.03]), s_tip, SUCTION_R, nz, style=CAST, bolts=12
    )
    d_tip = np.array([a0, gy + DISCHARGE_H, b0 - OFFSET])
    ex._nozzle(
        kit, np.array([a0, gy + DISCHARGE_H, b0 - rh + 0.06]), d_tip, DISCHARGE_R, nz, style=CAST, bolts=12
    )
    for tip, r_, sgn in ((s_tip, SUCTION_R, 1), (d_tip, DISCHARGE_R, -1)):
        g0 = tip - Z * sgn * 0.25 + Y * r_
        kit.cylinder(g0, g0 + Y * 0.18, 0.012, sides=6, group=nz, **ex.MACHINED)
        kit.cylinder(
            g0 + Y * 0.18 + Z * 0.025, g0 + Y * 0.18 - Z * 0.025, 0.055, sides=16, group=nz, **ex.MACHINED
        )

    # Discharge head on the can; the seal chamber on top of it.
    hd = part("head", "Basma başlığı",
              "Kolonu taşıyan ve basmayı yana çeviren döküm başlık; can flanşına cıvatalı.", sub=["Pompa"])  # fmt: skip
    kit.cylinder(up(top), up(top + 0.06), rh + 0.08, sides=32, group=hd, **CAST)
    kit.cylinder(up(top + 0.06), up(head_top - 0.05), rh, radius1=rh - 0.1, sides=32, group=hd, **CAST)
    kit.cylinder(up(head_top - 0.05), up(head_top), rh - 0.02, sides=32, group=hd, **CAST)
    for k in range(4):  # ribs
        t = math.pi / 4 + k * math.pi / 2
        e = np.array([math.cos(t), 0.0, math.sin(t)])
        kit.block(up((top + head_top) / 2) + e * (rh - 0.02), (0.03, HEAD_H - 0.15, 0.12),
                  rot=np.stack([np.cross(Y, e), Y, e], axis=1), chamfer=0.0, group=hd, **CAST)  # fmt: skip

    se = part("seal", "Çift mekanik salmastra ve bariyer kabı",
              "Pentan tarafında çift mekanik salmastra; aradaki bariyer yağı basınçsız bir kaptan beslenir "
              "(API 682 plan 52). Kabın seviye ve basınç anahtarları sızıntıyı haber verir.",
              sub=["Salmastra"])  # fmt: skip
    kit.cylinder(up(head_top), up(head_top + 0.22), 0.17, sides=20, group=se, **ex.MACHINED)
    kit.cylinder(up(head_top + 0.22), up(head_top + 0.26), 0.2, sides=20, group=se, **ex.MACHINED)
    pot = np.array([a0 - rh - 0.25, head_top + 0.15, b0 + 0.25])
    kit.cylinder(pot, pot + Y * 0.6, 0.09, sides=16, group=se, **ex.PAINTED)
    kit.cylinder(pot + Y * 0.6, pot + Y * 0.66, 0.06, sides=12, group=se, **ex.PAINTED)
    kit.block(
        pot + Y * 0.3 + X * 0.095, (0.012, 0.4, 0.03), chamfer=0.0, group=se, **ex.ORANGE
    )  # level glass
    _transmitter(kit, pot + Y * 0.66, Y, se)
    kit.block(pot + Y * 0.2 - Z * 0.11, (0.08, 0.05, 0.04), chamfer=0.0, group=se, **ex.SADDLE)
    for h0, h1 in ((0.1, head_top + 0.08), (0.5, head_top + 0.16)):
        _pipe(
            kit, [pot + Y * h0 + X * 0.08, pot + Y * h0 + X * 0.2, up(h1) - X * 0.17], 0.01, ex.STAINLESS, se
        )
    kit.beam(pot + Y * 0.05, up(head_top + 0.05) - X * (rh - 0.1), 0.05, 0.05, **dict(GALVANISED, group=se))

    # Motor stand with its coupling guard; inside, the spacer coupling.
    sd = part("stand", "Motor sehpası", "Başlıkla motor arasındaki pencereli sehpa; salmastra ve kaplin bu "
              "pencerelerden sökülür.", sub=["Tahrik"])  # fmt: skip
    rs = max(rm * 0.7, rh - 0.05)
    _ring(kit, up(head_top + 0.03), Y, rs - 0.08, rs, 0.06, n=32, group=sd, **CAST)
    _ring(kit, up(stand_top - 0.03), Y, rs - 0.08, rs, 0.06, n=32, group=sd, **CAST)
    for k in range(4):
        t = k * math.pi / 2
        e = np.array([math.cos(t), 0.0, math.sin(t)])
        kit.block(up(head_top + STAND_H / 2) + e * (rs - 0.04), (0.16, STAND_H - 0.1, 0.16),
                  rot=np.stack([np.cross(Y, e), Y, e], axis=1), chamfer=0.01, group=sd, **CAST)  # fmt: skip
    gd = part("guard", "Kaplin muhafazası", "Sehpa pencerelerinde delikli sac muhafaza.", sub=["Tahrik"],
              shell=True)  # fmt: skip
    for k in range(4):
        t = math.pi / 4 + k * math.pi / 2
        e = np.array([math.cos(t), 0.0, math.sin(t)])
        kit.block(up(head_top + STAND_H / 2) + e * (rs - 0.06), (rs * 1.2, STAND_H - 0.16, 0.01),
                  rot=np.stack([np.cross(Y, e), Y, e], axis=1), chamfer=0.0, group=gd, **GUARD)  # fmt: skip
    cp = part("coupling", "Ara parçalı kaplin", "Motor ve pompa milini bağlayan ara parçalı kaplin: salmastra, "
              "motor sökülmeden değişir.", sub=["Tahrik"], enclosed=True)  # fmt: skip
    kit.cylinder(up(head_top + 0.26), up(stand_top), 0.045, sides=12, group=cp, **ex.MACHINED)
    for h in (head_top + 0.32, stand_top - 0.12):
        kit.cylinder(up(h - 0.06), up(h + 0.06), 0.14, sides=20, group=cp, **ex.MACHINED)

    # Motor: P-base flange, ribbed frame, terminal box, fan cowl under a rain cap.
    mo = part("motor", f"Motor {p.motor_kw:.0f} kW",
              f"Dikey flanşlı asenkron motor, {p.motor_kw:.0f} kW, {RPM:.0f} dev/dk "
              f"({'6,3 kV' if p.motor_kw >= 400 else '400 V'}, VARSAYIM). Durum tablosundaki mil gücü "
              f"{p.shaft_kw:.0f} kW.", sub=["Tahrik"], explode=(0.0, 1.2, 0.0))  # fmt: skip
    kit.cylinder(up(stand_top), up(stand_top + 0.07), rm + 0.1, sides=32, group=mo, **MOTOR)
    body0, body1 = stand_top + 0.07, stand_top + 0.07 + p.motor_h
    kit.cylinder(up(body0), up(body1), rm, sides=32, group=mo, **MOTOR)
    for k in range(20):
        t = 2 * math.pi * k / 20
        e = np.array([math.cos(t), 0.0, math.sin(t)])
        kit.block(up((body0 + body1) / 2) + e * (rm + 0.03), (0.012, p.motor_h - 0.2, 0.06),
                  rot=np.stack([np.cross(Y, e), Y, e], axis=1), chamfer=0.0, group=mo, **MOTOR)  # fmt: skip
    kit.cylinder(up(body1), up(body1 + 0.3), rm + 0.02, sides=32, group=mo, **MOTOR)  # fan cowl
    kit.cylinder(up(body1 + 0.42), up(body1 + 0.46), rm + 0.14, sides=32, group=mo, **MOTOR)  # rain cap
    for k in range(3):
        t = 2 * math.pi * k / 3
        e = np.array([math.cos(t), 0.0, math.sin(t)])
        kit.cylinder(up(body1 + 0.3) + e * rm * 0.8, up(body1 + 0.42) + e * rm * 0.8, 0.015, sides=6, group=mo,
                     **MOTOR)  # fmt: skip
    tb = up(body0 + p.motor_h * 0.6) + X * (rm + 0.15)
    kit.block(tb, (0.25, 0.4, 0.45), chamfer=0.02, group=mo, **MOTOR)
    kit.cylinder(
        tb - Y * 0.2,
        tb - Y * 0.2 - Y * (body0 + p.motor_h * 0.6 - 0.2 - gy - 0.4),
        0.04,
        sides=10,
        group=mo,
        **DARK,
    )  # fmt: skip  cable down to the trench
    for sgn in (-1, 1):  # lifting eyes
        _ring(
            kit,
            up(body1 + 0.05) + Z * sgn * (rm + 0.06) + Y * 0.08,
            X,
            0.04,
            0.06,
            0.03,
            n=10,
            group=mo,
            **MOTOR,
        )

    # Vent from the can top back towards the tank's vapour space; vibration probes.
    ins = part("instruments", "Havalık ve ölçüm",
               "Can tepesinden tankın buhar boşluğuna havalık (ilk dolumda can gazdan arındırılır); motor yataklarında "
               "titreşim sensörleri.", sub=["Enstrüman"])  # fmt: skip
    v0 = up(top - 0.15) + X * rc
    _pipe(kit, [v0, v0 + X * 0.2, v0 + X * 0.2 + Y * 0.9], 0.025, ex.MACHINED, ins)
    ex._valve(kit, v0 + X * 0.2 + Y * 0.6, Y, 0.03, ins)
    for h in (body0 + 0.1, body1 - 0.1):
        kit.cylinder(up(h) - Z * rm, up(h) - Z * (rm + 0.08), 0.02, sides=8, group=ins, **DARK)

    ends = {"suction": tuple(float(v) for v in s_tip), "discharge": tuple(float(v) for v in d_tip)}
    if not inside:
        return [kit], ends

    # Below grade: column, shaft, bowls (cut open) with their impellers, the suction bell.
    bell_h = 0.35
    first = gy + p.first_stage  # bottom of the first stage (BELL over the can bottom)
    bowls_top = first + p.stages * p.stage_h
    co = part("column", "Kolon borusu ve mil",
              "Kademelerden çıkan sıvıyı başlığa taşıyan flanşlı kolon; içindeki ara mil, pompalanan pentanla "
              "yağlanan grafit yataklarda döner.", sub=["Pompa"], enclosed=True)  # fmt: skip
    kit.cylinder(up(bowls_top), up(top + 0.06), p.column_r, sides=20, caps=False, group=co, **CAST)
    h = bowls_top + 1.4
    while h < top - 0.3:
        kit.cylinder(up(h - 0.025), up(h + 0.025), p.column_r + 0.06, sides=20, group=co, **CAST)
        h += 1.4
    kit.cylinder(up(first - 0.1), up(head_top + 0.26), 0.028, sides=10, group=co, **ex.MACHINED)
    bw = part("bowls", f"{p.stages} kademe",
              f"{p.stages} kademeli difüzörlü gövde, {RPM:.0f} dev/dk; kademe başına ~{p.head / p.stages:.0f} m basma "
              "yüksekliği. Kesitte yarısı açık.", sub=["Kademeler"], enclosed=True)  # fmt: skip
    im = part("impellers", "Çarklar", f"Kapalı çarklar, Ø{p.impeller_d * 1000:.0f} mm.", sub=["Kademeler"],
              enclosed=True)  # fmt: skip
    rb = p.bowl_d / 2
    half = [(a0 + rb * math.cos(t), b0 + rb * math.sin(t)) for t in np.linspace(math.pi, 2 * math.pi, 17)]
    inner = [
        (a0 + (rb - 0.025) * math.cos(t), b0 + (rb - 0.025) * math.sin(t))
        for t in np.linspace(2 * math.pi, math.pi, 17)
    ]
    ri = p.impeller_d / 2
    for k in range(p.stages):
        h0 = first + k * p.stage_h
        kit.prism([*half, *inner], "h", h0, p.stage_h - 0.02, group=bw, **CAST)
        kit.prism(half, "h", h0 + p.stage_h - 0.03, 0.03, group=bw, **CAST)  # diffuser plate
        kit.cylinder(up(h0 + p.stage_h - 0.02), up(h0 + p.stage_h), rb + 0.03, sides=24, group=bw, **CAST)
        y0 = h0 + 0.03
        kit.cylinder(up(y0), up(y0 + 0.02), ri, sides=24, group=im, **BRONZE)  # back shroud
        kit.cylinder(
            up(y0 + 0.1), up(y0 + 0.12), ri, sides=24, group=im, **BRONZE
        )  # front shroud (eye below)
        kit.cylinder(up(y0 - 0.02), up(y0 + 0.14), 0.06, sides=12, group=im, **BRONZE)
        for v in range(6):
            t = 2 * math.pi * v / 6 + k * 0.3
            e = np.array([math.cos(t), 0.0, math.sin(t)])
            kit.block(up(y0 + 0.06) + e * ri * 0.6, (0.01, 0.08, ri * 0.75),
                      rot=np.stack([np.cross(Y, e), Y, e], axis=1), chamfer=0.0, group=im, **BRONZE)  # fmt: skip
    kit.cylinder(up(first), up(first - bell_h), rb, radius1=rc * 0.85, sides=24, caps=False, group=bw, **CAST)
    return [kit], ends


# -- the scene ---------------------------------------------------------------------------------------
SPACING = 5.0  # m between the two pumps in the scene


def scene(site_id: str) -> bytes:
    """A level I and a level II feed pump, the ground cut along b = 0 so the cans show."""
    g = Gltf("yont.io plants JES feed pumps")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    places = {1: -SPACING / 2, 2: SPACING / 2}
    ground = make("Zemin kesiti")
    deep = max(p.can_len for p in PUMPS.values()) - CAN_TOP + 0.8
    edge = 6.0
    profile = [(-edge, 0.0)]
    for lvl in (1, 2):
        a = places[lvl]
        r = PUMPS[lvl].can_od / 2 + 0.2
        profile += [
            (a - r, 0.0),
            *[(a + r * math.cos(t), r * math.sin(t)) for t in np.linspace(math.pi, 2 * math.pi, 17)][1:-1],
            (a + r, 0.0),
        ]
    profile += [(edge, 0.0), (edge, -5.0), (-edge, -5.0)]
    ground.prism(profile, "h", -0.3, 0.3, **ex.CONCRETE)
    ground.prism(profile, "h", -deep, deep - 0.3, **SOIL)
    for lvl in (1, 2):  # the concrete sleeve round each can, cut in half
        a = places[lvl]
        r0, r1 = PUMPS[lvl].can_od / 2 + 0.05, PUMPS[lvl].can_od / 2 + 0.2
        ring = [(a + r1 * math.cos(t), r1 * math.sin(t)) for t in np.linspace(math.pi, 2 * math.pi, 17)]
        ring += [(a + r0 * math.cos(t), r0 * math.sin(t)) for t in np.linspace(2 * math.pi, math.pi, 17)]
        ground.prism(ring, "h", -deep, deep - 0.3, **ex.CONCRETE)
    ground.emit()
    tops = {}
    for lvl, a in places.items():
        kits, ends = unit(make, (a, 0.0, 0.0), PUMPS[lvl], f"feed-pump-{lvl}a", inside=True)
        for kit in kits:
            kit.emit()
        tops[lvl] = ends
    p1 = PUMPS[1]
    motor_top = CAN_TOP + HEAD_H + STAND_H + p1.motor_h + 0.5
    viewpoints = {
        "overview": {"at": [8.0, 7.0, 11.0], "look": [0.0, 1.8, 0.0]},
        "section": {"at": [-2.5, 1.2, 4.2], "look": [-2.5, -1.8, 0.0]},
        "bowls": {"at": [-2.5, -0.6, 2.2], "look": [-2.5, -3.2, 0.0]},
        "seal": {"at": [-4.2, 3.2, 2.0], "look": [-2.5, 2.6, 0.0]},
        "motor": {"at": [-0.5, motor_top + 1.2, 2.5], "look": [-2.5, motor_top - 0.8, 0.0]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "feedpumps",
        "title": "Besleme pompaları",
        "revision": "jes-feedpumps-r1",
        "datum": 0.0,
        "axes": "metres; slab top at y = 0; level I pump at -x, level II at +x; the ground cut along z = 0",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Besleme pompaları",
            "section": "Can kesiti",
            "bowls": "Kademeler",
            "seal": "Salmastra",
            "motor": "Motor",
        },  # fmt: skip
        "names": {"feed-pump-1a": "Besleme pompası 1a", "feed-pump-2a": "Besleme pompası 2a"},
        "labels": [
            {
                "text": f"Besleme pompası {lvl}a",
                "at": [a, motor_top + 0.5, 0.0],
                "equipmentId": f"feed-pump-{lvl}a",
            }
            for lvl, a in places.items()
        ],  # fmt: skip
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.4,
            "maxDistance": 30.0,
            "near": 0.02,
            "box": [-10.0, -6.0, -8.0, 10.0, 10.0, 10.0],
            "targetBox": [-5.0, -4.5, -2.0, 5.0, 6.0, 2.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-6.0, -5.0, -3.0, 6.0, 7.0, 3.0],
        },  # fmt: skip
        "layout": {
            lvl: {"m3h": round(p.m3h), "head_m": round(p.head), "stages": p.stages, "motor_kw": p.motor_kw}
            for lvl, p in PUMPS.items()
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the feed-pump scene: python -m plants.jes.feedpumps --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-feedpumps.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

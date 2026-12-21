"""The JES reinjection pumps: three horizontal end-suction brine pumps (two running, one
standby) that send the cooled brine from the preheaters to the reinjection well, with their
suction strainers and valves, the suction and discharge headers; as the site's pumps and as a
scene of their own (`<site>-reinjection.glb`, the casing, bearing frame and coupling opened).

Pump frame (the site's plant frame): the shaft along a, the suction nozzle facing +a, the
motor towards -a, the discharge up at the impeller; y absolute, the slab at `gy`.

Reference card (3D standard, part 4)
- Mis-1 (Şimşek & Güngör Çelik 2025): the brine leaves the preheaters at ~83 °C and 540 kPa and
  is "pumped, together with the condensed geothermal fluid, to the reinjection wells"; 209.72
  kg/s (~780 m3/h).
- The nearest published Ormat OEC plant in Turkey, Salavatlı (Dora-1, 7.36 MW; Durmuş, ITU MSc
  2006): three hot-water pumps, one of them standby, 185 kW each, inject ~154 kg/s at 78.9 °C
  and 20 bar into a well 1.25 km away. Kızıldere's reinjection wells run at 0.5-36 barg
  (GRC 2023); reinjection pumps at Turkish plants are surface pumps with their own bearings and
  impellers (Zorlu Alaşehir, Karaoğlan SGW 2025) on frequency converters (EMO papers on Turkish
  JES drives: 690 V, VFD).
- Vendors' brine reinjection pumps: API 610 OH2 (overhung, single stage, centreline mounted)
  and BB2/BB3, duplex or super-duplex stainless (Sulzer, KSB).
- ASSUMPTION (not public for Mis-1): 3 x 50 % OH2 pumps, 2980 rpm; discharge 1900 kPa (the
  well ~0.7 km away, as Salavatlı's 20 bar over 1.25 km), so ~143 m of brine per pump and ~190
  kW at the shaft with 78 % efficiency; 250 kW motors (690 V, VFD in the MCC); a 0.33 m
  impeller (head coefficient ~1.05); DN250 suction, DN200 discharge; a basket strainer and a
  gate valve on each suction, a dual-plate check and a gate valve on each discharge; the
  discharge header 4 m up over the pumps.
- The calibration's other auxiliaries (200 kW, plants.jes.calibration) hold all the
  reinjection pumping, lighting and losses; two pumps at ~190 kW are more than that, so the
  fixed figure is low (noted in JES_YAPI_TASLAGI.md, not refitted here).
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the casing, bearing frame and guard are shells, the impeller,
  shaft, bearings, seal and coupling `enclosed` (drawn only in the scene).
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..res.nacelle import NO_GROUND, Inside, Parts, _ring, _studs
from . import exchangers as ex
from .feedpumps import CAST
from .machine import DARK, GUARD, MOTOR, RED, VALVE, Maker, X, Y, Z, _flange, _pipe, _style, _transmitter

RHO = 969.0  # kg/m3, brine at ~83 °C
G = 9.81
FLOW = 209.72 / 2  # kg/s per running pump (two of three)
SUCTION_KPA, DISCHARGE_KPA = 540.0, 1900.0
EFFICIENCY = 0.78
MOTOR_KW = 250.0
RPM = 2980.0
IMPELLER_D = 0.33  # m
SUCTION_R, DISCHARGE_R = 0.125, 0.10  # m, the pump's nozzles (DN250, DN200)
LINE_R = 0.15  # m, the suction branch (DN300) and the discharge branch past its reducer (DN250)
AXIS = 1.425  # m over the slab: the shaft, level with the brine lanes' axis
SUCTION_PORT = 2.1  # m from the impeller to the suction branch's open end (+a)
DISCHARGE_PORT = 3.2  # m over the slab: the discharge branch's open end
HEADER_H = 4.0  # m over the slab: the discharge header
DUPLEX = _style((0.66, 0.67, 0.66), 0.55, 0.38)  # unpainted duplex stainless


def head() -> float:
    """m of brine across one pump."""
    return (DISCHARGE_KPA - SUCTION_KPA) * 1000.0 / (RHO * G)


def hydraulic_kw() -> float:
    return FLOW / RHO * (DISCHARGE_KPA - SUCTION_KPA)


def shaft_kw() -> float:
    return hydraulic_kw() / EFFICIENCY


def head_coefficient() -> float:
    u = math.pi * IMPELLER_D * RPM / 60.0
    return 2.0 * G * head() / u**2


def specific_speed() -> float:
    """nq (rpm, m3/s, m): ~10-40 suits a single-stage overhung pump."""
    return RPM * math.sqrt(FLOW / RHO) / head() ** 0.75


def unit(make: Maker, base, eq: str, inside: bool, name: str) -> tuple[list[Kit], dict]:
    """Reinjection pump `eq` with its impeller at `base` (a, slab top, b); returns its kit and the
    open ends of its branches (a, h, b): `suction` (+a) and `discharge` (up)."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make(name)
    ex.materials(kit.g)
    part = Parts(kit, eq, eq, ["Reenjeksiyon pompaları", name])
    h = gy + AXIS
    c = np.array([a0, h, b0])

    def at(da, dh=0.0, db=0.0):
        return c + X * da + Y * dh + Z * db

    # Plinth and the grouted baseplate; the pump on its centreline feet, the motor on pads.
    bp = part("baseplate", "Kaide ve şase",
              "Beton kaide üstünde harçlı çelik şase; pompa gövdesi eksen hizasından (centreline) taşınır, "
              "motor ayar pullarıyla hizalanır.", sub=["Kaide"])  # fmt: skip
    plinth_top = h - 0.8
    kit.block((a0 - 1.3, (gy + plinth_top) / 2, b0), (4.4, plinth_top - gy, 1.4), chamfer=0.03, group=bp,
              **ex.CONCRETE)  # fmt: skip
    kit.block((a0 - 1.3, plinth_top + 0.125, b0), (4.2, 0.25, 1.1), chamfer=0.01, group=bp, **DARK)
    for da in (0.6, -3.1):
        _studs(kit, np.array([a0 + da, plinth_top + 0.25, b0]), Y, 0.45, 4, r=0.02, length=0.05, group=bp)

    # Casing: volute, suction cover and nozzle, the discharge nozzle on top, the centreline feet.
    cs = part("casing", "Pompa gövdesi (salyangoz)",
              f"Tek kademeli, uçtan emişli, eksenden taşınan (API 610 OH2) dupleks paslanmaz gövde; emme DN250 "
              f"+a ucunda, basma DN200 tepede. ~{FLOW / RHO * 3600:.0f} m³/sa, ~{head():.0f} m.",
              sub=["Pompa"], shell=True)  # fmt: skip
    kit.cylinder(at(-0.17), at(0.17), 0.38, sides=36, group=cs, **DUPLEX)
    _ring(kit, at(-0.17), X, 0.2, 0.41, 0.06, n=36, group=cs, **DUPLEX)
    _ring(kit, at(0.17), X, 0.2, 0.41, 0.06, n=36, group=cs, **DUPLEX)
    _studs(kit, at(0.2), X, 0.395, 16, r=0.016, length=0.035, group=cs)
    kit.block(at(0.0, 0.3, 0.12), (0.3, 0.32, 0.32), chamfer=0.05, group=cs, **DUPLEX)  # volute throat
    kit.cylinder(at(0.17), at(0.38), 0.3, radius1=0.17, sides=28, group=cs, **DUPLEX)  # suction cover
    kit.cylinder(at(0.38), at(0.5), SUCTION_R + 0.02, sides=24, group=cs, **DUPLEX)
    _flange(kit, at(0.52), X, SUCTION_R, SUCTION_R + 0.13, 0.05, 12, cs, DUPLEX)
    kit.cylinder(at(0.0, 0.36), at(0.0, 0.58), DISCHARGE_R + 0.02, sides=24, group=cs, **DUPLEX)
    _flange(kit, at(0.0, 0.6), Y, DISCHARGE_R, DISCHARGE_R + 0.13, 0.05, 12, cs, DUPLEX)
    for sgn in (-1, 1):  # centreline feet down to the baseplate
        kit.block(at(0.0, -0.4, sgn * 0.42), (0.22, 0.8, 0.14), chamfer=0.01, group=cs, **DUPLEX)
    kit.cylinder(at(0.0, -0.38), at(0.0, -0.5), 0.02, sides=6, group=cs, **ex.MACHINED)  # casing drain
    ex._valve(kit, at(0.0, -0.46), Y, 0.02, cs)

    # Seal chamber and the mechanical seal's gland; plan 11 flush from the discharge.
    sl = part("seal", "Mekanik salmastra",
              "Kartuş tipi mekanik salmastra; basmadan alınan yıkama hattı (API 682 plan 11) salmastra yüzlerini "
              "temiz ve soğuk tutar.", sub=["Pompa"])  # fmt: skip
    kit.cylinder(at(-0.17), at(-0.3), 0.22, sides=28, group=sl, **DUPLEX)
    kit.cylinder(at(-0.3), at(-0.38), 0.15, sides=24, group=sl, **ex.STAINLESS)
    _pipe(kit, [at(0.0, 0.5, 0.11), at(0.0, 0.5, 0.3), at(-0.34, 0.5, 0.3), at(-0.34, 0.15, 0.3),
                at(-0.34, 0.15, 0.12)], 0.012, ex.STAINLESS, sl)  # fmt: skip
    kit.cylinder(
        at(-0.34, 0.5, 0.3) + X * 0.06,
        at(-0.34, 0.5, 0.3) - X * 0.06,
        0.025,
        sides=10,
        group=sl,
        **ex.STAINLESS,
    )  # fmt: skip  orifice

    # Bearing frame: oil sump, fins, constant-level oiler, its foot; vibration probes.
    bf = part("bearing_frame", "Rulman yatağı",
              "Yağ banyolu rulman yatağı: pompa tarafında silindirik, kaplin tarafında çift eğik bilyalı rulman; "
              "sabit seviyeli yağdanlık, titreşim ve sıcaklık sensörleri.", sub=["Pompa"], shell=True)  # fmt: skip
    kit.cylinder(at(-0.38), at(-1.0), 0.18, sides=24, group=bf, **CAST)
    kit.block(at(-0.7, -0.22), (0.5, 0.18, 0.3), chamfer=0.03, group=bf, **CAST)  # sump
    for k in range(5):
        _ring(kit, at(-0.48 - k * 0.11), X, 0.18, 0.22, 0.03, n=24, group=bf, **CAST)
    kit.block(at(-0.8, -0.55), (0.2, 0.5, 0.36), chamfer=0.01, group=bf, **CAST)  # bearing frame foot
    oiler = at(-0.62, -0.12, -0.24)
    _pipe(kit, [at(-0.62, -0.12, -0.15), oiler], 0.012, ex.MACHINED, bf)
    kit.cylinder(oiler, oiler + Y * 0.16, 0.04, sides=12, group=bf, material="glass")
    kit.cylinder(oiler + Y * 0.16, oiler + Y * 0.19, 0.045, sides=12, group=bf, **ex.MACHINED)
    _transmitter(kit, at(-0.5, 0.18), Y, bf)
    _transmitter(kit, at(-0.9, 0.0, 0.18), Z, bf)

    # Spacer coupling under its guard; the motor.
    gd = part("guard", "Kaplin muhafazası", "Sarı saç muhafaza: dönen kaplini kapatır.", sub=["Tahrik"],
              shell=True)  # fmt: skip
    kit.block(at(-1.15, -0.05), (0.42, 0.5, 0.5), chamfer=0.04, group=gd, **GUARD)
    mt = part("motor", f"Elektrik motoru ({MOTOR_KW:.0f} kW)",
              f"{MOTOR_KW:.0f} kW, 2 kutuplu, 690 V asenkron motor; MCC'deki frekans konvertöründen beslenir, debiyi "
              "kuyunun aldığına göre ayarlar.", sub=["Tahrik"])  # fmt: skip
    m0, m1 = -1.4, -3.0
    kit.cylinder(at(m0), at(m0 - 0.08), 0.3, sides=28, group=mt, **MOTOR)  # D-end shield
    kit.cylinder(at(m0 - 0.08), at(m1), 0.34, sides=32, group=mt, **MOTOR)
    for k in range(14):  # cooling fins along the frame
        t = 2 * math.pi * k / 14
        e = Y * math.cos(t) + Z * math.sin(t)
        if math.cos(t) < -0.6:
            continue  # the feet are below
        kit.block(at((m0 + m1) / 2) + e * 0.37, (abs(m1 - m0) - 0.2, 0.06, 0.06),
                  rot=np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]]),
                  chamfer=0.0, group=mt, **MOTOR)  # fmt: skip
    kit.cylinder(at(m1), at(m1 - 0.3), 0.36, radius1=0.33, sides=28, group=mt, **MOTOR)  # fan cowl
    kit.cylinder(at(m1 - 0.3), at(m1 - 0.32), 0.3, sides=28, group=mt, **DARK)
    for sgn in (-1, 1):
        kit.block(at((m0 + m1) / 2, -0.4, sgn * 0.28), (1.3, 0.12, 0.16), chamfer=0.01, group=mt, **MOTOR)
        kit.block(
            at((m0 + m1) / 2, -0.5, sgn * 0.28), (1.4, 0.08, 0.22), chamfer=0.0, group=mt, **ex.MACHINED
        )
    kit.block(at(-2.0, 0.44, 0.0), (0.45, 0.2, 0.4), chamfer=0.03, group=mt, **MOTOR)  # terminal box
    _pipe(kit, [at(-2.0, 0.44, -0.2), at(-2.0, 0.44, -0.45), at(-2.0, -1.4 + 0.0, -0.45)], 0.03, DARK, mt)
    for da in (-1.7, -2.7):
        _ring(kit, at(da, 0.42), Z, 0.03, 0.06, 0.02, n=12, group=mt, **ex.MACHINED)  # lifting eyes

    # Suction: reducer, gate valve, basket strainer; discharge: reducer, check valve, gate valve.
    vl = part("valves", "Emme ve basma armatürleri",
              "Emmede redüksiyon, sürgülü vana ve sepet filtre (kum ve kabuk parçaları); basmada redüksiyon, "
              "çift klapeli çek valf ve sürgülü vana; her iki tarafta manometre.", sub=["Armatürler"])  # fmt: skip
    _pipe(kit, [at(0.55), at(0.85)], LINE_R, DUPLEX, vl)
    kit.cylinder(
        at(0.55), at(0.7), LINE_R, radius1=SUCTION_R + 0.005, sides=24, group=vl, **DUPLEX
    )  # reducer
    kit.cylinder(at(0.85), at(1.35), LINE_R * 1.45, sides=24, group=vl, **VALVE)  # suction gate valve
    _flange(kit, at(0.87), X, LINE_R, LINE_R + 0.13, 0.05, 12, vl, VALVE)
    _flange(kit, at(1.33), X, LINE_R, LINE_R + 0.13, 0.05, 12, vl, VALVE)
    kit.cylinder(at(1.1, 0.2), at(1.1, 0.75), 0.06, sides=12, group=vl, **VALVE)
    kit.cylinder(at(1.1, 0.75), at(1.1, 0.9), 0.015, sides=6, group=vl, **ex.MACHINED)
    kit.cylinder(at(1.1, 0.9), at(1.1, 0.93), 0.3, sides=20, group=vl, **RED)
    kit.cylinder(at(1.35), at(2.1), LINE_R + 0.03, sides=24, group=vl, **DUPLEX)  # strainer body
    kit.cylinder(at(1.72, 0.0), at(1.72, 0.55), 0.24, sides=24, group=vl, **DUPLEX)  # basket chamber
    kit.cylinder(at(1.72, 0.55), at(1.72, 0.62), 0.3, sides=24, group=vl, **DUPLEX)  # cover
    _studs(kit, at(1.72, 0.62), Y, 0.27, 10, r=0.016, length=0.035, group=vl)
    _transmitter(kit, at(1.72, 0.0, LINE_R + 0.03), Z, vl)  # strainer differential pressure
    _flange(kit, at(2.08), X, LINE_R, LINE_R + 0.13, 0.05, 12, vl, DUPLEX)
    _transmitter(kit, at(0.75, 0.0, -LINE_R), -Z, vl)  # suction pressure
    d0 = at(0.0, 0.62)
    kit.cylinder(d0, d0 + Y * 0.2, LINE_R, radius1=DISCHARGE_R + 0.005, sides=24, group=vl, **DUPLEX)
    _pipe(kit, [d0 + Y * 0.2, d0 + Y * 0.4], LINE_R, DUPLEX, vl)
    kit.cylinder(d0 + Y * 0.4, d0 + Y * 0.58, LINE_R + 0.11, sides=28, group=vl, **VALVE)  # dual-plate check
    kit.cylinder(d0 + Y * 0.58, d0 + Y * 1.08, LINE_R * 1.45, sides=24, group=vl, **VALVE)  # discharge gate
    _flange(kit, d0 + Y * 0.6, Y, LINE_R, LINE_R + 0.13, 0.05, 12, vl, VALVE)
    _flange(kit, d0 + Y * 1.06, Y, LINE_R, LINE_R + 0.13, 0.05, 12, vl, VALVE)
    hw = d0 + Y * 0.83 + Z * (LINE_R * 1.45)
    kit.cylinder(hw, hw + Z * 0.5, 0.06, sides=12, group=vl, **VALVE)
    kit.cylinder(hw + Z * 0.5, hw + Z * 0.65, 0.015, sides=6, group=vl, **ex.MACHINED)
    kit.cylinder(hw + Z * 0.65, hw + Z * 0.68, 0.28, sides=20, group=vl, **RED)
    top = gy + DISCHARGE_PORT
    _pipe(kit, [d0 + Y * 1.08, np.array([a0, top, b0])], LINE_R, DUPLEX, vl)
    _flange(kit, (a0, top - 0.03, b0), Y, LINE_R, LINE_R + 0.13, 0.05, 12, vl, DUPLEX)
    _transmitter(kit, d0 + Y * 0.3 + Z * LINE_R, Z, vl)  # discharge pressure
    # Local control station on its post by the motor.
    lc = at(-2.2, 0.0, -1.1)
    kit.cylinder((lc[0], gy, lc[2]), (lc[0], gy + 1.5, lc[2]), 0.04, sides=8, group=vl, **ex.MACHINED)
    kit.block((lc[0], gy + 1.35, lc[2] + 0.06), (0.22, 0.3, 0.12), chamfer=0.02, group=vl, **DARK)
    kit.cylinder(
        (lc[0], gy + 1.42, lc[2] + 0.12), (lc[0], gy + 1.42, lc[2] + 0.14), 0.03, sides=10, group=vl, **RED
    )  # fmt: skip  stop button

    if inside:
        # The casing and the bearing frame cut along the shaft: the far (-b) half stays round the
        # rotating parts when the viewer hides the whole shells.
        cut = part("casing_cut", "Gövde ve yatak kesiti",
                   "Kesitte: salyangozun ve emme kapağının yarısı, çarkın etrafındaki boşluk; rulman yatağının "
                   "yarısı ve yağ banyosu.", sub=["Pompa"], enclosed=True)  # fmt: skip

        def half(x0, x1, r0, r1, style, n=20):
            outer = [
                (b0 + r1 * math.cos(t), h + r1 * math.sin(t))
                for t in np.linspace(math.pi / 2, 1.5 * math.pi, n)
            ]
            inner = [
                (b0 + r0 * math.cos(t), h + r0 * math.sin(t))
                for t in np.linspace(1.5 * math.pi, math.pi / 2, n)
            ]
            kit.prism(outer + (inner if r0 > 0 else []), "a", a0 + x0, x1 - x0, group=cut, **style)

        half(-0.17, 0.17, 0.35, 0.38, DUPLEX)  # volute wall
        half(-0.2, -0.17, 0.045, 0.38, DUPLEX)  # back wall, the shaft through it
        half(0.17, 0.2, 0.085, 0.38, DUPLEX)  # front wall, the eye into the suction cover
        half(0.2, 0.29, 0.2, 0.28, DUPLEX)  # suction cover, stepped
        half(0.29, 0.38, 0.14, 0.2, DUPLEX)
        half(0.38, 0.52, SUCTION_R, SUCTION_R + 0.02, DUPLEX)  # suction nozzle
        half(-0.3, -0.2, 0.15, 0.22, DUPLEX)  # seal chamber
        half(-1.0, -0.38, 0.15, 0.18, CAST)  # bearing frame
        kit.block(at(-0.7, -0.22, -0.075), (0.5, 0.18, 0.15), chamfer=0.01, group=cut, **CAST)  # sump half
        kit.block(at(-0.8, -0.55), (0.2, 0.5, 0.36), chamfer=0.01, group=cut, **CAST)  # bearing frame foot
        kit.cylinder(
            at(0.0, 0.36), at(0.0, 0.6), DISCHARGE_R + 0.02, sides=24, group=cut, **DUPLEX
        )  # discharge
        kit.block(at(0.0, -0.4, -0.42), (0.22, 0.8, 0.14), chamfer=0.01, group=cut, **DUPLEX)  # the far foot

        # The rotating parts: closed impeller, shaft, bearings, seal faces, coupling.
        ip = part("impeller", "Çark", f"Kapalı çark, Ø{IMPELLER_D * 1000:.0f} mm, 6 geriye eğik kanat, süper dupleks; "
                  f"{RPM:.0f} d/dk.", sub=["Döner grup"], enclosed=True)  # fmt: skip
        r = IMPELLER_D / 2
        kit.cylinder(at(-0.07), at(-0.05), r, sides=36, group=ip, **ex.STAINLESS)  # back shroud
        _ring(kit, at(0.04), X, 0.075, r, 0.02, n=36, group=ip, **ex.STAINLESS)  # front shroud
        kit.cylinder(
            at(0.05), at(0.14), 0.085, radius1=0.1, sides=24, caps=False, group=ip, **ex.STAINLESS
        )  # eye
        kit.cylinder(at(-0.07), at(0.03), 0.05, sides=16, group=ip, **ex.STAINLESS)  # hub
        for k in range(6):
            t = 2 * math.pi * k / 6
            mid = at(-0.01) + (Y * math.cos(t) + Z * math.sin(t)) * (r * 0.62)
            lean = t + 0.6
            rot = np.array(
                [[1, 0, 0], [0, math.cos(lean), -math.sin(lean)], [0, math.sin(lean), math.cos(lean)]]
            )
            kit.block(mid, (0.09, r * 0.72, 0.012), rot=rot, chamfer=0.0, group=ip, **ex.STAINLESS)
        sh = part("shaft", "Mil, rulmanlar ve salmastra yüzleri",
                  "Paslanmaz mil; iki rulman yatağı, salmastranın döner ve sabit yüzleri; aralıklı (spacer) kaplin.",
                  sub=["Döner grup"], enclosed=True)  # fmt: skip
        kit.cylinder(at(0.04), at(-1.4), 0.04, sides=14, group=sh, **ex.MACHINED)
        for da in (-0.45, -0.9):
            _ring(kit, at(da), X, 0.045, 0.1, 0.06, n=24, group=sh, **ex.MACHINED)
        _ring(kit, at(-0.25), X, 0.045, 0.09, 0.03, n=24, group=sh, **DARK)
        _ring(kit, at(-0.28), X, 0.045, 0.09, 0.02, n=24, group=sh, **ex.STAINLESS)
        for da, rr in ((-1.0, 0.11), (-1.3, 0.11)):  # coupling hubs and the spacer between them
            kit.cylinder(at(da), at(da - 0.08), rr, sides=20, group=sh, **ex.MACHINED)
        kit.cylinder(at(-1.08), at(-1.22), 0.06, sides=16, group=sh, **ex.MACHINED)

    ends = {"suction": tuple(float(v) for v in at(SUCTION_PORT)), "discharge": (a0, top, b0)}
    return [kit], ends


def headers(kit: Kit, pumps, gy: float, collector_b: float, group: str = "") -> dict:
    """The scene's suction header (+a of the pumps, from the brine lane `collector_b`) and the
    discharge header over the pumps; the site draws its own on its ports."""
    a0 = pumps[0][0]
    sa = a0 + SUCTION_PORT + 0.6
    bs = [p[1] for p in pumps]
    h = gy + AXIS
    _pipe(kit, [(sa - 10.0, h, collector_b), (sa, h, collector_b), (sa, h, min(bs))], 0.425, ex.CLAD, group)
    for b in bs:
        _pipe(kit, [(sa, h, b), (a0 + SUCTION_PORT, h, b)], LINE_R, DUPLEX, group)
    out_b = min(bs) - 2.0
    _pipe(kit, [(a0, gy + HEADER_H, max(bs)), (a0, gy + HEADER_H, out_b), (a0, h, out_b), (a0 + 10.0, h, out_b)],
          0.425, ex.CLAD, group)  # fmt: skip
    for b in bs:
        _pipe(kit, [(a0, gy + DISCHARGE_PORT, b), (a0, gy + HEADER_H, b)], LINE_R, DUPLEX, group)
    return {"suction_a": sa, "out_b": out_b}


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """The three pumps on their plinths with the headers; internals drawn."""
    g = Gltf("yont.io plants JES reinjection pumps")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    slab = make("Döşeme")
    slab.block((0.0, -0.1, -3.0), (16.0, 0.2, 14.0), "slab", chamfer=0.02)
    slab.emit()
    pumps = [(0.0, b) for b in (3.0, 0.0, -3.0)]
    for k, (a, b) in enumerate(pumps):
        kits, _ = unit(
            make, (a, 0.0, b), f"reinjection-pump-{'abc'[k]}", True, f"Reenjeksiyon pompası {'ABC'[k]}"
        )
        for kt in kits:
            kt.emit()
    lines = make("Kolektörler")
    part = Parts(
        lines, "reinjection-pump-a", "reinjection-headers", ["Reenjeksiyon pompaları", "Kolektörler"]
    )
    hd = part("headers", "Emme ve basma kolektörleri",
              "Ön ısıtıcılardan gelen brine emme kolektörüyle üç pompaya dağılır; basma kolektörü pompaların "
              "üstünden reenjeksiyon hattına iner.", sub=["Kolektörler"])  # fmt: skip
    headers(lines, pumps, 0.0, 5.5, hd)
    for b in (1.5, -1.5, -4.5):  # header posts between the pumps
        for a in (0.0,):
            lines.cylinder((a, 0.0, b), (a, HEADER_H - 0.45, b), 0.08, sides=8, group=hd, **ex.SADDLE)
            lines.block((a, HEADER_H - 0.45, b), (0.9, 0.1, 0.2), chamfer=0.005, group=hd, **ex.SADDLE)
    lines.emit()
    viewpoints = {
        "overview": {"at": [9.0, 7.5, 9.0], "look": [-0.8, 1.6, -0.5]},
        "pump": {"at": [2.4, 2.6, 5.4], "look": [-0.6, 1.4, 3.0]},
        "impeller": {"at": [0.9, 1.9, 4.6], "look": [0.0, 1.425, 3.0]},
        "valves": {"at": [4.2, 3.4, 6.5], "look": [1.2, 2.2, 3.0]},
        "motor": {"at": [-2.5, 2.4, 5.6], "look": [-2.2, 1.4, 3.0]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "reinjection",
        "title": "Reenjeksiyon pompaları",
        "revision": "jes-reinjection-r1",
        "datum": 0.0,
        "axes": "metres; slab at y = 0; x along the shafts (suction +x), z across the three pumps",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Pompa grubu",
            "pump": "Pompa",
            "impeller": "Çark",
            "valves": "Armatürler",
            "motor": "Motor",
        },  # fmt: skip
        "names": {f"reinjection-pump-{k}": f"Reenjeksiyon pompası {k.upper()}" for k in "abc"},
        "labels": [
            {"text": f"Pompa {k.upper()}", "at": [-1.3, 2.6, b], "equipmentId": f"reinjection-pump-{k}"}
            for k, (_, b) in zip("abc", pumps, strict=True)
        ],  # fmt: skip
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.3,
            "maxDistance": 40.0,
            "near": 0.02,
            "box": [-14.0, -1.0, -14.0, 14.0, 14.0, 14.0],
            "targetBox": [-6.0, 0.0, -8.0, 6.0, 5.0, 7.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-8.0, -1.0, -9.0, 8.0, 6.0, 8.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the reinjection pump scene: python -m plants.jes.reinjection --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-reinjection.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

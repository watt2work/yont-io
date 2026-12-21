"""The JES well pads: the wellhead (casing heads, expansion spool, master valve, flow cross,
wing valve and choke), the vertical separator at the top of each production well, the vent
silencer, the calcite-inhibitor skid and the cellar; as the site's pads and as a scene of their
own (`<site>-wells.glb`, the casing strings and the valve and separator internals drawn).

Pad frame: the well at the origin, `a` along the flow line (towards the separator), `b` across,
y absolute; the slab (pad grade) at `gy`.

Reference card (3D standard, part 4)
- Mis-1 (Şimşek & Güngör Çelik 2025): three artesian wells of ~2000-2500 m, 155-160 °C, 7-9 bar,
  750-800 t/h together; vertical separators at the top of each well split the two-phase flow;
  the brine and the separated steam enter the plant apart (the steam passes vaporizer II, its
  NCG is vented after it).
- Turkish completions (Gül & Aslanoğlu, SGW 2018): 20" casing to ~200 m, 13 3/8" to ~700 m,
  9 5/8" to ~2000 m, a 7" slotted liner below; a 21 1/4" 2M casing head on the 20", a 13 5/8" 3M
  casing head on the 13 3/8", an 11" master valve. Alaşehir wells 220-635 t/h, one documented at
  270 t/h and 8.2 bar flowing (Akın, SGW 2017; Aydın et al., SGW 2025); CO2 2-4 wt% falling to
  0.2-0.3 wt%; the calcite inhibitor runs down a 1/4" capillary to below the flash depth (Aydın
  et al., SGW 2025; Karaoğlan, SGW 2025).
- Generic geothermal wellheads (Thórhallsson, UNU-GTP 2003): an expansion spool on the casing
  head lets the production casing grow with heat; master valve, then a cross with the wing
  (operating) valve, a top (swab) valve for logging, kill and bleed connections; concrete cellar.
- ASSUMPTION (not public for Mis-1): every height and size of the cellar, pad, separator (Ø2.0 x
  5.0 m for ~70 kg/s of brine and ~1.2 kg/s of steam each: the gas rises at ~0.1 m/s, the
  lower half of the shell holds ~1.5 min of brine), the angle choke on the wing, the
  level and pressure control valves, the inhibitor skid and the RTU cabinet; the reinjection
  head (no expansion spool, a check valve on its wing).
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the gate, stem and casing strings, and the separator's inlet
  device and mist pad, are `enclosed` (drawn only in the scene).
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import GALVANISED, railing
from ..res.nacelle import NO_GROUND, Inside, Parts, _studs
from . import exchangers as ex
from .machine import DARK, MOTOR, RED, VALVE, Maker, X, Y, Z, _flange, _pipe, _style, _transmitter

CELLAR = (2.6, 1.8)  # m, inside width and depth
CELLAR_WALL = 0.25
WELLHEAD_GREY = _style((0.36, 0.40, 0.42), 0.3, 0.5)
CASING = _style((0.30, 0.26, 0.22), 0.5, 0.6)
GATE = _style((0.55, 0.56, 0.57), 0.7, 0.35)
POLY = _style((0.90, 0.90, 0.86), 0.0, 0.6)  # chemical tank
CABINET = _style((0.78, 0.79, 0.77), 0.2, 0.5)

# The wellhead stack from the cellar floor up: (name, height, body radius, flange radius).
STACK = (
    ("conductor", 0.30, 0.27, 0.27),
    ("head_20", 0.45, 0.36, 0.50),  # 21 1/4" 2M casing head on the 20" casing
    ("head_13", 0.50, 0.30, 0.39),  # 13 5/8" 3M casing head on the 13 3/8"
    ("spool", 1.00, 0.24, 0.39),  # expansion spool: the 9 5/8" production casing slides in it
    ("master", 0.95, 0.30, 0.37),  # 11" 3M master gate valve
    ("cross", 0.60, 0.22, 0.37),  # 11" flow cross: wing (+a), kill (-a), top
    ("swab", 0.55, 0.16, 0.24),  # 4" top (swab) valve
    ("cap", 0.25, 0.12, 0.20),  # tree cap: capillary pack-off and gauge
)
WING = 0.20  # m, the 10" flow line
STEAM_R = 0.17  # m, a well's steam line (DN150) over its insulation
STEAM_MAIN_R = 0.24  # m, the plant's steam main (DN250) over its insulation
STEAM_H = 10.0  # m over the pad: the steam tee over the separator
STEAM_RISE = 1.2  # m, the steam field line over the brine line (Layout steam_rise)
PIPE_AXIS = 1.425  # m over the pad: the site's clad brine line axis (Layout pipe_height + insulated / 2)
SEP_X, SEP_R = 8.0, 1.0  # the separator's axis (a) and its shell radius
SEP_BOTTOM, SEP_SHELL = 3.3, 5.0  # m over the pad: the bottom tangent line and the shell length
SILENCER = (8.0, 11.0)  # (a, b) of the vent silencer
SKID = (6.5, -6.0)  # (a, b) of the inhibitor skid


def stack_heights(gy: float) -> dict:
    """Each stack element's bottom and top (absolute), from the cellar floor."""
    h = gy - CELLAR[1]
    out = {}
    for name, height, _, _ in STACK:
        out[name] = (h, h + height)
        h += height
    return out


def tree(make: Maker, eq: str, tag: str, gy: float, production: bool, inside: bool, name: str,
         wing_h: float | None = None):  # fmt: skip
    """The cellar and the wellhead at the pad origin. Returns its kits and its ends (a, h, b):
    `bore` (the wing's open end: after the choke on a producer, the check valve's inlet on the
    reinjection well) and `injection` (the capillary pack-off on the tree cap). A reinjection
    head has a plain adapter spool in place of the expansion spool, its length set so the wing
    meets the injection line at `wing_h`."""
    kit = make(f"{name} kuyu başı")
    ex.materials(kit.g)
    part = Parts(kit, eq, tag, [name, "Kuyu başı"])
    hs = stack_heights(gy)
    w, d = CELLAR
    floor = gy - d

    ce = part("cellar", "Kuyu bodrumu (cellar)",
              f"Betonarme bodrum, {w:.1f} x {w:.1f} m, {d:.1f} m derin; muhafaza borularının başları bodrum "
              "tabanında, vanalar zemin seviyesinden ulaşılır. Çevresinde korkuluk.", sub=["Bodrum"])  # fmt: skip
    wt = CELLAR_WALL
    kit.block((0.0, floor - 0.15, 0.0), (w + 2 * wt, 0.3, w + 2 * wt), chamfer=0.02, group=ce, **ex.CONCRETE)
    for sgn in (-1, 1):
        kit.block(
            (sgn * (w + wt) / 2, floor + d / 2, 0.0),
            (wt, d, w + 2 * wt),
            chamfer=0.02,
            group=ce,
            **ex.CONCRETE,
        )
        if inside and sgn > 0:
            continue  # the scene cuts the +b wall away
        kit.block((0.0, floor + d / 2, sgn * (w + wt) / 2), (w, d, wt), chamfer=0.02, group=ce, **ex.CONCRETE)
    inner, outer = w + 2 * wt, w + 2 * wt + 3.0  # the apron round the open cellar, a curb on its edge
    mid, band = (inner + outer) / 4, (outer - inner) / 2
    for sgn in (-1, 1):
        if not (inside and sgn > 0):  # the scene opens the +b side to look in
            kit.block(
                (0.0, gy - 0.02, sgn * mid), (outer, 0.04, band), chamfer=0.0, group=ce, surface="tread"
            )
        kit.block((sgn * mid, gy - 0.02, 0.0), (band, 0.04, inner), chamfer=0.0, group=ce, surface="tread")
        kit.block(
            (sgn * (w + wt) / 2, gy + 0.075, 0.0), (wt, 0.15, inner), chamfer=0.01, group=ce, **ex.CONCRETE
        )
        if not (inside and sgn > 0):
            kit.block(
                (0.0, gy + 0.075, sgn * (w + wt) / 2), (w, 0.15, wt), chamfer=0.01, group=ce, **ex.CONCRETE
            )
    if not inside:  # on the site the cellar is covered: chequer plates on the curb, the stack through them
        kit.block((0.0, gy + 0.165, 0.0), (inner, 0.03, inner), chamfer=0.0, group=ce, surface="tread")
    edge = w / 2 + wt / 2
    rail = [(-edge, gy, -edge), (edge, gy, -edge), (edge, gy, edge), (-edge, gy, edge)]
    railing(kit, rail, style=dict(GALVANISED, group=ce))

    # Casing heads, the expansion spool: flanged bodies with studs; annulus outlets with valves.
    ch = part("casing_heads", "Muhafaza başlıkları ve genleşme makarası",
              "21 1/4\" 2M başlık 20\" muhafazada, 13 5/8\" 3M başlık 13 3/8\" muhafazada; üstte genleşme makarası: "
              "9 5/8\" üretim muhafazası ısınınca içinde uzayabilir. Yan çıkışlar halka (annulus) vanalarıdır.",
              sub=["Kuyu başı"])  # fmt: skip
    yc0 = sum(hs["cross"]) / 2
    shift = 0.0 if production else (wing_h if wing_h is not None else yc0 - 0.3) - yc0
    assert hs["spool"][1] - hs["spool"][0] + shift > 0.3, "no room for the adapter spool"
    for key in ("conductor", "head_20", "head_13", "spool"):
        _, height, r, rf = next(s for s in STACK if s[0] == key)
        y0, y1 = hs[key]
        if key == "spool":  # the reinjection well's shorter adapter spool (a cold well grows little)
            y1 += shift
        kit.cylinder(
            (0.0, y0, 0.0),
            (0.0, y1, 0.0),
            r,
            sides=28,
            group=ch,
            **(CASING if key == "conductor" else WELLHEAD_GREY),
        )
        if key == "conductor":
            continue
        for yy in (y0, y1 - 0.08):
            kit.cylinder((0.0, yy, 0.0), (0.0, yy + 0.08, 0.0), rf, sides=32, group=ch, **WELLHEAD_GREY)
            _studs(kit, np.array([0.0, yy + 0.08, 0.0]), Y, rf - 0.05, 16, r=0.02, length=0.04, group=ch)
        if key in ("head_20", "head_13"):
            for sgn in (-1, 1):  # annulus side outlets with their valves
                p0 = np.array([0.0, (y0 + y1) / 2, 0.0]) + Z * sgn * r
                p1 = p0 + Z * sgn * 0.35
                _pipe(kit, [p0, p1], 0.05, WELLHEAD_GREY, ch)
                ex._valve(kit, p0 + Z * sgn * 0.22, Z * sgn, 0.05, ch)
                _flange(kit, p1, Z * sgn, 0.0, 0.1, 0.03, 4, ch, WELLHEAD_GREY)

    def at(key):
        y0, y1 = hs[key]
        return y0 + shift, y1 + shift

    # Master valve: a gate valve with its handwheel on a reduction gear.
    mv = part("master", "Ana vana (11\")",
              "Kuyuyu kapatan ana sürgülü vana; kuyu ömrü boyunca açık durur, işletmede kanat vanası kullanılır.",
              sub=["Kuyu başı"])  # fmt: skip
    y0, y1 = at("master")
    kit.cylinder((0.0, y0, 0.0), (0.0, y0 + 0.08, 0.0), 0.37, sides=32, group=mv, **VALVE)
    kit.cylinder((0.0, y1 - 0.08, 0.0), (0.0, y1, 0.0), 0.37, sides=32, group=mv, **VALVE)
    kit.block((0.0, (y0 + y1) / 2, 0.0), (0.62, y1 - y0 - 0.16, 0.5), chamfer=0.06, group=mv, **VALVE)
    bonnet = np.array([0.0, (y0 + y1) / 2, -0.25])
    kit.cylinder(bonnet, bonnet - Z * 0.45, 0.2, sides=20, group=mv, **VALVE)
    kit.block(bonnet - Z * 0.55, (0.3, 0.3, 0.2), chamfer=0.02, group=mv, **VALVE)  # gearbox
    kit.cylinder(
        bonnet - Z * 0.55 + X * 0.15, bonnet - Z * 0.55 + X * 0.45, 0.025, sides=6, group=mv, **ex.MACHINED
    )
    kit.cylinder(bonnet - Z * 0.55 + X * 0.45, bonnet - Z * 0.55 + X * 0.5, 0.3, sides=20, group=mv, **RED)
    for yy in (y0 + 0.08, y1):
        _studs(kit, np.array([0.0, yy, 0.0]), Y, 0.32, 12, r=0.02, length=0.04, group=mv)
    if inside:
        gt = part("gate", "Sürgü ve mil", "Gövde içindeki paralel sürgü ve yükselen mil (açık konumda).",
                  sub=["Kuyu başı"], enclosed=True)  # fmt: skip
        kit.block((0.0, (y0 + y1) / 2, -0.38), (0.5, 0.36, 0.06), chamfer=0.01, group=gt, **GATE)
        kit.cylinder(
            (0.0, (y0 + y1) / 2, -0.41), (0.0, (y0 + y1) / 2, -0.75), 0.03, sides=8, group=gt, **ex.MACHINED
        )

    # Flow cross: the wing (+a) to the operating valve and the choke; the kill line (-a); top valve.
    cx = part("cross", "Akış haçı, kanat vanası ve şok",
              "Haçın +a kolu kanat (işletme) vanasına ve açılı şoka gider: kuyunun debisi burada kısılır. -a kolu "
              "kuyu öldürme hattı, üstte loglama için tepe vanası. Kuyu başı basınç ve sıcaklık ölçümü haçta.",
              sub=["Kuyu başı"])  # fmt: skip
    y0, y1 = at("cross")
    yc = (y0 + y1) / 2
    kit.cylinder((0.0, y0, 0.0), (0.0, y1, 0.0), 0.24, sides=28, group=cx, **WELLHEAD_GREY)
    kit.block((0.0, yc, 0.0), (0.7, 0.42, 0.42), chamfer=0.04, group=cx, **WELLHEAD_GREY)
    _flange(kit, (0.0, y0 + 0.04, 0.0), Y, 0.0, 0.37, 0.08, 12, cx, WELLHEAD_GREY)
    _flange(kit, (0.0, y1 - 0.04, 0.0), Y, 0.0, 0.3, 0.08, 12, cx, WELLHEAD_GREY)
    _flange(kit, (0.37, yc, 0.0), X, 0.0, 0.34, 0.06, 12, cx, WELLHEAD_GREY)
    _flange(kit, (-0.37, yc, 0.0), X, 0.0, 0.2, 0.06, 8, cx, WELLHEAD_GREY)
    # Wing (operating) gate valve with handwheel.
    wa0, wa1 = 0.4, 1.15
    kit.cylinder((wa0, yc, 0.0), (wa0 + 0.06, yc, 0.0), 0.34, sides=28, group=cx, **VALVE)
    kit.block(((wa0 + wa1) / 2, yc, 0.0), (wa1 - wa0 - 0.12, 0.5, 0.42), chamfer=0.05, group=cx, **VALVE)
    kit.cylinder((wa1 - 0.06, yc, 0.0), (wa1, yc, 0.0), 0.34, sides=28, group=cx, **VALVE)
    kit.cylinder(
        ((wa0 + wa1) / 2, yc + 0.25, 0.0),
        ((wa0 + wa1) / 2, yc + 0.75, 0.0),
        0.12,
        sides=16,
        group=cx,
        **VALVE,
    )
    kit.cylinder(((wa0 + wa1) / 2, yc + 0.75, 0.0), ((wa0 + wa1) / 2, yc + 0.95, 0.0), 0.025, sides=6, group=cx,
                 **ex.MACHINED)  # fmt: skip
    kit.cylinder(
        ((wa0 + wa1) / 2, yc + 0.95, 0.0), ((wa0 + wa1) / 2, yc + 1.0, 0.0), 0.32, sides=20, group=cx, **RED
    )
    if production:
        # Angle choke: the body turns the flow down, the actuator on top.
        ca = 1.55
        _pipe(kit, [(wa1, yc, 0.0), (ca, yc, 0.0)], WING, WELLHEAD_GREY, cx)
        kit.block((ca + 0.15, yc, 0.0), (0.5, 0.55, 0.5), chamfer=0.06, group=cx, **VALVE)
        kit.cylinder(
            (ca + 0.15, yc + 0.27, 0.0), (ca + 0.15, yc + 0.6, 0.0), 0.14, sides=16, group=cx, **VALVE
        )
        kit.cylinder(
            (ca + 0.15, yc + 0.6, 0.0), (ca + 0.15, yc + 0.95, 0.0), 0.24, sides=24, group=cx, **DARK
        )  # actuator
        _transmitter(kit, (ca + 0.15, yc + 0.95, 0.0), Y, cx)
        bore = (ca + 0.45, yc, 0.0)
        _flange(kit, bore, X, 0.0, WING + 0.1, 0.05, 12, cx, WELLHEAD_GREY)
    else:
        # Check valve on the injection wing: a swing check with its cover.
        ca = 1.45
        _pipe(kit, [(wa1, yc, 0.0), (ca + 0.6, yc, 0.0)], 0.3, WELLHEAD_GREY, cx)
        kit.block((ca + 0.25, yc + 0.05, 0.0), (0.55, 0.6, 0.6), chamfer=0.08, group=cx, **VALVE)
        kit.cylinder(
            (ca + 0.25, yc + 0.35, 0.0), (ca + 0.25, yc + 0.42, 0.0), 0.25, sides=20, group=cx, **VALVE
        )
        bore = (ca + 0.6, yc, 0.0)
    # Kill line: a valve and a blind flange.
    _pipe(kit, [(-0.37, yc, 0.0), (-0.95, yc, 0.0)], 0.07, WELLHEAD_GREY, cx)
    ex._valve(kit, (-0.65, yc, 0.0), X, 0.07, cx)
    _flange(kit, (-0.95, yc, 0.0), -X, 0.0, 0.16, 0.05, 8, cx, WELLHEAD_GREY)
    _transmitter(kit, (0.0, yc, 0.24), Z, cx)  # wellhead pressure
    _transmitter(kit, (0.0, yc, -0.24), -Z, cx)  # wellhead temperature

    # Top (swab) valve and the tree cap with the capillary pack-off and a gauge.
    tp = part("top", "Tepe vanası ve kapak",
              "Loglama ve kuyu içi ölçüm için tepe (swab) vanası; kapaktaki salmastra, inhibitör kılcal hattını "
              "(1/4\") kuyuya sızdırmadan sokar.", sub=["Kuyu başı"])  # fmt: skip
    y0, y1 = at("swab")
    kit.block((0.0, (y0 + y1) / 2, 0.0), (0.36, y1 - y0 - 0.1, 0.3), chamfer=0.03, group=tp, **VALVE)
    for yy in (y0, y1 - 0.05):
        kit.cylinder((0.0, yy, 0.0), (0.0, yy + 0.05, 0.0), 0.24, sides=24, group=tp, **VALVE)
    kit.cylinder(
        (0.0, (y0 + y1) / 2, 0.15), (0.0, (y0 + y1) / 2, 0.55), 0.02, sides=6, group=tp, **ex.MACHINED
    )
    kit.cylinder((0.0, (y0 + y1) / 2, 0.55), (0.0, (y0 + y1) / 2, 0.58), 0.18, sides=16, group=tp, **RED)
    c0, c1 = at("cap")
    kit.cylinder((0.0, c0, 0.0), (0.0, c1, 0.0), 0.12, sides=20, group=tp, **WELLHEAD_GREY)
    kit.cylinder((0.0, c1, 0.0), (0.0, c1 + 0.05, 0.0), 0.2, sides=24, group=tp, **WELLHEAD_GREY)
    kit.cylinder((0.0, c1 + 0.05, 0.0), (0.0, c1 + 0.25, 0.0), 0.018, sides=6, group=tp, **ex.MACHINED)
    kit.cylinder((0.0, c1 + 0.25, -0.03), (0.0, c1 + 0.25, 0.03), 0.07, sides=16, group=tp, **ex.MACHINED)
    injection = (0.0, (c0 + c1) / 2, -0.25)
    if production:
        kit.cylinder(
            (0.0, (c0 + c1) / 2, -0.1), injection, 0.035, sides=10, group=tp, **ex.MACHINED
        )  # pack-off

    if inside:
        # Below the cellar floor: the casing strings, cut in half (the scene's ground is cut there).
        cs = part("casings", "Muhafaza boruları",
                  "Kesitte: 20\" (~200 m), 13 3/8\" (~700 m), 9 5/8\" üretim muhafazası (~2000 m) ve aralarındaki "
                  "çimento; en içte inhibitör kılcalı. Altta 7\" yarıklı liner (~2500 m) üretim zonuna iner.",
                  sub=["Kuyu"], enclosed=True)  # fmt: skip
        depth = 6.0
        for r_out, r_in, style in ((0.37, 0.254, ex.CONCRETE), (0.254, 0.24, CASING), (0.24, 0.17, ex.CONCRETE),
                                   (0.17, 0.158, CASING), (0.158, 0.122, ex.CONCRETE), (0.122, 0.111, CASING)):  # fmt: skip
            half = [(r_out * math.cos(t), r_out * math.sin(t)) for t in np.linspace(math.pi, 2 * math.pi, 17)]
            half += [(r_in * math.cos(t), r_in * math.sin(t)) for t in np.linspace(2 * math.pi, math.pi, 17)]
            kit.prism(half, "h", floor - 0.3 - depth, depth, group=cs, **style)
        kit.cylinder(
            (0.0, floor - 0.3 - depth, 0.0),
            (0.0, at("cap")[0], 0.0),
            0.004,
            sides=6,
            group=cs,
            **ex.STAINLESS,
        )  # fmt: skip  capillary

    ends = {"bore": tuple(float(v) for v in bore), "injection": tuple(float(v) for v in injection)}
    return [kit], ends, yc


def separator(make: Maker, eq: str, tag: str, gy: float, inside: bool, name: str):
    """The vertical separator at SEP_X on legs, with its platform and instruments. Returns its kits
    and ends (a, h, b): `in` (two-phase, -a side), `brine` (bottom), `steam` (top)."""
    kit = make(f"{name} seperatörü")
    ex.materials(kit.g)
    part = Parts(kit, eq, f"{tag}-separator", [name, "Seperatör"])
    sx, r = SEP_X, SEP_R
    y0, y1 = gy + SEP_BOTTOM, gy + SEP_BOTTOM + SEP_SHELL
    head = r * 0.5
    sh = part("shell", "Seperatör gövdesi",
              f"Dikey seperatör, Ø{2 * r:.1f} m: iki fazlı akış teğetsel girişte döner, brine dibe çöker ve tesise "
              "gider; buhar ve CO2 tepeden çıkar. Kuyu başı basıncı (7-9 bar) burada tutulur.",
              sub=["Seperatör"], shell=True)  # fmt: skip
    kit.cylinder((sx, y0, 0.0), (sx, y1, 0.0), r, sides=36, caps=False, group=sh, **ex.PAINTED)
    kit.cylinder((sx, y1, 0.0), (sx, y1 + head, 0.0), r, radius1=0.25, sides=36, group=sh, **ex.PAINTED)
    kit.cylinder((sx, y0, 0.0), (sx, y0 - head, 0.0), r, radius1=0.25, sides=36, group=sh, **ex.PAINTED)
    lg = part("legs", "Ayaklar", "Dört boru ayak, beton kaideler üstünde.", sub=["Seperatör"])  # fmt: skip
    for k in range(4):
        t = math.pi / 4 + k * math.pi / 2
        e = np.array([math.cos(t), 0.0, math.sin(t)])
        foot = np.array([sx, gy, 0.0]) + e * (r - 0.05)
        kit.block(foot + Y * 0.2, (0.6, 0.4, 0.6), chamfer=0.02, group=lg, **ex.CONCRETE)
        kit.cylinder(foot + Y * 0.4, foot + Y * (SEP_BOTTOM + 0.3), 0.11, sides=12, group=lg, **ex.SADDLE)
    nz = part("nozzles", "Nozullar ve kontrol vanaları",
              "Teğetsel iki fazlı giriş; dipte brine çıkışı ve seviye kontrol vanası, tepede buhar çıkışı ve basınç "
              "kontrol vanası; seviye köprüsü ve emniyet ventili.", sub=["Seperatör"])  # fmt: skip
    h_in = y0 + SEP_SHELL * 0.6
    p_in = (sx - r - 0.45, h_in, 0.0)
    ex._nozzle(kit, (sx - r + 0.05, h_in, 0.0), p_in, WING, nz)
    p_brine = (sx, y0 - head - 0.35, 0.0)
    ex._nozzle(kit, (sx, y0 - head + 0.05, 0.0), p_brine, 0.21, nz)
    p_steam = (sx, y1 + head + 0.35, 0.0)
    ex._nozzle(kit, (sx, y1 + head - 0.05, 0.0), p_steam, 0.18, nz)
    # Level bridle with two gauge glasses on +b; relief valve on top.
    bz = r + 0.35
    for hh in (y0 + 0.6, y0 + 2.6):
        _pipe(kit, [(sx, hh, r - 0.05), (sx, hh, bz)], 0.03, ex.MACHINED, nz)
    kit.cylinder((sx, y0 + 0.4, bz), (sx, y0 + 2.8, bz), 0.06, sides=12, group=nz, **ex.MACHINED)
    kit.block((sx + 0.09, y0 + 1.6, bz), (0.03, 1.6, 0.06), chamfer=0.0, group=nz, **ex.ORANGE)
    _transmitter(kit, (sx, y0 + 2.8, bz), Y, nz)
    _transmitter(kit, (sx - r * 0.7, y1 + head * 0.6, -r * 0.6), Y, nz)
    ex._psv(kit, np.array([sx + 0.45, y1 + head * 0.55, 0.0]), 0.08, 1.6, nz)
    # A bracket off the top head carries the steam line where it turns out over the edge.
    strut = (sx, gy + STEAM_H - 0.18 - 0.06, -r * 0.95)
    kit.cylinder((sx, y1 + 0.02, -r * 0.95), strut, 0.05, sides=8, group=nz, **ex.SADDLE)
    kit.block(strut, (0.4, 0.06, 0.12), chamfer=0.005, group=nz, **ex.SADDLE)
    # Platform round the top with its caged ladder.
    pf = part("platform", "Üst platform", "Emniyet ventili ve buhar nozuluna erişim; kafesli merdiven.",
              sub=["Seperatör"])  # fmt: skip
    yd = y1 - 0.3
    style = dict(GALVANISED, group=pf)
    kit.block((sx - r - 0.55, yd, 0.0), (1.0, 0.05, 2.4), chamfer=0.0, **style)
    railing(kit, [(sx - r - 1.05, yd, -1.2), (sx - r - 1.05, yd, 1.2)], style=style)
    for zz in (-1.2, 1.2):
        railing(kit, [(sx - r - 1.05, yd, zz), (sx - r - 0.05, yd, zz)], style=style)
        kit.beam((sx - r - 1.0, yd - 0.05, zz), (sx - r - 0.1, yd - 0.7, zz * 0.6), 0.08, 0.08, **style)
    ex._ladder(kit, np.array([sx - r - 0.6, gy, -1.4]), yd, -Z, pf)
    if inside:
        it = part("internals", "Giriş elemanı, girdap kırıcı ve damla tutucu",
                  "İçeride: girişteki teğetsel kılavuz akışı döndürür; dipte girdap kırıcı, tepede tel örgü damla "
                  "tutucu buhardan brine damlalarını ayırır.", sub=["Seperatör"], enclosed=True)  # fmt: skip
        kit.block(
            (sx - r * 0.45, h_in, r * 0.25), (0.06, 0.6, r * 0.9), chamfer=0.0, group=it, **ex.STAINLESS
        )
        kit.cylinder((sx, y1 - 0.5, 0.0), (sx, y1 - 0.2, 0.0), r - 0.05, sides=32, group=it, **ex.MESH)
        for k in range(4):
            t = k * math.pi / 2
            kit.block((sx, y0 + 0.15, 0.0), (0.03, 0.3, 0.6), rot=np.array([[math.cos(t), 0, math.sin(t)], [0, 1, 0],
                      [-math.sin(t), 0, math.cos(t)]]), chamfer=0.0, group=it, **ex.STAINLESS)  # fmt: skip
        kit.cylinder((sx, y0 - head + 0.3, 0.0), (sx, y0 + 0.4, 0.0), 0.2, sides=16, group=it, **ex.STAINLESS)
    ends = {k: tuple(float(v) for v in p) for k, p in (("in", p_in), ("brine", p_brine), ("steam", p_steam))}
    return [kit], ends


def steam_route(steam_h: float, out_h: float) -> list:
    """The separator steam from the tee over the separator to the field line's start (14, out_h, 0):
    out to -b clear of the brine line, so its posts stand beside it, then down and back."""
    return [(SEP_X, steam_h, -2.0), (12.5, steam_h, -2.0), (12.5, out_h, -2.0), (12.5, out_h, 0.0)]


def inhibitor_route(out, injection, gy: float = 0.0) -> list:
    """The inhibitor tubing from the dosing pump (`out`) to the pack-off on the tree cap: out of the
    sunshade towards the well, over the pad at 3.2 m, down to the cap."""
    ox, oy, oz = out
    ix, iy, iz = injection
    lane = SKID[1] + 1.2
    return [out, (ox, oy, lane), (ox, gy + 3.2, lane), (ix, gy + 3.2, lane), (ix, gy + 3.2, iz - 0.95),
            (ix, iy, iz - 0.95), injection]  # fmt: skip


def control_valve(kit: Kit, at, axis, r: float, group: str) -> None:
    """A globe control valve in a line along `axis` at `at`: body, bonnet and its actuator."""
    at, axis = np.asarray(at, float), np.asarray(axis, float)
    kit.block(
        at, np.abs(axis) * (r * 4.2) + (1 - np.abs(axis)) * (r * 3.0), chamfer=0.04, group=group, **VALVE
    )
    kit.cylinder(at + Y * r * 1.4, at + Y * (r * 1.4 + 0.35), r * 0.7, sides=14, group=group, **VALVE)
    kit.cylinder(
        at + Y * (r * 1.4 + 0.35), at + Y * (r * 1.4 + 0.6), r * 1.8 + 0.08, sides=24, group=group, **DARK
    )
    _transmitter(kit, at + Y * (r * 1.4 + 0.6), Y, group)


def silencer(make: Maker, eq: str, tag: str, gy: float, name: str):
    """The rock-filled vent silencer: start-up, test and upset venting of the separator steam."""
    kit = make(f"{name} susturucu")
    part = Parts(kit, eq, f"{tag}-silencer", [name, "Susturucu"])
    sa, sb = SILENCER
    si = part("silencer", "Tahliye susturucusu",
              "Beton gövdeli, taş dolgulu susturucu: devreye alma, kuyu testi ve arıza anında seperatör buharı "
              "buraya boşaltılır.", sub=["Susturucu"])  # fmt: skip
    kit.cylinder((sa, gy, sb), (sa, gy + 4.0, sb), 2.2, sides=28, group=si, **ex.CONCRETE)
    kit.cylinder((sa, gy + 4.0, sb), (sa, gy + 4.3, sb), 2.3, sides=28, caps=False, group=si, **ex.SADDLE)
    kit.cylinder(
        (sa, gy + 4.0, sb),
        (sa, gy + 4.05, sb),
        2.15,
        sides=28,
        group=si,
        surface="formed_concrete",
        tint=(0.52, 0.50, 0.47),
    )  # fmt: skip  rock fill
    return [kit], (sa, gy + 4.3, sb)


def inhibitor_skid(make: Maker, eq: str, tag: str, gy: float, name: str):
    """Calcite inhibitor: a chemical tank on a bund and the metering pump under a sunshade.
    Returns its kits and ends: `tank` (outlet), `in` (pump suction), `out` (pump discharge)."""
    kit = make(f"{name} inhibitör ünitesi")
    part = Parts(kit, eq, f"{tag}-inhibitor", [name, "İnhibitör ünitesi"])
    ka, kb = SKID
    sk = part("skid", "İnhibitör dozaj ünitesi",
              "Kimyasal tankı (taşma havuzlu) ve dozaj pompası; inhibitör kılcal hattan kuyu içine, flaş derinliğinin "
              "altına basılır (~1,2 L/sa).", sub=["İnhibitör"])  # fmt: skip
    kit.block((ka - 0.6, gy + 0.15, kb), (3.6, 0.3, 1.8), chamfer=0.02, group=sk, **ex.CONCRETE)  # bund floor
    for sgn in (-1, 1):
        kit.block(
            (ka - 0.6, gy + 0.45, kb + sgn * 0.85), (3.6, 0.3, 0.1), chamfer=0.01, group=sk, **ex.CONCRETE
        )
    kit.block((ka - 2.35, gy + 0.45, kb), (0.1, 0.3, 1.8), chamfer=0.01, group=sk, **ex.CONCRETE)
    kit.cylinder((ka - 1.6, gy + 0.3, kb), (ka - 1.6, gy + 1.9, kb), 0.55, sides=24, group=sk, **POLY)
    kit.cylinder((ka - 1.6, gy + 1.9, kb), (ka - 1.6, gy + 2.0, kb), 0.2, sides=16, group=sk, **POLY)
    kit.block(
        (ka - 1.6 + 0.56, gy + 1.1, kb), (0.02, 1.2, 0.05), chamfer=0.0, group=sk, **ex.ORANGE
    )  # level strip
    kit.block((ka, gy + 0.55, kb), (1.2, 0.5, 0.7), chamfer=0.02, group=sk, **ex.SADDLE)  # pump base
    kit.cylinder((ka - 0.35, gy + 0.95, kb), (ka + 0.15, gy + 0.95, kb), 0.16, sides=16, group=sk, **MOTOR)
    kit.block((ka + 0.3, gy + 1.0, kb), (0.25, 0.3, 0.3), chamfer=0.02, group=sk, **VALVE)  # pump head
    for da in (-0.6, 0.6):
        for db in (-0.6, 0.6):
            kit.cylinder((ka + da, gy + 0.3, kb + db), (ka + da, gy + 2.4, kb + db), 0.04, sides=8, group=sk,
                         **GALVANISED)  # fmt: skip
    kit.block((ka, gy + 2.45, kb), (1.5, 0.05, 1.5), chamfer=0.0, group=sk, **ex.PAINTED)  # sunshade
    ends = {
        "tank": (ka - 1.6 + 0.55, gy + 0.6, kb),
        "in": (ka + 0.4, gy + 1.0, kb),
        "out": (ka + 0.3, gy + 1.15, kb),
    }
    return [kit], ends


def rtu(make: Maker, eq: str, tag: str, gy: float, name: str, at=(-4.5, 4.5)):
    """The pad's field cabinet: the wellhead transmitters' RTU and its radio mast."""
    kit = make(f"{name} saha panosu")
    part = Parts(kit, eq, f"{tag}-rtu", [name, "Saha panosu"])
    a, b = at
    rt = part("rtu", "Saha panosu (RTU)",
              "Kuyu başı basınç/sıcaklık, seperatör seviye/basınç ve inhibitör debisi buradan kontrol odasına "
              "gider; anten direği.", sub=["Pano"])  # fmt: skip
    kit.block((a, gy + 0.2, b), (1.0, 0.4, 0.6), chamfer=0.02, group=rt, **ex.CONCRETE)
    kit.block((a, gy + 1.2, b), (0.9, 1.6, 0.45), chamfer=0.02, group=rt, **CABINET)
    kit.block((a, gy + 2.05, b), (1.05, 0.05, 0.6), chamfer=0.0, group=rt, **CABINET)
    kit.cylinder((a + 0.6, gy, b), (a + 0.6, gy + 5.0, b), 0.04, sides=8, group=rt, **GALVANISED)
    kit.cylinder((a + 0.6, gy + 5.0, b), (a + 0.6, gy + 5.6, b), 0.015, sides=6, group=rt, **DARK)
    return [kit]


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """A production pad: the wellhead in its cellar (the ground cut along b = 0 down the casings),
    the separator, the silencer and the inhibitor skid; internals drawn."""
    g = Gltf("yont.io plants JES well pad")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    ground = make("Zemin kesiti")
    w = CELLAR[0] / 2 + CELLAR_WALL
    deep = CELLAR[1] + 7.0
    profile = [(-8.0, 0.0), (-w, 0.0), (-w, -w), (w, -w), (w, 0.0), (16.0, 0.0), (16.0, -10.0), (-8.0, -10.0)]
    ground.prism(profile, "h", -0.3, 0.3, surface="tread")
    ground.prism(profile, "h", -deep, deep - 0.3, surface="formed_concrete", tint=(0.55, 0.45, 0.33))
    ground.prism([(-8.0, 0.0), (-w, 0.0), (-w, 4.5), (w, 4.5), (w, 0.0), (16.0, 0.0), (16.0, 14.0), (-8.0, 14.0)],
                 "h", -0.3, 0.3, surface="tread")  # fmt: skip
    bore = [(0.38 * math.cos(t), 0.38 * math.sin(t)) for t in np.linspace(0.0, -math.pi, 17)]
    ground.prism([(-w, 0.0), *bore[::-1], (w, 0.0), (w, -w), (-w, -w)], "h", -deep, deep - CELLAR[1] - 0.3,
                 surface="formed_concrete", tint=(0.55, 0.45, 0.33))  # fmt: skip
    ground.emit()
    kits, t_ends, yc = tree(make, "well-1", "well-1", 0.0, True, True, "Üretim kuyusu")
    s_kits, s_ends = separator(make, "well-1", "well-1", 0.0, True, "Üretim kuyusu")
    m_kits, muffler = silencer(make, "well-1", "well-1", 0.0, "Üretim kuyusu")
    i_kits, i_ends = inhibitor_skid(make, "well-1", "well-1", 0.0, "Üretim kuyusu")
    r_kits = rtu(make, "well-1", "well-1", 0.0, "Üretim kuyusu")
    lines = make("Hatlar")
    part = Parts(lines, "well-1", "well-1-lines", ["Üretim kuyusu", "Hatlar"])
    ln = part("lines", "Pad hatları", "Kuyudan seperatöre iki fazlı akış hattı, seperatörden tesise brine hattı, "
              "buhar hattı ve inhibitör kılcalı.", sub=["Hatlar"])  # fmt: skip
    b0 = np.array(t_ends["bore"])
    p_in = np.array(s_ends["in"])
    _pipe(lines, [b0, (5.6, b0[1], 0.0), (5.6, p_in[1], 0.0), p_in], WING, ex.MACHINED, ln)
    br = np.array(s_ends["brine"])
    _pipe(lines, [br, (SEP_X, PIPE_AXIS, 0.0), (15.0, PIPE_AXIS, 0.0)], 0.425, ex.CLAD, ln)
    control_valve(lines, (10.8, PIPE_AXIS, 0.0), X, 0.3, ln)
    st = np.array(s_ends["steam"])
    _pipe(lines, [st, (SEP_X, 10.0, 0.0), (SEP_X, 10.0, SILENCER[1]), muffler], 0.18, ex.MACHINED, ln)
    to_plant = [
        (SEP_X, 10.0, 0.0),
        *steam_route(10.0, PIPE_AXIS + STEAM_RISE),
        (15.0, PIPE_AXIS + STEAM_RISE, 0.0),
    ]
    _pipe(lines, to_plant, STEAM_R, ex.CLAD, ln)  # the separator steam to the plant
    control_valve(lines, (SEP_X, 10.0, 5.0), Z, 0.18, ln)
    out = np.array(i_ends["out"])
    inj = np.array(t_ends["injection"])
    _pipe(lines, inhibitor_route(out, inj), 0.012, ex.STAINLESS, ln)
    for kit in [*kits, *s_kits, *m_kits, *i_kits, *r_kits, lines]:
        kit.emit()
    viewpoints = {
        "overview": {"at": [-9.0, 9.0, 14.0], "look": [5.0, 2.0, 0.0]},
        "wellhead": {"at": [-2.5, 2.6, 3.6], "look": [0.0, 1.2, 0.0]},
        "cellar": {"at": [0.2, 1.4, 2.6], "look": [0.0, -1.6, -0.2]},
        "casings": {"at": [0.0, -0.4, 2.2], "look": [0.0, -4.5, -0.2]},
        "separator": {"at": [1.0, 10.5, 8.0], "look": [SEP_X, 6.5, 0.0]},
        "inhibitor": {"at": [2.5, 3.2, -11.0], "look": [5.5, 1.0, -6.0]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "wells",
        "title": "Üretim kuyusu",
        "revision": "jes-wells-r1",
        "datum": 0.0,
        "axes": "metres; pad grade at y = 0; x along the flow line to the separator, z across; the ground cut along z = 0",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Kuyu sahası",
            "wellhead": "Kuyu başı",
            "cellar": "Bodrum",
            "casings": "Muhafazalar",
            "separator": "Seperatör",
            "inhibitor": "İnhibitör",
        },  # fmt: skip
        "names": {"well-1": "Üretim kuyusu"},
        "labels": [
            {"text": "Kuyu başı", "at": [0.0, 3.6, 0.0], "equipmentId": "well-1"},
            {"text": "Seperatör", "at": [SEP_X, SEP_BOTTOM + SEP_SHELL + 1.6, 0.0], "equipmentId": "well-1"},
            {"text": "Susturucu", "at": [SILENCER[0], 5.2, SILENCER[1]], "equipmentId": "well-1"},
        ],  # fmt: skip
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.4,
            "maxDistance": 60.0,
            "near": 0.02,
            "box": [-20.0, -9.0, -20.0, 30.0, 25.0, 30.0],
            "targetBox": [-6.0, -8.0, -8.0, 14.0, 10.0, 12.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-8.0, -9.0, -8.0, 14.0, 10.0, 13.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the well-pad scene: python -m plants.jes.wells --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-wells.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

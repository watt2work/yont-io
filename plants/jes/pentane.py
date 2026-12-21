"""The JES n-pentane store: a horizontal pressure vessel (bullet) on saddles in a kerbed slab,
with its relief valves, gauges, walkway, water deluge and gas and flame detection, and the truck
unloading point; as the site's store and as a scene of their own (`<site>-pentane.glb`, the
shell opened onto the liquid and the dip tube).

Tank frame (the site's plant frame): the vessel's axis along a, y absolute, the slab at `gy`.

Reference card (3D standard, part 4)
- Ormat n-pentane plants keep their working fluid "in pressure vessels" (Casa Diablo IV SEIR
  2021, a two-level OEC like Mis-1): "one or two vessels in the range of 9,000 to 12,000
  gallons (34 to 45 kl)"; Heber 2 and Puna use 10,000 gal vessels (Heber 2: ~60 psig in
  service; Puna FEIS 2024). Sanko JES (15 MW, Salihli) keeps 27 m3 of its 100 m3 of n-pentane
  in storage tanks (ESIA 2018). A Turkish maker's geothermal n-pentane tanks: carbon steel,
  8.3 barg / 120 °C design, ASME VIII; its 55 m3 tank 11.0 x 2.95 m overall (Cryocan).
- Safety at CD4: an automatic water deluge on the storage vessels, tripped by flame detectors;
  pentane vapour and flame detectors at the tank; manual fire water monitors; relief valves to
  atmosphere, each behind a rupture disk with a gauge between them. Trucks fill through a 4 in
  hose at the bottom of the vessel (Heber 2); deliveries about once a year.
- ASSUMPTION (not public for Mis-1): one 45 m3 vessel, Ø2.8 m, 6.4 m between tangents, 2:1
  elliptical heads, white paint, 1.4 m clear under it; liquid drawn by a dip tube through the
  top (the make-up line), filled at the bottom; two relief valves on rupture disks venting up a
  common stack; a magnetic level gauge; a walkway along the top; a 0.25 m spill kerb (Tuscarora
  EA: a rupture "would likely result in a release to the ground"; no bund is described); the
  liquid shown at 40 %.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the shell is a shell, the far half cut, the liquid and the dip
  tube `enclosed` (drawn only in the scene).
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import GALVANISED, paint, railing
from ..res.nacelle import NO_GROUND, Inside, Parts, _ring, _studs
from . import exchangers as ex
from .machine import DARK, RED, VALVE, Maker, X, Y, Z, _flange, _pipe, _style, _transmitter

DIAMETER = 2.8  # m
TANGENT = 6.4  # m between the heads' tangent lines
HEAD = DIAMETER / 4  # m, a 2:1 elliptical head's depth
CLEAR = 1.4  # m from the slab to the shell's bottom
LEVEL = 0.4  # the liquid's fraction of the diameter in the scene
MAKEUP_A, FILL_A, DRAIN_A = -2.7, 1.2, -0.5  # m from the centre along a: the nozzles
FILL_POINT_B = -5.5  # m from the axis (b): the truck unloading point
WHITE = dict(surface="paint", tint=paint((0.86, 0.86, 0.84)), rough=0.5)
FIRE = _style((0.70, 0.06, 0.04), 0.1, 0.45)  # fire water: red
YELLOW = _style((0.95, 0.75, 0.05), 0.1, 0.5)  # detectors
PENTANE_LIQUID = dict(surface="paint", tint=paint((0.30, 0.58, 0.85)), rough=0.08)  # shown blue: it is clear


def volume() -> float:
    """m3, the cylinder and two 2:1 elliptical heads."""
    r = DIAMETER / 2
    return math.pi * r * r * TANGENT + 2 * math.pi * DIAMETER**3 / 24


def length() -> float:
    return TANGENT + 2 * HEAD


def axis_height() -> float:
    return CLEAR + DIAMETER / 2


def _head_steps(r: float, n: int = 5):
    """The 2:1 head as rings: (axial offset from the tangent line, radius)."""
    return [(HEAD * math.sin(t), r * math.cos(t)) for t in np.linspace(0.0, math.pi / 2 * 0.97, n + 1)]


def tank(make: Maker, base, eq: str, inside: bool, name: str) -> tuple[list[Kit], dict]:
    """The store with its centre at `base` (a, slab top, b); returns its kit and the open ends of
    its nozzles (a, h, b): `makeup` (top, the dip tube) and `fill` (bottom)."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make(name)
    ex.materials(kit.g)
    part = Parts(kit, eq, eq, ["n-Pentan deposu", name])
    r = DIAMETER / 2
    h = gy + axis_height()
    c = np.array([a0, h, b0])
    half = TANGENT / 2
    total = length()

    def at(da, dh=0.0, db=0.0):
        return c + X * da + Y * dh + Z * db

    # Slab with its spill kerb, the saddles' plinths, earthing.
    fd = part("slab", "Döşeme, kenar setleri ve kaideler",
              "Beton döşeme ve 25 cm kenar seti (dökülmede pentan dışarı yayılmaz); iki eyer kaidesi; topraklama.",
              sub=["Temel"])  # fmt: skip
    sl, sw = total + 5.0, DIAMETER + 5.0
    kit.block((a0, gy + 0.075, b0), (sl, 0.15, sw), chamfer=0.01, group=fd, **ex.CONCRETE)
    for sgn in (-1, 1):
        kit.block(
            (a0, gy + 0.2, b0 + sgn * (sw / 2 - 0.1)), (sl, 0.25, 0.2), chamfer=0.01, group=fd, **ex.CONCRETE
        )
        kit.block((a0 + sgn * (sl / 2 - 0.1), gy + 0.2, b0), (0.2, 0.25, sw - 0.4), chamfer=0.01, group=fd,
                  **ex.CONCRETE)  # fmt: skip
    saddles = (-0.34 * TANGENT, 0.34 * TANGENT)
    for sa in saddles:
        kit.block((a0 + sa, gy + 0.4, b0), (1.0, 0.5, DIAMETER + 0.4), chamfer=0.03, group=fd, **ex.CONCRETE)
    kit.block(
        (a0 + saddles[1] + 0.7, gy + 0.2, b0 + r + 0.6), (0.3, 0.1, 0.3), chamfer=0.01, group=fd, **DARK
    )

    # Saddles: web, wear plate, base plate.
    sd = part("saddles", "Eyerler", "Çelik eyerler; biri sabit, biri genleşme için kayar (oval delikli).",
              sub=["Temel"])  # fmt: skip
    for sa in saddles:
        top = h - r * 0.75
        kit.block((a0 + sa, (gy + 0.65 + top) / 2, b0), (0.3, top - gy - 0.65, DIAMETER * 0.85), chamfer=0.01,
                  group=sd, **ex.SADDLE)  # fmt: skip
        kit.block((a0 + sa, gy + 0.68, b0), (0.6, 0.06, DIAMETER + 0.1), chamfer=0.005, group=sd, **ex.SADDLE)
        prof = [
            (b0 + (r + 0.02) * math.cos(t), h + (r + 0.02) * math.sin(t))
            for t in np.linspace(-0.85 * math.pi, -0.15 * math.pi, 16)
        ]
        prof += [
            (b0 + (r - 0.01) * math.cos(t), h + (r - 0.01) * math.sin(t))
            for t in np.linspace(-0.15 * math.pi, -0.85 * math.pi, 16)
        ]
        kit.prism(prof, "a", a0 + sa - 0.25, 0.5, group=sd, **ex.SADDLE)

    # The shell and its heads.
    sh = part("shell", "Basınçlı tank gövdesi",
              f"Yatay basınçlı tank (bullet), Ø{DIAMETER:.1f} m, {length():.1f} m boy, ~{volume():.0f} m³; karbon çelik, "
              "8,3 barg / 120 °C tasarım; güneşi yansıtsın diye beyaz boyalı. Çevrimin bakımda boşaltılan pentanı "
              "da buraya alınır.", sub=["Tank"], shell=True)  # fmt: skip
    kit.cylinder(at(-half), at(half), r, sides=40, caps=False, group=sh, **WHITE)
    steps = _head_steps(r)
    for sgn in (-1, 1):
        for (x0, r0), (x1, r1) in zip(steps, steps[1:], strict=False):
            kit.cylinder(
                at(sgn * (half + x0)), at(sgn * (half + x1)), r0, radius1=r1, sides=40, group=sh, **WHITE
            )
    kit.block(
        at(half - 0.6, 0.0, -r - 0.005), (0.3, 0.2, 0.01), chamfer=0.0, group=sh, **ex.MACHINED
    )  # nameplate

    # Nozzles on top: make-up (dip tube), manway, relief valves, gauges; bottom: fill, drain; level gauge.
    nz = part("nozzles", "Nozullar, emniyet ventilleri ve göstergeler",
              "Üstte: takviye çıkışı (daldırma borusu), adam deliği, iki emniyet ventili (önlerinde patlama diski, "
              "arada manometre) ve ortak tahliye borusu, basınç ve sıcaklık; altta: dolum (4\") ve drenaj; yanda "
              "manyetik seviye göstergesi.", sub=["Tank"])  # fmt: skip
    makeup = at(MAKEUP_A, r + 0.5)
    ex._nozzle(kit, at(MAKEUP_A, r * 0.9), makeup, 0.1, nz, WHITE, 8)
    ex._valve(kit, at(MAKEUP_A, r + 0.3), Y, 0.08, nz)
    manway = at(half - 0.35, r - 0.05)
    kit.cylinder(manway, manway + Y * 0.35, 0.3, sides=24, group=nz, **WHITE)
    _flange(kit, manway + Y * 0.35, Y, 0.0, 0.36, 0.06, 16, nz, WHITE)
    kit.cylinder(
        manway + Y * 0.38 + Z * 0.36, manway + Y * 0.9 + Z * 0.36, 0.025, sides=8, group=nz, **ex.MACHINED
    )
    kit.cylinder(
        manway + Y * 0.9 + Z * 0.36, manway + Y * 0.9, 0.02, sides=8, group=nz, **ex.MACHINED
    )  # davit
    vent_h = h + r + 3.5
    psv_a = (-1.7, -0.9)
    for da in psv_a:
        root = at(da, r * 0.88, 0.6)
        neck = root + Y * 0.25
        kit.cylinder(root, neck, 0.06, sides=12, group=nz, **WHITE)
        kit.cylinder(neck, neck + Y * 0.08, 0.12, sides=16, group=nz, **ex.MACHINED)  # rupture disk holder
        _transmitter(kit, neck + Y * 0.04, Z, nz)  # the gauge between disk and valve
        body = neck + Y * 0.25
        kit.block(body, (0.2, 0.2, 0.2), chamfer=0.02, group=nz, **VALVE)
        kit.cylinder(neck + Y * 0.08, body - Y * 0.1, 0.06, sides=12, group=nz, **VALVE)
        kit.cylinder(
            body + Y * 0.1, body + Y * 0.55, 0.07, radius1=0.05, sides=12, group=nz, **VALVE
        )  # spring
        _pipe(kit, [body, body + Z * 0.35], 0.06, ex.MACHINED, nz)
    vx = at(psv_a[0], r * 0.88 + 0.5, 0.95)
    _pipe(kit, [at(psv_a[1], r * 0.88 + 0.5, 0.95), vx, (vx[0], vent_h, vx[2])], 0.07, ex.MACHINED, nz)
    kit.cylinder(
        (vx[0], vent_h, vx[2]),
        (vx[0], vent_h + 0.15, vx[2]),
        0.16,
        radius1=0.04,
        sides=12,
        group=nz,
        **ex.MACHINED,
    )  # fmt: skip  rain cap
    _transmitter(kit, at(-1.3, r * 0.86, -0.7), Y, nz)  # pressure, beside the walkway
    _transmitter(kit, at(-0.6, r * 0.86, -0.7), Y, nz)  # temperature
    fill = at(FILL_A, -r - 0.4)
    ex._nozzle(kit, at(FILL_A, -r * 0.9), fill, 0.06, nz, WHITE, 8)
    ex._valve(kit, at(FILL_A, -r - 0.22), Y, 0.06, nz)
    drain = at(DRAIN_A, -r - 0.45)
    ex._nozzle(kit, at(DRAIN_A, -r * 0.9), drain, 0.04, nz, WHITE, 6)
    ex._valve(kit, drain + Y * 0.15, Y, 0.04, nz)
    lz = r + 0.25
    for dh in (-r * 0.8, r * 0.8):
        _pipe(kit, [at(half - 0.4, dh, math.sqrt(r * r - dh * dh) - 0.05), at(half - 0.4, dh, lz)], 0.025,
              ex.MACHINED, nz)  # fmt: skip
    kit.cylinder(at(half - 0.4, -r * 0.85, lz), at(half - 0.4, r * 0.85, lz), 0.045, sides=12, group=nz,
                 **ex.STAINLESS)  # fmt: skip
    kit.block(at(half - 0.4, -0.2, lz + 0.05), (0.06, r * 1.0, 0.02), chamfer=0.0, group=nz, **ex.ORANGE)
    _transmitter(kit, at(half - 0.4, r * 0.85, lz), Y, nz)

    # Walkway on the top with a caged ladder and a landing.
    wk = part("walkway", "Üst yürüme yolu ve merdiven", "Vanalara erişim için tank üstünde ızgara yol; kafesli merdiven.",
              sub=["Erişim"])  # fmt: skip
    style = dict(GALVANISED, group=wk)
    deck = h + r + 0.08
    w0, w1 = -2.1, 2.4
    kit.block(at((w0 + w1) / 2, r + 0.08), (w1 - w0, 0.05, 0.8), chamfer=0.0, **style)
    for db in (-0.4, 0.4):
        railing(kit, [tuple(at(w0, r + 0.08, db)), tuple(at(w1, r + 0.08, db))], style=style)
    for da in (w0 + 0.3, (w0 + w1) / 2, w1 - 0.3):
        kit.block(at(da, r + 0.03), (0.1, 0.08, 0.7), chamfer=0.0, **style)  # clips on the shell
    land_b = -r - 0.6
    kit.block(at(w1 - 0.6, r + 0.08, (land_b - 0.4) / 2), (1.0, 0.05, -land_b - 0.4), chamfer=0.0, **style)
    railing(kit, [tuple(at(w1 - 1.1, r + 0.08, -0.4)), tuple(at(w1 - 1.1, r + 0.08, land_b)),
                  tuple(at(w1 - 0.1, r + 0.08, land_b))], style=style)  # fmt: skip
    kit.cylinder(
        at(w1 - 1.05, r + 0.05, land_b + 0.1),
        (a0 + w1 - 1.05, gy + 0.15, b0 + land_b + 0.1),
        0.05,
        sides=8,
        **style,
    )  # fmt: skip  landing post
    ex._ladder(kit, np.array([a0 + w1 - 0.5, gy + 0.15, b0 + land_b - 0.3]), deck, -Z, wk)

    # Water deluge: two spray pipes along the top quarter, fed from the deluge valve station.
    dl = part("deluge", "Su baskın (deluge) sistemi",
              "Alev dedektörü yangın görünce baskın vanası açılır; tankın üst yarısındaki iki püskürtme borusu gövdeyi "
              "suyla örter, ısınıp basınçlanmasını önler.", sub=["Yangın"])  # fmt: skip
    yd = r * 0.72 + 0.18
    for sgn in (-1, 1):
        zd = sgn * (r * 0.72 + 0.18)
        _pipe(kit, [at(-half - 0.2, yd, zd), at(half + 0.2, yd, zd)], 0.04, FIRE, dl)
        for da in np.arange(-half + 0.2, half, 0.8):
            kit.cylinder(at(da, yd, zd), at(da, yd, zd) - (Y * 0.7 + Z * sgn * 0.7) * 0.12, 0.018, sides=6, group=dl,
                         **ex.MACHINED)  # fmt: skip
    ring_a = -half - 0.2
    _pipe(kit, [at(ring_a, yd, -(r * 0.72 + 0.18)), at(ring_a, r + 0.55, 0.0), at(ring_a, yd, r * 0.72 + 0.18)], 0.04,
          FIRE, dl)  # fmt: skip
    st = (a0 - length() / 2 - 1.6, gy, b0 - 2.2)
    feed = [np.array([st[0], gy + 1.2, st[2]]), np.array([st[0], h + r + 0.55, st[2]]),
            np.array([a0 + ring_a, h + r + 0.55, st[2]]), at(ring_a, r + 0.55, 0.0)]  # fmt: skip
    _pipe(kit, feed, 0.05, FIRE, dl)
    kit.cylinder((st[0], gy, st[2]), (st[0], gy + 1.2, st[2]), 0.08, sides=14, group=dl, **FIRE)
    kit.block((st[0], gy + 1.0, st[2]), (0.4, 0.45, 0.35), chamfer=0.03, group=dl, **FIRE)  # deluge valve
    _transmitter(kit, (st[0], gy + 1.0, st[2] + 0.18), Z, dl)

    # Gas and flame detection, the fire monitor.
    gd = part("detection", "Gaz ve alev dedektörleri, yangın monitörü",
              "Pentan havadan ağır: gaz dedektörleri yere yakın; direkteki alev dedektörü baskın vanasını tetikler; "
              "elle kullanılan yangın suyu monitörü.", sub=["Yangın"])  # fmt: skip
    for da, db in ((-3.2, -r - 1.6), (3.2, -r - 1.6), (0.0, r + 1.6)):
        p = (a0 + da, gy, b0 + db)
        kit.cylinder(p, (p[0], gy + 0.6, p[2]), 0.03, sides=8, group=gd, **GALVANISED)
        kit.block((p[0], gy + 0.5, p[2]), (0.14, 0.18, 0.1), chamfer=0.01, group=gd, **YELLOW)
    fp = (a0 - length() / 2 - 1.0, gy, b0 + 2.6)
    kit.cylinder(fp, (fp[0], gy + 3.2, fp[2]), 0.04, sides=8, group=gd, **GALVANISED)
    kit.block((fp[0] + 0.08, gy + 3.15, fp[2]), (0.14, 0.14, 0.14), chamfer=0.01, group=gd, **YELLOW)
    kit.cylinder((fp[0] + 0.15, gy + 3.15, fp[2]), (fp[0] + 0.19, gy + 3.15, fp[2]), 0.04, sides=10, group=gd,
                 material="glass")  # fmt: skip
    mp = (a0 + length() / 2 + 3.0, gy, b0 - 3.2)
    kit.cylinder(mp, (mp[0], gy + 1.1, mp[2]), 0.08, sides=12, group=gd, **FIRE)
    kit.cylinder((mp[0], gy + 1.1, mp[2]), (mp[0], gy + 1.25, mp[2]), 0.11, sides=12, group=gd, **FIRE)
    nozzle = np.array([mp[0], gy + 1.3, mp[2]])
    kit.cylinder(nozzle, nozzle + (-X * 0.7 + Y * 0.3 + Z * 0.5) * 0.8, 0.05, radius1=0.03, sides=10, group=gd,
                 **FIRE)  # fmt: skip

    if inside:
        cut = part("shell_cut", "Gövde kesiti", "Kesitte: gövdenin ve başlıkların uzak yarısı.", sub=["Tank"],
                   enclosed=True)  # fmt: skip

        def half_ring(x0, x1, r0, r1, n=24):
            outer = [
                (b0 + r1 * math.cos(t), h + r1 * math.sin(t))
                for t in np.linspace(math.pi / 2, 1.5 * math.pi, n)
            ]
            inner = [
                (b0 + r0 * math.cos(t), h + r0 * math.sin(t))
                for t in np.linspace(1.5 * math.pi, math.pi / 2, n)
            ]
            kit.prism(outer + (inner if r0 > 0 else []), "a", a0 + x0, x1 - x0, group=cut, **WHITE)

        half_ring(-half, half, r - 0.025, r)
        for sgn in (-1, 1):
            for (x0, r0), (x1, r1) in zip(steps, steps[1:], strict=False):
                xa, xb = sorted((sgn * (half + x0), sgn * (half + x1)))
                half_ring(xa, xb, min(r0, r1) - 0.025, max(r0, r1))  # each step closes onto the next
        lq = part("liquid", "Sıvı n-pentan ve daldırma borusu",
                  f"Kesitte: sıvı pentan (%{LEVEL * 100:.0f} dolu, ~{LEVEL * 0.9 * volume():.0f} m³ ~ "
                  f"{LEVEL * 0.9 * volume() * 0.62:.0f} t) ve üstünde doymuş buharı; takviye çıkışının daldırma borusu "
                  "tabana iner, dolum alttan girer.", sub=["Tank"], enclosed=True)  # fmt: skip
        ri = r - 0.03
        lv = -1.0 + 2.0 * LEVEL  # the surface's height as a fraction of the radius
        t0 = math.asin(lv)
        # The far half only, cut with the shell: from the axis's foot round to the surface.
        seg = [(b0, h + lv * ri)]
        seg += [
            (b0 + ri * math.cos(t), h + ri * math.sin(t))
            for t in np.linspace(-math.pi / 2, -math.pi - t0, 20)
        ]
        kit.prism(seg, "a", a0 - half, TANGENT, group=lq, **PENTANE_LIQUID)
        for sgn in (-1, 1):  # the liquid in the heads, stepped
            for (x0, r0), (x1, r1) in zip(steps, steps[1:], strict=False):
                rr = (r0 + r1) / 2 - 0.03
                if rr <= abs(lv) * ri + 0.02:
                    continue
                t1 = math.asin(max(-1.0, min(1.0, lv * ri / rr)))
                sg = [(b0, h + lv * ri)]
                sg += [
                    (b0 + rr * math.cos(t), h + rr * math.sin(t))
                    for t in np.linspace(-math.pi / 2, -math.pi - t1, 14)
                ]
                xa, xb = sorted((sgn * (half + x0), sgn * (half + x1)))
                kit.prism(sg, "a", a0 + xa, xb - xa, group=lq, **PENTANE_LIQUID)
        kit.cylinder(at(MAKEUP_A, r * 0.9), at(MAKEUP_A, -r + 0.15), 0.05, sides=12, group=lq, **ex.STAINLESS)
        kit.cylinder(
            at(MAKEUP_A, -r + 0.15), at(MAKEUP_A, -r + 0.12), 0.12, sides=16, group=lq, **ex.STAINLESS
        )
        _ring(kit, at(half - 0.35, r - 0.2), Y, 0.28, 0.3, 0.3, n=24, group=lq, **WHITE)  # manway neck inside

    ends = {"makeup": tuple(float(v) for v in makeup), "fill": tuple(float(v) for v in fill)}
    return [kit], ends


def unloading(make: Maker, at_, eq: str, name: str) -> tuple[list[Kit], tuple]:
    """The truck unloading point at `at_` (a, slab top, b): a 4 in dry-break coupling on its
    stand facing the truck lane (-b), valves, an earthing reel and an emergency stop; returns its
    outlet (a, h, b) towards +b, 0.5 m up."""
    a, gy, b = (float(v) for v in at_)
    kit = make(name)
    ex.materials(kit.g)
    part = Parts(kit, eq, eq, ["n-Pentan deposu", name])
    up = part("station", "Tanker boşaltma noktası",
              "Tanker hortumu 4\" kuru kaplinle bağlanır; küresel vana ve çek valf; tanker önce topraklama "
              "makarasıyla topraklanır; acil durdurma butonu. Yılda yaklaşık bir dolum.", sub=["Dolum"])  # fmt: skip
    kit.block((a, gy + 0.075, b - 0.6), (3.0, 0.15, 2.4), chamfer=0.01, group=up, **ex.CONCRETE)
    for da in (-1.2, 1.2):  # bollards
        kit.cylinder(
            (a + da, gy + 0.15, b - 1.6), (a + da, gy + 1.0, b - 1.6), 0.08, sides=12, group=up, **YELLOW
        )
    cp = np.array([a, gy + 1.0, b - 0.35])
    _pipe(kit, [cp, (a, gy + 1.0, b), (a, gy + 0.5, b), (a, gy + 0.5, b + 0.3)], 0.06, ex.STAINLESS, up)
    _flange(kit, cp, -Z, 0.05, 0.12, 0.05, 8, up, ex.STAINLESS)
    kit.cylinder(cp, cp - Z * 0.15, 0.08, sides=16, group=up, **ex.MACHINED)  # dry-break coupling
    kit.cylinder(cp - Z * 0.15, cp - Z * 0.18, 0.1, sides=16, group=up, **RED)  # dust cap
    ex._valve(kit, (a, gy + 0.75, b), Y, 0.06, up)
    kit.cylinder(
        (a, gy + 0.15, b + 0.1), (a, gy + 1.2, b + 0.1), 0.05, sides=8, group=up, **GALVANISED
    )  # stand
    kit.block((a, gy + 1.0, b + 0.1), (0.25, 0.08, 0.25), chamfer=0.005, group=up, **GALVANISED)
    er = (a + 0.9, gy, b - 0.2)
    kit.cylinder(er, (er[0], gy + 1.3, er[2]), 0.04, sides=8, group=up, **GALVANISED)
    kit.cylinder(
        (er[0] - 0.12, gy + 1.0, er[2]), (er[0] + 0.12, gy + 1.0, er[2]), 0.2, sides=20, group=up, **YELLOW
    )
    kit.block((er[0], gy + 1.35, er[2]), (0.2, 0.25, 0.12), chamfer=0.01, group=up, **YELLOW)
    es = (a - 0.9, gy, b - 0.2)
    kit.cylinder(es, (es[0], gy + 1.3, es[2]), 0.04, sides=8, group=up, **GALVANISED)
    kit.block((es[0], gy + 1.25, es[2]), (0.16, 0.2, 0.1), chamfer=0.01, group=up, **YELLOW)
    kit.cylinder(
        (es[0], gy + 1.25, es[2] - 0.05), (es[0], gy + 1.25, es[2] - 0.09), 0.04, sides=12, group=up, **RED
    )
    _studs(kit, cp - Z * 0.02, -Z, 0.09, 6, r=0.012, length=0.03, group=up)
    return [kit], (a, gy + 0.5, b + 0.3)


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """The store and its unloading point on a slab; the shell opened onto the liquid."""
    g = Gltf("yont.io plants JES n-pentane store")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    slab = make("Zemin")
    slab.block((0.0, -0.1, -2.0), (24.0, 0.2, 20.0), "slab", chamfer=0.02)
    slab.emit()
    kits, ends = tank(make, (0.0, 0.0, 0.0), "pentane-tank", True, "n-Pentan tankı")
    u_kits, out = unloading(make, (FILL_A, 0.0, FILL_POINT_B), "fill-point", "Dolum noktası")
    lines = make("Dolum hattı")
    part = Parts(lines, "fill-point", "fill-line", ["n-Pentan deposu", "Dolum hattı"])
    ln = part(
        "line", "Dolum hattı", 'Boşaltma noktasından tankın altındaki dolum nozuluna 4" hat.', sub=["Dolum"]
    )
    f = ends["fill"]
    _pipe(lines, [out, (out[0], out[1], f[2]), f], 0.06, ex.STAINLESS, ln)
    for kt in [*kits, *u_kits, lines]:
        kt.emit()
    h = axis_height()
    viewpoints = {
        "overview": {"at": [9.0, 7.5, -11.0], "look": [0.0, 1.8, -1.0]},
        "top": {"at": [-4.5, h + 4.2, -3.5], "look": [-1.2, h + 1.6, 0.0]},
        "inside": {"at": [1.5, h + 0.6, 6.5], "look": [0.0, h - 0.6, 0.0]},
        "unloading": {"at": [4.5, 2.4, -9.5], "look": [FILL_A, 0.8, FILL_POINT_B]},
        "fire": {"at": [-9.0, 4.5, -6.5], "look": [-5.0, 1.8, -1.5]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "pentane",
        "title": "n-Pentan deposu",
        "revision": "jes-pentane-r1",
        "datum": 0.0,
        "axes": "metres; slab at y = 0; x along the vessel's axis, z across (the unloading point at -z)",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Depo",
            "top": "Üst vanalar",
            "inside": "İçi",
            "unloading": "Dolum noktası",
            "fire": "Yangın",
        },  # fmt: skip
        "names": {"pentane-tank": "n-Pentan tankı", "fill-point": "Dolum noktası"},
        "labels": [
            {
                "text": "n-Pentan tankı",
                "at": [0.0, h + DIAMETER / 2 + 2.0, 0.0],
                "equipmentId": "pentane-tank",
            },
            {"text": "Dolum noktası", "at": [FILL_A, 2.2, FILL_POINT_B], "equipmentId": "fill-point"},
        ],  # fmt: skip
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.3,
            "maxDistance": 50.0,
            "near": 0.02,
            "box": [-18.0, -1.0, -18.0, 18.0, 16.0, 16.0],
            "targetBox": [-8.0, 0.0, -9.0, 8.0, 7.0, 5.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-10.0, -1.0, -10.0, 10.0, 9.0, 7.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the n-pentane store scene: python -m plants.jes.pentane --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-pentane.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

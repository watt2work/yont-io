"""The JES air-cooled condensers: one bank per ORC level, as the site's condensers and as a
scene of their own (`<site>-condensers.glb`, bank II with everything inside).

Bank frame (the site's plant frame): `a` along the bank (bays in a row), `b` across it from
the bank's -b edge, y absolute. Two rows of bays stand back to back: the pentane vapour comes
in along the middle, the tubes slope down from there to the outer edges, the condensate leaves
along the edges.

Reference card (3D standard, part 4)
- Ormat air-cooled condensers (US 10871329, wind vanes; Ormat, "Mitigation of wind effect on
  air cooled condenser performance", Don A. Campbell): induced draft, fans on a deck over the
  bundles; a bay 60 x 26 ft (18.3 x 7.9 m) with three finned bundles and usually three 16 ft
  (4.9 m) fans in a line along the tubes; units of 7-8 up to 20-24 bays in a row. Don A.
  Campbell: 46 bays, 138 fans, 80-88 m3/s and 9.5-10.2 kW per fan. Upper Mahiao (n-pentane):
  9 and 7 bays of three fans per unit.
- Ormat's condenser patent (US 11473452): straight tubes from an inlet header to an outlet
  header, sloped down towards the outlet (3-20 deg, preferably 6), condensate by gravity to
  the feed pumps; support height 5.5-12 m.
- Turkish ORC plants: the vendors set the condenser rows back to back to shorten the vapour
  duct (Argün, EMO, on ORC plants in Turkey).
- Fan count from the state table (Şimşek & Güngör Çelik 2025, Case I): level I 4270 kg/s of
  air (33.5 -> 42 °C, 3810 m3/s at the fans), level II 3202 kg/s (2850 m3/s); at ~80 m3/s per
  fan that is 48 and 36 fans: 8 and 6 bays of two back-to-back rows. The fitted fan power
  (calibration FAN_KW_TOTAL, 628 kW) gives 7.5 kW per fan at full speed, in line with Don A.
  Campbell.
- ASSUMPTION (not public for Mis-1): the bank layout and every height; 1 in carbon-steel tubes
  with 57 mm aluminium fins, 3 rows at 63.5 mm (that is ~11 W/m2 K on the finned area for the
  state table's duty); box headers with plugs; one vapour header per row under the inlet
  headers, split at the duct; belt-driven fans with the motor under the hub; six blades;
  galvanised steel; walkways on the fan deck and a caged ladder.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the tubes (open to the air below and above) are drawn one for
  many in the scene and as finned slabs on the site; the fans are nodes of their own that turn
  with `fan_speed`.
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import ALUMINIUM, GALVANISED, paint, railing
from ..res.nacelle import NO_GROUND, Inside, Parts, _ring, _studs
from .layout import Condenser
from .machine import DARK, Maker, X, Y, Z, _pipe, _style, _transmitter, materials

FIN_R = 0.0286  # m, 57 mm fins on 1 in tubes
TUBE_PITCH = 0.0635
TUBE_ROWS = 3
DRAWN = 12  # tubes drawn per row and bundle
BUNDLES_PER_BAY = 3
FAN_RPM_PER_PERCENT = 2.4  # a 4.9 m fan turns ~240 rpm at full speed (tip ~60 m/s; ASSUMPTION)
FAN_VISUAL = 0.15  # shown slower than real, against strobing
Q_UP_FROM_X = [0.0, 0.0, math.sin(math.pi / 4), math.cos(math.pi / 4)]  # local x -> world y

FINS = _style((0.62, 0.63, 0.62), 0.6, 0.55)  # aluminium fins seen edge-on
FRAME = dict(GALVANISED)
SHEET = dict(surface="sheet", tint=paint((0.62, 0.63, 0.63)), rough=0.6)
HEADER = _style((0.45, 0.47, 0.48), 0.4, 0.55)
VAPOUR = dict(ALUMINIUM)  # insulated vapour headers (aluminium cladding)
CONDENSATE = _style((0.55, 0.47, 0.12), 0.1, 0.55)  # pentane liquid (as the site's lines)
MOTOR = _style((0.17, 0.26, 0.20), 0.3, 0.5)
FAN = _style((0.70, 0.71, 0.70), 0.2, 0.45)
CONCRETE = dict(surface="formed_concrete")


def tube_y(cond: Condenser, s: float) -> float:
    """Height over the slab of the tube centre line `s` m out from the bank's middle (0 at the
    inlet header, cond.tube at the outlet)."""
    return cond.inlet_height - s * math.tan(math.radians(cond.slope))


def fan_meshes(g: Gltf, diameter: float) -> list[tuple[str, int]]:
    """One fan (hub, six blades, seal disc) with its axis on local x, built once and shared."""
    kit = Kit(g, "Fan", (0.0, 0.0), 0.0, -1.0e4)
    kit.cylinder((-0.20, 0, 0), (0.20, 0, 0), 0.32, sides=20, **FAN)
    kit.cylinder((0.20, 0, 0), (0.32, 0, 0), 0.32, radius1=0.12, sides=20, **FAN)
    kit.cylinder((-0.05, 0, 0), (0.0, 0, 0), 0.62, sides=24, **FAN)  # seal disc
    radius = diameter / 2 - 0.05
    for k in range(6):
        t = 2 * math.pi * k / 6
        radial = np.array([0.0, math.cos(t), math.sin(t)])
        tangent = np.array([0.0, -math.sin(t), math.cos(t)])
        pitch = math.radians(16.0)
        across = math.cos(pitch) * tangent + math.sin(pitch) * X
        mid = radial * (0.3 + radius) / 2
        rot = np.stack([radial, np.cross(across, radial), across], axis=1)
        kit.block(mid, (radius - 0.3, 0.035, 0.36), rot=rot, chamfer=0.008, **FAN)
    return [(label, mesh) for label, mesh, _ in kit.meshes()]


def _sloped(kit, a0, a1, b0, b1, y0, y1, thick, group, style, h0=0.0) -> None:
    """A slab from (a0..a1) whose b runs b0 -> b1 while its middle falls y0 -> y1."""
    run = np.array([0.0, y1 - y0, b1 - b0])
    length = float(np.linalg.norm(run))
    u = run / length
    n = np.cross(X, u)
    if n[1] < 0:
        n = -n
    rot = np.stack([X, n, u], axis=1)
    centre = np.array([(a0 + a1) / 2, (y0 + y1) / 2, (b0 + b1) / 2]) + n * h0
    kit.block(centre, (a1 - a0, thick, length), rot=rot, chamfer=0.0, group=group, **style)


def bank(make: Maker, base, cond: Condenser, n: int, inside: bool, ladder: int = -1, reach: float = 1.5,
         drain_bay: int = 0, duct_r: float = 0.6):  # fmt: skip
    """Condenser bank `n` from `base` (its -a, -b corner on the slab). Returns its kits, its
    process ports (vapour inlet at the -a end, condensate drain on the -b edge, both (a, h, b))
    and the fan hubs (a, h, b)."""
    a0, gy, b0 = (float(v) for v in base)
    eq = f"condenser-{n}"
    roman = "I" if n == 1 else "II"
    kit = make(f"Hava soğutmalı kondenser {n}")
    materials(kit.g)  # machined studs and transmitters
    part = Parts(kit, eq, eq, [f"Kondenser {roman}"])
    L, W, bay, tube = cond.length, cond.width, cond.bay, cond.tube
    mid = b0 + W / 2
    deck = gy + cond.deck
    yh = gy + cond.header_height
    y_in, y_out = gy + tube_y(cond, 0.35), gy + tube_y(cond, tube - 0.35)

    def bb(side: int, s: float) -> float:  # b at distance s out from the middle, row `side` (-1 / +1)
        return mid + side * s

    # Structure: columns on the outer edges and the middle line at every bay line, bracing.
    st = part("structure", "Taşıyıcı çelik yapı",
              f"Galvanizli çelik kolonlar ve çaprazlar; {cond.bays} bölme x 2 sırt sırta sıra, bölme {bay:.1f} m. "
              "Boru demetleri ortadan kenarlara eğimli kirişlere oturur.", sub=["Yapı"])  # fmt: skip
    style = dict(FRAME, group=st)
    lines = [b0, mid, b0 + W]
    for i in range(cond.bays + 1):
        a = a0 + i * bay
        for b in lines:
            kit.block((a, gy + 0.25, b), (1.0, 0.5, 1.0), chamfer=0.03, group=st, **CONCRETE)
            kit.block((a, (gy + 0.5 + deck) / 2, b), (0.35, deck - gy - 0.5, 0.35), chamfer=0.005, **style)
        for side in (-1, 1):  # sloped bundle beams, middle to edge
            kit.beam((a, y_in - 0.42, mid), (a, y_out - 0.42, bb(side, tube)), 0.25, 0.4, **style)
        kit.block((a, deck - 0.25, mid), (0.3, 0.5, W), chamfer=0.005, **style)  # deck girder across
    for b in lines:
        kit.block((a0 + L / 2, deck - 0.25, b), (L, 0.5, 0.3), chamfer=0.005, **style)
    for i in range(cond.bays):
        if i % 2:
            continue
        for b in (b0, b0 + W):
            p, q = a0 + i * bay, a0 + (i + 1) * bay
            kit.beam((p, gy + 0.6, b), (q, y_out - 0.9, b), 0.16, 0.16, **style)
            kit.beam((q, gy + 0.6, b), (p, y_out - 0.9, b), 0.16, 0.16, **style)
    for a in (a0, a0 + L):
        for side in (-1, 1):
            kit.beam((a, gy + 0.6, mid), (a, y_out - 0.9, bb(side, tube)), 0.16, 0.16, **style)

    # Bundles: three per bay and row, sloped; frames, fins (and inside, the tubes).
    bu = part("bundles", "Kanatlı boru demetleri",
              f"Bölme başına {BUNDLES_PER_BAY} demet x 2 sıra; 1 in boru, 57 mm alüminyum kanat, {TUBE_ROWS} sıra. Borular "
              f"ortadaki giriş başlığından kenardaki çıkış başlığına {cond.slope:.0f}° eğimle iner; pentan içeride yoğuşur.",
              sub=["Boru demetleri"], explode=(0.0, 1.2, 0.0))  # fmt: skip
    tubes = None
    if inside:
        tubes = part("tubes", "Borular",
                     f"Her sırada {int(bay / BUNDLES_PER_BAY / TUBE_PITCH)} boru; görünen her boru birkaçını temsil eder.",
                     sub=["Boru demetleri"], explode=(0.0, 1.2, 0.0))  # fmt: skip
    width = bay / BUNDLES_PER_BAY - 0.08
    depth = (TUBE_ROWS - 1) * 0.055 + 2 * FIN_R + 0.06
    for i in range(cond.bays):
        for k in range(BUNDLES_PER_BAY):
            ca = a0 + i * bay + (k + 0.5) * (bay / BUNDLES_PER_BAY)
            for side in (-1, 1):
                p0, p1 = bb(side, 0.35), bb(side, tube - 0.35)
                if inside:
                    for r_ in range(TUBE_ROWS):
                        for t in range(DRAWN):
                            da = (t + 0.5 + 0.5 * (r_ % 2)) / (DRAWN + 0.5) * width - width / 2
                            dy = (r_ - (TUBE_ROWS - 1) / 2) * 0.055
                            kit.cylinder((ca + da, y_in + dy, p0), (ca + da, y_out + dy, p1), FIN_R, sides=6, caps=False,
                                         group=tubes, **FINS)  # fmt: skip
                else:
                    _sloped(kit, ca - width / 2, ca + width / 2, p0, p1, y_in, y_out, depth, bu, FINS)
                for e in (-1, 1):  # side frames
                    _sloped(kit, ca + e * width / 2 - 0.02, ca + e * width / 2 + 0.02, p0, p1, y_in, y_out,
                            depth + 0.12, bu, FRAME)  # fmt: skip

    # Headers: the inlet box headers along the middle, the outlet headers along the edges.
    hd = part("headers", "Başlıklar",
              "Ortada buhar giriş, kenarda yoğuşma çıkış kutu başlıkları; dış yüzlerindeki tapalar her borunun "
              "temizlik ağzıdır.", sub=["Başlıklar"])  # fmt: skip
    for i in range(cond.bays):
        for k in range(BUNDLES_PER_BAY):
            ca = a0 + i * bay + (k + 0.5) * (bay / BUNDLES_PER_BAY)
            for side in (-1, 1):
                for s, y in ((0.2, y_in), (tube - 0.2, y_out)):
                    kit.block(
                        (ca, y, bb(side, s)), (width, depth + 0.24, 0.3), chamfer=0.01, group=hd, **HEADER
                    )
                    if inside:
                        face = bb(side, s + 0.15 if s > 1 else s - 0.15)
                        out = Z * side * (1 if s > 1 else -1)
                        for t in range(0, DRAWN, 2):
                            da = (t + 0.5) / DRAWN * width - width / 2
                            for r_ in range(TUBE_ROWS):
                                _studs(kit, np.array([ca + da, y + (r_ - 1) * 0.055, face]), out, 0.0, 1, r=0.012,
                                       length=0.02, group=hd)  # fmt: skip

    # Vapour: the duct splits at the -a end into a header under each row's inlet headers.
    vp = part("vapour", "Buhar kolektörleri",
              "Türbin egzoz kanalı bankanın başında ikiye ayrılır; her sıranın giriş başlıkları altındaki "
              "kolektörden demet başına bir branşmanla beslenir. Alüminyum kaplı yalıtım.",
              sub=["Buhar kolektörleri"], explode=(0.0, -1.0, 0.0))  # fmt: skip
    hr = duct_r * 0.85
    inlet = (a0 - reach, yh, mid)
    split = a0 - 0.6
    for side in (-1, 1):
        hb = bb(side, 1.1)
        _pipe(kit, [inlet, (split, yh, mid), (split, yh, hb), (a0 + L - 0.4, yh, hb)], hr, VAPOUR, vp)
        kit.cylinder(
            (a0 + L - 0.4, yh, hb), (a0 + L - 0.3, yh, hb), hr + 0.05, sides=24, group=vp, **HEADER
        )  # end cap
        for i in range(cond.bays):
            for k in range(BUNDLES_PER_BAY):
                ca = a0 + i * bay + (k + 0.5) * (bay / BUNDLES_PER_BAY)
                _pipe(
                    kit,
                    [(ca, yh + hr * 0.6, hb), (ca, y_in - depth / 2 - 0.1, bb(side, 0.2))],
                    0.16,
                    VAPOUR,
                    vp,
                )
        for i in range(1, cond.bays):  # supports on the middle columns' cross beams
            a = a0 + i * bay
            kit.beam(
                (a, yh - hr - 0.05, mid - 1.6), (a, yh - hr - 0.05, mid + 1.6), 0.2, 0.2, **FRAME, group=vp
            )
    _transmitter(kit, (split + 0.5, yh + hr, mid), Y, vp)

    # Condensate: a collector under each edge's outlet headers; the +b one crosses under the
    # bundles at the drain bay to the -b edge, where the drain leaves towards the tank.
    cd = part("condensate", "Kondensat toplama",
              "Çıkış başlıklarından gelen sıvı pentan kenar kolektörlerinde toplanır ve drenaj bölmesinden "
              "kondensat tankına iner.", sub=["Kondensat"])  # fmt: skip
    yc = y_out - depth / 2 - 0.45
    da_ = a0 + (drain_bay + 0.5) * bay
    for side in (-1, 1):
        eb = bb(side, tube - 0.2)
        _pipe(kit, [(a0 + 0.3, yc + 0.08, eb), (a0 + L - 0.3, yc, eb)], 0.1, CONDENSATE, cd)
        for i in range(cond.bays):
            for k in range(BUNDLES_PER_BAY):
                ca = a0 + i * bay + (k + 0.5) * (bay / BUNDLES_PER_BAY)
                kit.cylinder(
                    (ca, y_out - depth / 2 - 0.12, eb), (ca, yc, eb), 0.05, sides=8, group=cd, **CONDENSATE
                )
    yd = yc - 0.5
    _pipe(kit, [(da_, yc, bb(1, tube - 0.2)), (da_, yd, bb(1, tube - 0.2)), (da_, yd, bb(-1, tube - 0.2))], 0.1,
          CONDENSATE, cd)  # fmt: skip
    drain = (da_, yd, b0 + 0.45)
    _pipe(kit, [(da_, yc, bb(-1, tube - 0.2)), (da_, yd, bb(-1, tube - 0.2)), drain], 0.12, CONDENSATE, cd)

    # Plenum: outer walls from the outlet headers up to the deck, end walls following the slope.
    pl = part("plenum", "Plenum", "Demetlerle fan güvertesi arasındaki saç muhafaza: fanlar havayı demetlerden "
              "yukarı çeker (emişli çekiş).", sub=["Plenum"], shell=True)  # fmt: skip
    top_out = y_out + depth / 2 + 0.12
    for side in (-1, 1):
        b = bb(side, tube + 0.05)
        kit.block(
            (a0 + L / 2, (top_out + deck) / 2, b), (L, deck - top_out, 0.06), chamfer=0.0, group=pl, **SHEET
        )
    top_in = y_in + depth / 2 + 0.12
    for a in (a0 - 0.03, a0 + L + 0.03):
        profile = [(bb(-1, tube + 0.05), top_out), (mid, top_in), (bb(1, tube + 0.05), top_out),
                   (bb(1, tube + 0.05), deck), (bb(-1, tube + 0.05), deck)]  # fmt: skip
        kit.prism(profile, "a", a - 0.03, 0.06, group=pl, **SHEET)

    # Fan deck: plates round the fan rings, the rings with inlet bells, the drives under the hubs.
    fd = part("deck", "Fan güvertesi ve halkaları",
              f"Bölme başına 3 x 2 fan, Ø{cond.fan_diameter:.1f} m; halka ve emiş ağzı havayı fana yönlendirir.",
              sub=["Fanlar"])  # fmt: skip
    dr = part("drives", "Fan tahrikleri",
              "Göbeğin altında köprü kirişine asılı motor ve kayış tahriki, değişken hızlı sürücüyle (VARSAYIM); "
              "yatak gövdesi fan milini taşır.", sub=["Fanlar"], explode=(0.0, -1.5, 0.0))  # fmt: skip
    r = cond.fan_diameter / 2
    cell_b = tube / cond.fans_per_bay
    fans = []
    for i in range(cond.bays):
        ca = a0 + (i + 0.5) * bay
        for side in (-1, 1):
            for j in range(cond.fans_per_bay):
                cb = bb(side, (j + 0.5) * cell_b)
                half_a, half_b = bay / 2, cell_b / 2
                for q in range(4):  # four plates round the ring, each a quarter of the cell less the hole
                    t0, t1 = q * math.pi / 2, (q + 1) * math.pi / 2
                    tm = (t0 + t1) / 2
                    edge = [
                        (ca + round(math.cos(t), 9) * half_a, cb + round(math.sin(t), 9) * half_b)
                        for t in (t0, t1)
                    ]
                    corner = (
                        ca + math.copysign(half_a, math.cos(tm)),
                        cb + math.copysign(half_b, math.sin(tm)),
                    )
                    arc = [
                        (ca + (r + 0.1) * math.cos(t), cb + (r + 0.1) * math.sin(t))
                        for t in np.linspace(t1, t0, 9)
                    ]
                    kit.prism([edge[0], corner, edge[1], *arc], "h", deck, 0.08, group=fd, **SHEET)
                kit.cylinder(
                    (ca, deck, cb), (ca, deck + 1.1, cb), r + 0.1, sides=40, caps=False, group=fd, **SHEET
                )
                _ring(kit, (ca, deck + 1.1, cb), Y, r + 0.08, r + 0.16, 0.06, n=40, group=fd, **FRAME)
                kit.cylinder(
                    (ca, deck - 0.3, cb),
                    (ca, deck, cb),
                    r + 0.45,
                    radius1=r + 0.1,
                    sides=40,
                    caps=False,
                    group=fd,
                    **SHEET,
                )  # fmt: skip  inlet bell
                hub = deck + 0.55
                kit.beam(
                    (ca - r - 0.1, deck - 0.45, cb),
                    (ca + r + 0.1, deck - 0.45, cb),
                    0.25,
                    0.3,
                    **FRAME,
                    group=dr,
                )
                kit.cylinder(
                    (ca, deck - 0.3, cb), (ca, hub - 0.25, cb), 0.12, sides=12, group=dr, **DARK
                )  # bearing housing
                kit.cylinder((ca + 0.55, deck - 1.25, cb), (ca + 0.55, deck - 0.6, cb), 0.24, sides=16, group=dr,
                             **MOTOR)  # fmt: skip
                kit.block(
                    (ca + 0.27, deck - 0.5, cb), (0.85, 0.12, 0.4), chamfer=0.02, group=dr, **MOTOR
                )  # belt guard
                fans.append((ca, hub, cb))
    # Walkways on the deck: along the middle and both edges, a caged ladder at one end.
    pf = part("platform", "Yürüme yolları", "Fan güvertesinde ortada ve kenarlarda yürüme yolları, korkuluklar ve "
              "bankanın ucunda kafesli merdiven.", sub=["Platform"])  # fmt: skip
    walk = dict(FRAME, group=pf)
    for b in (mid, b0 + 0.6, b0 + W - 0.6):
        kit.block((a0 + L / 2, deck + 0.1, b), (L, 0.05, 1.0), chamfer=0.0, **walk)
    for b in (b0, b0 + W):
        railing(kit, [(a0, deck + 0.12, b), (a0 + L, deck + 0.12, b)], style=walk)
    lx = a0 - 0.6 if ladder < 0 else a0 + L + 0.6
    out = -1 if ladder < 0 else 1
    lb = b0 + 1.2
    for db in (-0.22, 0.22):
        kit.cylinder((lx, gy, lb + db), (lx, deck + 1.2, lb + db), 0.025, sides=6, **walk)
    for k in range(int((deck - gy) / 0.3)):
        h = gy + 0.3 * (k + 1)
        kit.cylinder((lx, h, lb - 0.22), (lx, h, lb + 0.22), 0.014, sides=5, **walk)
    for k in range(int((deck - gy - 2.3) / 0.9) + 1):
        _ring(
            kit, (lx + out * 0.38, gy + 2.3 + 0.9 * k, lb), Y, 0.34, 0.36, 0.05, n=14, group=pf, **GALVANISED
        )
    kit.block((lx - out * 0.3, deck + 0.1, lb), (0.6, 0.05, 1.0), chamfer=0.0, **walk)

    kit.extras[""]["layout"] = {"bays": cond.bays, "fans": cond.fans, "fan_diameter": cond.fan_diameter}
    ports = {"inlet": tuple(float(v) for v in inlet), "drain": tuple(float(v) for v in drain)}
    return [kit], ports, fans


def place_fans(g: Gltf, fan: list, eq: str, hubs, world, rpm_per_percent=FAN_RPM_PER_PERCENT) -> None:
    """A node per fan at its hub (axis up), turning with the bank's fan speed."""
    for k, (a, h, b) in enumerate(hubs, start=1):
        x, y, z = world(a, h, b)
        mount = g.node(
            f"{eq} fan {k}", translation=(x, y, z), rotation=Q_UP_FROM_X, extras={"equipmentId": eq}
        )
        spin = g.node(f"{eq} fan {k} rotor", parent=mount, extras={
            "equipmentId": eq, "part": f"Fan {k}", "id": f"{eq}/fan-{k}", "assembly": eq,
            "path": [f"Kondenser {'I' if eq.endswith('1') else 'II'}", "Fanlar", f"Fan {k}"],
            "info": "Altı kanatlı eksenel fan; hızı yoğuşma basıncını tutan sürücüden gelir.", "explode": [0.0, 1.5, 0.0],
            "bind": {"signal": "fan_speed", "effect": "rotor", "ratio": rpm_per_percent, "visual": FAN_VISUAL}})  # fmt: skip
        for label, mesh in fan:
            g.node(label, mesh, extras={"equipmentId": eq, "part": f"Fan {k}"}, parent=spin)


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """Bank II on its slab with everything inside drawn; the fans turn with `fan_speed`."""
    from .layout import layout

    g = Gltf("yont.io plants JES air-cooled condenser")
    materials(g)
    lay = layout()
    cond = lay.condensers[1]

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    base = (-cond.length / 2, 0.0, -cond.width / 2)
    slab = make("Döşeme")
    slab.block((0.0, -0.15, 0.0), (cond.length + 10.0, 0.3, cond.width + 10.0), chamfer=0.02, **CONCRETE)
    slab.emit()
    kits, ports, hubs = bank(
        make, base, cond, 2, inside=True, ladder=-1, drain_bay=lay.drain_cells[1], duct_r=0.5
    )
    for kit in kits:
        kit.emit()
    place_fans(g, fan_meshes(g, cond.fan_diameter), "condenser-2", hubs, lambda a, h, b: (a, h, b))
    deck = cond.deck
    L, W = cond.length, cond.width
    viewpoints = {
        "overview": {"at": [L * 0.75, deck + 18.0, W * 1.1], "look": [0.0, deck * 0.6, 0.0]},
        "deck": {"at": [-L / 2 + 6.0, deck + 4.0, 4.0], "look": [-L / 2 + 14.0, deck, -2.0]},
        # The viewer keeps the camera over its target: the low views look level, not up.
        "under": {"at": [-L / 2 + 6.7, 5.2, -W / 2 + 9.3], "look": [-L / 2 + 14.7, 4.6, -W / 2 + 15.3]},
        "inlet": {"at": [-L / 2 - 12.0, cond.header_height + 1.7, -8.0], "look": [-L / 2, cond.header_height, 0.0]},
        "headers": {"at": [-L / 2 - 1.8, 6.2, -W / 2 - 3.2], "look": [-L / 2 + 4.7, 6.0, -W / 2 + 1.8]},
    }  # fmt: skip
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "condensers",
        "title": "Hava soğutmalı kondenser II",
        "revision": "jes-condensers-r1",
        "datum": 0.0,
        "axes": "metres; slab top at y = 0; x along the bank, z across; the vapour comes in at -x",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Kondenser II",
            "deck": "Fan güvertesi",
            "under": "Demetlerin altı",
            "inlet": "Buhar girişi",
            "headers": "Çıkış başlıkları",
        },  # fmt: skip
        "names": {"condenser-2": "Kondenser II"},
        "labels": [
            {"text": "Kondenser II", "at": [0.0, deck + 3.0, 0.0], "equipmentId": "condenser-2"},
            {"text": "Buhar girişi", "at": list(ports["inlet"]), "equipmentId": "condenser-2"},
            {"text": "Kondensat çıkışı", "at": list(ports["drain"]), "equipmentId": "condenser-2"},
        ],  # fmt: skip
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.8,
            "maxDistance": 140.0,
            "near": 0.05,
            "box": [-L / 2 - 30, -0.5, -W / 2 - 30, L / 2 + 30, 45.0, W / 2 + 30],
            "targetBox": [-L / 2, -0.3, -W / 2, L / 2, deck + 2.0, W / 2],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.45,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.5],
            "shadowBox": [-L / 2 - 2, -0.4, -W / 2 - 2, L / 2 + 2, deck + 2.0, W / 2 + 2],
        },  # fmt: skip
        "layout": {
            "bays": cond.bays,
            "fans": cond.fans,
            "fan_diameter": cond.fan_diameter,
            "slope": cond.slope,
        },
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the condenser scene: python -m plants.jes.condensers --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-condensers.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""The JES steelwork: the pipe rack that carries the working-fluid lines and the cable trays from
the exchanger row to the power block, and the canopy (weather shield) over the turbine-generator
with its overhead maintenance crane; in the site and as a scene of their own
(`<site>-steelwork.glb`).

Plant frame: (a, h, b), y absolute, the slab at `ground`.

Reference card (3D standard, part 4)
- Canopy: binary plants keep the turbine-generator "under a weather shield", the electrical
  equipment in a building (ESMAP / Iceida binary overview); the OEC turbines and generator are
  lifted out for overhaul, so the shield carries an overhead travelling crane over the set.
- Rack: single-level bents with a cable tray tier below the pipes; longitudinal struts tie the
  bents and vertical bracing in anchor bays carries the pipes' longitudinal anchor and friction
  loads (PIP STC01015; 20 psf a tray level); pipes guided on the bents.
- ASSUMPTION (not public for Mis-1): rolled I-sections (HEB300 rack columns and beams, HEB400 and
  IPE500 portal frames); 8 m rack bays, anchor bays as set by the layout; two 600 mm ladder trays;
  the canopy's six portal frames 6 m apart, 0.8 m ridge rise, trapezoidal sheeting on purlins,
  open sides; a 20 t double-girder crane on brackets, its hook clear of the set.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info`; the roof sheeting is a shell (opened in the scene).
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import GALVANISED, paint
from ..res.nacelle import NO_GROUND, Inside, Parts
from . import exchangers as ex
from .machine import DARK, GUARD, MOTOR, Maker, X, Y, Z, _style

STEEL = dict(surface="paint", tint=paint((0.30, 0.32, 0.34)), rough=0.7)  # as the site's steel
ROOF = dict(surface="sheet", tint=paint((0.50, 0.52, 0.52)), rough=0.6)
CABLE = _style((0.04, 0.04, 0.045), 0.0, 0.7)
LAMP = _style((0.85, 0.85, 0.80), 0.1, 0.3)

BAY = 8.0  # m, rack bent spacing
RACK_W = 3.0  # m, between the column centres
RACK_BEAM = 0.35  # m, depth of the pipe-level beam (its top is the rack top)
TRAY_DROP = 1.6  # m, the tray tier below the pipe level
TRAYS = (-0.65, 0.65)  # m, tray centres across the rack
TRAY_W = 0.6

EAVE, RIDGE = 10.0, 10.8  # m above the slab, rafter centre line at the columns and at the ridge
RAFTER = 0.6  # m, rafter depth
RUNWAY = 7.6  # m, runway girder centre (the crab clears the rafters at the eaves)
RUNWAY_D = 0.5  # m, runway girder depth
RAIL = RUNWAY + RUNWAY_D / 2 + 0.1  # m, the rail head
RUNWAY_IN = 0.55  # m, runway inboard of the column line, on brackets
FRAMES = 6
HOOK = 0.5  # m, the parked hook block's foot above the rail (its lowest point 0.45 below)
CRAB_TOP = 1.6  # m, the crab's top above the rail


def _ibeam(kit, p0, p1, depth, width, up, group, style=STEEL, tf=None):
    """A rolled I-section from p0 to p1: web along `up` (depth), flanges across it (width)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    u = np.asarray(up, float) / np.linalg.norm(up)
    tf = tf or max(0.015, depth * 0.06)
    kit.beam(p0, p1, max(0.01, depth * 0.035), depth - 2 * tf, up=tuple(u), group=group, chamfer=0.0, **style)
    for s in (-1, 1):
        o = u * s * (depth / 2 - tf / 2)
        kit.beam(p0 + o, p1 + o, width, tf, up=tuple(u), group=group, chamfer=0.0, **style)


def _rod(kit, p0, p1, r, group, style=STEEL):
    kit.cylinder(np.asarray(p0, float), np.asarray(p1, float), r, sides=8, group=group, **style)


def _base(kit, at, ground, size, group):
    """Pedestal, base plate and four anchor nuts under a column at `at` (a, b)."""
    a, b = at
    kit.block(
        (a, ground + 0.2, b), (size + 0.4, 0.4, size + 0.4), "formed_concrete", chamfer=0.02, group=group
    )
    kit.block((a, ground + 0.415, b), (size + 0.1, 0.03, size + 0.1), chamfer=0.0, group=group, **STEEL)
    for da in (-1, 1):
        for db in (-1, 1):
            p = np.array([a + da * size * 0.42, ground + 0.43, b + db * size * 0.42])
            kit.cylinder(p, p + Y * 0.06, 0.025, sides=6, group=group, **ex.MACHINED)


def bents(span) -> list[float]:
    return [float(a) for a in np.arange(span[0], span[1] + 0.1, BAY)]


def rack(
    make: Maker, span, b0: float, ground: float, height: float, anchors=(), name="Boru rafı"
) -> list[Kit]:
    """The pipe rack along a over `span` at b0: the pipe-level beam centre `height` above the slab
    (its top at `height + RACK_BEAM / 2`), the tray tier below; `anchors` = indices of braced bays."""
    kit = make(name)
    ex.materials(kit.g)
    part = Parts(kit, "pipe-rack", "pipe-rack", ["Boru rafı ve sundurma", "Boru rafı"])
    fn = part("foundations", "Kaideler ve ankrajlar", "Her dikme altında beton kaide, taban plakası, ankraj civataları.",
              sub=["Temel"])  # fmt: skip
    fr = part("bents", "Portal çerçeveler",
              f"Her {BAY:.0f} m'de bir portal: HEB300 dikmeler, boru seviyesi kirişi, kablo tavası kirişi, köşe "
              "dikmeleri.", sub=["Çelik"])  # fmt: skip
    st = part("struts", "Boyuna bağlantılar ve çaprazlar",
              "Portalları boyuna bağlayan kirişler; sabitleme açıklıklarında düşey ve yatay çaprazlar boruların "
              "sabitleme ve sürtünme yüklerini taşır.", sub=["Çelik"])  # fmt: skip
    tr = part("trays", "Kablo tavaları",
              "İki 600 mm merdiven tipi kablo tavası: elektrik binasından kondenser fanlarına, pompalara ve "
              "türbin-jeneratöre giden güç ve kumanda kabloları.", sub=["Kablo"])  # fmt: skip
    beam_y = ground + height
    tray_y = beam_y - TRAY_DROP
    col_top = beam_y + RACK_BEAM / 2
    w = RACK_W / 2
    a_list = bents(span)
    for a in a_list:
        for s in (-1, 1):
            b = b0 + s * w
            _base(kit, (a, b), ground, 0.3, fn)
            _ibeam(kit, (a, ground + 0.43, b), (a, col_top, b), 0.3, 0.3, Z, fr)
            for y, d in ((beam_y, RACK_BEAM), (tray_y, 0.25)):  # knee braces under both beams
                k0 = np.array([a, y - d / 2 - 0.6, b - s * 0.15])
                k1 = np.array([a, y - d / 2, b - s * 0.75])
                kit.beam(k0, k1, 0.08, 0.08, up=tuple(X), group=fr, chamfer=0.0, **STEEL)
        _ibeam(kit, (a, beam_y, b0 - w - 0.2), (a, beam_y, b0 + w + 0.2), RACK_BEAM, 0.3, Y, fr)
        _ibeam(kit, (a, tray_y, b0 - w - 0.15), (a, tray_y, b0 + w + 0.15), 0.25, 0.25, Y, fr)
    a0, a1 = a_list[0], a_list[-1]
    for s in (-1, 1):  # longitudinal struts at both levels, outside the columns
        b = b0 + s * (w + 0.22)
        _ibeam(kit, (a0, beam_y - 0.05, b), (a1, beam_y - 0.05, b), 0.2, 0.1, Y, st)
        _ibeam(kit, (a0, tray_y, b), (a1, tray_y, b), 0.16, 0.08, Y, st)
    for k in anchors:
        aa, ab = a_list[k], a_list[k + 1]
        for s in (-1, 1):
            b = b0 + s * (w + 0.12)
            for p0, p1 in (((aa, ground + 0.6), (ab, tray_y - 0.2)), ((ab, ground + 0.6), (aa, tray_y - 0.2)),
                           ((aa, tray_y + 0.15), (ab, beam_y - 0.2)), ((ab, tray_y + 0.15), (aa, beam_y - 0.2))):  # fmt: skip
                _rod(kit, (p0[0], p0[1], b), (p1[0], p1[1], b), 0.03, st)
        for p0, p1 in (((aa, b0 - w), (ab, b0 + w)), ((ab, b0 - w), (aa, b0 + w))):  # plan bracing
            _rod(kit, (p0[0], beam_y - 0.12, p0[1]), (p1[0], beam_y - 0.12, p1[1]), 0.025, st)
    for tb in TRAYS:  # ladder trays on the lower beams: side rails, rungs, the cables
        b = b0 + tb
        y = tray_y + 0.125
        for s in (-1, 1):
            kit.block(((a0 + a1) / 2, y + 0.06, b + s * TRAY_W / 2), (a1 - a0 + 0.6, 0.12, 0.025), chamfer=0.0,
                      group=tr, **GALVANISED)  # fmt: skip
        for a in np.arange(a0 - 0.2, a1 + 0.3, 0.9):
            kit.block((a, y + 0.015, b), (0.04, 0.03, TRAY_W), chamfer=0.0, group=tr, **GALVANISED)
        kit.block(
            ((a0 + a1) / 2, y + 0.06, b),
            (a1 - a0 + 0.5, 0.07, TRAY_W - 0.12),
            chamfer=0.01,
            group=tr,
            **CABLE,
        )
    return [kit]


def rack_solids(span, b0: float, ground: float, height: float):
    """Keep-outs (name, centre, size) for the rack's columns and tray tier, for the clash checks."""
    beam_y = ground + height
    tray_y = beam_y - TRAY_DROP
    out = []
    for a in bents(span):
        for s in (-1, 1):
            out.append(("Boru rafı dikmesi", (a, (ground + beam_y - RACK_BEAM / 2) / 2, b0 + s * RACK_W / 2),
                        (0.3, beam_y - RACK_BEAM / 2 - ground, 0.3)))  # fmt: skip
    a0, a1 = span[0], bents(span)[-1]
    out.append(
        ("Kablo tavaları", ((a0 + a1) / 2, tray_y + 0.15, b0), (a1 - a0, 0.3, 2 * max(TRAYS) + TRAY_W))
    )
    return out


def guides(make: Maker, runs, span, b0: float, top: float) -> Kit:
    """Pipe guides at each bent under the runs (a0, a1, b, r) that rest on the rack top `top`."""
    kit = make("Boru kılavuzları")
    ex.materials(kit.g)
    part = Parts(kit, "pipe-rack", "pipe-rack", ["Boru rafı ve sundurma", "Boru rafı"])
    g = part("guides", "Boru kılavuzları",
             "Her portal kirişinde borunun iki yanında kılavuz köşebentleri: boru boyuna kayar, yana kaçmaz.",
             sub=["Destek"])  # fmt: skip
    for a in bents(span):
        for a0, a1, b, r in runs:
            if min(a0, a1) + 0.2 <= a <= max(a0, a1) - 0.2:
                for s in (-1, 1):
                    kit.block(
                        (a, top + 0.05, b + s * (r + 0.04)), (0.12, 0.1, 0.05), chamfer=0.0, group=g, **STEEL
                    )
    return kit


def canopy(make: Maker, centre, ground: float, length: float, width: float, inside: bool) -> list[Kit]:
    """The weather shield over the turbine-generator: portal frames on a (centre a, b) footprint
    `length` x `width`, the crane on its runways, the roof (a shell)."""
    a0, b0 = centre
    kits = []
    kit = make("Türbin sundurması")
    ex.materials(kit.g)
    part = Parts(kit, "turbine-canopy", "turbine-canopy", ["Boru rafı ve sundurma", "Türbin sundurması"])
    fn = part("foundations", "Kaideler", "Kolon kaideleri, taban plakaları, ankrajlar.", sub=["Temel"])
    fr = part("frames", "Portal çerçeveler",
              f"{FRAMES} portal çerçeve, 6 m arayla: HEB400 kolonlar, IPE500 kirişler, saçak köşelerinde guseler; "
              "kolonlarda vinç yolu konsolları.", sub=["Çelik"])  # fmt: skip
    br = part(
        "bracing",
        "Rüzgar çaprazları ve aşıklar",
        "Uç açıklıklarda çatı ve yan düzlem çaprazları; kirişlerin üstünde aşıklar.",
        sub=["Çelik"],
    )
    ro = part("roof", "Çatı örtüsü",
              "Trapez sac çatı, mahya başlığı, saçak olukları ve iniş boruları; yanlar açık.", sub=["Çatı"],
              shell=True)  # fmt: skip
    rw = part("runway", "Vinç yolu", "Konsollar üstünde vinç yolu kirişleri ve raylar.", sub=["Vinç"])
    ca, cb = length / 2, width / 2
    rise = RIDGE - EAVE
    slope = math.atan2(rise, cb)

    def rafter_y(b):  # rafter centre line
        return ground + EAVE + rise * (1 - abs(b - b0) / cb)

    frames = list(np.linspace(a0 - ca, a0 + ca, FRAMES))
    for a in frames:
        for s in (-1, 1):
            b = b0 + s * cb
            _base(kit, (a, b), ground, 0.5, fn)
            _ibeam(kit, (a, ground + 0.43, b), (a, ground + EAVE + RAFTER / 2, b), 0.4, 0.3, Z, fr)
            e = np.array([a, ground + EAVE, b])
            r = np.array([a, ground + RIDGE, b0])
            _ibeam(kit, e - (r - e) / np.linalg.norm(r - e) * 0.2, r, RAFTER, 0.2,
                   np.cross(X, (r - e) / np.linalg.norm(r - e)) * -s, fr)  # fmt: skip
            hk0 = np.array([a, ground + EAVE - RAFTER / 2 - 1.2, b - s * 0.2])
            hk1 = np.array([a, rafter_y(b - s * 1.6) - RAFTER / 2, b - s * 1.6])
            kit.beam(
                hk0,
                hk1,
                0.02,
                0.35,
                up=tuple(np.cross(X, hk1 - hk0) / np.linalg.norm(hk1 - hk0)),
                group=fr,
                chamfer=0.0,
                **STEEL,
            )  # fmt: skip  haunch plate
            bk = np.array([a, ground + RUNWAY - 0.55, b - s * 0.45])  # runway bracket
            kit.block(tuple(bk), (0.3, 0.5, 0.7), chamfer=0.0, group=fr, **STEEL)
            kit.beam(
                bk + Y * -0.25 + Z * s * 0.3,
                bk + Y * -0.9 + Z * s * 0.33,
                0.02,
                0.3,
                up=tuple(Z),
                group=fr,
                chamfer=0.0,
                **STEEL,
            )  # fmt: skip  stiffener
    for s in (-1, 1):  # runway girders and rails
        b = b0 + s * (cb - RUNWAY_IN)
        _ibeam(
            kit,
            (frames[0] - 0.2, ground + RUNWAY, b),
            (frames[-1] + 0.2, ground + RUNWAY, b),
            RUNWAY_D,
            0.3,
            Y,
            rw,
        )
        kit.block((a0, ground + RAIL - 0.05, b), (length + 0.4, 0.1, 0.07), chamfer=0.0, group=rw, **DARK)
        for a in (frames[0] - 0.15, frames[-1] + 0.15):  # end stops
            kit.block((a, ground + RAIL + 0.15, b), (0.2, 0.3, 0.3), chamfer=0.01, group=rw, **GUARD)
    # Purlins every ~1.4 m up each slope, eave struts, ridge purlin.
    n = 6
    for s in (-1, 1):
        for k in range(n + 1):
            b = b0 + s * (cb - k * cb / n) if k < n else b0 + s * 0.15
            y = rafter_y(b) + RAFTER / 2 + 0.1
            up = np.array([0.0, math.cos(slope), -s * math.sin(slope)])
            _ibeam(kit, (frames[0] - 0.6, y, b), (frames[-1] + 0.6, y, b), 0.2, 0.07, up, br)
    for s in (-1, 1):  # side-wall bracing in the end bays
        b = b0 + s * cb
        for aa, ab in ((frames[0], frames[1]), (frames[-2], frames[-1])):
            for p0, p1 in (
                ((aa, ground + 0.6), (ab, ground + RUNWAY - 0.9)),
                ((ab, ground + 0.6), (aa, ground + RUNWAY - 0.9)),
            ):
                _rod(kit, (p0[0], p0[1], b), (p1[0], p1[1], b), 0.03, br)
    for aa, ab in ((frames[0], frames[1]), (frames[-2], frames[-1])):  # roof bracing, end bays
        for s in (-1, 1):
            e, r = b0 + s * cb, b0 + s * 0.3
            for p0, p1 in (((aa, e), (ab, r)), ((ab, e), (aa, r))):
                _rod(kit, (p0[0], rafter_y(p0[1]) + RAFTER / 2 - 0.05, p0[1]),
                     (p1[0], rafter_y(p1[1]) + RAFTER / 2 - 0.05, p1[1]), 0.022, br)  # fmt: skip
    # Roof: sheeting on the purlins, ribs down the slope, ridge cap, gutters, downpipes.
    over = 0.6
    for s in (-1, 1):
        t = s * slope
        rot = np.array([[1.0, 0.0, 0.0], [0.0, math.cos(t), -math.sin(t)], [0.0, math.sin(t), math.cos(t)]])
        run = (cb + over) / math.cos(slope)
        mid_b = b0 + s * (cb + over) / 2
        y = (rafter_y(b0) + rafter_y(b0 + s * (cb + over))) / 2 + RAFTER / 2 + 0.24
        kit.block((a0, y, mid_b), (length + 1.2, 0.04, run), rot=rot, chamfer=0.0, group=ro, **ROOF)
        for a in np.arange(a0 - ca - 0.45, a0 + ca + 0.6, 0.3):
            kit.block((a, y + 0.04, mid_b), (0.06, 0.05, run), rot=rot, chamfer=0.0, group=ro, **ROOF)
        gb = b0 + s * (cb + over + 0.1)
        gy = rafter_y(b0 + s * (cb + over)) + RAFTER / 2 + 0.12
        kit.block((a0, gy, gb), (length + 1.2, 0.18, 0.2), chamfer=0.01, group=ro, **ROOF)
        for a in (frames[0], frames[-1]):
            kit.cylinder(np.array([a + 0.4, gy, gb]), np.array([a + 0.4, ground + 0.3, gb]), 0.05, sides=10,
                         group=ro, **ROOF)  # fmt: skip
            kit.cylinder(np.array([a + 0.4, ground + 0.3, gb]), np.array([a + 0.4, ground + 0.1, gb + s * 0.3]), 0.05,
                         sides=10, group=ro, **ROOF)  # fmt: skip
    kit.block(
        (a0, rafter_y(b0) + RAFTER / 2 + 0.32, b0), (length + 1.2, 0.08, 0.6), chamfer=0.02, group=ro, **ROOF
    )
    lt = part(
        "lights",
        "Aydınlatma ve merdiven",
        "Kirişlere asılı projektörler; vinç yoluna kafesli bakım merdiveni.",
        sub=["Erişim"],
    )
    for a in frames[1:-1]:
        for s in (-1, 1):
            p = np.array([a, rafter_y(b0 + s * cb / 2) - RAFTER / 2, b0 + s * cb / 2])
            kit.cylinder(p, p - Y * 0.5, 0.015, sides=6, group=lt, **DARK)
            kit.cylinder(p - Y * 0.5, p - Y * 0.75, 0.25, radius1=0.12, sides=16, group=lt, **LAMP)
    ex._ladder(kit, np.array([frames[0] + 0.55, ground + 0.2, b0 + cb - 0.1]), ground + RUNWAY + 0.4, Z, lt)
    kits.append(kit)

    # -- the crane
    ck = make("Gezer köprü vinç")
    ex.materials(ck.g)
    cp = Parts(ck, "turbine-canopy", "turbine-canopy", ["Boru rafı ve sundurma", "Türbin sundurması"])
    cr = cp("crane", "Gezer köprü vinç",
            "Çift kirişli gezer köprü vinç (~20 t): türbin ve jeneratör revizyonda bununla sökülür; yürüyüş "
            "arabası, kanca bloğu, sarkıt kumanda.", sub=["Vinç"])  # fmt: skip
    span_b = cb - RUNWAY_IN
    ac = a0 + 2.0
    rail_y = ground + RAIL + 0.02  # the wheels' foot is 0.02 below this
    for s in (-1, 1):  # end carriages and wheels
        b = b0 + s * span_b
        ck.block((ac, rail_y + 0.35, b), (3.2, 0.55, 0.45), chamfer=0.02, group=cr, **GUARD)
        for da in (-1.2, 1.2):
            ck.cylinder(np.array([ac + da, rail_y + 0.18, b - 0.12]), np.array([ac + da, rail_y + 0.18, b + 0.12]),
                        0.2, sides=16, group=cr, **DARK)  # fmt: skip
        ck.block((ac - 1.3, rail_y + 0.75, b - s * 0.4), (0.35, 0.3, 0.3), chamfer=0.01, group=cr, **MOTOR)
    for da in (-0.6, 0.6):  # box girders
        ck.block((ac + da, rail_y + 0.75, b0), (0.45, 0.8, 2 * span_b), chamfer=0.01, group=cr, **GUARD)
        ck.block((ac + da, rail_y + 1.18, b0), (0.08, 0.06, 2 * span_b - 0.6), chamfer=0.0, group=cr, **DARK)
    tb = b0 - 1.2  # trolley parked off the centre line, hook hoisted to the top
    ck.block((ac, rail_y + 1.3, tb), (1.8, 0.4, 1.4), chamfer=0.02, group=cr, **GUARD)
    drum = rail_y + 1.38
    ck.cylinder(
        np.array([ac - 0.5, drum, tb]), np.array([ac + 0.5, drum, tb]), 0.2, sides=20, group=cr, **ex.MACHINED
    )
    ck.cylinder(
        np.array([ac + 0.55, drum, tb]), np.array([ac + 0.9, drum, tb]), 0.18, sides=16, group=cr, **MOTOR
    )
    hook_y = rail_y + HOOK
    for da, db in ((-0.12, -0.1), (0.12, -0.1), (-0.12, 0.1), (0.12, 0.1)):
        ck.cylinder(np.array([ac + da, rail_y + 1.1, tb + db]), np.array([ac + da, hook_y + 0.3, tb + db]), 0.012,
                    sides=6, group=cr, **ex.MACHINED)  # fmt: skip
    ck.block((ac, hook_y + 0.15, tb), (0.45, 0.35, 0.3), chamfer=0.03, group=cr, **GUARD)
    ck.cylinder(np.array([ac, hook_y - 0.02, tb]), np.array([ac, hook_y - 0.3, tb]), 0.05, sides=10, group=cr,
                **ex.MACHINED)  # fmt: skip
    ck.cylinder(np.array([ac, hook_y - 0.35, tb - 0.1]), np.array([ac, hook_y - 0.35, tb + 0.1]), 0.1, sides=12,
                group=cr, **ex.MACHINED)  # fmt: skip
    pb = b0 + span_b - 0.8  # pendant on the north girder end
    ck.cylinder(np.array([ac + 0.85, rail_y + 0.35, pb]), np.array([ac + 0.85, ground + 2.0, pb]), 0.01, sides=6,
                group=cr, **CABLE)  # fmt: skip
    ck.block((ac + 0.85, ground + 1.8, pb), (0.12, 0.35, 0.1), chamfer=0.02, group=cr, **GUARD)
    kits.append(ck)
    _ = inside
    return kits


def canopy_solids(centre, ground: float, length: float, width: float):
    """Keep-outs (name, centre, size) for the canopy columns, runways and crane."""
    a0, b0 = centre
    ca, cb = length / 2, width / 2
    out = []
    for a in np.linspace(a0 - ca, a0 + ca, FRAMES):
        for s in (-1, 1):
            out.append(("Sundurma kolonu", (a, ground + 5.0, b0 + s * cb), (0.9, 10.0, 0.9)))
    for s in (-1, 1):
        bottom = RUNWAY - RUNWAY_D / 2
        out.append(
            (
                "Vinç yolu",
                (a0, ground + (RAIL + bottom) / 2, b0 + s * (cb - RUNWAY_IN)),
                (length, RAIL - bottom, 0.5),
            )
        )
    rail_y = ground + RAIL + 0.02  # the wheels' foot is 0.02 below this
    out.append(("Gezer köprü vinç", (a0 + 2.0, rail_y + 0.6, b0), (3.2, 2.0, width - 2 * RUNWAY_IN + 0.5)))
    return out


# -- the scene ---------------------------------------------------------------------------------------
SCENE_RACK = ((-20.0, 20.0), -14.0)  # span, b
SCENE_CANOPY = ((0.0, 8.0), 30.0, 16.0)


def scene(site_id: str) -> bytes:
    """Five rack bays (one anchor bay) with sample lines, and the canopy with its crane."""
    g = Gltf("yont.io plants JES steelwork")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    slab = make("Zemin")
    slab.block((0.0, -0.1, 0.0), (52.0, 0.2, 44.0), "slab", chamfer=0.02)
    slab.emit()
    span, rb = SCENE_RACK
    kits = rack(make, span, rb, 0.0, 5.0, anchors=(2,))
    top = 5.0 + RACK_BEAM / 2
    sample = make("Örnek borular")
    ex.materials(sample.g)
    sp = Parts(sample, "pipe-rack", "pipe-rack", ["Boru rafı ve sundurma", "Boru rafı"])
    lines = sp(
        "sample", "Örnek hatlar", "Rafta yatan pentan buhar, sıvı ve takviye hatları (örnek).", sub=["Boru"]
    )
    runs = []
    for db, r in ((-0.9, 0.35), (0.1, 0.16), (0.9, 0.06)):
        b = rb + db
        sample.cylinder(np.array([span[0] - 1.0, top + r, b]), np.array([span[1] + 1.0, top + r, b]), r, sides=24,
                        group=lines, **ex.STAINLESS)  # fmt: skip
        runs.append((span[0] - 1.0, span[1] + 1.0, b, r))
    kits.append(sample)
    kits.append(guides(make, runs, span, rb, top))
    (ca, cb), length, width = SCENE_CANOPY
    kits += canopy(make, (ca, cb), 0.0, length, width, True)
    for kt in kits:
        kt.emit()
    viewpoints = {
        "overview": {"at": [-34.0, 22.0, -36.0], "look": [0.0, 4.0, 0.0]},
        "rack": {"at": [-10.0, 4.0, -22.0], "look": [-2.0, 4.0, -14.0]},
        "anchor": {"at": [4.0, 3.0, -19.0], "look": [0.0, 3.0, -14.0]},
        "canopy": {"at": [-24.0, 6.0, 8.0], "look": [0.0, 8.0, 8.0]},
        "crane": {"at": [2.0, 5.0, 2.5], "look": [2.0, 9.0, 8.0]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "steelwork",
        "title": "Boru rafı ve sundurma",
        "revision": "jes-steelwork-r1",
        "datum": 0.0,
        "axes": "metres; slab at y = 0; x along the rack and the shaft line (the site's a), z across",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Genel",
            "rack": "Boru rafı",
            "anchor": "Sabitleme açıklığı",
            "canopy": "Sundurma",
            "crane": "Gezer vinç",
        },  # fmt: skip
        "names": {"pipe-rack": "Boru rafı", "turbine-canopy": "Türbin sundurması"},
        "labels": [
            {"text": "Boru rafı", "at": [-12.0, 7.0, -14.0], "equipmentId": "pipe-rack"},
            {"text": "Türbin sundurması", "at": [0.0, 13.0, 8.0], "equipmentId": "turbine-canopy"},
        ],
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.3,
            "maxDistance": 110.0,
            "near": 0.05,
            "box": [-60.0, -1.0, -60.0, 60.0, 40.0, 60.0],
            "targetBox": [-24.0, 0.0, -20.0, 24.0, 14.0, 20.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-26.0, -1.0, -22.0, 26.0, 14.0, 22.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the steelwork scene: python -m plants.jes.steelwork --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-steelwork.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

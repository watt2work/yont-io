"""The JES ORC cycle as a compact flow model for yont.io's cycle tab (`<site>-cycle.glb`): the two
pentane levels of Mis-1 and the brine that drives them, laid out in flow order on a ~60 x 25 m
slab rather than in the site's real arrangement (the geothermal counterpart of the HES water way).

Frame: metres, y up, the slab top at y = 0; x along the brine's way (wells at -x, reinjection at
+x), z across (the brine row at +z, the turbine-generator in the middle, the condensers at -z).

Contract with the yont.io cycle tab (the shared-structure session, 11 Dec 2026):
- every station is one top node, extras {station, equipmentId}; its parts are children with
  `id`, `part`, `path`;
- every pipe segment is its own mesh, extras {flow: {loop, medium}}, loop brine | level1 | level2,
  medium brine-hot | brine-cool | vapour | liquid; TEXCOORD_0 u runs along the flow in metres
  (yont.io scrolls a texture on it); the pipe materials are opaque, yont.io colours them;
- condenser fans turn: extras bind {effect: rotor, signal: fan_speed}, equipmentId condenser-n;
- scene extras: viewpoints and viewpointNames ({at, look}, "overview" and one per station), tags
  (channel -> [x, y, z]), camera {minDistance, maxDistance, box}.
The equipment is simplified from the site models (plants.jes.*); sizes are shown, not designed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core.gltf import Gltf
from ..core.parts import GALVANISED
from ..res.nacelle import NO_GROUND, Inside, _ring
from . import condensers
from . import exchangers as ex
from .feedpumps import CAST
from .machine import DARK, GUARD, MOTOR, VALVE, X, Y, Z, _style

TURBINE = CAST  # blue-grey casings, as in the site
GENERATOR = _style((0.06, 0.18, 0.12), 0.3, 0.45)
SHELL = _style((0.62, 0.64, 0.64), 0.4, 0.5)  # exchanger and vessel shells
FLOW_TINT = {  # plain placeholders; yont.io gives the colours
    "brine-hot": (0.60, 0.20, 0.08),
    "brine-cool": (0.42, 0.30, 0.20),
    "vapour": (0.80, 0.70, 0.75),
    "liquid": (0.15, 0.35, 0.65),
}
R_BRINE, R_VAPOUR, R_EXHAUST, R_LIQUID = 0.2, 0.3, 0.45, 0.12

# station id -> (equipmentId on the yont.io cards, title)
STATIONS = {
    "wells": ("wells", "Üretim kuyuları"),
    "brine-header": ("wells", "Brine kolektörü"),
    "vaporizer-1": ("exchangers", "Buharlaştırıcı I"),
    "vaporizer-2": ("exchangers", "Buharlaştırıcı II"),
    "preheaters": ("exchangers", "Ön ısıtıcılar"),
    "turbine-1": ("turbine-1", "Türbin I"),
    "turbine-2": ("turbine-2", "Türbin II"),
    "generator": ("generator", "Jeneratör"),
    "recuperator-1": ("recuperator", "Reküperatör I"),
    "recuperator-2": ("recuperator", "Reküperatör II"),
    "condenser-1": ("condensers", "Kondenser I"),
    "condenser-2": ("condensers", "Kondenser II"),
    "receivers": ("receivers", "Kondensat tankları"),
    "feedpumps": ("feedpumps", "Besleme pompaları"),
    "reinjection": ("reinjection", "Reenjeksiyon"),
}

# -- geometry (x, z positions; see the module frame) ------------------------------------------------
WELLS_X, WELLS_Z = -27.0, (4.0, 8.0, 12.0)
HEADER_X, HEADER_Z, HEADER_Y, HEADER_R = -21.0, (3.0, 13.0), 1.2, 0.35
ROW_Z, SHELL_Y = 8.0, 1.6  # brine row: exchanger axis
VAP = {1: (-14.5, -7.5), 2: (-4.5, 2.5)}  # vaporizer shells (x0, x1), r 0.7
VAP_R = 0.7
PRE = {1: (5.0, 10.0), 2: (12.0, 17.0)}  # preheater shells, r 0.5
PRE_R = 0.5
PUMP_X, WELL_IN_X = 21.5, 27.0  # reinjection pump, reinjection well
TG_Z, SHAFT_Y = -1.0, 2.2
TURB = {1: (-9.0, -4.0), 2: (4.0, 9.0)}  # turbine casings (x0, x1), r 1.1
TURB_R = 1.1
INLET = {1: -6.5, 2: 6.5}
REC = {1: (-17.0, -12.0), 2: (12.0, 17.0)}  # recuperators, r 0.8
REC_R = 0.8
COND = {1: (-21.0, -12.0), 2: (12.0, 21.0)}  # condenser banks (x0, x1), z -12..-6
COND_Z = (-12.0, -6.0)
COND_DECK = 4.2  # the fan deck
FANS = 3
FAN_D = 2.6
RECV = {1: (-7.75, -4.25), 2: (4.25, 7.75)}  # receivers, axis y 1.4, r 0.6, z -9
RECV_Z, RECV_Y, RECV_R = -9.0, 1.4, 0.6
FEED = {1: -5.0, 2: 5.0}  # feed pumps (x), z -6
FEED_Z = -6.0


@dataclass(frozen=True)
class Segment:
    name: str
    loop: str  # brine | level1 | level2
    medium: str  # brine-hot | brine-cool | vapour | liquid
    src: str  # station ids it joins
    dst: str
    points: tuple
    radius: float

    def length(self) -> float:
        p = np.asarray(self.points, float)
        return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())


def segments() -> list[Segment]:
    """The pipes in flow order: the brine loop, then level 1 and level 2."""
    out = []

    def s(name, loop, medium, src, dst, pts, r):
        out.append(Segment(name, loop, medium, src, dst, tuple(tuple(float(v) for v in p) for p in pts), r))

    hx = HEADER_X - HEADER_R - 0.02
    for k, z in enumerate(WELLS_Z, start=1):
        s(f"Kuyu {k} -> kolektör", "brine", "brine-hot", "wells", "brine-header",
          [(WELLS_X + 0.7, 1.2, z), (hx, 1.2, z)], R_BRINE)  # fmt: skip
    v1, v2 = VAP[1], VAP[2]
    p1, p2 = PRE[1], PRE[2]
    s("Kolektör -> buharlaştırıcı I", "brine", "brine-hot", "brine-header", "vaporizer-1",
      [(HEADER_X + HEADER_R + 0.02, HEADER_Y, ROW_Z), (-17.0, HEADER_Y, ROW_Z), (-16.0, SHELL_Y, ROW_Z),
       (v1[0] - 0.45, SHELL_Y, ROW_Z)], R_BRINE)  # fmt: skip
    s("Buharlaştırıcı I -> buharlaştırıcı II", "brine", "brine-hot", "vaporizer-1", "vaporizer-2",
      [(v1[1] + 0.45, SHELL_Y, ROW_Z), (v2[0] - 0.45, SHELL_Y, ROW_Z)], R_BRINE)  # fmt: skip
    s("Buharlaştırıcı II -> ön ısıtıcı I", "brine", "brine-cool", "vaporizer-2", "preheaters",
      [(v2[1] + 0.45, SHELL_Y, ROW_Z), (p1[0] - 0.35, SHELL_Y, ROW_Z)], R_BRINE)  # fmt: skip
    s("Ön ısıtıcı I -> ön ısıtıcı II", "brine", "brine-cool", "preheaters", "preheaters",
      [(p1[1] + 0.35, SHELL_Y, ROW_Z), (p2[0] - 0.35, SHELL_Y, ROW_Z)], R_BRINE)  # fmt: skip
    s("Ön ısıtıcı II -> reenjeksiyon pompası", "brine", "brine-cool", "preheaters", "reinjection",
      [(p2[1] + 0.35, SHELL_Y, ROW_Z), (19.2, SHELL_Y, ROW_Z), (19.2, 0.7, ROW_Z), (PUMP_X - 1.25, 0.7, ROW_Z)],
      R_BRINE)  # fmt: skip
    s("Reenjeksiyon pompası -> kuyu", "brine", "brine-cool", "reinjection", "reinjection",
      [(PUMP_X - 0.55, 1.25, ROW_Z), (PUMP_X - 0.55, 2.0, ROW_Z), (WELL_IN_X - 0.7, 2.0, ROW_Z),
       (WELL_IN_X - 0.7, 1.2, ROW_Z)], R_BRINE)  # fmt: skip

    for n in (1, 2):
        loop = f"level{n}"
        sign = -1 if n == 1 else 1
        fx = FEED[n]
        pre = PRE[n]
        vap = VAP[n]
        y_feed = 6.0 if n == 1 else 6.5
        z_feed = 5.5 if n == 1 else 5.0
        x_in = pre[0] + 1.0  # preheater liquid inlet (its -z side)
        s(f"Kademe {n}: besleme pompası -> ön ısıtıcı", loop, "liquid", "feedpumps", "preheaters",
          [(fx, 1.0, FEED_Z + 0.42), (fx, 1.0, FEED_Z + 1.1), (fx, y_feed, FEED_Z + 1.1), (fx, y_feed, z_feed),
           (x_in, y_feed, z_feed), (x_in, SHELL_Y, z_feed), (x_in, SHELL_Y, ROW_Z - PRE_R - 0.12)], R_LIQUID)  # fmt: skip
        x_out = pre[1] - 1.0  # preheater liquid outlet (its +z side)
        if n == 1:
            pts = [(x_out, SHELL_Y, ROW_Z + PRE_R + 0.12), (x_out, SHELL_Y, 9.4), (vap[0] + 1.0, SHELL_Y, 9.4),
                   (vap[0] + 1.0, SHELL_Y, ROW_Z + VAP_R + 0.12)]  # fmt: skip
        else:
            pts = [(x_out, SHELL_Y, ROW_Z + PRE_R + 0.12), (x_out, SHELL_Y, 10.4), (x_out, 2.8, 10.4),
                   (vap[0] + 1.0, 2.8, 10.4), (vap[0] + 1.0, 2.8, ROW_Z), (vap[0] + 1.0, SHELL_Y + VAP_R + 0.12, ROW_Z)]  # fmt: skip
        s(
            f"Kademe {n}: ön ısıtıcı -> buharlaştırıcı",
            loop,
            "liquid",
            "preheaters",
            f"vaporizer-{n}",
            pts,
            R_LIQUID,
        )
        vx = vap[1] - 1.5  # vapour outlet on top
        s(f"Kademe {n}: buharlaştırıcı -> türbin", loop, "vapour", f"vaporizer-{n}", f"turbine-{n}",
          [(vx, SHELL_Y + VAP_R + DOME + 0.1, ROW_Z), (vx, 5.0, ROW_Z), (vx, 5.0, TG_Z), (INLET[n], 5.0, TG_Z),
           (INLET[n], SHAFT_Y + TURB_R + 0.4, TG_Z)], R_VAPOUR)  # fmt: skip
        t = TURB[n]
        rec = REC[n]
        t_end = t[0] if n == 1 else t[1]
        r_near = rec[1] if n == 1 else rec[0]
        s(f"Kademe {n}: türbin çürük buharı -> reküperatör", loop, "vapour", f"turbine-{n}", f"recuperator-{n}",
          [(t_end + sign * 0.55, SHAFT_Y, TG_Z), (r_near - sign * 0.45, SHAFT_Y, TG_Z)], R_EXHAUST)  # fmt: skip
        r_far = rec[0] if n == 1 else rec[1]
        xc = -19.0 if n == 1 else 19.0
        s(f"Kademe {n}: reküperatör -> kondenser", loop, "vapour", f"recuperator-{n}", f"condenser-{n}",
          [(r_far + sign * 0.45, SHAFT_Y, TG_Z), (xc, SHAFT_Y, TG_Z), (xc, 3.6, TG_Z - 1.5),
           (xc, 3.6, COND_Z[1] + 0.4)], R_VAPOUR)  # fmt: skip
        c_in = COND[n][1] if n == 1 else COND[n][0]
        rv = RECV[n]
        r_top = rv[0] + 0.75 if n == 1 else rv[1] - 0.75
        s(f"Kademe {n}: kondenser -> kondensat tankı", loop, "liquid", f"condenser-{n}", "receivers",
          [(c_in - sign * 0.4, 2.6, RECV_Z), (r_top, 2.6, RECV_Z), (r_top, RECV_Y + RECV_R + 0.05, RECV_Z)],
          R_LIQUID)  # fmt: skip
        s(f"Kademe {n}: kondensat tankı -> besleme pompası", loop, "liquid", "receivers", "feedpumps",
          [(fx, RECV_Y - RECV_R - 0.02, RECV_Z), (fx, 0.45, RECV_Z), (fx, 0.45, FEED_Z - 0.42)], R_LIQUID)  # fmt: skip
    return out


# -- keep-out boxes of the equipment bodies (lo, hi), for the clash checks ---------------------------
def bodies() -> dict[str, list[tuple[tuple, tuple]]]:
    out: dict[str, list] = {k: [] for k in STATIONS}
    for z in WELLS_Z:
        out["wells"].append(((WELLS_X - 0.4, 0.0, z - 0.4), (WELLS_X + 0.4, 2.4, z + 0.4)))
    out["brine-header"].append(((HEADER_X - HEADER_R, HEADER_Y - HEADER_R, HEADER_Z[0]),
                                (HEADER_X + HEADER_R, HEADER_Y + HEADER_R, HEADER_Z[1])))  # fmt: skip
    for n in (1, 2):
        x0, x1 = VAP[n]
        out[f"vaporizer-{n}"].append(
            ((x0, SHELL_Y - VAP_R, ROW_Z - VAP_R), (x1, SHELL_Y + VAP_R, ROW_Z + VAP_R))
        )
        x0, x1 = PRE[n]
        out["preheaters"].append(((x0, SHELL_Y - PRE_R, ROW_Z - PRE_R), (x1, SHELL_Y + PRE_R, ROW_Z + PRE_R)))
        x0, x1 = TURB[n]
        out[f"turbine-{n}"].append(
            ((x0, SHAFT_Y - TURB_R, TG_Z - TURB_R), (x1, SHAFT_Y + TURB_R, TG_Z + TURB_R))
        )
        x0, x1 = REC[n]
        out[f"recuperator-{n}"].append(
            ((x0, SHAFT_Y - REC_R, TG_Z - REC_R), (x1, SHAFT_Y + REC_R, TG_Z + REC_R))
        )
        x0, x1 = COND[n]
        out[f"condenser-{n}"].append(((x0, 0.0, COND_Z[0]), (x1, COND_DECK + 1.0, COND_Z[1])))
        x0, x1 = RECV[n]
        out["receivers"].append(
            ((x0, RECV_Y - RECV_R, RECV_Z - RECV_R), (x1, RECV_Y + RECV_R, RECV_Z + RECV_R))
        )
        out["feedpumps"].append(((FEED[n] - 0.4, 0.0, FEED_Z - 0.4), (FEED[n] + 0.4, 2.6, FEED_Z + 0.4)))
    out["generator"].append(((-2.5, 1.0, TG_Z - 1.4), (2.5, 3.6, TG_Z + 1.4)))
    out["reinjection"].append(((PUMP_X - 1.2, 0.0, ROW_Z - 0.5), (PUMP_X + 1.6, 1.3, ROW_Z + 0.5)))
    out["reinjection"].append(((WELL_IN_X - 0.4, 0.0, ROW_Z - 0.4), (WELL_IN_X + 0.4, 2.4, ROW_Z + 0.4)))
    return out


def clashes(margin: float = 0.05) -> list[str]:
    """Pipes through equipment (away from their own ends) and pipes through each other."""
    segs = segments()
    found = []
    samples = []
    for sg in segs:
        p = np.asarray(sg.points, float)
        pts = []
        for a, b in zip(p, p[1:], strict=False):
            n = max(2, int(np.linalg.norm(b - a) / 0.1))
            pts += [a + (b - a) * k / n for k in range(n)]
        pts.append(p[-1])
        pts = np.asarray(pts)
        ends = np.minimum(np.linalg.norm(pts - p[0], axis=1), np.linalg.norm(pts - p[-1], axis=1))
        samples.append((sg, pts, ends))
        for station, boxes in bodies().items():
            for lo, hi in boxes:
                lo_, hi_ = np.asarray(lo) - sg.radius - margin, np.asarray(hi) + sg.radius + margin
                inside = np.all((pts >= lo_) & (pts <= hi_), axis=1) & (ends > 1.2)
                if inside.any():
                    found.append(f"{sg.name} x {station}")
    for i, (a, pa, ea) in enumerate(samples):
        for b, pb, eb in samples[i + 1 :]:
            d = np.linalg.norm(pa[:, None, :] - pb[None, :, :], axis=2)
            near = d < a.radius + b.radius + margin
            near &= (ea[:, None] > 0.6) | (eb[None, :] > 0.6)
            if near.any():
                found.append(f"{a.name} x {b.name}")
    return found


# -- drawing -----------------------------------------------------------------------------------------
class Station:
    """One station: a kit whose groups are its parts, emitted under one top node."""

    def __init__(self, g: Gltf, sid: str):
        self.g, self.sid = g, sid
        self.eq, self.title = STATIONS[sid]
        self.kit = Inside(g, self.title, (0.0, 0.0), 0.0, NO_GROUND)
        self.kit.extras[""] = self._extras("body", self.title, "")
        self.fans: list[tuple[str, tuple, str]] = []

    def _extras(self, key, name, info, shell=False, enclosed=False):
        out = {"equipmentId": self.eq, "assembly": self.sid, "part": name, "id": f"{self.sid}/{key}",
               "path": ["ORC çevrimi", self.title, name], "info": info}  # fmt: skip
        if shell:
            out["shell"] = True
        if enclosed:
            out["enclosed"] = True
        return out

    def part(self, key: str, name: str, info: str = "", shell: bool = False, enclosed: bool = False) -> str:
        return self.kit.group(key, self._extras(key, name, info, shell, enclosed))

    def emit(self, fan_meshes=None) -> int:
        top = self.g.node(self.title, extras={"station": self.sid, "equipmentId": self.eq})
        for label, mesh, extras in self.kit.meshes():
            self.g.node(label, mesh, extras=extras, parent=top)
        for k, (eq, hub, label) in enumerate(self.fans, start=1):
            mount = self.g.node(f"{eq} fan {k}", translation=hub, rotation=condensers.Q_UP_FROM_X,
                                extras={"equipmentId": eq}, parent=top)  # fmt: skip
            spin = self.g.node(f"{eq} fan {k} rotor", parent=mount, extras={
                "equipmentId": eq, "part": label, "id": f"{self.sid}/fan-{k}", "assembly": self.sid,
                "path": ["ORC çevrimi", self.title, label],
                "bind": {"signal": "fan_speed", "effect": "rotor", "ratio": condensers.FAN_RPM_PER_PERCENT,
                         "visual": condensers.FAN_VISUAL}})  # fmt: skip
            for fl, fm in fan_meshes:
                self.g.node(fl, fm, extras={"equipmentId": eq, "part": label}, parent=spin)
        return top


WALL = 0.03  # m, vessel walls (shown, not designed)
LIQUID = _style((0.30, 0.55, 0.82), 0.0, 0.15)  # n-pentane liquid
BUNDLE = _style((0.60, 0.46, 0.34), 0.6, 0.4)  # tube bundle
LAMINATION = _style((0.22, 0.23, 0.25), 0.6, 0.45)
COPPER = _style((0.62, 0.32, 0.16), 0.8, 0.35)
DOME = 0.45  # m, the vaporizers' vapour dome above the shell


def _drum(kit, x0, x1, y, z, r, style, group, saddles=True, axis="x"):
    """A solid horizontal vessel along x (or z) with dished heads, on two saddles."""
    u = X if axis == "x" else Z
    other = Z if axis == "x" else X
    base = np.array([0.0, y, 0.0]) + other * z
    p0, p1 = base + u * x0, base + u * x1
    kit.cylinder(p0, p1, r, sides=28, group=group, **style)
    for p, d in ((p0, -u), (p1, u)):
        kit.cylinder(p, p + d * r * 0.3, r, radius1=r * 0.75, sides=28, group=group, **style)
        kit.cylinder(
            p + d * r * 0.3, p + d * r * 0.45, r * 0.75, radius1=r * 0.3, sides=28, group=group, **style
        )
    if saddles:
        _saddles(kit, p0, p1, y, r, u, other, group)


def _saddles(kit, p0, p1, y, r, u, other, group):
    for t in (0.2, 0.8):
        c = p0 + (p1 - p0) * t
        kit.block(tuple(np.array([c[0], (y - r * 0.6) / 2, c[2]])), tuple(np.abs(u * 0.3 + Y * (y - r * 0.6) + other * r * 1.5)),
                  chamfer=0.01, group=group, **ex.SADDLE)  # fmt: skip


def _vessel(st: Station, key, name, info, x0, x1, y, z, r, supports=True) -> str:
    """A hollow horizontal vessel along x (a shell part): a WALL-thick barrel and dished heads,
    on saddles (a separate part) so a cut opens the barrel only."""
    kit = st.kit
    sh = st.part(key, name, info, shell=True)
    c = np.array([(x0 + x1) / 2, y, z])
    _ring(kit, c, X, r - WALL, r, x1 - x0, n=48, group=sh, **SHELL)
    for x, d in ((x0, -X), (x1, X)):
        p = np.array([x, y, z])
        kit.cylinder(p, p + d * r * 0.3, r, radius1=r * 0.75, sides=28, group=sh, **SHELL)
        kit.cylinder(
            p + d * r * 0.3, p + d * r * 0.45, r * 0.75, radius1=r * 0.3, sides=28, group=sh, **SHELL
        )
    if supports:
        sp = st.part(f"{key}-saddles", f"{name}: kaideler", "Çelik semer kaideler.")
        _saddles(kit, np.array([x0, y, z]), np.array([x1, y, z]), y, r, X, Z, sp)
    return sh


def _segment(b0, y0, r, level, below=True, n=24):
    """(b, h) outline of the part of a circle (centre b0, y0) below (or above) `level`."""
    t = math.acos(max(-1.0, min(1.0, (level - y0) / r)))
    angles = np.linspace(-t, t, n) if not below else np.linspace(t, 2 * math.pi - t, n)
    return [(b0 + r * math.sin(a), y0 + r * math.cos(a)) for a in angles]


def _bundle(st: Station, key, name, info, x0, x1, y, z, r_shell, r_b, dy, baffles: str) -> None:
    """Tube sheets, a tube bundle (radius r_b, its axis dy off the shell's) and its plates:
    'support' plates round the bundle (kettle) or alternating 'segmental' baffles across the
    shell, which make the shell-side fluid cross the tubes."""
    kit = st.kit
    g = st.part(key, name, info, enclosed=True)
    r_in = r_shell - WALL - 0.005
    for x in (x0 + 0.04, x1 - 0.04):
        kit.cylinder(
            np.array([x - 0.03, y, z]), np.array([x + 0.03, y, z]), r_in, sides=32, group=g, **ex.MACHINED
        )
    a, b = x0 + 0.1, x1 - 0.1
    cy = y + dy
    kit.cylinder(np.array([a, cy, z]), np.array([b, cy, z]), r_b * 0.9, sides=24, group=g, **BUNDLE)
    for k in range(16):  # the outer row of tubes
        t = 2 * math.pi * k / 16
        off = np.array([0.0, math.cos(t), math.sin(t)]) * r_b * 0.95
        kit.cylinder(
            np.array([a, cy, z]) + off, np.array([b, cy, z]) + off, 0.022, sides=6, group=g, **BUNDLE
        )
    count = max(3, int((b - a) / 1.1))
    for k in range(1, count + 1):
        x = a + (b - a) * k / (count + 1)
        if baffles == "support":
            kit.cylinder(np.array([x - 0.01, cy, z]), np.array([x + 0.01, cy, z]), r_b + 0.04, sides=28, group=g,
                         **ex.MACHINED)  # fmt: skip
        else:
            cut = y + (0.35 if k % 2 else -0.35) * r_in
            kit.prism(
                _segment(z, y, r_in, cut, below=bool(k % 2)), "a", x - 0.01, 0.02, group=g, **ex.MACHINED
            )


def _stub(kit, at, d, r, group, style=SHELL):
    """A nozzle stub from the shell to `at` (pointing along d) with a flange."""
    at = np.asarray(at, float)
    d = np.asarray(d, float)
    kit.cylinder(at - d * 0.35, at, r + 0.03, sides=16, group=group, **style)
    kit.cylinder(at - d * 0.06, at, r + 0.1, sides=16, group=group, **ex.MACHINED)


def draw(g: Gltf) -> list[Station]:
    sts = {sid: Station(g, sid) for sid in STATIONS}

    # Wells: cellar, casing spool, master and wing valves, the flow line out towards +x.
    st = sts["wells"]
    for k, z in enumerate(WELLS_Z, start=1):
        grp = st.part(
            f"well-{k}", f"Üretim kuyusu {k}", "Kuyu başı: kuyu bodrumu, ana vanalar, akış hattı çıkışı."
        )
        kit = st.kit
        kit.block((WELLS_X, 0.05, z), (2.2, 0.1, 2.2), chamfer=0.02, group=grp, **ex.CONCRETE)
        c = np.array([WELLS_X, 0.1, z])
        kit.cylinder(c, c + Y * 0.5, 0.32, sides=20, group=grp, **SHELL)
        kit.cylinder(c + Y * 0.5, c + Y * 2.1, 0.16, sides=16, group=grp, **SHELL)
        for h in (0.9, 1.6):
            kit.block(tuple(c + Y * h), (0.45, 0.35, 0.45), chamfer=0.03, group=grp, **VALVE)
            kit.cylinder(c + Y * h + Z * 0.25, c + Y * h + Z * 0.35, 0.22, sides=16, group=grp, **DARK)
        kit.cylinder(c + Y * 2.1, c + Y * 2.3, 0.22, sides=16, group=grp, **ex.MACHINED)
        _stub(kit, (WELLS_X + 0.7, 1.2, z), X, R_BRINE, grp)
    # Brine header (collector) along z.
    st = sts["brine-header"]
    grp = st.part("header", "Brine kolektörü", "Üç kuyunun akışını toplayıp eşanjörlere veren kolektör.")
    _drum(st.kit, HEADER_Z[0], HEADER_Z[1], HEADER_Y, HEADER_X, HEADER_R, SHELL, grp, axis="z")
    for z in WELLS_Z:
        _stub(st.kit, (HEADER_X - HEADER_R - 0.02, HEADER_Y, z), -X, R_BRINE, grp)
    _stub(st.kit, (HEADER_X + HEADER_R + 0.02, HEADER_Y, ROW_Z), X, R_BRINE, grp)

    # Vaporizers (kettles): the bundle low in the shell under the boiling pentane, a vapour dome
    # with a mesh demister over the outlet.
    for n in (1, 2):
        st = sts[f"vaporizer-{n}"]
        x0, x1 = VAP[n]
        roman = "I" if n == 1 else "II"
        sh = _vessel(st, "shell", f"Buharlaştırıcı {roman}",
                     "Kazan tipi buharlaştırıcı: brine borularda, pentan gövdede kaynar; buhar üstteki kubbeden "
                     "çıkar.", x0, x1, SHELL_Y, ROW_Z, VAP_R)  # fmt: skip
        vx = x1 - 1.5
        k = st.kit
        lo, hi = SHELL_Y + 0.55, SHELL_Y + VAP_R + DOME  # the dome: a hollow neck and its top plate
        _ring(k, np.array([vx, (lo + hi) / 2, ROW_Z]), Y, 0.4 - WALL, 0.4, hi - lo, n=40, group=sh, **SHELL)
        k.cylinder(
            np.array([vx, hi - WALL, ROW_Z]), np.array([vx, hi, ROW_Z]), 0.4, sides=28, group=sh, **SHELL
        )
        nz = st.part(
            "nozzles", f"Buharlaştırıcı {roman}: ağızlar", "Brine giriş-çıkış, pentan girişi, buhar çıkışı."
        )
        _stub(k, (x0 - 0.45, SHELL_Y, ROW_Z), -X, R_BRINE, nz)
        _stub(k, (x1 + 0.45, SHELL_Y, ROW_Z), X, R_BRINE, nz)
        _stub(k, (vx, SHELL_Y + VAP_R + DOME + 0.1, ROW_Z), Y, R_VAPOUR, nz)
        if n == 1:
            _stub(k, (x0 + 1.0, SHELL_Y, ROW_Z + VAP_R + 0.12), Z, R_LIQUID, nz)
        else:
            _stub(k, (x0 + 1.0, SHELL_Y + VAP_R + 0.12, ROW_Z), Y, R_LIQUID, nz)
        _bundle(st, "bundle", f"Buharlaştırıcı {roman}: boru demeti",
                "Brine'ın geçtiği boru demeti, ayna plakaları ve destek plakaları; gövdenin alt kısmında, sıvı "
                "pentanın içinde.", x0, x1, SHELL_Y, ROW_Z, VAP_R, 0.42, -0.12, "support")  # fmt: skip
        lv = st.part("liquid", f"Buharlaştırıcı {roman}: kaynayan pentan",
                     "Demetin üstünde kaynayan sıvı pentan yüzeyi; seviye demeti örtecek kadar tutulur.",
                     enclosed=True)  # fmt: skip
        level = SHELL_Y + 0.36
        r_in = VAP_R - WALL - 0.005
        half = math.sqrt(r_in**2 - (level - SHELL_Y) ** 2)
        k.block(
            ((x0 + x1) / 2, level, ROW_Z), (x1 - x0 - 0.2, 0.03, 2 * half), chamfer=0.0, group=lv, **LIQUID
        )
        dm = st.part("demister", f"Buharlaştırıcı {roman}: damla tutucu",
                     "Kubbenin altında tel örgü damla tutucu: buharla sürüklenen damlaları ayırır.", enclosed=True)  # fmt: skip
        dy = SHELL_Y + VAP_R - 0.16
        half = math.sqrt(r_in**2 - (dy - SHELL_Y) ** 2)
        k.block((vx, dy, ROW_Z), (1.2, 0.1, 2 * half), chamfer=0.0, group=dm, **DARK)

    # Preheaters: liquid-full shells, segmental baffles make the pentane cross the tubes.
    st = sts["preheaters"]
    for n in (1, 2):
        x0, x1 = PRE[n]
        roman = "I" if n == 1 else "II"
        _vessel(st, f"preheater-{n}", f"Ön ısıtıcı {roman}",
                "Gövde-boru ön ısıtıcı: soğumuş brine borularda, pentan gövdede kaynama noktasına ısınır.",
                x0, x1, SHELL_Y, ROW_Z, PRE_R)  # fmt: skip
        nz = st.part(
            f"preheater-{n}-nozzles", f"Ön ısıtıcı {roman}: ağızlar", "Brine ve pentan giriş-çıkışları."
        )
        _stub(st.kit, (x0 - 0.35, SHELL_Y, ROW_Z), -X, R_BRINE, nz)
        _stub(st.kit, (x1 + 0.35, SHELL_Y, ROW_Z), X, R_BRINE, nz)
        _stub(st.kit, (x0 + 1.0, SHELL_Y, ROW_Z - PRE_R - 0.12), -Z, R_LIQUID, nz)
        _stub(st.kit, (x1 - 1.0, SHELL_Y, ROW_Z + PRE_R + 0.12), Z, R_LIQUID, nz)
        _bundle(st, f"preheater-{n}-bundle", f"Ön ısıtıcı {roman}: boru demeti ve şaşırtma plakaları",
                "Boru demeti; segmanlı şaşırtma plakaları sıvı pentanı boruların üstünden bir aşağı bir yukarı "
                "geçirir. Gövde sıvıyla dolu, buhar boşluğu yok.", x0, x1, SHELL_Y, ROW_Z, PRE_R, 0.36, 0.0,
                "segmental")  # fmt: skip

    # Turbine-generator on one pedestal; turbine I at -x, turbine II at +x.
    gen = sts["generator"]
    k = gen.kit
    pd = gen.part("pedestal", "Kaide", "Betonarme türbin-jeneratör kaidesi.")
    k.block((0.0, 0.5, TG_Z), (20.0, 1.0, 3.2), "board_concrete", chamfer=0.04, group=pd)
    fr = gen.part("frame", "Jeneratör gövdesi", "Kaynaklı çelik gövde; statoru taşır.", shell=True)
    gx, gy0, gy1, gz = 2.5, 1.0, 3.6, 1.3
    w = 0.06
    for y in (gy0 + w / 2, gy1 - w / 2):
        k.block((0.0, y, TG_Z), (2 * gx, w, 2 * gz), chamfer=0.01, group=fr, **GENERATOR)
    for s in (-1, 1):
        k.block((0.0, (gy0 + gy1) / 2, TG_Z + s * (gz - w / 2)), (2 * gx, gy1 - gy0, w), chamfer=0.01, group=fr,
                **GENERATOR)  # fmt: skip
        k.block((s * (gx - w / 2), (gy0 + gy1) / 2, TG_Z), (w, gy1 - gy0, 2 * gz - 2 * w), chamfer=0.01, group=fr,
                **GENERATOR)  # fmt: skip
    cl = gen.part("cooler", "Hava soğutucu", "Gövdenin üstündeki hava-hava soğutucu.")
    k.block((0.0, 3.85, TG_Z), (3.6, 0.5, 2.0), chamfer=0.04, group=cl, **GENERATOR)
    cp = gen.part("couplings", "Kaplinler", "Türbinleri jeneratöre bağlayan kaplinler ve muhafazaları.")
    for s in (-1, 1):
        k.cylinder(np.array([s * 2.5, SHAFT_Y, TG_Z]), np.array([s * 4.0, SHAFT_Y, TG_Z]), 0.18, sides=16, group=cp,
                   **ex.MACHINED)  # fmt: skip
        k.block((s * 3.25, SHAFT_Y, TG_Z), (0.8, 0.6, 0.6), chamfer=0.02, group=cp, **GUARD)
    sr = gen.part("stator-rotor", "Stator ve rotor",
                  "Saç paketli stator ve sargı başları; içinde dört kutuplu rotor ve mil.", enclosed=True)  # fmt: skip
    c = np.array([0.0, SHAFT_Y, TG_Z])
    _ring(k, c, X, 0.78, 1.1, 3.6, n=56, group=sr, **LAMINATION)
    for s in (-1, 1):
        _ring(k, c + X * s * 1.95, X, 0.82, 1.05, 0.3, n=40, group=sr, **COPPER)
    k.cylinder(c - X * 1.75, c + X * 1.75, 0.72, sides=32, group=sr, **LAMINATION)
    k.cylinder(c - X * (gx - w), c + X * (gx - w), 0.18, sides=16, group=sr, **ex.MACHINED)

    for n in (1, 2):
        st = sts[f"turbine-{n}"]
        x0, x1 = TURB[n]
        roman = "I" if n == 1 else "II"
        k = st.kit
        cs = st.part("casing", f"Türbin {roman} gövdesi",
                     "Pentan buharıyla dönen türbinin gövdesi; çürük buhar eksenel çıkıştan reküperatöre gider.",
                     shell=True)  # fmt: skip
        c = np.array([(x0 + x1) / 2, SHAFT_Y, TG_Z])
        _ring(k, c, X, TURB_R - 0.06, TURB_R, x1 - x0, n=56, group=cs, **TURBINE)
        for s in (-1, 1):  # the horizontal split flanges on both sides
            k.block(((x0 + x1) / 2, SHAFT_Y, TG_Z + s * (TURB_R + 0.06)), (x1 - x0 + 0.1, 0.12, 0.14), chamfer=0.01,
                    group=cs, **TURBINE)  # fmt: skip
        in_x = x1 if n == 1 else x0  # the generator end
        out_x = x0 if n == 1 else x1
        d = -X if n == 1 else X
        _ring(k, np.array([in_x, SHAFT_Y, TG_Z]), X, 0.2, TURB_R, 0.06, n=40, group=cs, **TURBINE)
        k.cylinder(np.array([out_x, SHAFT_Y, TG_Z]), np.array([out_x, SHAFT_Y, TG_Z]) + d * 0.4, TURB_R,
                   radius1=R_EXHAUST + 0.05, sides=28, group=cs, **TURBINE)  # fmt: skip
        nz = st.part(
            "nozzles", f"Türbin {roman}: giriş ve çıkış", "Buhar girişi, giriş vanası, egzoz çıkışı."
        )
        _stub(k, (out_x + d[0] * 0.55, SHAFT_Y, TG_Z), d, R_EXHAUST, nz, TURBINE)
        _stub(k, (INLET[n], SHAFT_Y + TURB_R + 0.4, TG_Z), Y, R_VAPOUR, nz, TURBINE)
        k.block(
            (INLET[n] + 0.9, SHAFT_Y + TURB_R + 0.15, TG_Z), (0.5, 0.5, 0.5), chamfer=0.03, group=nz, **VALVE
        )
        rt = st.part("rotor", f"Türbin {roman}: kademeler ve mil",
                     "Kademe diskleri ve kanat halkaları, aralarında sabit nozul diyaframları; mil jeneratöre gider.",
                     enclosed=True)  # fmt: skip
        k.cylinder(np.array([out_x - d[0] * 0.1, SHAFT_Y, TG_Z]), np.array([in_x - d[0] * 0.6, SHAFT_Y, TG_Z]),
                   0.15, sides=16, group=rt, **ex.MACHINED)  # fmt: skip
        stages = 3
        for j in range(stages):
            x = in_x + d[0] * (0.9 + j * 1.2)  # from the inlet (generator end) towards the exhaust
            k.cylinder(np.array([x - 0.04, SHAFT_Y, TG_Z]), np.array([x + 0.04, SHAFT_Y, TG_Z]), 0.72, sides=32,
                       group=rt, **ex.MACHINED)  # fmt: skip
            _ring(
                k, np.array([x, SHAFT_Y, TG_Z]), X, 0.72, 0.98 + 0.02 * j, 0.1, n=72, group=rt, **ex.MACHINED
            )
            _ring(
                k,
                np.array([x - d[0] * 0.35, SHAFT_Y, TG_Z]),
                X,
                0.74,
                TURB_R - 0.06,
                0.05,
                n=60,
                group=rt,
                **TURBINE,
            )  # fmt: skip  nozzle diaphragm

    # Recuperators: vapour on the shell side across segmental baffles, the feed liquid in the tubes.
    for n in (1, 2):
        st = sts[f"recuperator-{n}"]
        x0, x1 = REC[n]
        roman = "I" if n == 1 else "II"
        _vessel(st, "shell", f"Reküperatör {roman}",
                "Türbinden çıkan sıcak buhar, kondensere gitmeden önce besleme sıvısını ısıtır.",
                x0, x1, SHAFT_Y, TG_Z, REC_R)  # fmt: skip
        nz = st.part("nozzles", f"Reküperatör {roman}: ağızlar", "Buhar giriş ve çıkışı.")
        _stub(st.kit, (x0 - 0.45, SHAFT_Y, TG_Z), -X, R_VAPOUR if n == 1 else R_EXHAUST, nz)
        _stub(st.kit, (x1 + 0.45, SHAFT_Y, TG_Z), X, R_EXHAUST if n == 1 else R_VAPOUR, nz)
        _bundle(st, "bundle", f"Reküperatör {roman}: buhar ve sıvı geçişleri",
                "Sıvı pentan kanatlı borularda, buhar gövde tarafında; segmanlı şaşırtma plakaları buharı "
                "boruların üstünden zikzak geçirir.", x0, x1, SHAFT_Y, TG_Z, REC_R, 0.55, 0.0, "segmental")  # fmt: skip

    # Air-cooled condensers: legs, finned bundles in an A, the fan deck with fan rings.
    for n in (1, 2):
        st = sts[f"condenser-{n}"]
        x0, x1 = COND[n]
        z0, z1 = COND_Z
        k = st.kit
        fr = st.part("frame", "Taşıyıcı çelik", "Bacaklar ve fan güvertesi.")
        for x in (x0 + 0.2, (x0 + x1) / 2, x1 - 0.2):
            for z in (z0 + 0.2, z1 - 0.2):
                k.block((x, (COND_DECK - 0.8) / 2, z), (0.25, COND_DECK - 0.8, 0.25), chamfer=0.0, group=fr,
                        **GALVANISED)  # fmt: skip
        k.block(((x0 + x1) / 2, COND_DECK, (z0 + z1) / 2), (x1 - x0, 0.15, z1 - z0), chamfer=0.01, group=fr,
                **GALVANISED)  # fmt: skip
        bd = st.part("bundles", "Kanatlı boru demetleri",
                     "Buhar kanatlı borularda yoğuşur; fanların çektiği hava borular arasından geçer.")  # fmt: skip
        for s in (-1, 1):
            t = s * math.radians(30)
            rot = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
            k.block(((x0 + x1) / 2, COND_DECK - 1.6, (z0 + z1) / 2 + s * 1.4), (x1 - x0 - 0.4, 0.3, 3.0), rot=rot,
                    chamfer=0.01, group=bd, **_style((0.55, 0.57, 0.55), 0.6, 0.5))  # fmt: skip
        hd = st.part(
            "headers", "Buhar ve kondensat kolektörleri", "Üstte buhar dağıtıcı, altta kondensat toplayıcı."
        )
        xc = -19.0 if n == 1 else 19.0
        _stub(k, (xc, 3.6, z1 + 0.4), Z, R_VAPOUR, hd)
        k.cylinder(np.array([x0 + 0.3, 3.6, z1 - 0.1]), np.array([x1 - 0.3, 3.6, z1 - 0.1]), 0.35, sides=20,
                   group=hd, **SHELL)  # fmt: skip
        k.cylinder(np.array([x0 + 0.3, 2.6, RECV_Z]), np.array([x1 - 0.3, 2.6, RECV_Z]), 0.18, sides=16, group=hd,
                   **SHELL)  # fmt: skip
        c_in = x1 if n == 1 else x0
        _stub(k, (c_in + (0.4 if n == 1 else -0.4), 2.6, RECV_Z), X if n == 1 else -X, R_LIQUID, hd)
        fs = st.part("fan-rings", "Fan halkaları", "Fan güvertesinde halkalar.")
        for j in range(FANS):
            x = x0 + (x1 - x0) * (j + 0.5) / FANS
            c = np.array([x, COND_DECK + 0.07, (z0 + z1) / 2])
            k.cylinder(c, c + Y * 0.9, FAN_D / 2 + 0.12, sides=32, caps=False, group=fs, **GALVANISED)
            st.fans.append((f"condenser-{n}", tuple(c + Y * 0.45), f"Fan {j + 1}"))

    # Condensate tanks: liquid pentane at its working level, a vortex breaker over the outlet.
    st = sts["receivers"]
    for n in (1, 2):
        x0, x1 = RECV[n]
        roman = "I" if n == 1 else "II"
        _vessel(st, f"receiver-{n}", f"Kondensat tankı {roman}",
                "Yoğuşan pentanın toplandığı yatay tank; besleme pompasını besler.", x0, x1, RECV_Y, RECV_Z,
                RECV_R)  # fmt: skip
        nz = st.part(
            f"receiver-{n}-nozzles", f"Kondensat tankı {roman}: ağızlar", "Giriş üstte, çıkış altta."
        )
        r_top = x0 + 0.75 if n == 1 else x1 - 0.75
        _stub(st.kit, (r_top, RECV_Y + RECV_R + 0.05, RECV_Z), Y, R_LIQUID, nz)
        _stub(st.kit, (FEED[n], RECV_Y - RECV_R - 0.02, RECV_Z), -Y, R_LIQUID, nz)
        lq = st.part(f"receiver-{n}-liquid", f"Kondensat tankı {roman}: sıvı pentan",
                     "Çalışma seviyesindeki sıvı pentan; çıkışın üstünde girdap kırıcı.", enclosed=True)  # fmt: skip
        r_in = RECV_R - WALL - 0.005
        st.kit.prism(_segment(RECV_Z, RECV_Y, r_in, RECV_Y + 0.05), "a", x0 + 0.02, x1 - x0 - 0.04, group=lq,
                     **LIQUID)  # fmt: skip
        for s in (-1, 1):  # vortex breaker: two crossed plates over the outlet
            st.kit.block((FEED[n], RECV_Y - r_in + 0.12, RECV_Z), (0.3 if s > 0 else 0.02, 0.2, 0.02 if s > 0 else 0.3),
                         chamfer=0.0, group=lq, **ex.MACHINED)  # fmt: skip

    # Feed pumps: vertical cans with a stack of impellers.
    st = sts["feedpumps"]
    for n in (1, 2):
        fx = FEED[n]
        roman = "I" if n == 1 else "II"
        k = st.kit
        c = np.array([fx, 0.0, FEED_Z])
        bs = st.part(
            f"pump-{n}",
            f"Besleme pompası {roman}",
            "Dikey kanlı besleme pompası: kaide, basma kafası, motor.",
        )
        k.block(tuple(c + Y * 0.1), (1.0, 0.2, 1.0), chamfer=0.02, group=bs, **ex.CONCRETE)
        k.cylinder(c + Y * 1.45, c + Y * 1.6, 0.4, sides=20, group=bs, **CAST)
        k.cylinder(c + Y * 1.6, c + Y * 2.5, 0.3, sides=20, group=bs, **MOTOR)
        _stub(k, (fx, 0.45, FEED_Z - 0.42), -Z, R_LIQUID, bs, CAST)
        _stub(k, (fx, 1.0, FEED_Z + 0.42), Z, R_LIQUID, bs, CAST)
        cs = st.part(f"pump-{n}-can", f"Besleme pompası {roman}: kan", "Pompa gövdesi (kan).", shell=True)
        _ring(k, c + Y * 0.825, Y, 0.27, 0.32, 1.25, n=32, group=cs, **CAST)
        k.cylinder(c + Y * 0.2, c + Y * 0.24, 0.32, sides=20, group=cs, **CAST)
        im = st.part(f"pump-{n}-impellers", f"Besleme pompası {roman}: çarklar",
                     "Mil üstünde dört kademeli çark: her kademe basıncı biraz daha yükseltir.", enclosed=True)  # fmt: skip
        k.cylinder(c + Y * 0.3, c + Y * 1.6, 0.04, sides=10, group=im, **ex.MACHINED)
        for j in range(4):
            y = 0.42 + j * 0.25
            k.cylinder(c + Y * (y - 0.04), c + Y * (y + 0.04), 0.22, sides=24, group=im, **ex.MACHINED)

    # Reinjection: a horizontal pump skid and the reinjection wellhead.
    st = sts["reinjection"]
    k = st.kit
    grp = st.part(
        "pump",
        "Reenjeksiyon pompası",
        "Soğumuş brine'ı reenjeksiyon kuyusuna basan pompa: şase, kaplin, motor.",
    )
    k.block((PUMP_X + 0.2, 0.15, ROW_Z), (3.0, 0.3, 1.0), chamfer=0.02, group=grp, **ex.SADDLE)
    k.block((PUMP_X + 0.25, 0.7, ROW_Z), (0.5, 0.45, 0.45), chamfer=0.02, group=grp, **GUARD)
    k.cylinder(np.array([PUMP_X + 0.5, 0.7, ROW_Z]), np.array([PUMP_X + 1.6, 0.7, ROW_Z]), 0.38, sides=24, group=grp,
               **MOTOR)  # fmt: skip
    _stub(k, (PUMP_X - 1.25, 0.7, ROW_Z), -X, R_BRINE, grp, CAST)
    _stub(k, (PUMP_X - 0.55, 1.25, ROW_Z), Y, R_BRINE, grp, CAST)
    cs = st.part("pump-casing", "Reenjeksiyon pompası: gövde", "Pompa gövdesi.", shell=True)
    pc = np.array([PUMP_X - 0.55, 0.7, ROW_Z])
    _ring(k, pc, X, 0.34, 0.4, 0.9, n=36, group=cs, **CAST)
    k.cylinder(np.array([PUMP_X - 1.02, 0.7, ROW_Z]), np.array([PUMP_X - 0.98, 0.7, ROW_Z]), 0.4, sides=36, group=cs,
               **CAST)  # fmt: skip
    _ring(k, np.array([PUMP_X - 0.1, 0.7, ROW_Z]), X, 0.06, 0.4, 0.04, n=36, group=cs, **CAST)
    im = st.part(
        "pump-impeller", "Reenjeksiyon pompası: çark", "Kapalı çark, kanatlar ve mil.", enclosed=True
    )
    k.cylinder(pc - X * 0.04, pc + X * 0.04, 0.3, sides=28, group=im, **ex.MACHINED)
    for j in range(6):  # vanes
        t = 2 * math.pi * j / 6
        rot = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
        e = rot @ Y
        k.block(
            tuple(pc - X * 0.1 + e * 0.17), (0.08, 0.22, 0.02), rot=rot, chamfer=0.0, group=im, **ex.MACHINED
        )
    k.cylinder(pc, np.array([PUMP_X + 0.25, 0.7, ROW_Z]), 0.05, sides=10, group=im, **ex.MACHINED)
    wg = st.part("well", "Reenjeksiyon kuyusu", "Soğumuş brine rezervuara geri basılır.")
    c = np.array([WELL_IN_X, 0.1, ROW_Z])
    k.block((WELL_IN_X, 0.05, ROW_Z), (2.2, 0.1, 2.2), chamfer=0.02, group=wg, **ex.CONCRETE)
    k.cylinder(c, c + Y * 0.5, 0.32, sides=20, group=wg, **SHELL)
    k.cylinder(c + Y * 0.5, c + Y * 2.1, 0.16, sides=16, group=wg, **SHELL)
    k.block(tuple(c + Y * 1.6), (0.45, 0.35, 0.45), chamfer=0.03, group=wg, **VALVE)
    _stub(k, (WELL_IN_X - 0.7, 1.2, ROW_Z), -X, R_BRINE, wg)
    return list(sts.values())


def draw_flow(g: Gltf) -> None:
    """Every segment its own mesh with u along the flow in metres (the tube's v mapped to u)."""
    kit = Inside(g, "Akış hatları", (0.0, 0.0), 0.0, NO_GROUND)
    for k, sg in enumerate(segments()):
        grp = kit.group(f"flow-{k:02d}", {"part": sg.name, "flow": {"loop": sg.loop, "medium": sg.medium}})
        kit.tube(
            sg.points,
            sg.radius,
            surface="flow",
            tint=FLOW_TINT[sg.medium],
            sides=18,
            caps=(False, False),
            group=grp,
            rough=0.5,
        )
    for buf in kit.buffers.values():
        uv = buf["uv"]
        uv[0::2], uv[1::2] = uv[1::2], uv[0::2]
    kit.emit()


# -- the scene ---------------------------------------------------------------------------------------
TAGS = {
    "well_1_flow": [WELLS_X + 2.5, 2.4, WELLS_Z[0]],
    "well_1_wellhead_temperature": [WELLS_X, 3.2, WELLS_Z[0]],
    "brine_supply_temperature": [-17.0, 2.6, ROW_Z],
    "brine_supply_flow": [-18.5, 2.6, ROW_Z],
    "exchanger_differential_pressure": [-11.0, 3.4, ROW_Z],
    "turbine_1_inlet_pressure": [INLET[1], 6.2, TG_Z],
    "turbine_1_inlet_temperature": [INLET[1] - 1.5, 5.8, TG_Z],
    "turbine_1_working_fluid_flow": [-9.0, 5.8, 3.5],
    "turbine_2_inlet_pressure": [INLET[2], 6.2, TG_Z],
    "turbine_2_inlet_temperature": [INLET[2] + 1.5, 5.8, TG_Z],
    "turbine_2_working_fluid_flow": [1.0, 5.8, 3.5],
    "active_power": [0.0, 5.0, TG_Z],
    "condenser_1_condensing_pressure": [-19.0, 4.4, -4.5],
    "condenser_1_condensate_temperature": [-10.0, 3.4, RECV_Z],
    "condenser_1_fan_speed": [-16.5, COND_DECK + 2.2, -9.0],
    "condenser_2_condensing_pressure": [19.0, 4.4, -4.5],
    "condenser_2_condensate_temperature": [10.0, 3.4, RECV_Z],
    "condenser_2_fan_speed": [16.5, COND_DECK + 2.2, -9.0],
    "outdoor_air_temperature": [0.0, COND_DECK + 3.0, -11.0],
    "reinjection_temperature": [24.0, 3.0, ROW_Z],
    "auxiliary_power": [0.0, 1.6, -4.2],
}


STATION_TAGS = {  # the channel labels each station's view has to show
    "wells": ("well_1_flow", "well_1_wellhead_temperature"),
    "brine-header": ("brine_supply_temperature", "brine_supply_flow"),
    "vaporizer-1": ("exchanger_differential_pressure",),
    "turbine-1": ("turbine_1_inlet_pressure", "turbine_1_inlet_temperature", "turbine_1_working_fluid_flow"),
    "turbine-2": ("turbine_2_inlet_pressure", "turbine_2_inlet_temperature", "turbine_2_working_fluid_flow"),
    "generator": ("active_power", "auxiliary_power"),
    "condenser-1": ("condenser_1_condensing_pressure", "condenser_1_fan_speed"),
    "condenser-2": ("condenser_2_condensing_pressure", "condenser_2_fan_speed"),
    "receivers": ("condenser_1_condensate_temperature", "condenser_2_condensate_temperature"),
    "reinjection": ("reinjection_temperature",),
}
HALF_FOV = math.radians(20.0)  # a little inside a 45 degree vertical field of view
ELEVATION = math.radians(30.0)
AZIMUTH = math.radians(-20.0)  # from the +z side, a little from -x


def _from(look, distance) -> dict:
    d = np.array(
        [
            math.sin(AZIMUTH) * math.cos(ELEVATION),
            math.sin(ELEVATION),
            math.cos(AZIMUTH) * math.cos(ELEVATION),
        ]
    )
    at = np.asarray(look, float) + d * distance
    return {"at": [round(float(v), 2) for v in at], "look": [round(float(v), 2) for v in look]}


def views() -> dict:
    """The overview on the whole slab; each station 3-4 diameters off, 30 degrees up, its tags and
    the ends of its pipes in frame."""
    out = {"overview": _from((0.0, 0.0, 0.5), 64.0)}
    for sid, boxes in bodies().items():
        lo = np.min([b[0] for b in boxes], axis=0)
        hi = np.max([b[1] for b in boxes], axis=0)
        size = hi - lo
        diameter = float(sorted(size)[1])  # the middle extent: a vessel's diameter, a bank's width
        pts = [np.array([x, y, z]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        pts += [np.asarray(TAGS[t], float) for t in STATION_TAGS.get(sid, ())]
        look = (np.min(pts, axis=0) + np.max(pts, axis=0)) / 2
        reach = max(float(np.linalg.norm(p - look)) for p in pts)
        out[sid] = _from(look, max(3.5 * diameter, reach / math.sin(HALF_FOV), 9.0))
    return out


def scene(site_id: str) -> bytes:
    g = Gltf("yont.io plants JES ORC cycle")
    ex.materials(g)
    slab = Inside(g, "Döşeme", (0.0, 0.0), 0.0, NO_GROUND)
    slab.block((0.0, -0.15, 0.0), (62.0, 0.3, 28.0), "slab", chamfer=0.02)
    slab.emit()
    fan = condensers.fan_meshes(g, FAN_D)
    sts = draw(g)
    for st in sts:
        st.emit(fan)
    draw_flow(g)
    viewpoints, names = views(), {"overview": "Genel"}
    names.update({sid: t for sid, (_, t) in STATIONS.items()})
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "cycle",
        "title": "ORC çevrimi",
        "revision": "jes-cycle-r2",
        "datum": 0.0,
        "axes": "metres; y up; slab at y = 0; x along the brine (wells -x, reinjection +x), z across",
        "viewpoints": viewpoints,
        "viewpointNames": names,
        "names": {sid: t for sid, (_, t) in STATIONS.items()},
        "tags": TAGS,
        "layout": {"cut_y": SHELL_Y},  # the brine-row vessel axes; the turbine row is at SHAFT_Y
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 2.0,
            "maxDistance": 120.0,
            "near": 0.05,
            "box": [-60.0, -1.0, -45.0, 60.0, 50.0, 55.0],
        },
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-32.0, -1.0, -15.0, 32.0, 10.0, 15.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the cycle scene: python -m plants.jes.flowmodel --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-cycle.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

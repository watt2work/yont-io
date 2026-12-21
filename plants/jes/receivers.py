"""The JES condensate tanks: one horizontal receiver per level under its condenser bank's drain,
holding the liquid n-pentane the feed pumps draw; with its level instruments, relief valve and
drain; as the site's tanks and as a scene of their own (`<site>-receivers.glb`, the shell
opened onto the liquid, the inlet baffle and the vortex breaker).

Tank frame (the site's plant frame): the axis along a, y absolute, the slab at `gy`.

Reference card (3D standard, part 4)
- Condensed n-pentane from the air-cooled condensers drains by gravity to a receiver and the
  feed pumps draw from it (Mis-1 paper: condensers -> feed pumps; Ormat OEC flow sheets). Its
  low level sets the feed pumps' suction head (plants.jes.feedpumps: RECEIVER_LOW 1.55 m).
- ASSUMPTION (not public): Ø1.6 m x 6.0 m horizontal carbon-steel vessels (~11 m3), 2:1
  elliptical heads, axis 1.85 m over the slab on two saddles; the condensate in through a dip
  pipe onto a baffle, out at the bottom through a vortex breaker; a magnetic level gauge and a
  guided-wave radar transmitter with a low-level switch (the feed pumps' trip); one relief valve
  venting upwards; pressure and temperature; a drain; the liquid shown at half.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the shell is a shell, the far half cut, the liquid and the
  internals `enclosed` (drawn only in the scene).
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..core.parts import GALVANISED, paint
from ..res.nacelle import NO_GROUND, Inside, Parts
from . import exchangers as ex
from .feedpumps import RECEIVER_LOW
from .machine import RED, VALVE, Maker, X, Y, Z, _flange, _pipe, _transmitter
from .pentane import PENTANE_LIQUID

DIAMETER = 1.6  # m
LENGTH = 6.0  # m overall
HEAD = DIAMETER / 4  # m, 2:1 elliptical
AXIS = 1.85  # m over the slab: 1.05 m clear under the shell (feedpumps.RECEIVER_LOW counts on it)
IN_A, MAKEUP_A = -0.35 * LENGTH, 0.35 * LENGTH  # m from the centre along a: top nozzles
IN_R, MAKEUP_R, OUT_R = 0.12, 0.08, 0.15  # m
NOZZLE = 0.5  # m, the top nozzles' faces over the shell
OUT_DROP = 0.25  # m, the outlet's face under the shell
LEVEL = 0.5  # the liquid's fraction of the diameter in the scene
SHELL = dict(surface="paint", tint=paint((0.62, 0.64, 0.62)), rough=0.55)


def volume() -> float:
    r = DIAMETER / 2
    return math.pi * r * r * (LENGTH - 2 * HEAD) + 2 * math.pi * DIAMETER**3 / 24


def low_level() -> float:
    """m over the slab: the low-level switch, the feed pumps' trip (feedpumps.RECEIVER_LOW)."""
    return RECEIVER_LOW


def _steps(r: float, n: int = 4):
    return [(HEAD * math.sin(t), r * math.cos(t)) for t in np.linspace(0.0, math.pi / 2 * 0.95, n + 1)]


def tank(make: Maker, base, eq: str, inside: bool, name: str) -> tuple[list[Kit], dict]:
    """One condensate tank, its centre at `base` (a, slab top, b); returns its kit and the open
    ends (a, h, b) of `in` and `makeup` (top) and `out` (bottom)."""
    a0, gy, b0 = (float(v) for v in base)
    kit = make(name)
    ex.materials(kit.g)
    part = Parts(kit, eq, eq, ["Kondensat tankları", name])
    r, half = DIAMETER / 2, LENGTH / 2 - HEAD
    h = gy + AXIS
    c = np.array([a0, h, b0])

    def at(da, dh=0.0, db=0.0):
        return c + X * da + Y * dh + Z * db

    sd = part("saddles", "Eyerler ve kaideler", "İki beton kaide üstünde çelik eyer; biri kayar (ısıl genleşme).",
              sub=["Temel"])  # fmt: skip
    for sa in (-0.3 * LENGTH, 0.3 * LENGTH):
        kit.block((a0 + sa, gy + 0.25, b0), (0.8, 0.5, DIAMETER + 0.4), chamfer=0.03, group=sd, **ex.CONCRETE)
        top = h - r * 0.7
        kit.block((a0 + sa, (gy + 0.5 + top) / 2, b0), (0.25, top - gy - 0.5, DIAMETER * 0.8), chamfer=0.01,
                  group=sd, **ex.SADDLE)  # fmt: skip
        prof = [
            (b0 + (r + 0.015) * math.cos(t), h + (r + 0.015) * math.sin(t))
            for t in np.linspace(-0.82 * math.pi, -0.18 * math.pi, 14)
        ]
        prof += [
            (b0 + (r - 0.01) * math.cos(t), h + (r - 0.01) * math.sin(t))
            for t in np.linspace(-0.18 * math.pi, -0.82 * math.pi, 14)
        ]
        kit.prism(prof, "a", a0 + sa - 0.2, 0.4, group=sd, **ex.SADDLE)

    sh = part("shell", "Tank gövdesi",
              f"Yatay kondensat tankı, Ø{DIAMETER:.1f} m x {LENGTH:.1f} m, ~{volume():.0f} m³; kondenserden "
              "yerçekimiyle akan sıvı pentanı toplar, besleme pompaları buradan emer. Düşük seviyesi pompaların "
              "emme basıncını (NPSH) belirler.", sub=["Tank"], shell=True)  # fmt: skip
    kit.cylinder(at(-half), at(half), r, sides=32, caps=False, group=sh, **SHELL)
    steps = _steps(r)
    for sgn in (-1, 1):
        for (x0, r0), (x1, r1) in zip(steps, steps[1:], strict=False):
            kit.cylinder(
                at(sgn * (half + x0)), at(sgn * (half + x1)), r0, radius1=r1, sides=32, group=sh, **SHELL
            )

    nz = part("nozzles", "Nozullar, emniyet ventili, drenaj",
              "Üstte: kondensat girişi, takviye girişi, emniyet ventili (yukarı boşaltır), basınç ve sıcaklık; "
              "altta: pompa emiş çıkışı ve drenaj vanası.", sub=["Tank"])  # fmt: skip
    ends = {}
    for key, da, rn in (("in", IN_A, IN_R), ("makeup", MAKEUP_A, MAKEUP_R)):
        tip = at(da, r + NOZZLE)
        ex._nozzle(kit, at(da, r * 0.9), tip, rn, nz, SHELL, 8)
        ends[key] = tuple(float(v) for v in tip)
    out = at(0.0, -r - OUT_DROP)
    ex._nozzle(kit, at(0.0, -r * 0.9), out, OUT_R, nz, SHELL, 8)
    ends["out"] = tuple(float(v) for v in out)
    dr = at(-half + 0.5, -r - 0.35)
    kit.cylinder(at(-half + 0.5, -r * 0.9), dr, 0.04, sides=10, group=nz, **SHELL)
    ex._valve(kit, dr + Y * 0.12, Y, 0.04, nz)
    root = at(0.9, r * 0.9)
    body = root + Y * 0.45
    kit.cylinder(root, body - Y * 0.1, 0.06, sides=12, group=nz, **SHELL)
    _flange(kit, body - Y * 0.1, Y, 0.05, 0.11, 0.04, 6, nz, SHELL)
    kit.block(body, (0.18, 0.2, 0.18), chamfer=0.02, group=nz, **VALVE)
    kit.cylinder(
        body + Y * 0.1, body + Y * 0.5, 0.06, radius1=0.045, sides=12, group=nz, **VALVE
    )  # spring bonnet
    vent = body + Z * 0.3
    _pipe(
        kit, [body, vent, vent + Y * 2.4], 0.05, ex.MACHINED, nz
    )  # discharge up, clear of the walkway height
    _transmitter(kit, at(-0.4, r * 0.95), Y, nz)
    _transmitter(kit, at(-0.15, r * 0.95), Y, nz)

    lv = part("level", "Seviye göstergesi ve transmitteri",
              "Manyetik seviye göstergesi (turuncu bayrak) ve dalga kılavuzlu radar transmitter; düşük seviye "
              "anahtarı besleme pompalarını kavitasyondan korumak için durdurur. Seviye, kondensere ne kadar "
              "pentan biriktiğini de gösterir.", sub=["Enstrüman"])  # fmt: skip
    gz = -(r + 0.3)
    ga = half - 0.3
    for dh in (-r * 0.75, r * 0.75):
        _pipe(kit, [at(ga, dh, -math.sqrt(r * r - dh * dh) + 0.05), at(ga, dh, gz)], 0.022, ex.MACHINED, lv)
    kit.cylinder(at(ga, -r * 0.8, gz), at(ga, r * 0.8, gz), 0.04, sides=12, group=lv, **ex.STAINLESS)
    kit.block(at(ga, -r * 0.2, gz - 0.045), (0.05, r * 0.9, 0.015), chamfer=0.0, group=lv, **ex.ORANGE)
    _transmitter(kit, at(ga, r * 0.8, gz), Y, lv)
    rd = at(-half + 1.2, r * 0.9)
    kit.cylinder(rd, rd + Y * 0.35, 0.06, sides=12, group=lv, **SHELL)
    kit.block(rd + Y * 0.45, (0.16, 0.2, 0.16), chamfer=0.02, group=lv, **ex.MACHINED)  # radar head
    sw = at(-half + 1.8, -r * 0.35, -math.sqrt(r * r - (r * 0.35) ** 2))
    _pipe(kit, [sw, sw - Z * 0.3], 0.03, ex.MACHINED, lv)
    kit.block(sw - Z * 0.38, (0.12, 0.16, 0.1), chamfer=0.01, group=lv, **RED)  # low-level switch
    kit.block((a0 + ga, gy + 0.6, b0 + gz - 0.4), (0.05, 1.2, 0.05), chamfer=0.0, group=lv, **GALVANISED)

    if inside:
        cut = part("shell_cut", "Gövde kesiti", "Kesitte: gövdenin ve başlıkların uzak yarısı.", sub=["Tank"],
                   enclosed=True)  # fmt: skip

        def half_ring(x0, x1, r0, r1, n=20):
            outer = [
                (b0 + r1 * math.cos(t), h + r1 * math.sin(t))
                for t in np.linspace(math.pi / 2, 1.5 * math.pi, n)
            ]
            inner = [
                (b0 + r0 * math.cos(t), h + r0 * math.sin(t))
                for t in np.linspace(1.5 * math.pi, math.pi / 2, n)
            ]
            kit.prism(outer + inner, "a", a0 + x0, x1 - x0, group=cut, **SHELL)

        half_ring(-half, half, r - 0.02, r)
        for sgn in (-1, 1):
            for (x0, r0), (x1, r1) in zip(steps, steps[1:], strict=False):
                xa, xb = sorted((sgn * (half + x0), sgn * (half + x1)))
                half_ring(xa, xb, min(r0, r1) - 0.02, max(r0, r1))

        lq = part("internals", "Sıvı pentan, giriş bölmesi, girdap kırıcı",
                  f"Kesitte: sıvı pentan (%{LEVEL * 100:.0f}, ~{LEVEL * volume():.0f} m³). Kondensat daldırma "
                  "borusuyla girer ve bir bölme levhasına çarpar (yüzey çalkalanmaz); çıkışın üstündeki çapraz "
                  "levhalar girdabı kırar, pompa buhar yutmaz.", sub=["Tank"], enclosed=True)  # fmt: skip
        ri = r - 0.025
        lvl = -1.0 + 2.0 * LEVEL
        t0 = math.asin(lvl)
        seg = [(b0, h + lvl * ri)]
        seg += [
            (b0 + ri * math.cos(t), h + ri * math.sin(t))
            for t in np.linspace(-math.pi / 2, -math.pi - t0, 16)
        ]
        kit.prism(seg, "a", a0 - half, 2 * half, group=lq, **PENTANE_LIQUID)
        for sgn in (-1, 1):
            for (x0, r0), (x1, r1) in zip(steps, steps[1:], strict=False):
                rr = (r0 + r1) / 2 - 0.025
                if rr <= abs(lvl) * ri + 0.02:
                    continue
                t1 = math.asin(max(-1.0, min(1.0, lvl * ri / rr)))
                sg = [(b0, h + lvl * ri)]
                sg += [
                    (b0 + rr * math.cos(t), h + rr * math.sin(t))
                    for t in np.linspace(-math.pi / 2, -math.pi - t1, 10)
                ]
                xa, xb = sorted((sgn * (half + x0), sgn * (half + x1)))
                kit.prism(sg, "a", a0 + xa, xb - xa, group=lq, **PENTANE_LIQUID)
        kit.cylinder(at(IN_A, r * 0.9), at(IN_A, -r * 0.45), IN_R - 0.02, sides=14, group=lq, **ex.STAINLESS)
        kit.block(
            at(IN_A + 0.35, -r * 0.45), (0.02, r * 0.9, r * 1.2), chamfer=0.0, group=lq, **ex.STAINLESS
        )  # baffle
        for rot in (0.0, math.pi / 2):  # vortex breaker: two crossed plates over the outlet
            e = Z * math.cos(rot) + X * math.sin(rot)
            kit.block(at(0.0, -r + 0.12), tuple(np.abs(e * 0.5 + Y * 0.2 + (X if rot == 0 else Z) * 0.015)),
                      chamfer=0.0, group=lq, **ex.STAINLESS)  # fmt: skip
        kit.cylinder(
            at(0.0, -r + 0.23), at(0.0, -r + 0.25), 0.3, sides=16, group=lq, **ex.STAINLESS
        )  # cap plate
    return [kit], ends


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """Both condensate tanks side by side on a slab, one opened."""
    g = Gltf("yont.io plants JES condensate tanks")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    slab = make("Zemin")
    slab.block((0.0, -0.1, 0.0), (16.0, 0.2, 10.0), "slab", chamfer=0.02)
    slab.emit()
    for k, b in enumerate((-2.0, 2.0), start=1):
        kits, _ = tank(make, (0.0, 0.0, b), f"receiver-{k}", k == 2, f"Kondensat tankı {'I' * k}")
        for kt in kits:
            kt.emit()
    viewpoints = {
        "overview": {"at": [7.5, 4.5, -8.0], "look": [0.0, 1.6, 0.0]},
        "level": {"at": [5.0, 2.2, -4.5], "look": [2.4, 1.8, -2.9]},
        "inside": {"at": [1.0, 3.4, 6.5], "look": [0.0, 1.5, 2.0]},
        "top": {"at": [-3.5, 4.8, -3.5], "look": [-0.5, 2.8, -2.0]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "receivers",
        "title": "Kondensat tankları",
        "revision": "jes-receivers-r1",
        "datum": 0.0,
        "axes": "metres; slab at y = 0; x along the tanks' axes; tank I at -z, tank II (opened) at +z",
        "viewpoints": viewpoints,
        "viewpointNames": {"overview": "Tanklar", "level": "Seviye", "inside": "İçi", "top": "Üst nozullar"},
        "names": {"receiver-1": "Kondensat tankı I", "receiver-2": "Kondensat tankı II"},
        "labels": [
            {"text": "Kondensat tankı I", "at": [0.0, 3.4, -2.0], "equipmentId": "receiver-1"},
            {"text": "Kondensat tankı II", "at": [0.0, 3.4, 2.0], "equipmentId": "receiver-2"},
        ],  # fmt: skip
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.3,
            "maxDistance": 40.0,
            "near": 0.02,
            "box": [-14.0, -1.0, -14.0, 14.0, 12.0, 14.0],
            "targetBox": [-6.0, 0.0, -5.0, 6.0, 5.0, 5.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-8.0, -1.0, -6.0, 8.0, 7.0, 6.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the condensate tanks scene: python -m plants.jes.receivers --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-receivers.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

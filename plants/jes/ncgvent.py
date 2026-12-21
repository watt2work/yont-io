"""The JES gas vent: the non-condensable gas (almost all CO2) and the little steam left with it,
released from the top of vaporizer II through a vent pot, a pressure control valve and a riser;
as the site's vent (on vaporizer II's vent nozzle) and as a scene of its own
(`<site>-ncgvent.glb`, the pot opened onto its demister).

Frame: the plant frame, y absolute; everything hangs off the vent nozzle's flange face `tip`.

Reference card (3D standard, part 4)
- At Ormat two-level plants with separators the separator steam condenses in the level 2
  vaporizer and the CO2 leaves from its top; the steam condenses above atmospheric pressure, so
  no compressor or vacuum pump is needed (Layman, Stanford 2017, on Dora II and Zorlu
  Alaşehir). At Gürmat's Ormat units the gas is "vented through a vessel on top of the
  vaporizer", with a little steam, no stack and no H2S treatment (EBRD EIA addendum). Mis-1
  ("M-1, Gediz, 2018, 12.3 MW") released 22.2 t/h CO2 at start-up and 12.0 t/h in Aug 2019
  (Akın, Stanford 2020, table 1); the gas is >96 % CO2. Nearby the gas comes off at ~7-8 bar.
- ASSUMPTION (not public for Mis-1): a Ø0.7 m vent pot bolted on the DN250 vent nozzle (what
  condenses runs back into the shell), a demister pad, a DN150 outlet with a gate valve and a
  pressure control valve (with a manual bypass) holding the shell's pressure, a DN300 riser
  about 9 m over the slab, open upwards, with a low-point drain; pressure transmitter, gauge
  glass, temperature.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the pot is a shell, its cut and demister `enclosed`.
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..res.nacelle import NO_GROUND, Inside, Parts, _ring
from . import exchangers as ex
from .machine import Maker, X, Y, Z, _flange, _pipe, _transmitter
from .wells import control_valve

CO2_TH = (22.24, 12.02)  # t/h: Mis-1 at start-up (2018) and in August 2019 (Akın 2020)
POT_R = 0.35  # m
NECK = 0.22  # m, the neck from the nozzle's face to the pot's bottom cone
POT_H = (0.38, 1.78)  # m over the nozzle's face: the pot's tangent lines
OUTLET_R = 0.08  # m, DN150
RISER_R = 0.15  # m, DN300
RUN_H = 2.25  # m over the face: the outlet's horizontal run
RISER_A = -1.5  # m along a from the nozzle: the riser
RISER_TOP = 6.5  # m over the face
STEEL = ex.PAINTED


def riser_velocity() -> float:
    """m/s of the start-up CO2 at atmospheric pressure (~1.8 kg/m3) in the riser."""
    return CO2_TH[0] / 3.6 / 1.8 / (math.pi * RISER_R**2)


def vent(make: Maker, tip, eq: str, inside: bool, name: str, neck: bool = True) -> tuple[list[Kit], dict]:
    """The vent on the nozzle face `tip` (a, h, b); returns its kit, `in` (the pot's inlet, NECK over
    the face) and `top` (the riser's open end). Without `neck` the site's vent line draws the neck."""
    t = np.asarray(tip, float)
    kit = make(name)
    ex.materials(kit.g)
    part = Parts(kit, eq, eq, ["Gaz tahliyesi", name])

    def up(h, da=0.0, db=0.0):
        return t + Y * h + X * da + Z * db

    pot = part("pot", "Tahliye kabı",
               f"Buharlaştırıcı II'nin tahliye nozuluna bağlı dikey kap, Ø{2 * POT_R:.1f} m. Yoğuşmayan gazlar "
               f"(%96'dan fazlası CO₂; Mis-1'de {CO2_TH[1]:.0f}-{CO2_TH[0]:.0f} t/h) ve az bir buhar buradan çıkar; "
               "yoğuşan su gövdeye geri akar.", sub=["Tahliye"], shell=True)  # fmt: skip
    _flange(kit, t, Y, 0.11, 0.24, 0.05, 12, pot, STEEL)
    if neck:
        kit.cylinder(t, up(NECK), 0.13, sides=16, group=pot, **STEEL)
    kit.cylinder(up(0.22), up(POT_H[0]), 0.13, radius1=POT_R, sides=24, group=pot, **STEEL)
    kit.cylinder(up(POT_H[0]), up(POT_H[1]), POT_R, sides=24, caps=False, group=pot, **STEEL)
    kit.cylinder(up(POT_H[1]), up(POT_H[1] + 0.12), POT_R, radius1=0.2, sides=24, group=pot, **STEEL)
    kit.cylinder(up(POT_H[1] + 0.12), up(POT_H[1] + 0.18), 0.2, radius1=OUTLET_R + 0.01, sides=24, group=pot,
                 **STEEL)  # fmt: skip
    _flange(
        kit, up(1.05), Y, POT_R - 0.01, POT_R + 0.06, 0.06, 16, pot, STEEL
    )  # body flange (the demister out)

    ins = part("instruments", "Basınç, sıcaklık, seviye camı",
               "Basınç transmitteri kontrol vanasını sürer (gövde basıncını sabit tutar); sıcaklık; kaptaki suyu "
               "gösteren seviye camı.", sub=["Enstrüman"])  # fmt: skip
    _transmitter(kit, up(1.55, 0.0, -POT_R), -Z, ins)  # pressure, above the gauge glass
    _transmitter(kit, up(1.5, POT_R, 0.0), X, ins)
    for h in (0.55, 1.25):
        _pipe(kit, [up(h, 0.0, -POT_R), up(h, 0.0, -POT_R - 0.15)], 0.02, ex.MACHINED, ins)
    kit.cylinder(up(0.5, 0.0, -POT_R - 0.15), up(1.3, 0.0, -POT_R - 0.15), 0.03, sides=10, group=ins,
                 material="glass")  # fmt: skip

    vl = part("valves", "Kontrol vanası, vanalar ve baypas",
              "DN150 çıkışta sürgülü vana ve basınç kontrol vanası; bakımda elle kullanılan baypas vanası.",
              sub=["Tahliye"])  # fmt: skip
    top = up(POT_H[1] + 0.18)
    run = up(RUN_H)
    a_gate, a_pcv, a_out = -0.45, -0.95, RISER_A + 0.3
    _pipe(kit, [top, run, up(RUN_H, a_out)], OUTLET_R, STEEL, vl)
    ex._valve(kit, up(RUN_H, a_gate), X, OUTLET_R, vl)
    control_valve(kit, up(RUN_H, a_pcv), X, OUTLET_R, vl)
    by = 0.6
    _pipe(
        kit, [up(RUN_H, -0.2), up(RUN_H + by, -0.2), up(RUN_H + by, -1.25), up(RUN_H, -1.25)], 0.04, STEEL, vl
    )
    ex._valve(kit, up(RUN_H + by, -0.72), X, 0.04, vl)
    for da in (-0.2, -1.25):
        kit.cylinder(up(RUN_H + 0.04, da), up(RUN_H + 0.12, da), 0.05, sides=10, group=vl, **STEEL)

    rs = part("riser", "Tahliye borusu",
              f"DN300 dikey boru, açık ucu zeminden ~{t[1] + RISER_TOP - 0.0:.0f} m kotta; CO₂ havadan ağır "
              f"olduğu için gaz yükseğe ve hızla (~{riser_velocity():.0f} m/s) atılır. Alt ucunda drenaj; kaba "
              "iki kelepçeyle tutturulmuş.", sub=["Tahliye"])  # fmt: skip
    rb = up(RUN_H, RISER_A)
    kit.cylinder(
        up(RUN_H, a_out),
        up(RUN_H, RISER_A + RISER_R),
        OUTLET_R,
        radius1=RISER_R * 0.8,
        sides=16,
        group=rs,
        **STEEL,
    )  # fmt: skip  reducer
    low = up(0.9, RISER_A)
    kit.cylinder(low, up(RISER_TOP, RISER_A), RISER_R, sides=20, group=rs, **STEEL)
    _ring(
        kit, up(RISER_TOP - 0.06, RISER_A), Y, RISER_R - 0.01, RISER_R + 0.03, 0.06, n=20, group=rs, **STEEL
    )
    kit.cylinder(low, low - Y * 0.08, RISER_R + 0.02, sides=20, group=rs, **STEEL)  # cap
    ex._valve(kit, low - Y * 0.2, Y, 0.03, rs)
    kit.cylinder(low - Y * 0.08, low - Y * 0.35, 0.02, sides=6, group=rs, **STEEL)
    for h in (1.1, 1.65):
        p0, p1 = up(h, -POT_R), up(h, RISER_A + RISER_R)
        kit.block(tuple((p0 + p1) / 2), (float(p0[0] - p1[0]), 0.08, 0.1), chamfer=0.0, group=rs, **ex.SADDLE)
        _ring(kit, up(h, RISER_A), Y, RISER_R, RISER_R + 0.02, 0.1, n=16, group=rs, **ex.SADDLE)
    _ = rb

    if inside:
        cut = part("pot_cut", "Kap kesiti ve demister",
                   "Kesitte: kabın uzak yarısı; üstte gazın taşıdığı damlaları tutan tel örgü demister, altta "
                   "suyun gövdeye döndüğü boyun.", sub=["Tahliye"], enclosed=True)  # fmt: skip
        a0, b0 = t[0], t[2]

        def half(h0, h1, r0, r1):
            """The far (-b) half of a ring r0..r1 from h0 to h1 over the face."""
            outer = [(a0 + r1 * math.cos(q), b0 - r1 * math.sin(q)) for q in np.linspace(0.0, math.pi, 16)]
            inner = [(a0 + r0 * math.cos(q), b0 - r0 * math.sin(q)) for q in np.linspace(math.pi, 0.0, 16)]
            kit.prism((outer + inner)[::-1], "h", t[1] + h0, h1 - h0, group=cut, **STEEL)

        half(0.0, 0.22, 0.115, 0.13)  # the neck
        cone = np.linspace(0.22, POT_H[0], 4)
        for k in range(3):  # the bottom cone, stepped
            rr = 0.13 + (POT_R - 0.13) * (k + 1) / 3
            half(float(cone[k]), float(cone[k + 1]), 0.13 + (POT_R - 0.13) * k / 3 - 0.012, rr)
        half(POT_H[0], POT_H[1], POT_R - 0.012, POT_R)
        half(POT_H[1], POT_H[1] + 0.12, 0.2 - 0.012, POT_R)  # the top head, stepped
        half(POT_H[1] + 0.12, POT_H[1] + 0.18, OUTLET_R, 0.2)
        h1 = t[1] + POT_H[1]
        demister = [(a0 + (POT_R - 0.015) * math.cos(q), b0 - (POT_R - 0.015) * math.sin(q))
                    for q in np.linspace(0.0, math.pi, 16)]  # fmt: skip
        kit.prism([*demister, (a0 - POT_R + 0.015, b0), (a0 + POT_R - 0.015, b0)][::-1], "h", h1 - 0.35, 0.15,
                  group=cut, **ex.MACHINED)  # fmt: skip
        kit.cylinder(up(POT_H[0] + 0.05), up(POT_H[0] + 0.5), 0.1, sides=14, group=cut, **ex.STAINLESS)
    return [kit], {
        "in": tuple(float(v) for v in up(NECK)),
        "top": tuple(float(v) for v in up(RISER_TOP, RISER_A)),
    }


# -- the scene ---------------------------------------------------------------------------------------
def scene(site_id: str) -> bytes:
    """Vaporizer II (outside) with the vent on its top, the pot opened."""
    g = Gltf("yont.io plants JES gas vent")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    slab = make("Zemin")
    slab.block((0.0, -0.1, 0.0), (22.0, 0.2, 10.0), "slab", chamfer=0.02)
    slab.emit()
    s = ex.VAPORIZER_2
    kits, ports = ex.shell_parts(make, (0.0, 0.0, 0.0), s, False)
    v_kits, ends = vent(make, ports["vent"], "ncg-vent", True, "Gaz tahliyesi")
    out = ends["top"]
    for kt in [*kits, *v_kits]:
        kt.emit()
    tip = ports["vent"]
    viewpoints = {
        "overview": {"at": [tip[0] + 8.0, tip[1] + 3.5, -9.0], "look": [tip[0] - 0.5, tip[1] + 1.5, tip[2]]},
        "vent": {"at": [tip[0] + 2.0, tip[1] + 3.0, -3.8], "look": [tip[0] - 0.7, tip[1] + 1.8, tip[2]]},
        "inside": {"at": [tip[0] + 0.4, tip[1] + 1.7, 2.6], "look": [tip[0], tip[1] + 1.1, tip[2]]},
        "top": {"at": [out[0] + 2.5, out[1] + 2.0, out[2] - 2.5], "look": [out[0], out[1] - 0.5, out[2]]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "ncgvent",
        "title": "Gaz tahliyesi",
        "revision": "jes-ncgvent-r1",
        "datum": 0.0,
        "axes": "metres; slab at y = 0; x along vaporizer II's axis; the vent on its top",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Buharlaştırıcı II",
            "vent": "Tahliye",
            "inside": "İçi",
            "top": "Boru ucu",
        },
        "names": {"ncg-vent": "Gaz tahliyesi", "vaporizer-2": "Buharlaştırıcı II"},
        "labels": [
            {"text": "Gaz tahliyesi", "at": [out[0], out[1] + 1.2, out[2]], "equipmentId": "ncg-vent"}
        ],
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.3,
            "maxDistance": 45.0,
            "near": 0.02,
            "box": [-18.0, -1.0, -14.0, 18.0, 16.0, 14.0],
            "targetBox": [-8.0, 0.0, -4.0, 8.0, 11.0, 4.0],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.5,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.55],
            "shadowBox": [-11.0, -1.0, -5.0, 11.0, 12.0, 5.0],
        },  # fmt: skip
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the gas vent scene: python -m plants.jes.ncgvent --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-ncgvent.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

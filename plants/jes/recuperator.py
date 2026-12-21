"""The JES recuperator: level I's exhaust vapour preheats its feed liquid, as the site's unit
and as a scene of its own (`<site>-recuperator.glb`, with the coils inside).

Unit frame (the site's plant frame): the axis along `a`, the turbine exhaust comes in at +a
and the vapour leaves at -a towards the condenser; `b` across, y absolute.

Reference card (3D standard, part 4)
- Ormat (US 5664419, US 7797940, EP 2532845; Kaplan, EGC 2007): the recuperator sits between
  the turbine exhaust and the condenser; the dry-expanding pentane leaves the turbine
  superheated and that heat goes to the pumped condensate before the preheater. One per level
  that has one (Mis-1: level I). Ormat publishes no construction.
- Other ORC makers (Turboden EP 4571061): "finned coil" regenerators, the liquid in finned
  tubes, the exhaust across them on the shell side, baffles or perforated plates guiding the
  vapour; the exhaust-side pressure drop costs power, so the face velocity is kept low.
- Duty from the state table (Şimşek & Güngör Çelik 2025, Case I): liquid 15 -> 16 (55.6 ->
  68.8 °C, 1370 kPa), h 188.51 -> 220.66 kJ/kg at 98.69 kg/s = 3173 kW (h15 = h14 + the feed
  pump's 450 kW / 98.69); vapour 12 -> 13 (84.8 -> 69.8 °C, 187 kPa), the same 32.15 kJ/kg.
  Counterflow by coil: LMTD (16.0, 14.2 K) = 15.1 K.
- ASSUMPTION (not public for Mis-1): the casing, Ø3.2 m x 10 m over its cones, on the turbine
  I shaft line; ~22 m3/s of vapour (4.6 kg/m3) at 6.3 m/s across a 2.2 x 1.6 m coil face; four
  coils of 13 rows x 25 tubes, 1 in carbon-steel tubes with 57 mm aluminium fins (1.67 m2 of
  finned surface per metre), U 0.045 kW/m2 K on the finned surface: 4670 m2 needed, 4770 m2
  drawn; the liquid 1.5 m/s in the tubes, the coils in series through box headers; painted,
  not insulated; stiffening rings for full vacuum.
- Appearance only: no manufacturer shapes or marks. Parts carry `equipmentId`, `assembly`,
  `path`, `info` and `explode`; the coils, headers and plates inside are `enclosed`, tubes drawn
  one for two.
"""

from __future__ import annotations

import math

import numpy as np

from ..core.gltf import Gltf
from ..core.kit import Kit
from ..res.nacelle import NO_GROUND, Inside, Parts, _studs
from . import exchangers as ex
from .machine import DARK, Maker, X, Y, Z, _flange, _pipe, _shell, _transmitter

FLOW = 98.69  # kg/s, level I pentane
H_LIQUID = (188.51, 220.66)  # kJ/kg, state points 15 -> 16
T_LIQUID = (55.6, 68.8)
T_VAPOUR = (84.8, 69.8)  # state points 12 -> 13
DUTY_KW = FLOW * (H_LIQUID[1] - H_LIQUID[0])
U_FINNED = 0.045  # kW/m2 K on the finned surface (ASSUMPTION)

R = 1.6  # m, casing outside
WALL = 0.012
HALF = 5.0  # m, flange face to the casing centre
CONE = 1.6  # m, each transition from the duct to the casing
DUCT_R = 0.60  # m, DN1200 (the turbine I exhaust)
LIQUID_R = 0.20  # m, the liquid nozzles (as the site's lines)
FACE = (2.2, 1.6)  # m, a coil's face: tube length (across b) x height
COILS = (-2.25, -0.75, 0.75, 2.25)  # coil centres along a; the liquid goes -a -> +a
ROWS, PER_ROW = 13, 25
ROW_PITCH, TUBE_PITCH = 0.055, 0.064
FIN_R = 0.0285
FINNED_PER_M = 1.67  # m2 of finned surface per metre of tube
HEADER = 0.16  # m, header box width (b)

FINS = dict(surface="paint", tint=(0.62, 0.63, 0.62), metal=0.6, rough=0.55)


def lmtd() -> float:
    d1, d2 = T_VAPOUR[0] - T_LIQUID[1], T_VAPOUR[1] - T_LIQUID[0]
    return (d1 - d2) / math.log(d1 / d2)


def area_needed() -> float:
    return DUTY_KW / (U_FINNED * lmtd())


def area_drawn() -> float:
    return len(COILS) * ROWS * PER_ROW * FACE[0] * FINNED_PER_M


def unit(make: Maker, base, axis_h: float, inside: bool) -> tuple[list[Kit], dict]:
    """The recuperator with its centre at `base` (a, slab top, b) and its axis at `axis_h`;
    returns its kit and the open ends of its process nozzles (a, h, b)."""
    a0, gy, b0 = (float(v) for v in base)
    c = np.array([a0, axis_h, b0])
    kit = make("Reküperatör I")
    ex.materials(kit.g)
    part = Parts(kit, "recuperator-1", "recuperator-1", ["Reküperatör I"])
    x_cyl = HALF - CONE  # the cylinder runs -x_cyl .. x_cyl
    ri = R - WALL

    # Casing: the cylinder, the two cones, the duct flanges, stiffening rings.
    sh = part("casing", "Gövde",
              f"Ø{2 * R:.1f} m çelik gövde, iki ucunda kanal geçiş konileri; türbin I egzozu +a ucundan girer, "
              "kondensere -a ucundan çıkar. Tam vakuma göre takviye halkaları.", sub=["Gövde"], shell=True)  # fmt: skip
    if inside:
        _shell(kit, c, -x_cyl, x_cyl, R, R, WALL, 56, sh, ex.PAINTED)
        for sgn in (-1, 1):
            _shell(kit, c, sgn * x_cyl, sgn * (HALF - 0.08), R, DUCT_R + 0.01, WALL, 48, sh, ex.PAINTED)
    else:
        kit.cylinder(c - X * x_cyl, c + X * x_cyl, R, sides=48, caps=False, group=sh, **ex.PAINTED)
        for sgn in (-1, 1):
            kit.cylinder(c + X * sgn * x_cyl, c + X * sgn * (HALF - 0.08), R, radius1=DUCT_R + 0.01, sides=48,
                         caps=False, group=sh, **ex.PAINTED)  # fmt: skip
    for sgn in (-1, 1):
        kit.cylinder(c + X * sgn * (HALF - 0.1), c + X * sgn * HALF, DUCT_R + 0.01, sides=40, caps=False, group=sh,
                     **ex.PAINTED)  # fmt: skip
        _flange(
            kit, c + X * sgn * (HALF - 0.03), X * sgn, DUCT_R - 0.01, DUCT_R + 0.14, 0.06, 32, sh, ex.PAINTED
        )
    for x in (-x_cyl + 0.05, -1.0, 1.0, x_cyl - 0.05):
        kit.cylinder(c + X * (x - 0.01), c + X * (x + 0.01), R + 0.12, sides=48, group=sh, **ex.PAINTED)

    # Coils: four finned-tube coils across the vapour, seal plates round each face.
    w, h = FACE[0] / 2, FACE[1] / 2
    depth = (ROWS - 1) * ROW_PITCH + 2 * FIN_R + 0.04
    co = part("coils", "Kanatlı boru serpantinleri",
              f"{len(COILS)} serpantin x {ROWS} sıra x {PER_ROW} boru; 1 in boru, 57 mm alüminyum kanat, "
              f"~{area_drawn():.0f} m² kanatlı yüzey. Buhar boruların arasından geçer, sıvı borularda; serpantinler "
              "sıvı tarafında seri, buhara karşı akışta.", sub=["Serpantinler"], enclosed=True,
              explode=(0.0, 2.2, 0.0))  # fmt: skip
    hd = part("headers", "Başlıklar ve geçişler",
              "Her serpantinin iki yanında kutu başlık (tapalı); bir serpantinin çıkışı geçiş borusuyla sonrakinin "
              "girişine bağlanır.", sub=["Serpantinler"], enclosed=True, explode=(0.0, 2.2, 0.0))  # fmt: skip
    sp = part("seals", "Sızdırmazlık ve dağıtım levhaları",
              "Serpantin yüzü çevresindeki levhalar buharı borulardan geçmeye zorlar; giriş konisinin sonundaki "
              "delikli levha buharı yüze yayar.", sub=["Serpantinler"], enclosed=True)  # fmt: skip
    hb = w + HEADER / 2 + 0.02  # header centre line (|b|)
    if inside:
        for k, xc in enumerate(COILS):
            for r_ in range(ROWS):
                x = xc + (r_ - (ROWS - 1) / 2) * ROW_PITCH
                for t in range(0, PER_ROW, 2):
                    y = (t + 0.5 + 0.5 * (r_ % 2)) / (PER_ROW + 0.5) * FACE[1] - h
                    kit.cylinder(c + X * x + Y * y - Z * w, c + X * x + Y * y + Z * w, FIN_R, sides=6,
                                 caps=False, group=co, **FINS)  # fmt: skip
            for yy in (-h - 0.02, h + 0.02):  # coil casing top and bottom
                kit.block(c + X * xc + Y * yy, (depth, 0.03, FACE[0]), chamfer=0.0, group=co, **ex.CARBON)
            kit.block(c + X * xc, (depth, FACE[1], 0.02), chamfer=0.0, group=co, **ex.CARBON)  # mid support
            # Box headers on both sides; plugs on their outer faces.
            for side in (-1, 1):
                kit.block(c + X * xc + Z * side * hb, (depth, FACE[1] + 0.08, HEADER), chamfer=0.01, group=hd,
                          **ex.CARBON)  # fmt: skip
                for r_ in range(0, ROWS, 3):
                    for t in range(0, PER_ROW, 4):
                        y = (t + 0.5) / PER_ROW * FACE[1] - h
                        x = xc + (r_ - (ROWS - 1) / 2) * ROW_PITCH
                        _studs(kit, c + X * x + Y * y + Z * side * (hb + HEADER / 2), Z * side, 0.0, 1, r=0.013,
                               length=0.02, group=hd)  # fmt: skip
            # Seal plates on the coil's upstream (+a) face.
            xs = xc + depth / 2 + 0.01
            tm = math.acos((h + 0.04) / ri)  # the segments over and under the face (their chords close them)
            arc = [(ri * math.sin(t), ri * math.cos(t)) for t in np.linspace(-tm, tm, 25)]
            kit.prism([(b0 + b, axis_h + y) for b, y in arc[::-1]], "a", xs, 0.01, group=sp, **ex.STAINLESS)
            kit.prism([(b0 + b, axis_h - y) for b, y in arc], "a", xs, 0.01, group=sp, **ex.STAINLESS)
            for side in (-1, 1):
                yl = h + 0.04
                edge = hb + HEADER / 2
                arc = [(math.sqrt(max(ri**2 - y**2, 0.0)), y) for y in np.linspace(yl, -yl, 9)]
                prof = [(b0 + side * edge, axis_h - yl), (b0 + side * edge, axis_h + yl)] + [
                    (b0 + side * b, axis_h + y) for b, y in arc
                ]
                kit.prism(prof if side > 0 else prof[::-1], "a", xs, 0.01, group=sp, **ex.STAINLESS)
            # Jumpers: the outlet header of coil k to the inlet header of coil k+1, alternate sides.
            if k + 1 < len(COILS):
                side = 1 if k % 2 == 0 else -1
                p0 = c + X * (xc + depth / 2) + Y * (-h + 0.25) + Z * side * hb
                p1 = c + X * (COILS[k + 1] - depth / 2) + Y * (-h + 0.25) + Z * side * hb
                _pipe(kit, [p0, p1], 0.13, ex.CARBON, hd)
        kit.cylinder(c + X * (x_cyl + 0.02), c + X * (x_cyl + 0.04), ri - 0.01, sides=40, group=sp, **ex.MESH)

    # Liquid nozzles on top over the first and last coil; inside, down to their -b headers.
    nz = part("nozzles", "Nozullar",
              f"Buhar girişi ve çıkışı DN{round(DUCT_R * 2000, -2):.0f} (kanal flanşları); sıvı giriş ve çıkışı üstte, "
              "ilk ve son serpantinin başlığına iner. Altta drenaj, üstte havalık.", sub=["Nozullar"])  # fmt: skip
    ends = {"hot_in": (a0 + HALF, axis_h, b0), "hot_out": (a0 - HALF, axis_h, b0)}
    for name, xc in (("cold_in", COILS[0]), ("cold_out", COILS[-1])):
        tip = c + X * xc + Y * (R + 0.5)
        ex._nozzle(kit, c + X * xc + Y * (R - 0.05), tip, LIQUID_R, nz)
        ends[name] = tuple(float(v) for v in tip)
        if inside:
            _pipe(kit, [c + X * xc + Y * (R - 0.05), c + X * xc + Y * (h + 0.35), c + X * xc + Y * (h + 0.35) - Z * (hb - 0.25),
                        c + X * xc + Y * (h + 0.04) - Z * hb], 0.12, ex.CARBON, hd)  # fmt: skip
    for x in (-x_cyl + 0.6, x_cyl - 0.6):  # drains under the cylinder
        ex._nozzle(kit, c + X * x - Y * (R - 0.05), c + X * x - Y * (R + 0.35), 0.05, nz, bolts=4)
        ex._valve(kit, c + X * x - Y * (R + 0.48), Y, 0.04, nz)
    ex._nozzle(kit, c + Y * (R - 0.05), c + Y * (R + 0.3), 0.05, nz, bolts=4)  # vent
    ex._valve(kit, c + Y * (R + 0.42), Y, 0.04, nz)

    # Manways on the +b side, between the coils.
    mw = part("manways", "Adam delikleri", "İki Ø600 adam deliği, serpantin aralarına bakar; kör flanşlı, mafsallı "
              "taşıma kollu.", sub=["Gövde"])  # fmt: skip
    for x in (-1.5, 1.5):
        root, tip = c + X * x + Z * (R - 0.05), c + X * x + Z * (R + 0.35)
        ex._nozzle(kit, root, tip, 0.3, mw, bolts=20)
        kit.cylinder(tip, tip + Z * 0.05, 0.42, sides=28, group=mw, **ex.PAINTED)
        _studs(kit, tip + Z * 0.05, Z, 0.36, 16, r=0.016, length=0.03, group=mw)
        arm = [
            tip + Z * 0.08 + Y * 0.0,
            tip + Z * 0.2,
            tip + Z * 0.2 + X * 0.5,
            c + X * (x + 0.5) + Z * (R + 0.05),
        ]
        _pipe(kit, arm, 0.03, ex.MACHINED, mw)

    # Instruments: vapour temperatures at both cones, a differential pressure across the coils,
    # liquid temperatures at its nozzles; a relief valve on the casing (fire case).
    ins = part("instruments", "Ölçüm ve emniyet",
               "Buhar giriş/çıkış sıcaklığı, serpantinler boyunca fark basıncı (kirlenme izlemesi), sıvı giriş/çıkış "
               "sıcaklığı; gövdede yangın durumu emniyet ventili.", sub=["Enstrüman"])  # fmt: skip
    for sgn in (-1, 1):
        x = sgn * (x_cyl + CONE * 0.45)
        r_here = R + (DUCT_R - R) * 0.45
        _transmitter(kit, c + X * x + Y * r_here, Y, ins)
        _transmitter(kit, c + X * x - Z * r_here, -Z, ins)
    kit.block(
        c + X * 0.0 - Z * (R + 0.35) + Y * 0.6, (0.18, 0.22, 0.14), chamfer=0.02, group=ins, **DARK
    )  # dP cell
    for sgn in (-1, 1):
        x = sgn * (x_cyl - 0.3)
        _pipe(kit, [c + X * x - Z * R * 0.92 + Y * R * 0.38, c + X * x - Z * (R + 0.35) + Y * 0.6,
                    c + X * 0.0 - Z * (R + 0.35) + Y * 0.6], 0.012, ex.MACHINED, ins)  # fmt: skip
    for xc in (COILS[0], COILS[-1]):
        _transmitter(kit, c + X * (xc + 0.35) + Y * (R + 0.35), Y, ins)
    ex._psv(kit, c + X * 0.6 + Y * (R - 0.05), 0.08, 1.8, ins)

    # Saddles on plinths: fixed at -a (the condenser side), sliding at +a.
    sd = part("saddles", "Mesnetler",
              "İki çelik semer: -a ucundaki sabit, türbin tarafındaki teflon altlıkla kayar (egzoz kanalının ısıl "
              "uzaması); beton kaideler üstünde.", sub=["Mesnetler"])  # fmt: skip
    ws = R * math.sin(math.radians(60))
    for sgn in (-1, 1):
        xs = a0 + sgn * 2.6
        kit.block((xs, gy + 0.25, b0), (0.9, 0.5, 2 * ws + 0.5), chamfer=0.03, group=sd, **ex.CONCRETE)
        kit.block((xs, gy + 0.515, b0), (0.5, 0.03, 2 * ws + 0.1), chamfer=0.0, group=sd, **ex.SADDLE)
        if sgn > 0:
            kit.block((xs, gy + 0.505, b0), (0.52, 0.01, 2 * ws + 0.12), chamfer=0.0, group=sd, **ex.PTFE)
        top = [
            (b0 + R * math.sin(t), axis_h - R * math.cos(t))
            for t in np.linspace(math.radians(60), math.radians(-60), 13)
        ]
        profile = [(b0 - ws, gy + 0.53), (b0 + ws, gy + 0.53), *top]
        for dx in (-0.14, 0.14):
            kit.prism(profile, "a", xs + dx - 0.012, 0.024, group=sd, **ex.SADDLE)
        for dz in (-ws + 0.12, ws - 0.12):
            _studs(kit, np.array([xs, gy + 0.53, b0 + dz]), Y, 0.0, 1, r=0.03, length=0.08, group=sd)

    kit.extras[""]["layout"] = {
        "duty_kw": round(DUTY_KW),
        "area_m2": round(area_drawn()),
        "coils": len(COILS),
    }
    return [kit], {k: tuple(float(v) for v in p) for k, p in ends.items()}


# -- the scene ---------------------------------------------------------------------------------------
AXIS = 3.0  # m over the slab, as on the site (the turbine I shaft line)


def scene(site_id: str) -> bytes:
    """The recuperator on its slab with its duct stubs, the coils drawn inside."""
    g = Gltf("yont.io plants JES recuperator")
    ex.materials(g)

    def make(name: str) -> Kit:
        return Inside(g, name, (0.0, 0.0), 0.0, NO_GROUND)

    slab = make("Döşeme")
    slab.block((0.0, -0.15, 0.0), (16.0, 0.3, 9.0), chamfer=0.02, **ex.CONCRETE)
    slab.emit()
    kits, ports = unit(make, (0.0, 0.0, 0.0), AXIS, inside=True)
    stubs = make("Kanal uçları")
    for name, sgn in (("hot_in", 1), ("hot_out", -1)):
        p = np.array(ports[name])
        _pipe(stubs, [p, p + X * sgn * 1.4], DUCT_R, ex.PAINTED, "")
    for name in ("cold_in", "cold_out"):
        p = np.array(ports[name])
        _pipe(stubs, [p, p + Y * 0.8], LIQUID_R, ex.PENTANE, "")
    for kit in [*kits, stubs]:
        kit.emit()
    viewpoints = {
        "overview": {"at": [9.0, 7.5, 10.0], "look": [0.0, AXIS, 0.0]},
        "inlet": {"at": [8.5, 4.2, 3.5], "look": [4.0, AXIS, 0.0]},
        "coils": {"at": [-0.1, 4.6, 5.2], "look": [0.0, AXIS, 0.0]},
        "manways": {"at": [0.0, 3.6, 6.0], "look": [0.0, AXIS, R]},
        "saddles": {"at": [-6.5, 1.6, -4.5], "look": [-2.6, 0.8, 0.0]},
    }
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "recuperator",
        "title": "Reküperatör I",
        "revision": "jes-recuperator-r1",
        "datum": 0.0,
        "axes": "metres; slab top at y = 0; x along the axis (the exhaust comes in at +x), z across",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Reküperatör I",
            "inlet": "Buhar girişi",
            "coils": "Serpantinler",
            "manways": "Adam delikleri",
            "saddles": "Mesnetler",
        },  # fmt: skip
        "names": {"recuperator-1": "Reküperatör I"},
        "labels": [
            {"text": "Reküperatör I", "at": [0.0, AXIS + R + 1.2, 0.0], "equipmentId": "recuperator-1"},
            {"text": "Türbin egzozu", "at": list(ports["hot_in"]), "equipmentId": "recuperator-1"},
            {"text": "Kondensere", "at": list(ports["hot_out"]), "equipmentId": "recuperator-1"},
        ],  # fmt: skip
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.5,
            "maxDistance": 40.0,
            "near": 0.03,
            "box": [-14.0, -0.5, -10.0, 14.0, 14.0, 10.0],
            "targetBox": [-6.0, -0.3, -2.5, 6.0, 5.5, 2.5],
        },  # fmt: skip
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.45,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.5],
            "shadowBox": [-7.0, -0.4, -3.0, 7.0, 6.0, 3.0],
        },  # fmt: skip
        "layout": {"duty_kw": round(DUTY_KW), "area_m2": round(area_drawn()), "lmtd": round(lmtd(), 1)},
    }
    return g.to_glb()


def main(argv=None) -> int:
    """Write the recuperator scene: python -m plants.jes.recuperator --site jes --out DIR"""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--site", default="jes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.site}-recuperator.glb"
    target.write_bytes(scene(args.site))
    print(f"{target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

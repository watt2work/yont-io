"""The inside of a V90-2.0 class nacelle and its hub: a scene of its own (`<site>-nacelle.glb`).

Local metres in the nacelle (yaw) frame of `plants.res.turbine`: x towards the rotor from the
tower axis, y up from the tower top flange, z across. The cover is the site scene's cover (same
sections), seen from inside; the drivetrain sits on the 6 deg tilted shaft axis through the hub
centre, built in that axis's own frame (x along the shaft towards the rotor, origin at the hub
centre) under a tilted node.

Reference card (3D standard, part 4)
- Source: Vestas, General Specification V90-1.8/2.0 MW 50 Hz VCS, document 0004-6207 V14
  (2013-09-24). Taken from it: cast ball-shell hub carrying three double-row four-point contact
  blade bearings and one hydraulic pitch cylinder per blade (bore/rod/stroke 125/80/760 mm),
  accumulators in the hub, oil fed through the gearbox and main shaft by a rotating transfer;
  forged trumpet main shaft on two spherical roller bearings in a cast foot housing; gearbox of
  one planetary and two helical stages, ratio 1:112.8, on torque arms with vibration dampers,
  disc brake on the high-speed shaft, then a composite coupling (two discs, glass-fibre tube,
  aluminium flanges, three-armed hubs); four-pole asynchronous generator with wound rotor and
  slip rings, an air-to-air cooler on its top; plain-bearing yaw system on a forged ring with six
  yaw gears (1.5 kW motors, brakes); single chain-hoist service crane (800 kg); two-part
  bedplate (cast front, welded girder rear carrying controller panels, generator and
  transformer); hydraulic power unit (260 l, 18.5 kW, plate heat exchanger); water cooling to
  the free-wind cooler on the roof; dry-type cast-resin step-up transformer in a separate
  locked room at the back, forced-air cooled from a fan under the service floor with six hoses;
  hatches in the floor, skylights in the roof; GRP cover.
- ASSUMPTION: every size and position not stated there (all of them are first sizes for a 2 MW
  geared turbine, chosen to fit the 10.4 x 3.5 x 4.0 m cover): shaft stations, bearing and
  housing sizes, gearbox stage sizes and the high-speed shaft 0.62 m above the main axis, gear
  tooth counts, the generator frame, cabinet sizes and places, yaw drive places, colours (castings
  grey, gearbox blue-grey, generator blue, guards yellow), the cable loop, the tower-top
  platform. The blades in the hub stand at 0 deg pitch: the cylinders are drawn at that stroke
  (the live pitch is on the panel and the site scene turns the blades).
- Appearance only: no manufacturer marks. Every part carries `equipmentId` wtg-n, `assembly`,
  `path`, `info` and an `explode` offset; parts inside a housing are `enclosed` (drawn while
  inspected), housings and the cover are `shell` (see-through on request).

Live signals (wtg-n): the rotor, main shaft and planet carrier turn with `rotor_speed`; the
high-speed shaft, brake disc, coupling and generator rotor with it times the gear ratio (`ratio`,
shown at 1/20); the gearbox housing warms with `gearbox_oil_temperature`, the generator frame with
`stator_temperature`, its drive-end bearing with `generator_bearing_temperature`; the green lamp
on the top controller follows `unit_state`; the controller's screen shows the turbine's values.
"""

from __future__ import annotations

import math

import numpy as np

from ..core import parts
from ..core.gltf import Gltf
from ..core.kit import Kit, axes, yaw
from ..core.parts import GALVANISED, paint
from .layout import Layout, TurbineSize
from .turbine import (
    NOSE,
    _loft,
    _qmul,
    _ring_x,
    _smooth,
    blade_sections,
    cover_fittings,
    cover_hole,
    cover_section,
    cover_stations,
    spinner_back,
)
from .turbine import materials as turbine_materials

GEAR_RATIO = 112.8  # 1 planetary + 2 helical stages (specification)
SHOWN = 0.05  # fast shafts turn at 1/20 on screen: 1680 rpm would alias into a crawl
HSS_Y = 0.62  # m, high-speed shaft above the main axis (shaft frame), ASSUMPTION
INTER = (0.30, -0.42)  # (y, z) of the intermediate shaft, ASSUMPTION
BOX = (-4.95, -5.68)  # helical stage box, shaft frame x
COOLER = (-5.6, -0.05, 0.75)  # gearbox oil/water cooler, shaft frame
FLOOR = 0.0  # service floor (nacelle frame y)
# Walk-in layout (ASSUMPTION, after modern walk-in nacelles, a user decision of 2026-12-09): x ranges
# in the nacelle frame. Walkways from the cross walk to the ship stairs, a cross walk behind the
# generator in front of the transformer room wall, platforms beside the main bearing.
WALK = (-5.05, -1.0)
CROSS = (-5.9, -5.05)  # the transformer room wall stands at CROSS[0]
STAIR = (-1.95, -0.75)
PLATFORM = 1.75  # m, platform height (over the torque arms and the yaw drives)
PLAT_END = 2.2
RAIL_Z = 0.88  # walkway railings either side of the drivetrain
HUB_R = 1.30  # m, outer radius of the cast ball-shell hub, ASSUMPTION
NO_GROUND = -1.0e4
UP = np.array([0.0, 1.0, 0.0])


def _style(rgb, metal=0.25, rough=0.5) -> dict:
    """Painted steel: the structure library's worn `paint` (as the HES machines), tinted."""
    return dict(surface="paint", tint=paint(rgb), metal=metal, rough=rough)


# Colours after the yont.io wind references (web/src/plants/wind/media): blue machinery, light grey
# castings and bedplate, grey ribbed generator, yellow guards and rails, orange power cables.
CAST = _style((0.40, 0.42, 0.43), 0.35, 0.5)  # castings: hub, bedplate, pads
HOUSING = _style((0.035, 0.085, 0.24), 0.3, 0.45)  # main bearing housing, blue as the gearbox
GEARBOX = _style((0.035, 0.085, 0.24), 0.3, 0.45)  # gentian blue
GENERATOR = _style((0.13, 0.14, 0.15), 0.5, 0.45)  # dark grey ribbed frame
CABINET = _style((0.62, 0.64, 0.62), 0.1, 0.45)  # RAL 7035
DARK = _style((0.07, 0.075, 0.08), 0.2, 0.6)
YELLOW = _style((0.86, 0.62, 0.04), 0.1, 0.5)
RED = _style((0.62, 0.07, 0.05), 0.1, 0.45)
MOTOR = _style((0.04, 0.10, 0.27), 0.3, 0.45)  # yaw and pump motors, blue
WATER_PIPE = _style((0.15, 0.40, 0.22), 0.2, 0.5)  # DIN 2403: water green
OIL_PIPE = _style((0.40, 0.24, 0.10), 0.2, 0.5)  # oil brown
RESIN = _style((0.14, 0.17, 0.20), 0.0, 0.32)  # cast-resin coils
CABLE = _style((0.75, 0.22, 0.04), 0.0, 0.6)  # orange-sheathed power cable
STEEL = dict(material="machined")
RUBBER = dict(material="rubber")
COPPER = dict(material="copper")
LAMINATION = dict(material="lamination")
TREAD = dict(surface="tread", tint=(0.85, 0.86, 0.87), metal=0.6, rough=0.5)


def materials(g: Gltf) -> None:
    turbine_materials(g)
    for name, colour, metal, rough, surface in (
        ("machined", (0.56, 0.57, 0.58), 0.9, 0.3, "paint"),  # scratched bright steel
        ("rubber", (0.03, 0.03, 0.032), 0.0, 0.8, "paint"),
        ("composite", (0.20, 0.25, 0.22), 0.0, 0.35, "paint"),
        ("grp-inner", (0.62, 0.63, 0.60), 0.0, 0.7, "plaster"),
        ("grp-cut", (0.80, 0.74, 0.58), 0.0, 0.8, "plaster"),  # sawn laminate of the blade stub
        ("copper", (0.62, 0.30, 0.13), 1.0, 0.35, "paint"),
        ("lamination", (0.30, 0.32, 0.34), 0.7, 0.45, "paint"),
    ):
        g.material(name, paint(colour), metal, rough, extras={"surface": surface})
    g.material("glass", (0.55, 0.62, 0.66), 0.0, 0.05, alpha=0.16)
    g.material("screen", (0.02, 0.05, 0.08), 0.0, 0.2, emissive=(0.10, 0.32, 0.52))
    g.material("lamp", (1.0, 0.97, 0.9), 0.0, 0.5, emissive=(1.0, 0.95, 0.82))
    g.material("lamp-green", (0.10, 0.55, 0.20), 0.0, 0.3, alpha=0.95, emissive=(0.15, 1.0, 0.35))
    g.material("light", (0.6, 0.05, 0.04), 0.0, 0.4, emissive=(1.0, 0.08, 0.05))


class Inside(Kit):
    """Indoor parts: no grime, no rain streaks."""

    def _weather(self, verts, ground, top, water):
        return (NO_GROUND, 1.0e4, self.water)


class Parts:
    """Named part groups of one kit, all of turbine `eq`, under one assembly and branch."""

    def __init__(self, kit: Kit, eq: str, assembly: str, branch: list[str]):
        self.kit, self.eq, self.assembly, self.branch = kit, eq, assembly, branch
        kit.extras[""] = {"equipmentId": eq, "assembly": assembly}
        kit.path = branch

    def __call__(
        self, key, name, info, explode=(0.0, 0.0, 0.0), sub=(), shell=False, enclosed=False, bind=None
    ):
        extras = {
            "id": f"{self.assembly}/{key}",
            "equipmentId": self.eq,
            "part": name,
            "assembly": self.assembly,
            "info": info,
            "explode": [round(float(v), 3) for v in explode],
            "path": [*self.branch, *sub, name],
        }
        if shell:
            extras["shell"] = True
        if enclosed:
            extras["enclosed"] = True
        if bind:
            extras["bind"] = bind
        return self.kit.group(key, extras)


# -- small shapes -------------------------------------------------------------------------------
def _perp(axis) -> tuple[np.ndarray, np.ndarray]:
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    hint = np.array([0.0, 1.0, 0.0]) if abs(a[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(a, hint)
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(a, e1)


def _ring(kit, centre, axis, r0, r1, length, n=40, group="", **style) -> None:
    """A thick ring (annulus r0..r1, `length` along `axis`) built from n blocks."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    e1, e2 = _perp(a)
    rm, wall = (r0 + r1) / 2, r1 - r0
    width = 2 * math.pi * r1 / n * 1.04
    for k in range(n):
        t = 2 * math.pi * k / n
        radial = math.cos(t) * e1 + math.sin(t) * e2
        rot = np.stack([radial, a, np.cross(radial, a)], axis=1)
        kit.block(
            np.asarray(centre) + rm * radial,
            (wall, length, width),
            rot=rot,
            chamfer=0.0,
            group=group,
            **style,
        )


def _studs(kit, centre, axis, radius, n, r=0.018, length=0.04, group="", style=STEEL) -> None:
    """Bolt heads on a circle round `axis`, standing `length` out of the face along it."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    e1, e2 = _perp(a)
    for k in range(n):
        t = 2 * math.pi * (k + 0.5) / n
        p = np.asarray(centre) + radius * (math.cos(t) * e1 + math.sin(t) * e2)
        kit.cylinder(p, p + length * a, r, sides=6, group=group, **style)


def _eye(kit, base, size=0.09, group="", along=(1.0, 0.0, 0.0)) -> None:
    """A lifting eye bolt standing on a top face at `base`: collar, shank and the ring (in the
    plane of `along` and up)."""
    b = np.asarray(base, float)
    kit.cylinder(b - (0, 0.005, 0), b + (0, 0.025, 0), 0.45 * size, sides=12, group=group, **STEEL)
    kit.cylinder(b, b + (0, 0.6 * size, 0), 0.16 * size, sides=8, group=group, **STEEL)
    a = np.asarray(along, float) / np.linalg.norm(along)
    centre = b + (0, 1.05 * size, 0)
    ring = [
        centre + 0.5 * size * (math.cos(q) * a + math.sin(q) * UP) for q in np.linspace(0, 2 * math.pi, 17)
    ]
    kit.tube(ring, 0.11 * size, caps=(False, False), group=group, **STEEL)


def _teeth(kit, centre, axis, radius, n, depth, length, outward=True, group="", **style) -> None:
    """Gear teeth on a circle: n blocks `depth` deep, `length` wide along the axis."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    e1, e2 = _perp(a)
    pitch = 2 * math.pi * radius / n
    for k in range(n):
        t = 2 * math.pi * k / n
        radial = math.cos(t) * e1 + math.sin(t) * e2
        rot = np.stack([radial, a, np.cross(radial, a)], axis=1)
        c = np.asarray(centre) + (radius + (depth / 2 if outward else -depth / 2)) * radial
        kit.block(c, (depth, length, 0.5 * pitch), rot=rot, chamfer=0.0, group=group, **style)


def _gear(kit, centre, axis, radius, width, teeth, group="", bore=0.0, **style) -> None:
    """A spur/helical gear: web, rim and teeth (teeth from the tooth count)."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    c = np.asarray(centre, float)
    depth = min(0.05, 2.2 * radius / teeth)
    kit.cylinder(
        c - a * width / 2, c + a * width / 2, radius - depth, sides=max(24, teeth), group=group, **style
    )
    _teeth(kit, c, a, radius - depth, teeth, depth, width, group=group, **style)
    if bore:
        kit.cylinder(
            c - a * (width / 2 + 0.06), c + a * (width / 2 + 0.06), bore, sides=20, group=group, **STEEL
        )


def _rollers(kit, centre, axis, radius, n, length, r, cant=0.0, group="") -> None:
    """Bearing rollers on a circle, each canted `cant` rad out of the axis (spherical rollers)."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    e1, e2 = _perp(a)
    for k in range(n):
        t = 2 * math.pi * (k + 0.5) / n
        radial = math.cos(t) * e1 + math.sin(t) * e2
        d = math.cos(cant) * a + math.sin(cant) * radial
        p = np.asarray(centre) + radius * radial
        kit.cylinder(p - d * length / 2, p + d * length / 2, r, sides=10, group=group, **STEEL)


def _sphere(kit, R, xs, holes, material, inward=False, group="") -> None:
    """A ball shell about the x axis between the stations `xs` (front to back), with the quads
    inside `holes` (unit direction, half angle) left out."""
    rings = []
    for x in xs:
        r = math.sqrt(max(R * R - x * x, 1e-6))
        t = 2 * np.pi * np.arange(64) / 64
        rings.append(_ring_x(x, np.stack([r * np.cos(t), r * np.sin(t)], axis=-1)))
    limits = [(np.asarray(d) / np.linalg.norm(d), math.cos(h)) for d, h in holes]

    def skip(c):
        u = c / (np.linalg.norm(c) or 1.0)
        return any(u @ d > lim for d, lim in limits)

    _loft(kit, rings, material, group=group, inward=inward, skip=skip)


# -- the shaft line ------------------------------------------------------------------------------
class Shaft:
    """Stations along the tilted shaft: s metres behind the hub centre (shaft frame x = -s)."""

    def __init__(self, t: TurbineSize):
        self.tilt = math.radians(t.tilt_deg)
        self.hub = np.array([t.overhang, t.hub_above_flange, 0.0])

    def nacelle(self, p) -> np.ndarray:
        """Shaft-frame point (x, y, z) in the nacelle frame."""
        c, s = math.cos(self.tilt), math.sin(self.tilt)
        x, y, z = p
        return self.hub + np.array([x * c - y * s, x * s + y * c, z])

    def local(self, p) -> np.ndarray:
        c, s = math.cos(self.tilt), math.sin(self.tilt)
        d = np.asarray(p, float) - self.hub
        return np.array([d[0] * c + d[1] * s, -d[0] * s + d[1] * c, d[2]])


X = np.array([1.0, 0.0, 0.0])


def drivetrain_fixed(g, eq: str) -> Inside:
    """Main bearing housing and bearings, gearbox housing and gears, brake caliper, coupling guard,
    generator frame and stator, slip-ring housing: shaft frame, nothing turning."""
    kit = Inside(g, "Aktarma organları", (0.0, 0.0), 0.0, NO_GROUND)
    part = Parts(kit, eq, f"{eq}-drivetrain", ["Aktarma organları"])
    # Main bearing housing: cast foot housing with a lowered centre, two spherical roller bearings.
    housing = part(
        "bearing-housing",
        "Ana yatak gövdesi",
        "Döküm ayaklı yatak gövdesi; iki küresel makaralı ana yatağı taşır, rotor yükünü şaseye verir.",
        explode=(0.0, 1.3, 0.0),
        sub=["Ana yatak"],
        shell=True,
    )
    kit.cylinder((-1.80, 0, 0), (-3.55, 0, 0), 0.74, sides=48, group=housing, **HOUSING)
    for x0, x1, r in ((-1.74, -1.82, 0.70), (-3.53, -3.61, 0.66)):  # end covers with seals
        kit.cylinder((x0, 0, 0), (x1, 0, 0), r, sides=48, group=housing, **HOUSING)
    kit.block((-2.68, -0.62, 0), (1.70, 0.46, 1.62), chamfer=0.06, group=housing, **HOUSING)  # foot
    for z in (-0.62, 0.62):
        for x in (-2.0, -3.35):
            kit.cylinder((x, -0.84, z), (x, -0.88, z), 0.06, sides=6, group=housing, **STEEL)
        kit.block((-2.68, -0.25, z * 1.05), (1.5, 0.5, 0.08), chamfer=0.01, group=housing, **HOUSING)  # ribs
    for x in (-2.35, -3.0):  # lifting eyes on the housing top
        _eye(kit, (x, 0.74, 0.0), size=0.07, group=housing)
    for x in (-2.1, -3.25):  # grease nipples and temperature sensors on top
        kit.cylinder((x, 0.73, 0), (x, 0.80, 0), 0.025, sides=8, group=housing, **STEEL)
        kit.block((x + 0.15, 0.76, 0.2), (0.1, 0.07, 0.08), chamfer=0.01, group=housing, **DARK)
    for key, name, x, r_in, r_out, width in (
        ("front-bearing", "Ön ana yatak", -2.15, 0.45, 0.70, 0.40),
        ("rear-bearing", "Arka ana yatak", -3.25, 0.40, 0.64, 0.32),
    ):
        grp = part(
            key,
            name,
            "Küresel makaralı yatak: iki sıra fıçı makara, dış bilezik gövdede; gres ile yağlanır, elle yeniden greslenir.",
            explode=(0.0, 1.3, 0.0),
            sub=["Ana yatak"],
            enclosed=True,
        )
        _ring(kit, (x, 0, 0), X, r_out - 0.07, r_out, width, n=40, group=grp, **STEEL)
        mid = (r_in + r_out) / 2
        for side in (-1, 1):
            _rollers(
                kit,
                (x + side * width / 4, 0, 0),
                X,
                mid,
                22,
                width * 0.38,
                0.045,
                cant=side * 0.18,
                group=grp,
            )

    # Gearbox: planetary stage housing (ring gear), two helical stages in the box behind it.
    box = part(
        "gearbox-housing",
        "Dişli kutusu gövdesi",
        f"Bir gezegen + iki helis kademe, oran 1:{GEAR_RATIO}; yağ pompası ve soğutucusu ile. Renk yağ sıcaklığını gösterir (yağ soğutucusu ~60 °C'nin altında tutar).",
        sub=["Dişli kutusu"],
        shell=True,
        bind={"signal": "gearbox_oil_temperature", "effect": "heat", "low": 50.0, "high": 64.0},
    )
    kit.cylinder((-3.96, 0, 0), (-4.04, 0, 0), 0.93, sides=56, group=box, **GEARBOX)
    kit.cylinder((-4.04, 0, 0), (-4.95, 0, 0), 0.98, sides=56, group=box, **GEARBOX)
    for x in (-4.2, -4.5, -4.8):  # stiffening rings on the ring-gear housing
        kit.cylinder((x, 0, 0), (x - 0.05, 0, 0), 1.02, sides=56, group=box, **GEARBOX)
    _studs(kit, (-3.96, 0, 0), X, 0.86, 36, length=0.03, group=box)
    bx = (BOX[0] + BOX[1]) / 2
    kit.block((bx, 0.21, -0.21), (BOX[0] - BOX[1], 1.42, 1.38), chamfer=0.08, group=box, **GEARBOX)
    kit.block((bx, 0.93, -0.21), (0.5, 0.04, 0.8), chamfer=0.01, group=box, **GEARBOX)  # inspection cover
    for z in (-0.75, 0.33):  # lifting eyes
        _eye(kit, (bx, 0.92, z), group=box)

    kit.cylinder((BOX[1], HSS_Y, 0), (BOX[1] - 0.08, HSS_Y, 0), 0.16, sides=24, group=box, **GEARBOX)  # seal
    kit.cylinder(
        (BOX[1], 0, 0), (BOX[1] - 0.12, 0, 0), 0.12, sides=20, group=box, **STEEL
    )  # rotating transfer
    kit.block(
        (BOX[1] - 0.01, -0.3, 0.3), (0.03, 0.14, 0.08), chamfer=0.005, group=box, material="glass"
    )  # oil glass
    # Torque arms either side onto elastomer dampers on the bedplate ears.
    arms = part(
        "torque-arms",
        "Tork kolları ve titreşim sönümleyiciler",
        "Dişli kutusunun reaksiyon torkunu şaseye veren iki kol; elastomer takozlar titreşimi keser.",
        sub=["Dişli kutusu"],
        explode=(0.0, 0.0, 0.0),
    )
    for side in (-1, 1):
        kit.block((-4.5, -0.05, side * 1.16), (0.62, 0.42, 0.46), chamfer=0.05, group=arms, **GEARBOX)
        for dy in (-0.34, 0.24):
            kit.block((-4.5, dy, side * 1.36), (0.5, 0.16, 0.26), chamfer=0.03, group=arms, **RUBBER)
        kit.block((-4.5, 0.36, side * 1.36), (0.56, 0.08, 0.3), chamfer=0.01, group=arms, **CAST)  # retainer
    # Oil pump, filter and the oil/water cooler on the gearbox side.
    aux = part(
        "gearbox-oil",
        "Dişli yağı pompası, filtre ve soğutucu",
        "Dişli yağını filtreden ve yağ/su eşanjöründen geçiren pompa; 2 kW ısıtıcı soğukta yağı ısıtır.",
        sub=["Dişli kutusu"],
        explode=(0.0, 0.0, 0.9),
    )
    kit.cylinder((-5.05, -0.45, 0.62), (-5.55, -0.45, 0.62), 0.12, sides=16, group=aux, **MOTOR)
    kit.cylinder((-4.97, -0.45, 0.62), (-5.05, -0.45, 0.62), 0.09, sides=16, group=aux, **GEARBOX)
    kit.cylinder((-5.15, 0.05, 0.62), (-5.15, 0.45, 0.62), 0.09, sides=16, group=aux, **DARK)  # filter
    kit.block(COOLER, (0.18, 0.42, 0.5), chamfer=0.02, group=aux, **STEEL)  # oil/water plate cooler
    kit.tube([(-5.15, 0.45, 0.62), (-5.15, 0.6, 0.7), (COOLER[0], 0.6, COOLER[2]), (COOLER[0], 0.16, COOLER[2])],
             0.025, group=aux, **OIL_PIPE)  # fmt: skip

    # Gears inside (enclosed): ring gear, sun, the helical stages.
    gears = part(
        "gear-stages",
        "Helis kademeler ve güneş dişlisi",
        "Gezegen kademesinin güneş dişlisi, iki paralel helis kademe; hızlı mili ana eksenin üstüne taşır.",
        sub=["Dişli kutusu", "İç aksam"],
        explode=(-0.9, 0.0, 0.0),
        enclosed=True,
    )
    ring = part(
        "ring-gear",
        "Halka dişli",
        "Gövdeye sabit iç dişli halka; gezegen dişlileri bunun üzerinde yuvarlanır.",
        sub=["Dişli kutusu", "İç aksam"],
        enclosed=True,
    )
    _ring(kit, (-4.5, 0, 0), X, 0.78, 0.9, 0.42, n=48, group=ring, **STEEL)
    _teeth(kit, (-4.5, 0, 0), X, 0.78, 96, 0.04, 0.42, outward=False, group=ring, **STEEL)
    _gear(kit, (-4.5, 0, 0), X, 0.2, 0.42, 18, group=gears, **STEEL)  # sun
    kit.cylinder((-4.5, 0, 0), (BOX[1] + 0.01, 0, 0), 0.09, sides=16, group=gears, **STEEL)  # sun shaft
    _gear(kit, (-5.2, 0, 0), X, 0.38, 0.22, 60, group=gears, **STEEL)  # stage 2 wheel
    _gear(kit, (-5.2, INTER[0], INTER[1]), X, 0.136, 0.24, 20, group=gears, **STEEL)
    kit.cylinder((BOX[0] - 0.01, INTER[0], INTER[1]), (BOX[1] + 0.01, INTER[0], INTER[1]), 0.07, sides=14, group=gears,
                 **STEEL)  # intermediate shaft, wall to wall  # fmt: skip
    _gear(kit, (-5.45, INTER[0], INTER[1]), X, 0.39, 0.2, 62, group=gears, **STEEL)  # stage 3 wheel
    _gear(kit, (-5.45, HSS_Y, 0), X, 0.138, 0.22, 20, group=gears, **STEEL)  # pinion on the fast shaft

    # Disc brake caliper on the gearbox back, coupling guard.
    caliper = part(
        "brake-caliper",
        "Disk fren kaliperi",
        "Hızlı mildeki diske basan hidrolik kaliper; park ve acil fren (asıl fren kanatların bayrağa alınmasıdır).",
        sub=["Fren ve kaplin"],
        explode=(-0.3, -0.5, 0.0),
    )
    kit.block((-5.89, HSS_Y - 0.36, 0), (0.22, 0.2, 0.32), chamfer=0.03, group=caliper, **RED)
    kit.block((-5.80, HSS_Y - 0.48, 0), (0.08, 0.18, 0.4), chamfer=0.01, group=caliper, **GEARBOX)
    kit.tube([(-5.89, HSS_Y - 0.46, 0.12), (-5.89, HSS_Y - 0.62, 0.2), (-5.7, -0.3, 0.5)], 0.012,
             group=caliper, **RUBBER)  # fmt: skip
    guard = part(
        "coupling-guard",
        "Kaplin koruyucusu",
        "Fren diski ve kaplinin üstündeki sarı koruma kafesi.",
        sub=["Fren ve kaplin"],
        explode=(0.0, 0.9, 0.0),
        shell=True,
    )
    for t in np.linspace(math.radians(-20), math.radians(200), 12):
        c, s = math.cos(t), math.sin(t)
        kit.block((-6.38, HSS_Y + 0.45 * s, 0.45 * c), (0.9, 0.02, 0.13), rot=axes(X, (0, s, c)), chamfer=0.0,
                  group=guard, **YELLOW)  # fmt: skip
    for x in (-5.95, -6.83):
        kit.tube([(x, HSS_Y + 0.45 * math.sin(t), 0.45 * math.cos(t)) for t in np.linspace(-0.35, 3.5, 14)], 0.015,
                 caps=(False, False), group=guard, **YELLOW)  # fmt: skip

    # Generator: frame with its air-to-air cooler, end shields, terminal box, slip-ring housing.
    gx0, gx1 = -6.86, -8.92
    gc = (gx0 + gx1) / 2
    frame = part(
        "generator-frame",
        "Jeneratör gövdesi",
        "4 kutuplu, rotoru sargılı asenkron jeneratör (690 V, 2,0 MW), ~7,5 t. Renk stator sargı sıcaklığını gösterir.",
        sub=["Jeneratör"],
        explode=(-1.6, 0.0, 0.0),
        shell=True,
        bind={"signal": "stator_temperature", "effect": "heat", "low": 75.0, "high": 98.0},
    )
    kit.block((gc, HSS_Y, 0), (gx0 - gx1 - 0.16, 1.28, 1.28), chamfer=0.2, group=frame, **GENERATOR)
    for x in np.linspace(gx0 - 0.15, gx1 + 0.15, 15):  # cooling ribs round the frame
        kit.block((x, HSS_Y, 0), (0.035, 1.38, 1.38), chamfer=0.2, group=frame, **GENERATOR)
    for side in (-1, 1):  # feet
        kit.block((gc, -0.1, side * 0.52), (1.7, 0.18, 0.26), chamfer=0.02, group=frame, **GENERATOR)
    kit.block(
        (gc + 0.2, HSS_Y + 0.05, -0.72), (0.6, 0.5, 0.22), chamfer=0.03, group=frame, **GENERATOR
    )  # terminals
    kit.block(
        (gc + 0.2, HSS_Y + 0.15, -0.835), (0.25, 0.12, 0.01), chamfer=0.0, group=frame, **STEEL
    )  # plate
    cooler = part(
        "generator-cooler",
        "Jeneratör hava/hava soğutucusu",
        "Jeneratörün üstündeki hava/hava eşanjörü: iki iç fan sargıyı, bir dış fan nasel havasıyla eşanjörü soğutur (60 kW).",
        sub=["Jeneratör"],
        explode=(-1.6, 1.2, 0.0),
    )
    top = HSS_Y + 0.64
    kit.block((gc, top + 0.27, 0), (1.9, 0.54, 1.16), chamfer=0.04, group=cooler, **GENERATOR)
    for k in range(9):
        kit.block((gc - 0.8 + 0.2 * k, top + 0.27, 0.585), (0.03, 0.42, 0.01), chamfer=0.0, group=cooler,
                  material="radiator")  # fmt: skip
    kit.cylinder(
        (gx1 + 0.05, top + 0.3, 0), (gx1 - 0.35, top + 0.3, 0), 0.26, sides=28, group=cooler, **GENERATOR
    )
    kit.cylinder((gx1 - 0.35, top + 0.3, 0), (gx1 - 0.38, top + 0.3, 0), 0.24, sides=28, group=cooler,
                 material="opening")  # fmt: skip
    de = part(
        "generator-de-bearing",
        "Jeneratör ön yatağı",
        "Tahrik tarafı yatağı: otomatik gresleme ünitesinden sürekli gres alır, iki PT100 ile izlenir. Renk yatak sıcaklığını gösterir.",
        sub=["Jeneratör"],
        explode=(-1.0, 0.0, 0.0),
        bind={"signal": "generator_bearing_temperature", "effect": "heat", "low": 50.0, "high": 70.0},
    )
    kit.cylinder((gx0 + 0.1, HSS_Y, 0), (gx0 - 0.02, HSS_Y, 0), 0.34, sides=32, group=de, **GENERATOR)
    kit.cylinder((gx0 + 0.16, HSS_Y, 0), (gx0 + 0.1, HSS_Y, 0), 0.16, sides=20, group=de, **STEEL)
    kit.block((gx0 + 0.04, HSS_Y + 0.38, 0.0), (0.08, 0.1, 0.1), chamfer=0.01, group=de, **DARK)  # PT100
    grease = part(
        "grease-unit",
        "Otomatik gresleme ünitesi",
        "Jeneratör yataklarına yılda ~2400 cm³ gres basan ünite; nasel -10 °C'nin üstündeyken çalışır.",
        sub=["Jeneratör"],
        explode=(-1.0, 0.0, -0.6),
    )
    kit.cylinder((gx0 - 0.3, -0.15, -0.75), (gx0 - 0.3, 0.2, -0.75), 0.1, sides=16, group=grease, **RED)
    kit.cylinder((gx0 - 0.3, 0.2, -0.75), (gx0 - 0.3, 0.45, -0.75), 0.09, sides=16, group=grease,
                 material="glass")  # fmt: skip
    kit.tube([(gx0 - 0.3, 0.0, -0.65), (gx0 + 0.05, 0.2, -0.5), (gx0 + 0.05, HSS_Y - 0.2, -0.25)], 0.008,
             group=grease, **RUBBER)  # fmt: skip
    # Stator inside the frame (enclosed): core and windings.
    stator = part(
        "stator",
        "Stator çekirdeği ve sargıları",
        "Sac paketi ve form sargılar; düşük güçte yıldız, yüksek güçte üçgen bağlanır. Sıcak noktalarda üç PT100.",
        sub=["Jeneratör", "İç aksam"],
        explode=(-1.6, 0.0, 0.0),
        enclosed=True,
    )
    _ring(kit, (gc, HSS_Y, 0), X, 0.36, 0.56, 1.5, n=48, group=stator, **LAMINATION)
    e1, e2 = _perp(X)
    for k in range(48):
        t = 2 * math.pi * (k + 0.5) / 48
        p = np.array([gc, HSS_Y, 0]) + 0.375 * (math.cos(t) * e1 + math.sin(t) * e2)
        kit.block(p, (1.62, 0.03, 0.028), rot=axes(X, math.cos(t) * e1 + math.sin(t) * e2), chamfer=0.0,
                  group=stator, **COPPER)  # fmt: skip
    for x in (gc + 0.84, gc - 0.84):
        _ring(kit, (x, HSS_Y, 0), X, 0.37, 0.52, 0.16, n=40, group=stator, **COPPER)
    # Slip-ring housing with the brush gear (fixed); the rings themselves turn.
    slip = part(
        "slip-ring-housing",
        "Bilezik muhafazası ve fırçalar",
        "Rotor sargılarını konvertöre bağlayan bilezik-fırça düzeni; ayrı hava ile soğutulur, soğukta ısıtılır.",
        sub=["Jeneratör", "Bilezikler"],
        explode=(-2.4, 0.0, 0.0),
        shell=True,
    )
    kit.block((gx1 - 0.22, HSS_Y, 0), (0.44, 0.8, 0.8), chamfer=0.08, group=slip, **GENERATOR)
    brushes = part(
        "brushes",
        "Fırça tutucular",
        "Her bilezikte karbon fırçalar; aşınma düzenli bakımda kontrol edilir.",
        sub=["Jeneratör", "Bilezikler"],
        explode=(-2.4, 0.0, 0.0),
        enclosed=True,
    )
    for k in range(3):
        kit.block((gx1 - 0.12 - 0.09 * k, HSS_Y + 0.21, 0), (0.05, 0.08, 0.1), chamfer=0.005, group=brushes,
                  material="steel-dark")  # fmt: skip
    kit.block((gx1 - 0.21, HSS_Y + 0.29, 0), (0.3, 0.05, 0.14), chamfer=0.005, group=brushes, **DARK)
    encoder = part(
        "encoder",
        "Hız algılayıcı (enkoder)",
        "Arka uçta jeneratör hızını ölçen enkoder.",
        sub=["Jeneratör", "Bilezikler"],
        explode=(-2.8, 0.0, 0.0),
    )
    kit.cylinder((gx1 - 0.44, HSS_Y, 0), (gx1 - 0.56, HSS_Y, 0), 0.08, sides=16, group=encoder, **DARK)
    # Drivetrain vibration: the accelerometer on the gearbox (drivetrain_acceleration).
    sensor = part(
        "accelerometer",
        "Titreşim algılayıcı",
        "Dişli kutusu ve ana yatak üzerindeki ivmeölçerler; güç aktarma titreşimini (mm/s²) izler.",
        sub=["Dişli kutusu"],
        explode=(0.0, 0.4, 0.0),
    )
    # On the ring-gear housing top (r 0.98) and the bearing housing top (r 0.74); each cable runs
    # along the casting into a junction box screwed to it.
    for p, route, box_at in (
        (
            (-4.35, 0.975, 0.0),
            [(-4.35, 1.04, 0.0), (-4.75, 1.0, 0.0), (-4.98, 0.96, 0.0), (-5.08, 0.935, 0.0)],
            (-5.2, 0.96, 0.0),
        ),
        (
            (-2.68, 0.735, 0.0),
            [(-2.68, 0.80, 0.0), (-2.75, 0.79, -0.12), (-2.88, 0.74, -0.2)],
            (-3.0, 0.72, -0.25),
        ),
    ):
        kit.cylinder(p, np.asarray(p) + (0, 0.065, 0), 0.025, sides=12, group=sensor, **STEEL)
        kit.block(box_at, (0.14, 0.08, 0.1), chamfer=0.01, group=sensor, **DARK)
        kit.tube([*route, box_at], 0.005, caps=(False, False), group=sensor, **RUBBER)
    return kit


def rotor_parts(g, eq: str, t: TurbineSize) -> tuple[Inside, Inside, list]:
    """What turns with the rotor, in the shaft frame: hub, spinner, main shaft, planet carrier.
    Returns the hub kit, the shaft kit and per blade (arm translation, rotation, kit)."""
    hub = Inside(g, "Göbek", (0.0, 0.0), 0.0, NO_GROUND)
    part = Parts(hub, eq, f"{eq}-hub", ["Göbek"])
    cone = math.radians(t.cone_deg)
    arms = []
    dirs = []
    for k in range(3):
        a = 2 * math.pi * k / 3
        q = _qmul(
            (math.sin(a / 2), 0.0, 0.0, math.cos(a / 2)), (0.0, 0.0, math.sin(-cone / 2), math.cos(-cone / 2))
        )
        rot = _matrix(q)
        dirs.append(rot @ UP)
        arms.append(((0.0, t.root_radius * math.cos(a), t.root_radius * math.sin(a)), q, rot))
    casting = part(
        "hub-casting",
        "Göbek dökümü",
        "Küresel kabuk döküm göbek (EN-GJS-400-18U-LT): üç kanat yatağını ve kanat açısı silindirlerini taşır, yükü ana mile verir.",
        explode=(1.4, 0.0, 0.0),
        shell=True,
    )
    holes = [(d, math.radians(40)) for d in dirs] + [((1, 0, 0), math.radians(27))]
    xs = np.linspace(1.16, -0.95, 30)
    _sphere(hub, HUB_R, xs, holes, "hub-cast", group=casting)
    _sphere(hub, HUB_R - 0.06, xs, holes, "hub-cast", inward=True, group=casting)
    hub.cylinder((-0.9, 0, 0), (-1.22, 0, 0), 0.95, sides=56, group=casting, **CAST)  # rear flange
    _studs(hub, (-1.22, 0, 0), -X, 0.86, 48, length=0.03, group=casting)
    for d in dirs:  # bearing seats: machined bosses round each blade opening
        _ring(hub, 0.865 * np.array(d), d, 0.84, 1.2, 0.13, n=56, group=casting, **CAST)
    _ring(hub, (1.12, 0, 0), X, 0.5, 0.62, 0.08, n=32, group=casting, **CAST)  # front hatch frame
    acc = part(
        "accumulators",
        "Hidrolik akümülatörler",
        "Göbekteki basınçlı yağ tüpleri: hidrolik beslemesi kesilse de kanatları bayrağa almaya yetecek yağı tutar.",
        explode=(0.0, 0.0, 0.0),
        sub=["Kanat açısı sistemi"],
    )
    for k in range(3):
        a = 2 * math.pi * (k + 0.5) / 3
        p = np.array([0.0, 0.58 * math.cos(a), 0.58 * math.sin(a)])
        hub.cylinder(p + (-0.85, 0, 0), p + (-0.2, 0, 0), 0.12, sides=20, group=acc, **YELLOW)
        hub.cylinder(p + (-0.2, 0, 0), p + (-0.1, 0, 0), 0.05, sides=12, group=acc, **STEEL)
        for x in (-0.75, -0.3):  # clamps to the hub
            hub.block(p + (x, 0, 0) - 0.12 * p / 0.58, (0.05, 0.08, 0.3), rot=axes(X, p), chamfer=0.01, group=acc,
                      **DARK)  # fmt: skip
    manifold = part(
        "pitch-manifold",
        "Döner geçiş ve dağıtım bloğu",
        "Nasel hidrolik ünitesinden dişli kutusu ve ana mil içinden gelen yağı üç kanat silindirine dağıtan blok.",
        explode=(0.6, 0.0, 0.0),
        sub=["Kanat açısı sistemi"],
    )
    hub.block((-0.75, 0, 0), (0.3, 0.36, 0.36), chamfer=0.03, group=manifold, **STEEL)
    hub.cylinder((-0.9, 0, 0), (-1.25, 0, 0), 0.08, sides=16, group=manifold, **STEEL)
    for k, (offset, _q, rot) in enumerate(arms):
        base = np.asarray(offset) + rot @ np.array([0.15, -0.55, -0.75])
        hub.tube([(-0.62, 0.0, 0.0), (-0.55, 0.12 * math.cos(2.1 * k), 0.12 * math.sin(2.1 * k)),
                  0.5 * (base + np.array([-0.55, 0, 0])), base], 0.018, group=manifold, **RUBBER)  # fmt: skip
    spinner = part(
        "spinner",
        "Burun konisi (spinner)",
        "Göbeği örten CTP koni; kanat kökleri yakalarından geçer.",
        explode=(3.0, 0.0, 0.0),
        shell=True,
    )
    back = spinner_back(t)
    R, shoulder, tip = t.spinner_diameter / 2, 0.35, t.spinner_length + back
    rings = []
    for x in np.linspace(back, shoulder, 6):
        rings.append(_ring_x(x, _circle(R * (0.95 + 0.05 * _smooth((x - back) / (shoulder - back))), 64)))
    for k in range(1, 15):
        u = k / 15
        rings.append(_ring_x(shoulder + (tip - shoulder) * u, _circle(R * (1 - u**2.2) ** (1 / 2.2), 64)))
    blade_holes = [(d, math.radians(36)) for d in dirs]

    def skip(c):
        u = c / (np.linalg.norm(c) or 1.0)
        return any(u @ (d / np.linalg.norm(d)) > math.cos(h) for d, h in blade_holes)

    _loft(hub, rings, "nacelle-grp", cap_end=True, group=spinner, skip=skip)
    _loft(hub, [r * 0.985 for r in rings], "grp-inner", cap_end=True, group=spinner, inward=True, skip=skip)
    # Collars where the blades leave the spinner, on each blade's own axis as the site turbine's (turbine._collar):
    # a wall round the opening, down into the spinner past the edge of its opening (6 cm wider than the site's: the
    # coarse spinner loses whole quads round it), and a lip closing it to the root.
    out, r = R - t.root_radius, t.blade_root_diameter / 2
    for offset, _q, rot in arms:
        c, at = rot @ UP, np.asarray(offset, float)
        hub.cylinder(at + (out - 0.6) * c, at + (out + 0.12) * c, r + 0.26, sides=64, group=spinner,
                     material="nacelle-grp", caps=False)  # fmt: skip
        _ring(
            hub,
            at + (out + 0.1) * c,
            c,
            r + 0.01,
            r + 0.26,
            0.04,
            n=96,
            group=spinner,
            material="nacelle-grp",
        )

    # Main shaft and the planet carrier: they turn with the rotor.
    shaft = Inside(g, "Ana mil", (0.0, 0.0), 0.0, NO_GROUND)
    spart = Parts(shaft, eq, f"{eq}-drivetrain", ["Aktarma organları"])
    main = spart(
        "main-shaft",
        "Ana mil",
        "Dövme 'trompet' mil (42CrMo4): önde göbek flanşı, iki ana yatakta döner, arkada dişli kutusuna sıkma bileziğiyle bağlanır. İçinden hidrolik hat geçer.",
        explode=(1.2, 0.0, 0.0),
        sub=["Ana mil"],
    )
    shaft.cylinder((-1.22, 0, 0), (-1.36, 0, 0), 0.92, sides=56, group=main, **STEEL)
    _studs(shaft, (-1.22, 0, 0), X, 0.84, 48, r=0.022, length=0.035, group=main)
    rings = [
        _ring_x(-1.36 - 0.49 * u, _circle(0.86 - 0.41 * _smooth(u) ** 0.8, 48)) for u in np.linspace(0, 1, 10)
    ]
    _loft(shaft, rings, "machined", group=main)
    shaft.cylinder((-1.85, 0, 0), (-2.42, 0, 0), 0.45, sides=40, group=main, **STEEL)
    shaft.cylinder((-2.42, 0, 0), (-3.62, 0, 0), 0.40, sides=40, group=main, **STEEL)
    shaft.cylinder((-3.62, 0, 0), (-4.1, 0, 0), 0.36, sides=40, group=main, **STEEL)
    shrink = spart(
        "shrink-disc",
        "Sıkma bileziği",
        "Ana mili dişli kutusunun içi boş giriş miline sürtünmeyle bağlayan bilezik.",
        explode=(0.6, 0.0, 0.0),
        sub=["Ana mil"],
    )
    shaft.cylinder((-3.72, 0, 0), (-3.98, 0, 0), 0.54, sides=48, group=shrink, **STEEL)
    _studs(shaft, (-3.72, 0, 0), X, 0.46, 24, r=0.016, length=0.03, group=shrink)
    carrier = spart(
        "planet-carrier",
        "Gezegen taşıyıcı ve gezegenler",
        "Rotor hızında dönen taşıyıcı; üç gezegen dişli halka dişliyle güneş dişlisi arasında yuvarlanır.",
        explode=(-0.0, 0.0, 0.0),
        sub=["Dişli kutusu", "İç aksam"],
        enclosed=True,
    )
    shaft.cylinder((-4.1, 0, 0), (-4.2, 0, 0), 0.74, sides=40, group=carrier, **STEEL)
    shaft.cylinder((-4.8, 0, 0), (-4.9, 0, 0), 0.74, sides=40, group=carrier, **STEEL)
    for k in range(3):
        a = 2 * math.pi * k / 3 + math.pi / 6
        c = np.array([-4.5, 0.48 * math.cos(a), 0.48 * math.sin(a)])
        _gear(shaft, c, X, 0.28, 0.42, 34, bore=0.08, group=carrier, **STEEL)
    return hub, shaft, arms


def _circle(radius: float, sides: int) -> np.ndarray:
    a = 2 * np.pi * np.arange(sides) / sides
    return np.stack([radius * np.cos(a), radius * np.sin(a)], axis=-1)


def _matrix(q) -> np.ndarray:
    x, y, z, w = q
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def blade_root(g, eq: str, t: TurbineSize, k: int) -> Inside:
    """Blade bearing, pitch cylinder and the blade stub of blade k, in the blade's frame (+y along
    the blade from its root flange, x upwind)."""
    kit = Inside(g, f"Kanat {k} kökü", (0.0, 0.0), 0.0, NO_GROUND)
    part = Parts(kit, eq, f"{eq}-hub", ["Göbek", f"Kanat {k}"])
    out = (0.0, 0.9, 0.0)
    bearing = part(
        f"blade-bearing-{k}",
        f"Kanat yatağı {k}",
        "Çift sıra dört nokta temaslı bilyalı yatak: dış bilezik göbeğe, iç bilezik kanada cıvatalı; kanat açısı -5°…90°.",
        explode=out,
    )
    _ring(kit, (0, -0.09, 0), UP, 0.98, 1.18, 0.12, n=56, group=bearing, **STEEL)
    _ring(kit, (0, 0.03, 0), UP, 0.86, 1.04, 0.12, n=56, group=bearing, **STEEL)
    _studs(kit, (0, -0.15, 0), -UP, 1.1, 54, r=0.016, length=0.03, group=bearing)
    _studs(kit, (0, 0.09, 0), UP, 0.94, 54, r=0.016, length=0.03, group=bearing, style=STEEL)
    for a in np.linspace(0, 2 * math.pi, 6, endpoint=False):  # grease nipples on the outer ring
        p = np.array([1.18 * math.cos(a), -0.09, 1.18 * math.sin(a)])
        kit.cylinder(p, p * 1.04, 0.012, sides=6, group=bearing, **STEEL)
    crank = part(
        f"pitch-crank-{k}",
        f"Kanat açısı kolu {k}",
        "İç bileziğe cıvatalı kol: silindirin itmesini kanadı döndüren torka çevirir.",
        explode=out,
        sub=["Kanat açısı sistemi"],
    )
    pin = np.array([0.78, -0.1, 0.0])
    kit.block((0.82, -0.04, 0.0), (0.3, 0.1, 0.24), chamfer=0.02, group=crank, **CAST)
    kit.cylinder(pin + (0, -0.08, 0), pin + (0, 0.04, 0), 0.05, sides=12, group=crank, **STEEL)
    cyl = part(
        f"pitch-cylinder-{k}",
        f"Kanat açısı silindiri {k}",
        "Hidrolik silindir Ø125/80, strok 760 mm: kanadı rüzgâra göre döndürür, durdururken bayrağa (90°) alır.",
        explode=(0.0, 0.45, 0.0),
        sub=["Kanat açısı sistemi"],
    )
    base = np.array([0.15, -0.55, -0.75])
    d = (pin - base) / np.linalg.norm(pin - base)
    body_end = base + 0.66 * d
    kit.cylinder(base, body_end, 0.085, sides=20, group=cyl, **DARK)
    kit.cylinder(base - 0.05 * d, base + 0.04 * d, 0.1, sides=20, group=cyl, **DARK)
    kit.cylinder(body_end - 0.04 * d, body_end + 0.02 * d, 0.1, sides=20, group=cyl, **DARK)
    kit.cylinder(body_end, pin - 0.04 * d, 0.04, sides=16, group=cyl, **STEEL)
    kit.block(base - 0.12 * d, (0.18, 0.16, 0.18), rot=axes(d), chamfer=0.02, group=cyl, **CAST)  # trunnion
    kit.block(base - 0.12 * d + np.array([0, -0.2, 0.25]), (0.14, 0.5, 0.14), chamfer=0.02, group=cyl, **CAST)
    kit.block(base + 0.15 * d + np.array([0, 0.11, 0]), (0.16, 0.1, 0.12), rot=axes(d), chamfer=0.01, group=cyl,
              **STEEL)  # valve block  # fmt: skip
    blade = part(
        f"blade-{k}",
        f"Kanat {k} kökü",
        "44 m CTP kanadın kökü: çelik gömme cıvatalarla iç bileziğe bağlanır. İçte kök perdesi ve servis kapağı.",
        explode=(0.0, 1.4, 0.0),
    )
    rings = blade_sections(t)
    stations = [r + np.array([0.0, 0.09, 0.0]) for r in rings if r[0, 1] <= 2.5]
    wall = [r * np.array([0.955, 1.0, 0.955]) for r in stations]  # ~50-100 mm laminate, ASSUMPTION
    _loft(kit, stations, "blade-grp", group=blade)
    _loft(kit, wall, "grp-inner", group=blade, inward=True)
    _loft(kit, [stations[-1], wall[-1]], "grp-cut", group=blade)  # the sawn face
    kit.cylinder((0, 0.09, 0), (0, 0.13, 0), 0.99, sides=48, group=blade, material="steel-dark", caps=False)
    for a in np.linspace(0, 2 * math.pi, 54, endpoint=False):  # T-bolt cross dowels in the laminate
        p = np.array([0.975 * math.cos(a), 0.3, 0.975 * math.sin(a)])
        kit.cylinder(p * (0.97, 1, 0.97), p * (1.006, 1, 1.006), 0.02, sides=6, group=blade, **STEEL)
    kit.cylinder((0, 0.75, 0), (0, 0.79, 0), 0.97, sides=48, group=blade, **YELLOW)  # root bulkhead
    kit.cylinder((0.3, 0.74, 0.0), (0.3, 0.80, 0.0), 0.25, sides=24, group=blade, **DARK)  # hatch in it
    return kit


def yaw_system(g, eq: str, t: TurbineSize) -> Inside:
    """Tower top, yaw ring and its plain bearings, six yaw drives, the platform and cable loop."""
    kit = Inside(g, "Sapma sistemi", (0.0, 0.0), 0.0, NO_GROUND)
    part = Parts(kit, eq, f"{eq}-yaw", ["Sapma sistemi"])
    r_top = t.tower_top_diameter / 2
    tower = part(
        "tower-top",
        "Kule tepesi",
        "Konik çelik kulenin en üst bölümü ve üst flanşı; nasele giriş sapma halkasının içinden.",
        shell=True,
    )
    rings = [_ring_y(y, _circle(r_top, 56)) for y in np.linspace(-3.4, -0.1, 6)]
    _loft(kit, rings, "tower-paint", group=tower)
    _loft(kit, [r * np.array([0.985, 1, 0.985]) for r in rings], "grp-inner", group=tower, inward=True)
    _ring(kit, (0, -0.1, 0), UP, r_top - 0.17, r_top + 0.04, 0.2, n=56, group=tower, **_style(RAL, 0.0, 0.35))
    _studs(kit, (0, 0.0, 0), UP, r_top - 0.07, 72, length=0.03, group=tower)
    ring = part(
        "yaw-ring",
        "Sapma çemberi",
        "Dövme, ısıl işlemli sapma çemberi; dış dişlerine altı sapma dişlisinin pinyonları geçer.",
        explode=(0.0, -0.5, 0.0),
    )
    _ring(kit, (0, 0.07, 0), UP, 0.98, 1.30, 0.14, n=64, group=ring, **STEEL)
    _teeth(kit, (0, 0.07, 0), UP, 1.30, 140, 0.05, 0.12, group=ring, **STEEL)
    pads = part(
        "yaw-bearing",
        "Kaymalı sapma yatakları",
        "Sapma çemberini alttan ve üstten saran PETP kaymalı yataklar: yerleşik sürtünme naseli rüzgârda tutar.",
        explode=(0.0, 0.25, 0.0),
    )
    for deg in (0, 30, -30, 90, -90, 142, -142):  # between the yaw drives
        a = math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        kit.block((1.22 * c, 0.2, 1.22 * s), (0.36, 0.1, 0.3), rot=yaw(a), chamfer=0.01, group=pads, **CAST)
        kit.block((1.42 * c, 0.06, 1.42 * s), (0.12, 0.36, 0.3), rot=yaw(a), chamfer=0.01, group=pads, **CAST)
        kit.block((1.3 * c, -0.06, 1.3 * s), (0.3, 0.06, 0.28), rot=yaw(a), chamfer=0.01, group=pads, **CAST)
    for k, deg in enumerate((62, 118, 168, -62, -118, -168), 1):
        a = math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        p = np.array([1.47 * c, 0.0, 1.47 * s])
        grp = part(
            f"yaw-drive-{k}",
            f"Sapma motoru {k}",
            "1,5 kW, 6 kutuplu asenkron motor, frenli; sonsuz vida + üç gezegen kademe (1120:1), çıkışta ~1 dev/dk. Nasel ≤0,5°/s döner.",
            explode=(0.7 * c, 0.5, 0.7 * s),
            sub=["Sapma motorları"],
        )
        kit.cylinder(p + (0, -0.06, 0), p + (0, 0.2, 0), 0.075, sides=16, group=grp, **STEEL)  # pinion shaft
        _gear(kit, p + (0, 0.07, 0), UP, 0.12, 0.14, 15, group=grp, **STEEL)
        kit.cylinder(
            p + (0, -0.1, 0), p + (0, -0.04, 0), 0.09, sides=16, group=grp, **STEEL
        )  # lower bearing cap
        kit.cylinder(p + (0, 0.16, 0), p + (0, 0.34, 0), 0.13, sides=20, group=grp, **MOTOR)  # output housing
        kit.cylinder(p + (0, 0.3, 0), p + (0, 0.72, 0), 0.16, sides=20, group=grp, **MOTOR)  # gearbox
        kit.cylinder(
            p + (0, 0.34, 0), p + (0, 0.4, 0), 0.24, sides=20, group=grp, **MOTOR
        )  # flange on the bedplate
        _studs(kit, p + (0, 0.4, 0), UP, 0.21, 10, r=0.014, length=0.025, group=grp)
        kit.block(
            p + (0.2 * c, 0.58, 0.2 * s), (0.24, 0.2, 0.2), rot=yaw(a), chamfer=0.02, group=grp, **MOTOR
        )
        kit.cylinder(p + (0, 0.72, 0), p + (0, 1.06, 0), 0.13, sides=20, group=grp, **MOTOR)  # motor
        kit.cylinder(p + (0, 1.06, 0), p + (0, 1.16, 0), 0.11, sides=20, group=grp, **DARK)  # brake
        for j in range(8):
            q = j * math.pi / 4
            kit.block(p + (0.13 * math.cos(q), 0.89, 0.13 * math.sin(q)), (0.03, 0.3, 0.03), chamfer=0.0,
                      group=grp, **MOTOR)  # fmt: skip
        kit.block(
            p + (0, 0.95, 0) + 0.15 * np.array([-s, 0, c]), (0.12, 0.1, 0.1), chamfer=0.01, group=grp, **DARK
        )
    plat = part(
        "tower-platform",
        "Kule üst platformu",
        "Sapma sisteminin altındaki ızgara platform; kule merdiveni buraya çıkar, kablo döngüsü ortasından iner.",
        explode=(0.0, -0.6, 0.0),
        sub=["Kule tepesi"],
    )
    for k in range(12):
        a = 2 * math.pi * k / 12
        kit.block((0.62 * math.cos(a), -2.0, 0.62 * math.sin(a)), (0.95, 0.04, 0.52), rot=yaw(a), chamfer=0.0,
                  group=plat, **TREAD)  # fmt: skip
    for k in range(8):
        a = 2 * math.pi * k / 8
        kit.beam((0.3 * math.cos(a), -2.1, 0.3 * math.sin(a)), ((r_top - 0.05) * math.cos(a), -2.1,
                 (r_top - 0.05) * math.sin(a)), 0.06, 0.12, group=plat, **GALVANISED)  # fmt: skip
    ladder = part(
        "tower-ladder",
        "Kule merdiveni ve düşüş önleyici",
        "Kule içindeki dik merdiven; ortadaki ray düşüş önleyici kızağı taşır.",
        sub=["Kule tepesi"],
    )
    lx, lz = -0.72, -0.42
    e = np.array([-lz, 0, lx]) / math.hypot(lx, lz)
    radial = np.array([lx, 0, lz]) / math.hypot(lx, lz)
    for side in (-1, 1):
        p = np.array([lx, 0, lz]) + side * 0.22 * e
        kit.cylinder(p + (0, -3.4, 0), p + (0, 0.3, 0), 0.025, sides=8, group=ladder, **GALVANISED)
        # Bracket to the inner face of the bedplate ring (r 0.86) and a grab hoop over its top.
        kit.block(p + (0, 0.27, 0) + 0.06 * radial, (0.1, 0.08, 0.05), rot=axes(radial), chamfer=0.0, group=ladder,
                  **GALVANISED)  # fmt: skip
        foot = p + 0.08 * radial
        kit.tube([foot + (0, 0.33, 0), foot + (0, 1.0, 0), foot + (0, 1.12, 0) - 0.08 * radial,
                  foot + (0, 1.0, 0) - 0.16 * radial, foot + (0, 0.62, 0) - 0.16 * radial,
                  p + (0, 0.3, 0) - 0.08 * radial], 0.02, caps=(False, False), group=ladder, **GALVANISED)  # fmt: skip
    for y in np.arange(-3.3, 0.3, 0.28):
        kit.cylinder(np.array([lx, y, lz]) - 0.22 * e, np.array([lx, y, lz]) + 0.22 * e, 0.014, sides=6,
                     group=ladder, **GALVANISED)  # fmt: skip
    kit.block((lx, -1.55, lz), (0.04, 3.7, 0.04), chamfer=0.0, group=ladder, **STEEL)
    loop = part(
        "cable-loop",
        "Kablo döngüsü",
        "Naselden kuleye inen OG ve AG kablolar; nasel dönünce burulur, sapma sistemi belli turdan sonra çözer.",
        explode=(0.0, -0.4, 0.0),
        sub=["Kule tepesi"],
    )
    for j in range(6):
        a0 = 2 * math.pi * j / 6
        pts = []
        for y in np.linspace(0.3, -3.4, 24):
            a = a0 + 0.6 * (0.3 - y)
            r = 0.16 + 0.05 * math.sin(3 * y)
            pts.append((0.1 + r * math.cos(a), y, 0.15 + r * math.sin(a)))
        kit.tube(pts, 0.035 if j < 3 else 0.02, caps=(False, False), group=loop, **RUBBER)
    kit.block((0.1, -1.4, 0.15), (0.6, 0.08, 0.6), chamfer=0.01, group=loop, **GALVANISED)  # saddle
    for y in (-1.4, -3.37):  # saddle and lower clamp beams, wall to wall across the tower
        kit.block((0.0, y, 0.15), (2 * r_top - 0.12, 0.06, 0.08), chamfer=0.0, group=loop, **GALVANISED)
    kit.block((0.1, -3.37, 0.15), (0.6, 0.06, 0.6), chamfer=0.01, group=loop, **GALVANISED)  # clamp plate
    return kit


RAL = (0.597, 0.630, 0.604)


def _ring_y(y: float, xz) -> np.ndarray:
    xz = np.asarray(xz)
    return np.stack([xz[:, 0], np.full(len(xz), y), xz[:, 1]], axis=-1)


def frame_and_cover(g, eq: str, t: TurbineSize, sh: Shaft) -> Inside:
    """Bedplate (cast front, girder rear), service floor, crane, cover with skylights, lamps."""
    kit = Inside(g, "Şase ve kapak", (0.0, 0.0), 0.0, NO_GROUND)
    part = Parts(kit, eq, f"{eq}-structure", ["Şase ve kapak"])
    front = part(
        "bedplate-front",
        "Ön şase (döküm)",
        "Döküm ön şase (EN-GJS-400-18U-LT): aktarma organlarını taşır, rotor yüklerini sapma sistemi üzerinden kuleye verir; sapma dişlileri buna cıvatalıdır.",
        explode=(0.0, -0.4, 0.0),
    )
    _ring(kit, (0, 0.27, 0), UP, 0.86, 1.6, 0.14, n=56, group=front, **CAST)
    # Deck under the bearing housing follows the tilted shaft; walls either side.
    xs = np.linspace(-1.25, 3.0, 9)
    top = [float(sh.nacelle((sh.local((x, 0, 0))[0], -0.85, 0))[1]) for x in xs]
    for side in (-1, 1):
        prof = [(xs[0], 0.2)] + [(x, y) for x, y in zip(xs, top, strict=True)] + [(3.0, 0.25), (2.0, 0.2)]
        kit.prism(prof, "b", side * 1.15 - (0.16 if side > 0 else 0.0), 0.16, group=front, **CAST)
    deck = [(0.95, y0) for y0 in [0.2]] + [(x, y) for x, y in zip(xs, top, strict=True) if x >= 0.95]
    deck += [(3.0, 0.2)]
    kit.prism(deck, "b", -1.0, 2.0, group=front, **CAST)
    kit.block((2.95, 0.55, 0), (0.12, 0.7, 2.3), chamfer=0.03, group=front, **CAST)
    for side in (-1, 1):  # ears under the torque-arm dampers
        p = sh.nacelle((-4.5, -0.42, side * 1.36))
        kit.block(
            (p[0], (p[1] + 0.27) / 2, p[2]), (0.62, p[1] - 0.27, 0.36), chamfer=0.03, group=front, **CAST
        )
    rear = part(
        "bedplate-rear",
        "Arka şase (kaynaklı kafes)",
        "Kaynaklı kiriş ızgara: jeneratörü, kontrol panolarını ve trafoyu taşır; vinç kirişleri buna oturur.",
        explode=(0.0, -0.4, 0.0),
    )
    for z in (-0.62, 0.62):
        kit.block((-4.15, 0.35, z), (5.8, 0.4, 0.2), chamfer=0.01, group=rear, **CAST)
    for z in (-1.9, 1.9):  # outer girders under the wall cabinets
        kit.block((-4.28, -0.15, z), (6.05, 0.26, 0.16), chamfer=0.01, group=rear, **CAST)
    for x in (-1.4, -2.6, -3.8, -5.0, -6.2, -7.25):
        kit.block((x, 0.3, 0), (0.18, 0.3, 1.24), chamfer=0.01, group=rear, **CAST)
        for side in (-1, 1):  # cross members, their tops under the floor plates
            kit.block((x, -0.13, side * 1.3), (0.16, 0.2, 1.2), chamfer=0.01, group=rear, **CAST)
    gen = part(
        "generator-mounts",
        "Jeneratör takozları",
        "Jeneratör ayaklarının altındaki elastik takozlar; hizayı kaplin toleranslar.",
        explode=(-1.6, 0.0, 0.0),
        sub=["Aktarma organları"],
    )
    for xs_ in (-7.2, -8.6):
        for side in (-1, 1):
            p = sh.nacelle((xs_, -0.19, side * 0.52))
            kit.block((p[0], (p[1] + 0.55) / 2, side * 0.52), (0.3, p[1] - 0.55, 0.26), chamfer=0.02, group=gen,
                      **RUBBER)  # fmt: skip
    floor = part(
        "service-floor",
        "Servis zemini ve kapaklar",
        "Izgara servis zemini; arkada malzeme indirip kaldırmak ve tahliye için zemin kapağı.",
        explode=(0.0, -0.3, 0.0),
    )
    # Walkways either side of the drivetrain (clear 0.8 m between the railing and the wall cabinets),
    # a cross walk behind the generator, the transformer room floor (ASSUMPTION, after walk-in nacelles).
    for side in (-1, 1):
        kit.block((WALK[0] / 2 + WALK[1] / 2, FLOOR - 0.02, side * 1.48), (WALK[1] - WALK[0], 0.04, 1.24),
                  chamfer=0.0, group=floor, **TREAD)  # fmt: skip
    kit.block((CROSS[0] / 2 + CROSS[1] / 2, FLOOR - 0.02, 0), (CROSS[1] - CROSS[0], 0.04, 4.1), chamfer=0.0,
              group=floor, **TREAD)  # fmt: skip
    kit.block((-6.6, FLOOR - 0.02, 0), (1.4, 0.04, 3.8), chamfer=0.0, group=floor, **TREAD)
    hatch, half = (-5.45, -1.05), 0.35  # floor hatch under the crane, yellow frame
    for dx, dz, sx, sz in (
        (0, -half, 2 * half, 0.06),
        (0, half, 2 * half, 0.06),
        (-half, 0, 0.06, 2 * half),
        (half, 0, 0.06, 2 * half),
    ):
        kit.block(
            (hatch[0] + dx, FLOOR + 0.005, hatch[1] + dz), (sx, 0.02, sz), chamfer=0.0, group=floor, **YELLOW
        )
    rail = dict(YELLOW, group=floor)
    for side in (-1, 1):
        z_in = side * RAIL_Z
        parts.railing(kit, [(CROSS[1] + 0.05, FLOOR, z_in), (STAIR[0] - 0.05, FLOOR, z_in)], height=1.0,
                      spacing=0.9, style=rail)  # fmt: skip
        # Ship stair (rises of PLATFORM / 7) from the walkway up to the platform beside the main bearing.
        rise, going = PLATFORM / 7, (STAIR[1] - STAIR[0]) / 6
        zc, zw = side * 1.4, 0.7
        for k in range(1, 7):
            x = STAIR[0] + going * (k - 0.5)
            kit.block((x, rise * k - 0.02, zc), (going + 0.04, 0.04, zw), chamfer=0.0, group=floor, **TREAD)
        for zs in (zc - side * zw / 2, zc + side * zw / 2):  # stringers
            kit.beam((STAIR[0], FLOOR, zs), (STAIR[1], PLATFORM, zs), 0.03, 0.16, group=floor, **GALVANISED)
        parts.railing(kit, [(STAIR[0], FLOOR + 0.2, zc - side * zw / 2), (STAIR[1], PLATFORM, zc - side * zw / 2)],
                      height=1.0, spacing=0.8, style=rail, toe=False)  # fmt: skip
        # Platform: grating on legs down to the yaw deck, a railing on its drivetrain side and front.
        z0, z1 = side * 1.05, side * 1.85
        kit.block(((STAIR[1] + PLAT_END) / 2, PLATFORM - 0.02, (z0 + z1) / 2), (PLAT_END - STAIR[1], 0.04, 0.8),
                  chamfer=0.0, group=floor, **TREAD)  # fmt: skip
        for x, z in ((-0.7, 1.8), (1.4, 1.25), (1.4, 1.8), (2.15, 1.25), (2.15, 1.8)):
            kit.beam(
                (x, FLOOR, side * z), (x, PLATFORM - 0.04, side * z), 0.06, 0.06, group=floor, **GALVANISED
            )
        parts.railing(kit, [(STAIR[1] + 0.15, PLATFORM, z0), (PLAT_END, PLATFORM, z0), (PLAT_END, PLATFORM, z1)],
                      height=1.0, spacing=0.9, style=rail)  # fmt: skip
    crane = part(
        "service-crane",
        "Servis vinci",
        "Tek zincirli elektrikli vinç, 800 kg: parçaları arka zemin kapağından aşağı indirir, kaldırır.",
        explode=(0.0, 0.6, 0.0),
    )
    # Posts stand at the wall line at the two ends, clear of the walkways; the girders run high over
    # the drivetrain.
    for x in (2.35, -5.75):
        for side in (-1, 1):
            kit.beam((x, FLOOR, side * 1.6), (x, 3.19, side * 1.6), 0.12, 0.12, group=crane, **GALVANISED)
            kit.beam((x, 3.25, side * 0.9), (x, 3.25, side * 1.66), 0.12, 0.12, group=crane, **GALVANISED)
    for side in (-1, 1):
        kit.beam((2.4, 3.25, side * 0.95), (-5.8, 3.25, side * 0.95), 0.16, 0.12, group=crane, **GALVANISED)
    cx = -2.4
    kit.beam((cx, 3.1, -1.0), (cx, 3.1, 1.0), 0.14, 0.18, group=crane, **GALVANISED)
    kit.block((cx, 2.88, 0.2), (0.32, 0.26, 0.3), chamfer=0.03, group=crane, **YELLOW)  # hoist
    kit.cylinder((cx, 2.88, 0.38), (cx, 2.88, 0.5), 0.1, sides=16, group=crane, **MOTOR)
    for y in np.arange(2.73, 2.6, -0.06):  # chain
        kit.block((cx, y, 0.2), (0.012, 0.05, 0.03 if round(y / 0.06) % 2 else 0.012), chamfer=0.0, group=crane,
                  material="steel-dark")  # fmt: skip
    kit.block((cx, 2.54, 0.2), (0.08, 0.14, 0.05), chamfer=0.01, group=crane, **YELLOW)  # hook block
    kit.cylinder((cx, 2.47, 0.2), (cx, 2.4, 0.25), 0.03, sides=8, group=crane, **STEEL)
    # Cover: the site cover's sections, seen from inside; skylights cut through the roof.
    cover = part(
        "cover",
        "Nasel kapağı",
        "CTP kapak, kiriş iskelete bağlı; çatıda rüzgâr algılayıcılar ve içeriden açılan çatı pencereleri.",
        explode=(0.0, 2.2, 0.0),
        shell=True,
    )
    frontx = t.nacelle_front
    xs = cover_stations(t, middle=24)
    roof = t.nacelle_centre + t.nacelle_height / 2
    lights = [(frontx - 0.9, 0.5), (frontx - 2.3, -0.45), (frontx - 3.6, -0.45)]

    def skylight(c):
        return c[1] > roof - 0.25 and any(abs(c[0] - x) < 0.5 and abs(c[2] - z) < 0.34 for x, z in lights)

    def inner_top(x, z=0.0):
        """Height of the inside of the roof at (x, z)."""
        ring = cover_section(t, x, 0.975)
        near = ring[np.argsort(np.abs(ring[:, 2] - z))[:2]]
        return float(near[:, 1].max())

    outer = [cover_section(t, x) for x in xs]
    inner = [cover_section(t, x, 0.975) for x in xs]
    hole = cover_hole(t, 1.05)  # the main shaft and the hub flange pass through the front face
    _loft(kit, [hole, *outer], "nacelle-grp", cap_end=True, group=cover, skip=skylight)
    _loft(kit, [hole + np.array([-0.06, 0, 0]), *inner], "grp-inner", cap_end=True, group=cover, inward=True,
          skip=skylight)  # fmt: skip
    # GRP frame ribs inside the shell (they carry the shell on the crane posts and the bedplate).
    rear = t.nacelle_front - t.nacelle_length
    for x in np.arange(frontx - NOSE - 0.3, rear + 1.3, -1.05):
        if any(abs(x - lx_) < 0.6 for lx_, _ in lights):
            continue
        rib = [(x - 0.04, 0.975), (x - 0.04, 0.95), (x + 0.04, 0.95), (x + 0.04, 0.975)]
        _loft(kit, [cover_section(t, xr, f) for xr, f in rib], "grp-inner", group=cover)
    for x, z in lights:
        for dx, dz, sx, sz in (
            (0, -0.36, 1.06, 0.06),
            (0, 0.36, 1.06, 0.06),
            (-0.52, 0, 0.06, 0.78),
            (0.52, 0, 0.06, 0.78),
        ):
            kit.block(
                (x + dx, roof - 0.04, z + dz), (sx, 0.1, sz), chamfer=0.01, group=cover, material="steel-dark"
            )
        kit.block((x, roof - 0.07, z), (1.0, 0.02, 0.68), chamfer=0.0, group=cover, material="glass")
    sensors = part(
        "wind-sensors",
        "Rüzgâr algılayıcıları",
        "Soğutucunun üst plakasında, paratoner halkalarının altında kupalı rüzgârölçer ve rüzgâr gülü: kontrolör rüzgâr hızına göre türbini devreye alır ya da durdurur, rüzgâr yönüne göre naseli döndürür.",
        explode=(0.0, 0.6, 0.0),
    )
    lights = part(
        "obstacle-lights",
        "Uçak ikaz lambaları",
        "Soğutucunun üst plakasında iki kırmızı engel ışığı: türbini uçuşlar için işaretler.",
        explode=(0.0, 0.6, 0.0),
    )
    # Outside, the site's cover as it is (turbine.cover_fittings): joints, lifting points, drip rails, roof vents, side
    # intakes, and on the cooler's top plate the wind sensors and the obstacle lights, parts of their own with the
    # cover. The cooler itself is the water cooling's (systems()).
    roof_parts = {"cover": cover, "sensors": sensors, "lights": lights}
    cover_fittings(kit, t, kinds=("cover", "sensors", "lights"), group=roof_parts.__getitem__)
    lamps = part("lamps", "Aydınlatma", "Nasel içi aydınlatma armatürleri.", explode=(0.0, 0.4, 0.0))
    for p in lamp_points(t):
        if p[1] > 2.0:
            kit.block((p[0], p[1] + 0.1, p[2]), (1.2, 0.06, 0.14), chamfer=0.01, group=lamps, **CABINET)
            kit.block(
                (p[0], p[1] + 0.065, p[2]), (1.1, 0.02, 0.08), chamfer=0.0, group=lamps, material="lamp"
            )
            for dx in (-0.55, 0.55):  # hanger rods up to the roof, at the fitting ends
                x = p[0] + dx
                kit.cylinder((x, p[1] + 0.12, p[2]), (x, inner_top(x, p[2]) + 0.03, p[2]), 0.008, sides=6,
                             group=lamps, **STEEL)  # fmt: skip
    return kit


def lamp_points(t: TurbineSize) -> list[list[float]]:
    """Lamps under the roof over the drivetrain and the walkways, in the transformer room, the hub
    and the tower top."""
    return (
        [[x, 3.05, 0.0] for x in (2.0, 0.2)]
        + [[x, 3.1, s * 1.0] for x in (-2.3, -4.4) for s in (-1, 1)]
        + [[-6.75, 2.75, 0.0], [t.overhang, 1.7, 0.0], [0.0, -1.0, 0.0]]
    )


def systems(g, eq: str, t: TurbineSize, sh: Shaft) -> Inside:
    """Hydraulic power unit, water cooling, converter, top controller, transformer room, cables."""
    kit = Inside(g, "Sistemler", (0.0, 0.0), 0.0, NO_GROUND)
    hyd = Parts(kit, eq, f"{eq}-systems", ["Hidrolik ve soğutma"])
    el = Parts(kit, eq, f"{eq}-electrical", ["Elektrik"])
    # Hydraulic power unit on the right of the gearbox.
    hpu = hyd(
        "hydraulic-unit",
        "Hidrolik güç ünitesi",
        "260 l tank, 18,5 kW motor, 44 l/dk pompa, 180-200 bar: kanat açısı silindirlerini ve freni besler.",
        explode=(0.0, 0.0, 0.8),
    )
    hx, hz = -2.55, 1.88  # against the right wall
    kit.block((hx, FLOOR + 0.34, hz), (1.1, 0.68, 0.5), chamfer=0.03, group=hpu, **MOTOR)  # tank
    kit.cylinder(
        (hx - 0.25, FLOOR + 0.85, hz), (hx + 0.35, FLOOR + 0.85, hz), 0.17, sides=20, group=hpu, **MOTOR
    )
    kit.cylinder(
        (hx + 0.35, FLOOR + 0.85, hz), (hx + 0.5, FLOOR + 0.85, hz), 0.12, sides=16, group=hpu, **DARK
    )
    for dx in (-0.42, -0.3):  # accumulators
        kit.cylinder((hx + dx, FLOOR + 0.68, hz - 0.12), (hx + dx, FLOOR + 1.25, hz - 0.12), 0.07, sides=16,
                     group=hpu, **YELLOW)  # fmt: skip
    kit.block((hx + 0.35, FLOOR + 0.74, hz - 0.18), (0.22, 0.12, 0.18), chamfer=0.01, group=hpu, **STEEL)
    for k in range(8):  # plate heat exchanger
        kit.block((hx - 0.48 + 0.025 * k, FLOOR + 0.95, hz + 0.16), (0.018, 0.32, 0.2), chamfer=0.0, group=hpu,
                  **STEEL)  # fmt: skip
    kit.cylinder((hx + 0.1, FLOOR + 0.7, hz - 0.26), (hx + 0.1, FLOOR + 0.7, hz - 0.28), 0.05, sides=16,
                 group=hpu, material="glass")  # gauge  # fmt: skip
    p = sh.nacelle((-5.86, 0, 0))
    kit.tube([(hx + 0.5, FLOOR + 0.6, hz - 0.2), (hx + 0.6, FLOOR - 0.1, hz - 0.2), (hx + 0.7, FLOOR - 0.12, 0.6),
              (p[0] - 0.1, p[1], 0.3), (p[0] - 0.05, p[1], 0.0)], 0.022, group=hpu, **RUBBER)  # under the floor  # fmt: skip
    # Water cooling: pump station, expansion tank, pipes up to the roof cooler.
    water = hyd(
        "water-cooling",
        "Su soğutma sistemi",
        "Yarı kapalı devre: dişli kutusu, hidrolik ve konvertörü soğutan üç paralel kol; çatıdaki serbest rüzgâr soğutucusuna gider, termostatik vana 35 °C altında soğutucuyu atlar.",
        explode=(0.0, 0.5, 0.6),
    )
    # The free-wind cooler the pipes run up to: the site turbine's own (turbine.cover_fittings).
    cover_fittings(kit, t, kinds=("cooler",), group=lambda _kind: water)
    wx, wz = -5.15, 1.9  # pump station at the right wall, pipes under the floor
    kit.cylinder((wx, FLOOR, wz), (wx, FLOOR + 0.4, wz), 0.15, sides=16, group=water, **MOTOR)
    kit.cylinder(
        (-5.55, FLOOR + 1.6, 1.85), (-5.55, FLOOR + 2.2, 1.85), 0.14, sides=20, group=water, **WATER_PIPE
    )
    for dz in (-0.1, 0.1):
        kit.tube([(wx, FLOOR + 0.4, wz + dz), (wx, 2.4, wz + dz), (wx - 0.6, 3.0, 1.0 + dz),
                  (wx - 0.6, 3.5, 1.0 + dz)], 0.04, group=water, **WATER_PIPE)  # fmt: skip
    kit.tube([(wx, FLOOR + 0.05, wz - 0.15), (wx + 0.1, FLOOR - 0.1, wz - 0.15), (-4.0, FLOOR - 0.1, 0.8),
              (-1.6, FLOOR + 0.5, 0.8), sh.nacelle(COOLER) + (0.0, -0.25, 0.0)], 0.03, group=water,
             **WATER_PIPE)  # fmt: skip
    kit.tube([(wx, FLOOR + 0.05, wz), (wx + 0.1, FLOOR - 0.1, 2.03), (hx - 0.6, FLOOR - 0.1, 2.03),
              (hx - 0.5, FLOOR + 0.95, hz + 0.16)], 0.03, group=water, **WATER_PIPE)  # fmt: skip
    vent = hyd(
        "nacelle-conditioning",
        "Nasel havalandırma ve ısıtıcılar",
        "Bir fan sıcak havayı atar, 2 × 6 kW ısıtıcı naseli dışarıdan +5 °C sıcak tutar (yoğuşma olmasın).",
        explode=(0.0, 0.4, -0.5),
    )
    kit.cylinder((-5.3, 2.4, -2.02), (-5.3, 2.4, -1.72), 0.26, sides=24, group=vent, **CABINET)
    kit.cylinder((-5.3, 2.4, -1.72), (-5.3, 2.4, -1.7), 0.24, sides=24, group=vent, material="opening")
    for x in (-4.7, -5.5):  # heaters low on the left wall
        kit.block((x, FLOOR + 0.25, -1.98), (0.4, 0.36, 0.16), chamfer=0.02, group=vent, **CABINET)
    # Converter cabinets on the left, top controller on the right.
    conv = el(
        "converter",
        "Konvertör (VCS)",
        "Rotor devresinin frekans çeviricisi: 480 V tarafında rotor akımını ayarlayarak değişken hızda şebekeye bağlı çalıştırır; anahtar modülleri su soğutmalı.",
        explode=(0.0, 0.0, -0.9),
    )
    cz, depth = -1.88, 0.45  # against the left wall
    face = cz + depth / 2
    for k, x in enumerate((-2.55, -3.27, -3.99)):
        kit.block((x, FLOOR + 1.0, cz), (0.7, 2.0, depth), chamfer=0.01, group=conv, **CABINET)
        kit.block(
            (x, FLOOR + 1.0, face - 0.002),
            (0.004, 1.9, 0.004),
            chamfer=0.0,
            group=conv,
            material="steel-dark",
        )
        kit.block(
            (x + 0.27, FLOOR + 1.1, face + 0.015), (0.03, 0.2, 0.03), chamfer=0.005, group=conv, **DARK
        )  # handle
        for j in range(4):  # louvres
            kit.block((x, FLOOR + 0.25 + 0.05 * j, face), (0.45, 0.015, 0.01), chamfer=0.0, group=conv,
                      material="opening")  # fmt: skip
        if k == 1:
            parts.warning_sign(kit, "b", face + 0.005, 1, x, FLOOR + 1.6, size=0.18)
    ctl = el(
        "top-controller",
        "Üst kontrolör",
        "Nasel kontrol panosu: türbinin kontrol sistemi, sensör ve aktüatör bağlantıları, servis ekranı.",
        explode=(0.0, 0.0, 0.9),
    )
    cx, cz = -4.0, 1.88  # against the right wall
    kit.block((cx, FLOOR + 1.0, cz), (0.9, 1.6, 0.42), chamfer=0.01, group=ctl, **CABINET)
    kit.block((cx + 0.38, FLOOR + 1.2, cz - 0.23), (0.03, 0.2, 0.03), chamfer=0.005, group=ctl, **DARK)
    kit.cylinder((cx - 0.3, FLOOR + 1.45, cz - 0.21), (cx - 0.3, FLOOR + 1.45, cz - 0.26), 0.04, sides=16, group=ctl,
                 **RED)  # emergency stop  # fmt: skip
    kit.cylinder((cx - 0.3, FLOOR + 1.45, cz - 0.21), (cx - 0.3, FLOOR + 1.45, cz - 0.215), 0.06, sides=16, group=ctl,
                 **YELLOW)  # fmt: skip
    screen = el(
        "hmi",
        "Servis ekranı",
        "Üst kontrolördeki servis ekranı: türbinin anlık değerleri.",
        explode=(0.0, 0.0, 0.9),
        bind={
            "effect": "display",
            "title": f"{eq.upper()} · üst kontrolör",
            "state": [eq, "unit_state"],
            "bar": [eq, "active_power", 2.0],
            "rows": [
                [eq, "wind_speed", "Rüzgâr", "m/s", 1],
                [eq, "rotor_speed", "Rotor", "rpm", 1],
                [eq, "pitch_angle", "Kanat açısı", "°", 1],
                [eq, "gearbox_oil_temperature", "Dişli yağı", "°C", 1],
                [eq, "generator_bearing_temperature", "Jen. yatağı", "°C", 1],
                [eq, "stator_temperature", "Stator", "°C", 1],
            ],
            "trend": [eq, "active_power", 0.0, 2.0, "Güç", "MW"],
            "flip": True,
        },
    )
    kit.block(
        (cx + 0.08, FLOOR + 1.28, cz - 0.215),
        (0.34, 0.36, 0.01),
        chamfer=0.0,
        group=screen,
        material="screen",
    )
    lamp = el(
        "status-lamp",
        "Durum lambası",
        "Türbin üretimdeyken yanar.",
        bind={"signal": "unit_state", "effect": "opacity", "full": 2.0},
    )
    kit.cylinder((cx - 0.3, FLOOR + 1.68, cz - 0.21), (cx - 0.3, FLOOR + 1.68, cz - 0.27), 0.035, sides=12,
                 group=lamp, material="lamp-green")  # fmt: skip
    trays = el(
        "cable-trays",
        "Kablo tavaları",
        "Pano, jeneratör, trafo ve kule kablolarını taşıyan galvaniz tavalar.",
        explode=(0.0, -0.3, 0.0),
    )
    for side in (-1, 1):  # over the walkways, 2.9 m up
        kit.block((-3.75, 2.95, side * 1.35), (3.5, 0.06, 0.3), chamfer=0.0, group=trays, **GALVANISED)
        for k in range(4):
            z = side * 1.35 - 0.09 + 0.06 * k
            kit.cylinder((-2.05 - 0.3 * k, 3.0, z), (-5.45, 3.0, z), 0.02, sides=8, group=trays, **CABLE)
        for x in (-2.05, -3.75, -5.45):  # hangers from the cover frame
            kit.block((x, 3.12, side * 1.47), (0.05, 0.04, 0.6), chamfer=0.0, group=trays, **GALVANISED)
            for dz in (-0.16, 0.16):
                kit.block((x, 3.04, side * (1.35 + dz)), (0.03, 0.16, 0.03), chamfer=0.0, group=trays,
                          **GALVANISED)  # fmt: skip
    # Transformer room: steel wall with a locked door, the cast-resin transformer, its cooling.
    room = el(
        "transformer-room",
        "Trafo odası duvarı ve kapısı",
        "Trafoyu nasel içinden ayıran kilitli, yangına dayanıklı bölme; kapı yalnız enerji kesikken açılır.",
        explode=(1.0, 0.0, 0.0),
        sub=["Trafo"],
        shell=True,
    )
    wx = CROSS[0]
    for z0, z1 in ((-1.95, -0.45), (0.45, 1.95)):
        kit.block((wx, 1.4, (z0 + z1) / 2), (0.06, 2.8, z1 - z0), chamfer=0.0, group=room, **CABINET)
    kit.block((wx, 2.55, 0), (0.06, 0.5, 0.9), chamfer=0.0, group=room, **CABINET)
    # Sliding door (ASSUMPTION), open: it stands against the wall, clear of the cross walk.
    kit.block((wx + 0.06, 1.05, -0.9), (0.04, 2.08, 0.86), chamfer=0.01, group=room, **CABINET)
    parts.warning_sign(kit, "a", wx + 0.035, 1, 0.7, 1.55, size=0.24)
    tx = wx - 0.85
    tr = el(
        "transformer",
        "Yükseltici trafo",
        "Kuru tip, döküm reçineli, kendi kendini söndüren üç fazlı trafo: 690/480 V'u orta gerilime çıkarır; YG sargıları üçgen.",
        explode=(-0.6, 0.0, 0.0),
        sub=["Trafo"],
        shell=True,  # the cast HV coils: the x-ray and the partial section show the core and the LV windings inside
    )
    core = el(
        "transformer-core",
        "Trafo çekirdeği",
        "Üç bacaklı, yönlendirilmiş silisli sac çekirdek; alt ve üst boyunduruk sıkma çerçeveleriyle sıkılır.",
        explode=(-0.6, 0.0, 0.0),
        sub=["Trafo"],
        enclosed=True,
    )
    lv = el(
        "transformer-lv",
        "AG sargıları",
        "Her bacakta çekirdeğe yakın alçak gerilim sargısı (alüminyum folyo); YG sargısıyla arasında soğutma havası geçen kanal var.",
        explode=(-0.6, 0.0, 0.0),
        sub=["Trafo"],
        enclosed=True,
    )
    # ASSUMPTION: the inside after a cast-resin dry transformer of this size: a three-limb core, the LV foil winding
    # on each limb and the cast HV coil round it with an air duct between.
    for z in (-0.62, 0.0, 0.62):
        kit.cylinder((tx, FLOOR + 0.32, z), (tx, FLOOR + 1.58, z), 0.29, sides=40, group=tr, **RESIN)
        for y in (FLOOR + 0.5, FLOOR + 1.4):
            kit.cylinder((tx, y, z), (tx, y + 0.03, z), 0.295, sides=40, group=tr, **DARK)
        kit.cylinder(
            (tx - 0.28, FLOOR + 1.3, z), (tx - 0.36, FLOOR + 1.3, z), 0.03, sides=10, group=tr, **COPPER
        )
        kit.cylinder((tx, FLOOR + 1.58, z), (tx, FLOOR + 1.72, z), 0.04, sides=10, group=tr, **COPPER)
        kit.cylinder((tx, FLOOR + 0.36, z), (tx, FLOOR + 1.54, z), 0.2, sides=36, group=lv, **COPPER)
        kit.block((tx, FLOOR + 0.95, z), (0.22, 1.28, 0.22), chamfer=0.0, group=core, **LAMINATION)  # limb
    for y in (FLOOR + 0.2, FLOOR + 1.7):  # core yokes with clamping frames
        kit.block((tx, y, 0), (0.33, 0.22, 1.9), chamfer=0.0, group=core, **LAMINATION)
        kit.block((tx + 0.19, y, 0), (0.04, 0.26, 2.0), chamfer=0.005, group=core, **DARK)
        kit.block((tx - 0.19, y, 0), (0.04, 0.26, 2.0), chamfer=0.005, group=core, **DARK)
    kit.block((tx, FLOOR + 0.04, 0), (0.7, 0.08, 2.0), chamfer=0.0, group=tr, **DARK)  # base frame
    kit.beam((tx, FLOOR + 1.9, -0.62), (tx, FLOOR + 1.9, 0.62), 0.05, 0.08, group=tr, **COPPER)  # HV links
    for z in (-0.62, 0.0, 0.62):
        kit.cylinder((tx, FLOOR + 1.72, z), (tx, FLOOR + 1.9, z), 0.025, sides=8, group=tr, **COPPER)
    hv = el(
        "hv-cable",
        "OG kablosu",
        "Dört damarlı, halojensiz kauçuk OG kablosu (3 × 70/70 mm²): trafodan kule dibindeki hücreye iner.",
        explode=(0.0, -0.4, 0.0),
        sub=["Trafo"],
    )
    for j, dz in enumerate((-0.1, 0.0, 0.1)):
        kit.tube([(tx + 0.3, FLOOR + 1.85, 0.62 - 0.62 * j), (tx + 0.55, FLOOR + 1.0, 0.1 + dz), (tx + 0.6, -0.4, dz),
                  (-1.4, -0.45, 0.15 + dz), (0.1, -0.2, 0.15 + dz), (0.1, 0.3, 0.15 + dz)], 0.03, group=hv, **RUBBER)  # fmt: skip
    fan = el(
        "transformer-cooling",
        "Trafo soğutma fanı",
        "Servis zemini altındaki merkezi fan; dağıtım kanalı ve altı hortumla havayı YG ve AG sargıları arasına üfler.",
        explode=(0.0, -0.5, 0.0),
        sub=["Trafo"],
    )
    kit.cylinder((tx + 0.52, -0.35, 0.6), (wx + 0.3, -0.35, 0.6), 0.2, sides=24, group=fan, **CABINET)
    kit.block((tx + 0.4, -0.25, 0), (0.25, 0.2, 1.8), chamfer=0.02, group=fan, **CABINET)
    for z in (-0.8, 0.0, 0.8):  # straps up to the floor
        kit.block((tx + 0.4, -0.09, z), (0.27, 0.11, 0.04), chamfer=0.0, group=fan, **GALVANISED)
    kit.block((wx + 0.1, -0.1, 0.6), (0.06, 0.14, 0.3), chamfer=0.0, group=fan, **GALVANISED)
    for z in (-0.9, 0.9):  # duct end caps
        kit.block((tx + 0.4, -0.25, z), (0.27, 0.22, 0.02), chamfer=0.0, group=fan, **CABINET)
    for k in range(6):
        z = -0.75 + 0.3 * k
        kit.tube([(tx + 0.4, -0.15, z), (tx + 0.42, FLOOR + 0.1, z), (tx + 0.3, FLOOR + 0.3, z * 0.9)], 0.035,
                 group=fan, material="steel-dark")  # fmt: skip
    return kit


def scene(site_id: str, lay: Layout, eq: str = "wtg-1") -> bytes:
    """The nacelle scene of turbine `eq` (its live values drive the moving and warming parts)."""
    t = lay.turbine
    g = Gltf("yont.io plants RES nacelle")
    materials(g)
    g.material("hub-cast", paint((0.36, 0.39, 0.41)), 0.3, 0.55, extras={"surface": "paint"})
    sh = Shaft(t)
    for kit in (yaw_system(g, eq, t), frame_and_cover(g, eq, t, sh), systems(g, eq, t, sh)):
        kit.emit()
    tilt = g.node("Ana mil ekseni", translation=sh.hub.tolist(),
                  rotation=[0.0, 0.0, math.sin(sh.tilt / 2), math.cos(sh.tilt / 2)])  # fmt: skip
    for label, mesh, extras in drivetrain_fixed(g, eq).meshes():
        g.node(label, mesh, extras=extras, parent=tilt)
    rotor = g.node(
        "Rotor",
        extras={"equipmentId": eq, "bind": {"signal": "rotor_speed", "effect": "rotor", "direction": -1}},
        parent=tilt,
    )
    hub, shaft, arms = rotor_parts(g, eq, t)
    for kit in (hub, shaft):
        for label, mesh, extras in kit.meshes():
            g.node(label, mesh, extras=extras, parent=rotor)
    for k, (offset, q, _) in enumerate(arms, 1):
        arm = g.node(f"Kanat {k}", translation=offset, rotation=q, parent=rotor)
        for label, mesh, extras in blade_root(g, eq, t, k).meshes():
            g.node(label, mesh, extras=extras, parent=arm)
    fast = g.node(
        "Hızlı mil",
        translation=(0.0, HSS_Y, 0.0),
        extras={
            "equipmentId": eq,
            "bind": {
                "signal": "rotor_speed",
                "effect": "rotor",
                "direction": -1,
                "ratio": GEAR_RATIO,
                "visual": SHOWN,
            },
        },
        parent=tilt,
    )
    for label, mesh, extras in fast_shaft(g, eq).meshes():
        g.node(label, mesh, extras=extras, parent=fast)

    hub_c = sh.hub
    viewpoints = {
        "overview": {"at": [1.6, 2.9, 0.0], "look": [-4.5, 1.1, 0.0]},
        "gearbox": {
            "at": [-3.3, 2.85, 1.0],
            "look": [-0.3, 1.35, 0.0],
        },  # over the generator, along the drivetrain
        "generator": {"at": [-2.2, 1.65, -1.45], "look": [-3.2, 1.4, 0.0]},  # walkway, behind the stair foot
        "hub": {"at": [hub_c[0] + 0.6, hub_c[1] + 0.3, 0.25], "look": [hub_c[0] - 0.4, hub_c[1] + 0.6, -0.6]},
        "yaw": {"at": [0.55, -1.3, 0.35], "look": [-0.9, 0.6, -0.5]},
        "transformer": {"at": [CROSS[0] + 0.2, 1.6, -0.15], "look": [CROSS[0] - 1.05, 1.0, 0.0]},
        "controller": {"at": [-3.4, 1.65, 1.0], "look": [-4.0, 1.25, 1.88]},
    }
    labels = [
        {"text": "Göbek", "at": [hub_c[0], hub_c[1] + 1.0, 0.0], "equipmentId": eq},
        {"text": "Ana yatak", "at": sh.nacelle((-2.68, 0.95, 0)).tolist(), "equipmentId": eq},
        {"text": "Dişli kutusu", "at": sh.nacelle((-4.6, 1.35, 0)).tolist(), "equipmentId": eq},
        {"text": "Jeneratör", "at": sh.nacelle((-7.9, HSS_Y + 1.35, 0)).tolist(), "equipmentId": eq},
        {"text": "Hidrolik ünite", "at": [-2.55, 1.4, 1.88], "equipmentId": eq},
        {"text": "Konvertör", "at": [-3.27, 2.2, -1.88], "equipmentId": eq},
        {"text": "Üst kontrolör", "at": [-4.0, 1.95, 1.88], "equipmentId": eq},
        {"text": "Trafo", "at": [CROSS[0] - 0.85, 2.2, 0.0], "equipmentId": eq},
        {"text": "Sapma motorları", "at": [0.69, 1.45, 1.3], "equipmentId": eq},
    ]
    for item in [*labels, *viewpoints.values()]:
        for key in ("at", "look"):
            if key in item:
                item[key] = [round(float(v), 2) for v in item[key]]
    n = eq.split("-")[-1]
    g.doc["scenes"][0]["extras"] = {
        "site": site_id,
        "scene": "nacelle",
        "title": "Nasel içi",
        "revision": "res-nacelle-r2",
        "datum": 0.0,
        "axes": "metres; tower top flange at y = 0; x towards the rotor from the tower axis, z across",
        "viewpoints": viewpoints,
        "viewpointNames": {
            "overview": "Nasel içi",
            "gearbox": "Ana yatak ve dişli kutusu",
            "generator": "Fren, kaplin, jeneratör",
            "hub": "Göbek içi",
            "yaw": "Sapma sistemi",
            "transformer": "Trafo odası",
            "controller": "Üst kontrolör",
        },
        "names": {eq: f"WTG-{n} · nasel"},
        "labels": labels,
        "stateNames": {"1": "Rüzgâr bekliyor"},
        "structures": "library/structures.json",
        "camera": {
            "minDistance": 0.4,
            "maxDistance": 8.0,
            "near": 0.03,
            "look": "around",
            "box": [-7.6, -3.2, -2.0, 5.5, 3.3, 2.0],
            "targetBox": [-7.7, -3.3, -2.05, 5.6, 3.4, 2.05],
        },
        "lighting": {
            "environment": "room",
            "environmentIntensity": 0.4,
            "hemisphere": ["#eef2f6", "#8a8a84", 0.45],
            "shadowBox": [-8.2, -3.5, -2.4, 6.2, 3.8, 2.4],
            "lamps": {"at": lamp_points(t), "colour": "#eef2f2", "intensity": 4.5, "distance": 5.0},
        },
        "layout": {
            "gear_ratio": GEAR_RATIO,
            "nacelle": [t.nacelle_length, t.nacelle_width, t.nacelle_height],
            "overhang": t.overhang,
            "tilt_deg": t.tilt_deg,
        },
    }
    return g.to_glb()


def fast_shaft(g, eq: str) -> Inside:
    """What turns at the generator speed, in the fast-shaft frame (x along it, origin on its
    axis): output stub, brake disc, coupling, generator rotor, slip rings."""
    kit = Inside(g, "Hızlı mil", (0.0, 0.0), 0.0, NO_GROUND)
    part = Parts(kit, eq, f"{eq}-drivetrain", ["Aktarma organları"])
    disc = part(
        "brake-disc",
        "Fren diski",
        "Hızlı mildeki çelik disk; kaliper bunu sıkarak rotoru park konumunda tutar.",
        explode=(-0.3, 0.0, 0.0),
        sub=["Fren ve kaplin"],
    )
    kit.cylinder((BOX[1] - 0.02, 0, 0), (-5.98, 0, 0), 0.08, sides=16, group=disc, **STEEL)
    kit.cylinder((-5.85, 0, 0), (-5.93, 0, 0), 0.33, sides=48, group=disc, **STEEL)
    kit.cylinder((-5.84, 0, 0), (-5.94, 0, 0), 0.12, sides=20, group=disc, **DARK)
    coupling = part(
        "coupling",
        "Esnek kaplin",
        "Kompozit kaplin: iki kompozit disk, alüminyum flanşlı cam elyaf ara boru; dişli kutusu ile jeneratör arasındaki kaçıklığı alır, elektriksel yalıtım sağlar.",
        explode=(-0.8, 0.0, 0.0),
        sub=["Fren ve kaplin"],
    )
    for x in (-6.0, -6.78):  # three-armed hubs and the composite discs
        for k in range(3):
            a = 2 * math.pi * k / 3 + (0.0 if x > -6.5 else math.pi / 3)
            kit.block((x, 0.15 * math.cos(a), 0.15 * math.sin(a)), (0.08, 0.3, 0.09), rot=axes(X, (0, math.cos(a),
                      math.sin(a))), chamfer=0.01, group=coupling, **STEEL)  # fmt: skip
        kit.cylinder((x - 0.04, 0, 0), (x - 0.08, 0, 0), 0.3, sides=40, group=coupling, material="composite")
        kit.cylinder(
            (x - 0.08, 0, 0), (x - 0.14, 0, 0), 0.24, sides=40, group=coupling, material="steel-dark"
        )
    kit.cylinder((-6.14, 0, 0), (-6.64, 0, 0), 0.17, sides=32, group=coupling, material="composite")
    rotor = part(
        "generator-rotor",
        "Jeneratör rotoru",
        "Sargılı rotor (form sargı, yıldız bağlı, milden yalıtılmış): bilezikler üzerinden konvertöre bağlıdır.",
        explode=(-2.6, 0.0, 0.0),
        sub=["Jeneratör", "İç aksam"],
        enclosed=True,
    )
    kit.cylinder((-6.78, 0, 0), (-9.3, 0, 0), 0.09, sides=20, group=rotor, **STEEL)
    _ring(kit, (-7.89, 0, 0), X, 0.12, 0.34, 1.5, n=40, group=rotor, **LAMINATION)
    e1, e2 = _perp(X)
    for k in range(36):
        t = 2 * math.pi * (k + 0.5) / 36
        p = np.array([-7.89, 0, 0]) + 0.32 * (math.cos(t) * e1 + math.sin(t) * e2)
        kit.block(p, (1.6, 0.03, 0.025), rot=axes(X, math.cos(t) * e1 + math.sin(t) * e2), chamfer=0.0, group=rotor,
                  **COPPER)  # fmt: skip
    fan_grp = part(
        "generator-fans",
        "İç soğutma fanları",
        "Rotor milindeki fanlar; sargı havasını üstteki eşanjörden dolaştırır.",
        explode=(-2.6, 0.0, 0.0),
        sub=["Jeneratör", "İç aksam"],
        enclosed=True,
    )
    for x in (-7.0, -8.78):
        for k in range(8):
            a = 2 * math.pi * k / 8
            kit.block((x, 0.22 * math.cos(a), 0.22 * math.sin(a)), (0.1, 0.2, 0.02), rot=axes(X, (0, math.cos(a),
                      math.sin(a))), chamfer=0.0, group=fan_grp, **STEEL)  # fmt: skip
    rings = part(
        "slip-rings",
        "Bilezikler",
        "Üç bakır bilezik: rotor sargılarının akımı fırçalar üzerinden konvertöre geçer.",
        explode=(-2.4, 0.0, 0.0),
        sub=["Jeneratör", "Bilezikler"],
        enclosed=True,
    )
    for k in range(3):
        x = -9.07 - 0.09 * k
        kit.cylinder((x, 0, 0), (x - 0.05, 0, 0), 0.15, sides=32, group=rings, **COPPER)
        kit.cylinder((x - 0.05, 0, 0), (x - 0.09, 0, 0), 0.11, sides=24, group=rings, **DARK)
    return kit

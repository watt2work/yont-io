"""Physical dimensions of the RES farm for the 3D scenes.

The reference farm runs Vestas V90-2.0 turbines. The turbine sizes come from the turbine's
public general specification (document 0004-6207 V14) and its outline drawings, see
`plants.res.turbine` for what is stated, what is read off the drawings and what is assumed.
Hub height is not in any source found for this farm (ASSUMPTION: 80 m, the specification's
first option). Elevations are metres above sea level; the scenes use y = elevation - DATUM,
with x along the ridge and z across it, all in metres.
"""

from dataclasses import dataclass

from . import calibration as c

DATUM = 800.0  # m; scene y = 0, about the turbine bases on the Turguttepe ridge (~750-1100 m)


@dataclass(frozen=True)
class TurbineSize:
    rotor_diameter: float = c.ROTOR_DIAMETER_M
    hub_height: float = c.HUB_HEIGHT_M  # above the ground, as the specification counts it
    tilt_deg: float = 6.0  # rotor shaft tilt (specification)
    cone_deg: float = 2.0  # hub coning (specification)
    hub_above_flange: float = 1.7  # m, tower top flange to the hub centre (specification)
    # Blades (specification: 44 m, maximum chord 3.512 m, 0.391 m at R44.5, 27 deg twist).
    root_radius: float = 1.0  # m, blade root flange from the rotor axis: rotor radius - 44 m
    blade_root_diameter: float = 2.0  # m, the round root (outline drawing)
    root_cylinder: float = 1.2  # m of round root before the transition, ASSUMPTION
    blade_max_chord: float = 3.512  # m
    max_chord_radius: float = 10.0  # m from the rotor axis, ASSUMPTION
    blade_tip_chord: float = 0.391  # m
    tip_chord_radius: float = 44.5  # m
    twist_total_deg: float = 27.0
    # Tower: conical, flanged sections; diameters usual for 80 m towers of this class (ASSUMPTION).
    tower_base_diameter: float = 4.15  # m
    tower_top_diameter: float = 2.3  # m
    tower_flanges: tuple[float, ...] = (21.0, 47.0)  # m above the foundation top, ASSUMPTION
    door_sill: float = 0.95  # m above the foundation top, ASSUMPTION
    door_width: float = 0.85  # m, ASSUMPTION
    door_height: float = 2.05  # m, ASSUMPTION
    # Nacelle. The brochure's transport sizes are 10.4 x 3.5 x 4.0 m; the cover here is roomier
    # (ASSUMPTION, a user decision of 2026-12-09 after modern walk-in nacelles): 0.85 m walkways
    # either side of the drivetrain, a rear service bay ahead of the transformer room, and at least
    # 2 m of headroom over every walkway. Positions are still read off the outline drawing.
    nacelle_length: float = 11.2  # m, without the spinner
    nacelle_width: float = 4.6  # m
    nacelle_height: float = 4.4  # m
    nacelle_front: float = 3.15  # m ahead of the tower axis
    nacelle_centre: float = 1.35  # m above the top flange (bottom 0.85 m below it)
    cooler_height: float = 1.9  # m, the cooler's top plate above the roof
    overhang: float = 4.4  # m, tower axis to the hub centre
    spinner_diameter: float = 3.5  # m
    spinner_length: float = 3.8  # m
    # Foundation: top 0.2 m above the ground (specification); plinth size ASSUMPTION.
    foundation_diameter: float = 18.0  # m, the buried slab
    pedestal_diameter: float = 6.0  # m
    pedestal_height: float = 0.2  # m above ground

    @property
    def blade_length(self) -> float:
        return self.rotor_diameter / 2 - self.root_radius

    @property
    def tower_height(self) -> float:
        """Foundation top to the top flange."""
        return self.hub_height - self.pedestal_height - self.hub_above_flange

    @property
    def tip_height(self) -> float:
        return self.hub_height + self.rotor_diameter / 2


@dataclass(frozen=True)
class Layout:
    """The farm: turbines on their pads, roads, the substation."""

    turbine: TurbineSize = TurbineSize()
    turbines: int = c.TURBINES
    crane_pad: tuple[float, float] = (40.0, 25.0)  # m, levelled hardstand beside each tower, ASSUMPTION
    pad_blend: float = 18.0  # m of slope blending the pad into the ground
    road_width: float = 5.0  # m, gravel access road, ASSUMPTION
    substation_size: tuple[float, float] = (
        46.0,
        32.0,
    )  # m, fenced 154 kV yard, ASSUMPTION (see res.structures)


def layout() -> Layout:
    return Layout()

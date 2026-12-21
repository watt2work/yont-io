"""Physical dimensions of the JES plant for the 3D scenes.

The process sizes come from the reference plant's state table (`plants.jes.calibration`): two
ORC levels on one generator, air-cooled condensers with 48 + 36 fans, three production wells.
The plant's own drawings are not public, so the plan, the vessel sizes and the fan diameter are
generic for a 12 MW two-level binary plant (ASSUMPTION, each one sized from the heat duty or
the flows below).

Frame: the plant in its own frame, `a` along the condenser row, `b` across it, metres; the
frame is turned by `Layout.heading` from the scene's +x (east) towards +z (south), so the
plant's long side follows the road beside it. Scene y = elevation - DATUM.
"""

from dataclasses import dataclass

from . import calibration as c

DATUM = 150.0  # m; scene y = 0, about the plain at the plant (DEM 145-160 m)


@dataclass(frozen=True)
class Condenser:
    """An Ormat-type air-cooled condenser bank (plants.jes.condensers): induced-draft fans on a
    deck over finned bundles sloped 6 deg, two rows of bays back to back, three fans a bay."""

    fans: int
    fans_per_bay: int = 3
    rows: int = 2  # rows of bays, back to back (the vapour comes in along the middle)
    bay: float = 7.9  # m along the bank (26 ft, Ormat's bay)
    tube: float = 18.3  # m, one row across (60 ft): the tube length
    fan_diameter: float = 4.9  # m (16 ft)
    slope: float = 6.0  # deg, tubes down from the inlet to the outlet header
    inlet_height: float = 8.6  # m, tube centre line at the inlet headers (ASSUMPTION)
    header_height: float = 7.3  # m, the vapour headers under the inlet headers (ASSUMPTION)
    plenum: float = 1.8  # m, the deck over the highest bundle (ASSUMPTION)

    @property
    def bays(self) -> int:
        return self.fans // (self.fans_per_bay * self.rows)

    @property
    def length(self) -> float:
        return self.bays * self.bay

    @property
    def width(self) -> float:
        return self.rows * self.tube

    @property
    def deck(self) -> float:  # m, the fan deck over the slab
        return self.inlet_height + 0.25 + self.plenum

    @property
    def top(self) -> float:  # the fan rings' top
        return self.deck + 1.2


@dataclass(frozen=True)
class Vessel:
    """A horizontal shell-and-tube exchanger on two saddles."""

    name: str
    diameter: float
    length: float


@dataclass(frozen=True)
class Layout:
    heading: float = 0.427  # rad, the plant's +a from east towards south: along the road (24.5 deg)
    condensers: tuple[Condenser, Condenser] = (
        Condenser(c.LEVELS["hp"]["fans"]),
        Condenser(c.LEVELS["lp"]["fans"]),
    )
    condenser_gap: float = 9.2  # m between the two banks: the level II exhaust duct comes straight up into it
    inlet_reach: float = 1.5  # m, each bank's vapour header out beyond its -a end (the duct joins)
    condenser_b: float = 24.0  # m, the banks' near edge from the plant origin (b)
    # Heat exchangers per level: the trains of plants.jes.exchangers (vaporizer, then the
    # preheater shells) start here; level I's recuperator sits on its turbine's exhaust.
    vessel_starts: tuple[float, float] = (-78.0, 18.0)  # m (a), each train's -a end
    vessel_b: float = -16.0  # m, the exchanger trains' axis (b)
    recuperator: Vessel = Vessel("Reküperatör I", 3.2, 10.0)  # plants.jes.recuperator
    recuperator_a: float = -24.0  # m, on the turbine I shaft line, west of the canopy
    # Condensate: a tank under each bank's drain, two feed pumps (duty, standby) beside it.
    receivers: tuple[Vessel, Vessel] = (
        Vessel("Kondensat tankı I", 1.6, 6.0),
        Vessel("Kondensat tankı II", 1.6, 6.0),
    )
    receiver_b: float = 19.5  # m, between the canopy and the condenser columns
    drain_cells: tuple[int, int] = (5, 3)  # the bay (along a) where each bank's condensate drains
    feed_pumps: tuple[tuple[float, float], tuple[float, float]] = ((-21.0, -24.5), (33.0, 29.5))  # m (a)
    feed_pump_b: float = 16.0
    feed_risers: tuple[float, float] = (-27.25, 27.0)  # m (a), where each feed line climbs
    duct_b: float = 19.0  # m, level I's exhaust duct runs along a here, high over the tanks
    # Pipe rack between the exchangers and the power block; slots across it (b from rack_b) for
    # the vapour, the level I liquid and the n-pentane make-up; lines cross over it.
    rack_b: float = -6.0
    rack_height: float = 5.0
    rack_span: tuple[float, float] = (-72.0, 64.0)
    rack_slots: tuple[float, float, float] = (-0.9, 0.1, 0.9)
    rack_anchors: tuple[int, ...] = (4, 12)  # braced bays (from the -a end), plants.jes.steelwork
    crossing_height: float = 6.8  # m: over the rack, under the canopy's crane runway
    # Brine: the field lines join a manifold inside the west fence; lanes on sleepers south of the
    # exchangers (supply, vaporizer I -> II, to the preheaters, to the reinjection pumps).
    manifold_a: float = -90.0
    manifold_pitch: float = 1.6  # m between the three field lines at the manifold
    # The field lines' lanes west of the plant, west to east, and their places on the manifold
    # (-1, 0, +1 pitches along b), chosen so that no line crosses another: a line from further
    # west takes a lane further west and ties in south of the lines it passes.
    field_lanes: tuple[int, int, int] = (3, 2, 1)  # lane rank per well, 1 nearest the plant
    manifold_slots: tuple[int, int, int] = (0, -1, 1)  # per well
    lane_spacing: float = 16.0  # m: wider than an expansion loop (10 m) and its clearance
    header_b: float = -26.0
    # The separators' steam: each field line rides 1.2 m over its brine line on shared portals,
    # the three join over the manifold and run on their own lane south of the brine lanes.
    steam_rise: float = 1.2
    steam_lane: float = -30.5
    brine_lanes: tuple[float, float, float, float] = (-26.0, -23.5, -21.0, -28.5)
    # Reinjection pumps (plants.jes.reinjection): three, two running; (a of the impeller, b).
    reinjection_pumps: tuple[tuple[float, float], ...] = ((70.0, -30.0), (70.0, -33.0), (70.0, -36.0))
    reinjection_b: float = -38.5  # m, the reinjection line leaves through the east fence here
    pentane_tank_at: tuple[float, float] = (66.0, -44.0)  # the store, plants.jes.pentane
    # Auxiliary systems (plants.jes.auxiliaries): the utility yard along the south fence (the fire
    # water tank's centre; the other units at fixed offsets along +a), the vapour recovery skid by
    # the pentane store, pillar hydrants on the buried ring main.
    utility_yard: tuple[float, float] = (-20.0, -50.0)
    vapour_recovery_at: tuple[float, float] = (55.0, -45.0)
    hydrants: tuple[tuple[float, float], ...] = (
        (-44.0, -36.0),
        (0.0, -36.0),
        (40.0, -36.0),
        (-88.0, 0.0),
        (60.0, 12.0),
        (60.0, 40.0),
        (-74.0, 30.0),
    )
    power_block: tuple[float, float] = (30.0, 16.0)  # m, turbine-generator canopy (a, b)
    power_block_b: float = 6.0  # m, its centre (b)
    pedestal: float = 1.4  # m, turbine-generator foundation above the slab
    fence: tuple[float, float, float, float] = (-92.0, -62.0, 92.0, 66.0)  # a0, b0, a1, b1
    brine_pipe: float = 0.61  # m, 24-inch brine line, ASSUMPTION
    insulated: float = 0.85  # m over the aluminium-clad insulation
    pipe_height: float = 1.0  # m, pipe axis above the ground on its supports
    support_spacing: float = 9.0  # m
    pad: tuple[float, float] = (45.0, 32.0)  # m, well pad, ASSUMPTION
    road_width: float = 5.0  # m, gravel access roads
    substation_size: tuple[float, float] = (46.0, 32.0)  # m, the 154 kV yard (as at the RES)
    substation_at: tuple[float, float] = (-20.0, -92.0)  # m (a, b), outside the -b fence
    gate: tuple[float, float] = (-62.0, -62.0)  # m (a, b), the plant gate on the -b fence
    # Well pads and the reinjection pad, metres east (x) and south (z) of the plant centre
    # (ASSUMPTION: the wells are not public; 300-700 m out, as on the plain's other fields).
    wells: tuple[tuple[float, float], ...] = ((-430.0, -260.0), (-180.0, -520.0), (-560.0, 210.0))
    reinjection: tuple[float, float] = (620.0, 330.0)

    @property
    def condenser_row(self) -> float:
        return self.condensers[0].length + self.condenser_gap + self.condensers[1].length


def layout() -> Layout:
    return Layout()

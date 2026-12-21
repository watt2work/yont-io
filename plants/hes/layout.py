"""Physical dimensions of the HES plant for the 3D scenes, derived from the design numbers.

Every size comes from the plant spec (power, flow, head) through a standard sizing relation,
or from the reference plant's published numbers; the rest is marked ASSUMPTION. Elevations are
metres above sea level; the scenes use y = elevation - DATUM, x downstream along the valley
and z across it (left bank positive), all in metres.
"""

import math
from dataclasses import dataclass

from . import calibration as c
from .model import PlantSpec

DATUM = 450.0  # m; scene y = 0
GRID_HZ = 50.0


@dataclass(frozen=True)
class UnitSize:
    speed_rpm: float  # synchronous speed
    specific_speed: float  # metric n_s = n sqrt(P_kW) / H^1.25
    runner_diameter: float  # m, runner outlet D3
    spiral_width: float  # m, outer width of the spiral case
    inlet_diameter: float  # m, unit inlet pipe and valve
    generator_diameter: float  # m, outer diameter of the generator housing
    generator_height: float  # m, housing height above the generator floor
    spacing: float  # m, unit centre to centre


def unit_size(spec: PlantSpec) -> UnitSize:
    """Francis unit sizes from power, head and flow.

    - Speed: the synchronous speed (50 Hz) nearest to a specific speed of ~120, typical for a
      Francis runner at 100-200 m head.
    - Runner: de Siervo & de Leva (1976), D3 = 84.5 (0.31 + 2.488e-3 n_q) sqrt(H) / n.
    - Spiral case ~5 D3 wide, inlet pipe sized for ~5 m/s.
    - Generator: apparent power at power factor 0.9 and an output coefficient of
      7 kVA min/m³ give the air-gap diameter for ~60 m/s rim speed; housing adds ~1.8 m.
    These are textbook first sizes, not the plant's drawings (ASSUMPTION).
    """
    head = spec.rated_net_head
    power_kw = spec.unit_rated_mw * 1000
    flow = spec.unit_design_flow
    target = 120.0 * head**1.25 / math.sqrt(power_kw)
    speeds = [60 * GRID_HZ / pairs for pairs in range(2, 40)]
    speed = min(speeds, key=lambda n: abs(n - target))
    ns = speed * math.sqrt(power_kw) / head**1.25
    nq = speed * math.sqrt(flow) / head**0.75
    runner = 84.5 * (0.31 + 2.488e-3 * nq) * math.sqrt(head) / speed
    inlet = math.sqrt(4 * flow / (math.pi * 5.0))
    air_gap = 60.0 / (math.pi * speed / 60)  # rim speed ~60 m/s
    generator = air_gap + 1.8
    spiral = 5.0 * runner
    return UnitSize(
        speed_rpm=speed,
        specific_speed=ns,
        runner_diameter=runner,
        spiral_width=spiral,
        inlet_diameter=inlet,
        generator_diameter=generator,
        generator_height=2.6,
        spacing=max(9.0, 2.6 * spiral),
    )


@dataclass(frozen=True)
class Layout:
    """Where the water path runs and how big each structure is."""

    spec: PlantSpec
    unit: UnitSize
    # River and valley
    river_length: float = 4300.0  # m, weir to tailrace along the valley, ASSUMPTION
    weir_x: float = 0.0
    thalweg_weir: float = c.WEIR_THALWEG
    thalweg_tailrace: float = c.TAILWATER_LEVEL - 1.5
    # Weir and intake (Tyrolean): crest length, rack and settling basin
    weir_length: float = c.WEIR_LENGTH
    weir_crest: float = c.WEIR_CREST
    rack_length: float = 12.0  # m along the crest, ASSUMPTION
    rack_width: float = 2.0  # m, ASSUMPTION
    sand_trap: tuple[float, float, float] = (40.0, 8.0, 4.0)  # length, width, depth; ASSUMPTION
    # Headrace tunnel: free-surface, sized for the intake capacity at ~2 m/s half full
    tunnel_length: float = c.TUNNEL_LENGTH
    tunnel_offset: float = 250.0  # m into the left bank, ASSUMPTION
    # Forebay: active volume over the storage drawdown sets the area
    forebay_level: float = c.FOREBAY_NORMAL_LEVEL
    forebay_spill_crest: float = c.FOREBAY_SPILL_CREST
    forebay_depth: float = 5.0  # m, floor to wall top, ASSUMPTION
    # Powerhouse on the left bank, near the river
    powerhouse_offset: float = 45.0  # m from the river axis, ASSUMPTION
    tailwater: float = c.TAILWATER_LEVEL

    @property
    def forebay_size(self) -> tuple[float, float]:
        """Length and width of the forebay basin (2:1) from its active volume over 3 m."""
        area = c.FOREBAY_ACTIVE_VOLUME / 3.0
        width = math.sqrt(area / 2)
        return 2 * width, width

    @property
    def tunnel_diameter(self) -> float:
        """Horseshoe tunnel running half full at the intake capacity and ~2 m/s."""
        capacity = c.INTAKE_CAPACITY * self.spec.design_flow / c.DESIGN_FLOW
        return math.sqrt(2 * capacity / c.TUNNEL_VELOCITY * 4 / math.pi)

    @property
    def penstock_diameter(self) -> float:
        """Main penstock for ~4 m/s at design flow."""
        return math.sqrt(4 * self.spec.design_flow / (math.pi * 4.0))

    @property
    def powerhouse_x(self) -> float:
        return self.river_length - 50.0

    @property
    def forebay_x(self) -> float:
        return self.powerhouse_x - 350.0

    @property
    def powerhouse_size(self) -> tuple[float, float, float]:
        """Length, width, height: units at their spacing plus an erection bay; crane clearance."""
        units = self.spec.units
        length = units * self.unit.spacing + 12.0
        width = max(15.0, 2.2 * self.unit.spiral_width + 6.0)
        return length, width, 14.0

    @property
    def penstock_length(self) -> float:
        dx = self.powerhouse_x - self.forebay_x
        dz = self.tunnel_offset - self.powerhouse_offset
        dy = self.forebay_level - self.tailwater
        return math.sqrt(dx * dx + dz * dz + dy * dy)

    def thalweg(self, x: float) -> float:
        """River-bed elevation along the valley; steeper upstream as mountain streams are."""
        t = min(1.0, max(0.0, (x - self.weir_x) / self.river_length))
        fall = self.thalweg_weir - self.thalweg_tailrace
        return self.thalweg_weir - fall * (0.85 * t + 0.15 * t * t)

    def river_z(self, x: float) -> float:
        """Gentle meander of the river axis."""
        return 18.0 * math.sin(x / 520.0) + 9.0 * math.sin(x / 190.0 + 1.3)


def layout(spec: PlantSpec) -> Layout:
    return Layout(spec=spec, unit=unit_size(spec))

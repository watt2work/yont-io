"""HES plant physics: a run-of-river derivation scheme.

Water path: river -> weir and Tyrolean intake (`intake-1`: environmental flow, trash rack,
spill) -> headrace tunnel (travel delay) -> forebay (`forebay-1`) -> penstock (head loss) ->
two Francis units (`turbine-N` hydraulics, `generator-N` machine) -> plant meter (`meter-1`).
Natural conditions come from weather falling on the catchment (hydrology.py): the river
flow, its temperature and the outdoor air. The powerhouse air follows the outdoor air through
the building and the machines' heat; the site reports both on `ambient-1`, with rainfall.

The operator logic runs one unit at low flow and both when the flow exceeds one unit, and
spills what the units cannot take. Unit machine behaviour (bearing, vibration, stator) is
the ABB-calibrated model. See plants/hes/calibration.py for sources.
"""

import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..core.catalog import SignalSpec
from ..core.curves import interp
from ..core.noise import AR1
from ..core.package import installation_package
from ..core.samples import Sample
from . import calibration as c
from .hydrology import River

_LEAF_FALL = c.RACK_LEAF_PEAK_DAY, c.RACK_LEAF_WIDTH_DAYS


@dataclass(frozen=True)
class PlantSpec:
    units: int
    unit_rated_mw: float
    design_flow: float  # m³/s, whole plant
    gross_head: float  # m, forebay normal level to tailwater
    river_scale: float = 1.0  # multiplies the reference river

    @property
    def unit_design_flow(self) -> float:
        return self.design_flow / self.units

    @property
    def rated_net_head(self) -> float:
        return self.gross_head - c.HEAD_LOSS_COEFFICIENT * self.design_flow**2 * self._loss_scale

    @property
    def _loss_scale(self) -> float:
        # Keep the same relative loss (~5 % of gross head at design flow) for other sizes.
        return (c.DESIGN_FLOW / self.design_flow) ** 2

    def head_loss(self, flow: float) -> float:
        return c.HEAD_LOSS_COEFFICIENT * self._loss_scale * flow**2


PRESETS: dict[str, PlantSpec] = {
    # Reference plant (calibration.py): 2 x 12.89 MW, 17.8 m³/s, ~160 m net head.
    "hes-a": PlantSpec(c.UNITS, c.UNIT_RATED_MW, c.DESIGN_FLOW, c.FOREBAY_NORMAL_LEVEL - c.TAILWATER_LEVEL),
    # Placeholder until hes-b has its own reference plant: a smaller scheme on a smaller river.
    "hes-b": PlantSpec(2, 11.0, 15.2, 168.0, river_scale=0.85),
}


def _lag(state: float, target: float, dt: float, tau_seconds: float) -> float:
    return state + (target - state) * (1.0 - math.exp(-dt / tau_seconds))


def efficiency(gate: float, k=c) -> float:
    eta = k.EFFICIENCY_PEAK - k.EFFICIENCY_CURVATURE * (gate - k.EFFICIENCY_PEAK_GATE) ** 2
    return min(k.EFFICIENCY_PEAK, max(0.6, eta))


_VIBRATION_MEAN = [(g, m) for g, m, _ in c.VIBRATION_CURVE]
_VIBRATION_SD = [(g, s) for g, _, s in c.VIBRATION_CURVE]


def vibration_mean(gate: float, k=c) -> float:
    return (
        interp([(g, m) for g, m, _ in k.VIBRATION_CURVE], gate)
        if k is not c
        else interp(_VIBRATION_MEAN, gate)
    )


def vibration_sd(gate: float, k=c) -> float:
    return (
        interp([(g, s) for g, _, s in k.VIBRATION_CURVE], gate) if k is not c else interp(_VIBRATION_SD, gate)
    )


def weir_head(flow: float, length: float) -> float:
    """Water depth over a weir crest for `flow` m³/s (Q = C L h^1.5)."""
    return (max(0.0, flow) / (c.WEIR_COEFFICIENT * length)) ** (2 / 3)


class Intake:
    """Weir with a Tyrolean intake: releases the environmental flow first, takes what the
    clogged rack allows, and spills the rest over the crest."""

    def __init__(self, spec: PlantSpec, rng: random.Random):
        self.spec = spec
        self.clog = 0.05
        self.cleaning_until: datetime | None = None
        self.capacity_clean = c.INTAKE_CAPACITY * spec.design_flow / c.DESIGN_FLOW
        self.environmental = c.ENVIRONMENTAL_FLOW * spec.river_scale
        self.level_noise = AR1(rng, 0.01, 0.9)
        self.meter_noise = AR1(rng, 0.02, 0.9)
        self.rack_noise = AR1(rng, 0.3, 0.8)

    def capacity(self) -> float:
        open_area = (1.0 - self.clog) / (1.0 - c.RACK_SPARE_AREA)
        return self.capacity_clean * min(1.0, open_area)

    def step(self, at: datetime, dt: float, river: float) -> dict:
        environmental = min(river, self.environmental)
        taken = min(river - environmental, self.capacity())
        spill = river - environmental - taken
        relative = river / self.spec.design_flow
        leaves = 1.0 + c.RACK_LEAF_FACTOR * math.exp(
            -0.5 * ((at.timetuple().tm_yday - _LEAF_FALL[0]) / _LEAF_FALL[1]) ** 2
        )
        debris = c.RACK_DEBRIS_PER_DAY * relative**c.RACK_DEBRIS_FLOW_EXPONENT * leaves * dt / 86400
        self.clog = min(0.9, self.clog + debris)
        rack_cm = c.RACK_LOSS_CLEAN_CM * (taken / self.spec.design_flow) ** 2 / (1.0 - self.clog) ** 2
        if self.cleaning_until is None and rack_cm > c.RACK_CLEAN_TRIGGER_CM:
            self.cleaning_until = at + timedelta(hours=c.RACK_CLEAN_HOURS)
        cleaning = self.cleaning_until is not None
        if cleaning and at >= self.cleaning_until:
            self.clog *= c.RACK_CLEAN_LEAVES
            self.cleaning_until = None
        level = c.WEIR_CREST + weir_head(spill + environmental, c.WEIR_LENGTH)
        return {
            "river": river,
            "environmental": environmental,
            "taken": taken,
            "spill": spill,
            "rack_cm": rack_cm,
            "cleaning": cleaning,
            "level": level + self.level_noise.step(dt),
            "environmental_measured": environmental * (1.0 + self.meter_noise.step(dt)),
            "rack_measured": max(0.0, rack_cm + self.rack_noise.step(dt)),
        }


class Unit:
    """One Francis unit: guide vanes, generator and the ABB-calibrated machine behaviour."""

    def __init__(
        self, number: int, spec: PlantSpec, rng: random.Random, air: float, start: datetime, params=c
    ):
        self.k = params  # calibration constants (a module or namespace)
        self.number = number
        self.spec = spec
        self.rng = rng
        self.running = False
        self.started_at = start - timedelta(days=1)
        self.running_hours = rng.uniform(0, 100)
        self.outage_until: datetime | None = None
        self.next_outage = start + timedelta(days=rng.expovariate(self.k.FORCED_OUTAGE_PER_YEAR / 365.25))
        self.gate = 0.0
        self.bearing = air + self.k.BEARING_STOPPED_ABOVE_AIR
        self.stator = air
        self.noise = {
            "gate": AR1(rng, self.k.GATE_RIPPLE_SIGMA, self.k.GATE_RIPPLE_PHI),
            "head": AR1(rng, self.k.HEAD_NOISE_FRACTION, self.k.HEAD_NOISE_PHI),
            "power": AR1(rng, self.k.POWER_NOISE_SIGMA_PU, self.k.POWER_NOISE_PHI),
            "bearing": AR1(rng, self.k.BEARING_NOISE_SIGMA, self.k.BEARING_NOISE_PHI),
            "vibration": AR1(rng, 1.0, self.k.VIBRATION_NOISE_PHI),  # scaled by the band sd
            "stator": AR1(rng, self.k.STATOR_NOISE_SIGMA, self.k.STATOR_NOISE_PHI),
        }

    @property
    def min_flow(self) -> float:
        return self.k.UNIT_MIN_FLOW_FRACTION * self.spec.unit_design_flow

    @property
    def max_flow(self) -> float:
        return self.k.UNIT_MAX_FLOW_FRACTION * self.spec.unit_design_flow

    def in_maintenance(self, at: datetime) -> bool:
        start_day = self.k.MAINTENANCE_START_DAY[(self.number - 1) % len(self.k.MAINTENANCE_START_DAY)]
        day = at.timetuple().tm_yday
        return start_day <= day < start_day + self.k.MAINTENANCE_DAYS

    def available(self, at: datetime) -> bool:
        if self.outage_until is not None and at >= self.outage_until:
            self.outage_until = None
            self.next_outage = at + timedelta(
                days=self.rng.expovariate(self.k.FORCED_OUTAGE_PER_YEAR / 365.25)
            )
        if self.outage_until is None and at >= self.next_outage:
            self.outage_until = at + timedelta(hours=self.rng.uniform(*self.k.FORCED_OUTAGE_HOURS))
        return self.outage_until is None and not self.in_maintenance(at)

    def power_pu(self, gate: float, head: float) -> float:
        return self.k.POWER_K * gate * (head / self.spec.rated_net_head) ** self.k.POWER_HEAD_EXPONENT

    def flow_at(self, gate: float, head: float) -> float:
        power = self.power_pu(gate, head) * self.spec.unit_rated_mw * 1e6
        return power / (self.k.RHO * self.k.GRAVITY * head * efficiency(gate, self.k)) if gate > 0 else 0.0

    def gate_for(self, flow: float, head: float) -> float:
        """Opening that passes `flow` at `head` (fixed point; efficiency varies slowly)."""
        if flow <= 0:
            return 0.0
        full = self.flow_at(1.0, head) * efficiency(1.0, self.k)
        gate = 0.5
        for _ in range(6):
            gate = flow * efficiency(gate, self.k) / full
        return min(1.0, max(0.0, gate))

    def step(self, site_id: str, at: datetime, dt: float, flow: float, head: float, air: float):
        """Run at `flow` m³/s (0 = stopped). Returns samples, power (MW) and the flow taken."""
        running = flow > 0
        if running and not self.running:
            self.started_at = at
        self.running = running
        if running:
            self.running_hours += dt / 3600
        target = self.gate_for(flow, head)
        self.gate = _lag(self.gate, target, dt, 120.0)
        gate = min(1.0, max(0.0, self.gate + self.noise["gate"].step(dt))) if running else 0.0
        power_noise = self.noise["power"].step(dt)
        if running and gate > 0.02:
            load = min(1.05, max(0.0, self.power_pu(gate, head) + power_noise))
        else:
            load = 0.0
        power = load * self.spec.unit_rated_mw
        taken = (
            power * 1e6 / (self.k.RHO * self.k.GRAVITY * head * efficiency(gate, self.k))
            if power > 0
            else 0.0
        )

        if running:
            bearing_target = (
                self.k.BEARING_BASE + self.k.BEARING_PER_AIR * air + self.k.BEARING_PER_GATE * gate
            )
            stator_target = self.k.STATOR_BASE + self.k.STATOR_PER_AIR * air + self.k.STATOR_PER_LOAD * load
            vibration_noise = self.noise["vibration"].step(dt)
            vibration = max(0.0, vibration_mean(gate, self.k) + vibration_sd(gate, self.k) * vibration_noise)
        else:
            bearing_target = air + self.k.BEARING_STOPPED_ABOVE_AIR
            stator_target = air
            self.noise["vibration"].step(dt)
            vibration = self.k.VIBRATION_STOPPED
        self.bearing = _lag(self.bearing, bearing_target, dt, self.k.BEARING_TAU_MIN * 60)
        self.stator = _lag(self.stator, stator_target, dt, self.k.STATOR_TAU_MIN * 60)

        if not running:
            state = self.k.UNIT_STATE["stopped"]
        elif at - self.started_at < timedelta(minutes=self.k.STARTUP_MINUTES):
            state = self.k.UNIT_STATE["starting"]
        else:
            state = self.k.UNIT_STATE["running"]

        n = self.number
        gen, tur = f"generator-{n}", f"turbine-{n}"
        measured_head = head * (1.0 + self.noise["head"].step(dt))
        samples = [
            Sample(site_id, gen, "unit_state", at, float(state), "state"),
            Sample(site_id, gen, "active_power", at, power, "MW"),
            Sample(
                site_id, gen, "bearing_temperature", at, self.bearing + self.noise["bearing"].step(dt), "°C"
            ),
            Sample(site_id, gen, "bearing_vibration", at, vibration, "mm/s"),
            Sample(site_id, gen, "stator_temperature", at, self.stator + self.noise["stator"].step(dt), "°C"),
            Sample(site_id, tur, "guide_vane_opening", at, 100.0 * gate, "%"),
            Sample(site_id, tur, "net_head", at, measured_head, "m"),
            Sample(site_id, tur, "flow", at, taken, "m³/s", derived=True),
        ]
        return samples, power, taken


class Hall:
    """Powerhouse air: the outdoor air reaches it through the building over hours, the running
    machines warm it, and heaters keep it above a set-point in winter."""

    def __init__(self, rng: random.Random, outdoor: float):
        self.air = max(c.HALL_HEATING_SETPOINT, outdoor + c.HALL_GAIN_BASE + 0.5 * c.HALL_GAIN_PER_LOAD)
        self.noise = AR1(rng, c.HALL_NOISE_SIGMA, 0.9)

    def step(self, dt: float, outdoor: float, load: float) -> float:
        target = max(c.HALL_HEATING_SETPOINT, outdoor + c.HALL_GAIN_BASE + c.HALL_GAIN_PER_LOAD * load)
        self.air = _lag(self.air, target, dt, 3600 * c.HALL_TAU_HOURS)
        return self.air + self.noise.step(dt)


class Operator:
    """Unit commitment: one unit at low flow, both above one unit's capacity, with delays."""

    def __init__(self, start: datetime, rng: random.Random):
        self.rng = rng
        self.second_since: datetime | None = None
        self.below_since: datetime | None = None
        self.two_units = False
        self.cycling_on = True  # intermittent mode: running on stored water
        self.trip_until: datetime | None = None
        self.next_trip = start + timedelta(days=rng.expovariate(c.GRID_TRIP_PER_YEAR / 365.25))

    def grid_ok(self, at: datetime) -> bool:
        if self.trip_until is not None and at >= self.trip_until:
            self.trip_until = None
            self.next_trip = at + timedelta(days=self.rng.expovariate(c.GRID_TRIP_PER_YEAR / 365.25))
        if self.trip_until is None and at >= self.next_trip:
            self.trip_until = at + timedelta(hours=self.rng.uniform(*c.GRID_TRIP_HOURS))
        return self.trip_until is None

    def dispatch(
        self, at: datetime, available_flow: float, units: list[Unit], storage: float = 1.0
    ) -> dict[int, float]:
        """Flow per unit number; units left out are stopped. `storage` is the stored-water
        fraction (forebay and tunnel), used when the inflow is below one unit's minimum."""
        ready = [u for u in units if u.available(at)]
        if not self.grid_ok(at) or not ready:
            self.two_units, self.second_since, self.below_since = False, None, None
            return {}
        ordered = sorted(ready, key=lambda u: (not u.running, u.running_hours))
        lead = ordered[0]
        if available_flow < lead.min_flow:
            # Intermittent: run one unit at its minimum on stored water, stop, refill.
            self.two_units, self.second_since, self.below_since = False, None, None
            if self.cycling_on and storage <= 0.0:
                self.cycling_on = False
            elif not self.cycling_on and storage >= 1.0:
                self.cycling_on = True
            return {lead.number: lead.min_flow} if self.cycling_on else {}
        self.cycling_on = True
        one = lead.max_flow
        if available_flow > one:
            self.below_since = None
            self.second_since = self.second_since or at
            if at - self.second_since >= timedelta(minutes=c.SECOND_UNIT_START_MINUTES):
                self.two_units = True
        else:
            self.second_since = None
            if available_flow < c.SECOND_UNIT_STOP_FRACTION * one:
                self.below_since = self.below_since or at
                if at - self.below_since >= timedelta(minutes=c.SECOND_UNIT_STOP_MINUTES):
                    self.two_units = False
            else:
                self.below_since = None
        # Running units keep running; a new start goes to the unit with fewer hours.
        count = 2 if self.two_units and len(ordered) >= 2 else 1
        chosen = ordered[:count]
        share = available_flow / count
        if count == 2 and share < chosen[0].min_flow:
            chosen, share = chosen[:1], available_flow
        return {u.number: min(share, u.max_flow) for u in chosen}


class HesPlant:
    """A run-of-river hydro plant. Deterministic for a given seed."""

    def __init__(self, site_id: str, spec: PlantSpec, start: datetime, seed: int = 0, weather=None):
        if spec.units < 1:
            raise ValueError("A plant needs at least one unit")
        self.site_id = site_id
        self.spec = spec
        rng = lambda name: random.Random(f"{seed}:{site_id}:{name}")  # noqa: E731
        # weather: None generates it; a RecordedWeather replays a real record (recorded_weather()).
        self.river = River(rng("river"), spec.river_scale, weather=weather)
        self.river.step(start, 0.0)  # spins the catchment up to the start date
        self.hall = Hall(rng("hall"), self._outdoor())
        self.intake = Intake(spec, rng("intake"))
        self.operator = Operator(start, rng("operator"))
        air = self.hall.air
        self.load = 0.5  # plant output / capacity at the last step, warms the hall
        self.weather_noise = {
            "outdoor": AR1(rng("outdoor"), c.OUTDOOR_NOISE_SIGMA, 0.9),
            "water": AR1(rng("water"), c.WATER_TEMP_NOISE_SIGMA, 0.95),
        }
        self.units = [Unit(i + 1, spec, rng(f"unit-{i + 1}"), air, start) for i in range(spec.units)]
        self.tunnel_flow = None  # set from the first river value
        self.tunnel_tau = c.TUNNEL_LENGTH / c.TUNNEL_VELOCITY
        self.storage_volume = c.STORAGE_VOLUME
        self.storage = self.storage_volume
        self.forebay_noise = AR1(rng("forebay"), 0.02, 0.9)
        self.meter_noise = AR1(rng("meter"), 0.003, 0.9)

    @classmethod
    def preset(cls, site_id: str, start: datetime, seed: int = 0, weather=None) -> "HesPlant":
        return cls(site_id, PRESETS[site_id], start, seed, weather)

    def _outdoor(self) -> float:
        """Outdoor air at the powerhouse, lower and warmer than the weir."""
        weir = self.river.conditions.air_temperature
        return weir + self.river.catchment.lapse_rate * (c.WEATHER_ELEVATION - c.TAILWATER_LEVEL) / 1000

    @property
    def capacity_mw(self) -> float:
        return self.spec.units * self.spec.unit_rated_mw

    def package(self, source: str, enterprise: str | None = None) -> dict:
        """yont.io installation package that registers this plant's equipment for `source`."""
        capacity = {f"generator-{u.number}": u.spec.unit_rated_mw for u in self.units}
        return installation_package(
            self.site_id, enterprise or f"Watt2Work {self.site_id.upper()}", self.catalog(), source, capacity
        )

    def step(self, at: datetime, dt: float) -> list[Sample]:
        site = self.site_id
        river = self.river.step(at, dt)
        nature = self.river.conditions
        outdoor = self._outdoor()
        air = self.hall.step(dt, outdoor, self.load)
        intake = self.intake.step(at, dt, river)
        if self.tunnel_flow is None:
            self.tunnel_flow = intake["taken"]
        self.tunnel_flow = _lag(self.tunnel_flow, intake["taken"], dt, self.tunnel_tau)
        available = self.tunnel_flow

        filled = self.storage / self.storage_volume
        plan = self.operator.dispatch(at, available, self.units, filled)
        total_planned = sum(plan.values())
        drawdown = (1.0 - filled) * c.STORAGE_DRAWDOWN
        head = self.spec.gross_head - drawdown - self.spec.head_loss(total_planned)
        noise = self.weather_noise
        samples = [
            Sample(site, "ambient-1", "air_temperature", at, air, "°C"),
            Sample(
                site, "ambient-1", "outdoor_air_temperature", at, outdoor + noise["outdoor"].step(dt), "°C"
            ),
            Sample(site, "ambient-1", "precipitation", at, nature.precipitation, "mm/h"),
        ]
        power_total, flow_total = 0.0, 0.0
        for unit in self.units:
            unit_samples, power, taken = unit.step(site, at, dt, plan.get(unit.number, 0.0), head, air)
            samples += unit_samples
            power_total += power
            flow_total += taken

        # Stored water absorbs the difference; what does not fit spills over the side weir.
        self.storage += (available - flow_total) * dt
        forebay_spill = max(0.0, self.storage - self.storage_volume) / dt
        self.storage = min(self.storage_volume, max(0.0, self.storage))
        if forebay_spill > 0.0:
            level = c.FOREBAY_SPILL_CREST + weir_head(forebay_spill, c.FOREBAY_SPILL_LENGTH)
        else:
            level = c.FOREBAY_NORMAL_LEVEL - drawdown
        self.load = power_total / self.capacity_mw
        meter = max(0.0, power_total * (1.0 - c.AUXILIARY_FRACTION) * (1.0 + self.meter_noise.step(dt)))
        water = max(0.0, nature.water_temperature + noise["water"].step(dt))
        samples += [
            Sample(site, "intake-1", "water_level", at, intake["level"], "m"),
            Sample(site, "intake-1", "environmental_flow", at, intake["environmental_measured"], "m³/s"),
            Sample(site, "intake-1", "river_flow", at, intake["river"], "m³/s", derived=True),
            Sample(site, "intake-1", "spill_flow", at, intake["spill"], "m³/s", derived=True),
            Sample(site, "intake-1", "rack_differential", at, intake["rack_measured"], "cm"),
            Sample(site, "intake-1", "rack_cleaner_state", at, float(intake["cleaning"]), "state"),
            Sample(site, "intake-1", "water_temperature", at, water, "°C"),
            Sample(site, "forebay-1", "water_level", at, level + self.forebay_noise.step(dt), "m"),
            Sample(site, "forebay-1", "spill_flow", at, forebay_spill, "m³/s", derived=True),
            Sample(site, "meter-1", "active_power", at, meter, "MW"),
        ]
        return samples

    def catalog(self) -> list[SignalSpec]:
        """Every signal this plant emits, with meaning, kind and a normal running range.

        Normal ranges are the simulator's own running envelope (roughly p0.1-p99.9), not
        alarm limits; alarm limits belong to yont.io rules.
        """
        spec = self.spec
        q = spec.design_flow
        specs = [
            SignalSpec(
                "ambient-1",
                "air_temperature",
                "°C",
                "measured",
                "Santral içi hava sıcaklığı",
                "Powerhouse air temperature",
            ),
            SignalSpec(
                "ambient-1",
                "outdoor_air_temperature",
                "°C",
                "measured",
                "Santral dışı hava sıcaklığı",
                "Outdoor air temperature at the powerhouse",
                -15.0,
                38.0,
            ),
            SignalSpec(
                "ambient-1",
                "precipitation",
                "mm/h",
                "measured",
                "Yağış şiddeti (yağmur ölçer)",
                "Precipitation rate (rain gauge)",
                0.0,
                30.0,
            ),
            SignalSpec(
                "intake-1",
                "water_level",
                "m",
                "measured",
                "Regülatör su kotu",
                "Weir pond water level",
                c.WEIR_CREST,
                c.WEIR_CREST + 2.0,
            ),
            SignalSpec(
                "intake-1",
                "environmental_flow",
                "m³/s",
                "measured",
                "Can suyu debisi (mansaba bırakılan)",
                "Environmental flow released downstream",
                0.0,
                1.1 * c.ENVIRONMENTAL_FLOW * spec.river_scale,
            ),
            SignalSpec(
                "intake-1",
                "river_flow",
                "m³/s",
                "derived",
                "Regülatöre gelen nehir debisi (hesaplanan)",
                "River inflow at the weir (computed)",
                derivation="can suyu + alınan debi + savaklanan debi; no river gauge at the weir",
            ),
            SignalSpec(
                "intake-1",
                "spill_flow",
                "m³/s",
                "derived",
                "Regülatörden savaklanan debi (hesaplanan)",
                "Flow spilled over the weir (computed)",
                derivation="nehir debisi - can suyu - alınan debi",
            ),
            SignalSpec(
                "intake-1",
                "rack_differential",
                "cm",
                "measured",
                "Izgara önü-arkası seviye farkı",
                "Trash rack head loss",
                0.0,
                c.RACK_CLEAN_TRIGGER_CM,
            ),
            SignalSpec(
                "intake-1",
                "rack_cleaner_state",
                "state",
                "state",
                "Izgara temizleme durumu",
                "Trash rack cleaner state",
                states=dict(c.RACK_CLEANER_STATE),
            ),
            SignalSpec(
                "intake-1",
                "water_temperature",
                "°C",
                "measured",
                "Su alma yapısında nehir suyu sıcaklığı",
                "River water temperature at the intake",
                0.0,
                20.0,
            ),
            SignalSpec(
                "forebay-1",
                "water_level",
                "m",
                "measured",
                "Yükleme havuzu su kotu",
                "Forebay water level",
                c.FOREBAY_NORMAL_LEVEL - c.STORAGE_DRAWDOWN - 0.1,
                c.FOREBAY_SPILL_CREST + 0.6,
            ),
            SignalSpec(
                "forebay-1",
                "spill_flow",
                "m³/s",
                "derived",
                "Yükleme havuzundan dökülen debi (hesaplanan)",
                "Forebay spillway flow (computed)",
                derivation="tünelden gelen debi - türbin debileri",
            ),
            SignalSpec(
                "meter-1",
                "active_power",
                "MW",
                "measured",
                "Santral net aktif gücü (sayaç)",
                "Plant net active power (meter)",
                0.0,
                1.05 * self.capacity_mw,
            ),
        ]
        for unit in self.units:
            n = unit.number
            gen, tur = f"generator-{n}", f"turbine-{n}"
            specs += [
                SignalSpec(
                    gen,
                    "unit_state",
                    "state",
                    "state",
                    f"Ünite {n} işletim durumu",
                    f"Unit {n} operating state",
                    states=dict(c.UNIT_STATE),
                ),
                SignalSpec(
                    gen,
                    "active_power",
                    "MW",
                    "measured",
                    f"Ünite {n} aktif güç",
                    f"Unit {n} active power",
                    0.0,
                    1.05 * spec.unit_rated_mw,
                ),
                SignalSpec(
                    gen,
                    "bearing_temperature",
                    "°C",
                    "measured",
                    f"Ünite {n} jeneratör yatak metal sıcaklığı",
                    f"Unit {n} generator bearing metal temperature",
                    20.0,
                    50.0,
                ),
                SignalSpec(
                    gen,
                    "bearing_vibration",
                    "mm/s",
                    "measured",
                    f"Ünite {n} yatak titreşimi (RMS)",
                    f"Unit {n} bearing vibration (RMS)",
                    0.0,
                    3.3,
                ),
                SignalSpec(
                    gen,
                    "stator_temperature",
                    "°C",
                    "measured",
                    f"Ünite {n} stator sargı sıcaklığı",
                    f"Unit {n} stator winding temperature",
                    10.0,
                    80.0,
                ),
                SignalSpec(
                    tur,
                    "guide_vane_opening",
                    "%",
                    "measured",
                    f"Ünite {n} ayar kanadı açıklığı",
                    f"Unit {n} guide vane opening",
                    0.0,
                    100.0,
                ),
                SignalSpec(
                    tur,
                    "net_head",
                    "m",
                    "measured",
                    f"Ünite {n} net düşü (türbin giriş basıncı)",
                    f"Unit {n} net head (turbine inlet pressure)",
                    spec.gross_head - spec.head_loss(1.05 * q) - 2.0,
                    spec.gross_head + 1.0,
                ),
                SignalSpec(
                    tur,
                    "flow",
                    "m³/s",
                    "derived",
                    f"Ünite {n} türbin debisi (hesaplanan)",
                    f"Unit {n} turbine flow (computed)",
                    derivation="Q = P / (rho * g * H * eta(gate)); no flow sensor at the unit",
                ),
            ]
        return specs

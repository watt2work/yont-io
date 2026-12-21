"""Yeşilırmak HES physics: a storage plant with a concrete dam and one 60 MW Francis unit.

Water path: Kelkit river (weather -> catchment, hydrology.py) -> reservoir (`reservoir-1`, level
from the GLO-30 level-volume curve) -> environmental flow through the bottom outlet
(`outlet-1`), the gated spillway (`spillway-1`, three radial gates) and the intake tower
(`intake-1`, trash rack) -> penstock -> Francis unit (`turbine-1` hydraulics, `generator-1`
machine, cooled by reservoir water `cooling-1`) -> tailrace (`tailrace-1`) -> plant meter.

The reservoir holds ~84 hm³ between the minimum operating and the normal level, three weeks of
the mean river, so the plant is dispatched: each local day the operator sets a water budget
from the recent inflow and the distance to the rule level, and shapes it by the hourly value of
energy (an evening peak and a morning shoulder, as Almus HES runs) inside a normal band of
0.55-0.80 of the design flow. Dry days run the band minimum in the best hours only; floods
first raise the unit to its maximum, then open the spillway gates (middle bay first) to hold
the normal level.

Constants: yesilirmak.py. Unit machine behaviour (bearing, vibration, stator) is the hes-a
Unit class with this plant's values. YONT_IO_SIGNALS maps the plant signals to yont.io's hydro
reference contract on `generator-1` (web/src/plants/hydro/reference.json).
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
from .hydrology import River
from .model import Hall, PlantSpec, Unit, _lag
from .yesilirmak import K

SITE_COORDINATES = (37.0179, 40.4678)  # lon, lat of the dam axis

# yont.io hydro reference signal on generator-1 <- (equipment, signal) of this plant.
YONT_IO_SIGNALS = {
    "headwater_level": ("reservoir-1", "water_level"),
    "turbine_flow": ("turbine-1", "flow"),
    "penstock_pressure": ("turbine-1", "inlet_pressure"),
    "net_head": ("turbine-1", "net_head"),
    "guide_vane_position": ("turbine-1", "guide_vane_opening"),
    "active_power": ("generator-1", "active_power"),
    "bearing_temperature": ("generator-1", "bearing_temperature"),
    "tailwater_level": ("tailrace-1", "water_level"),
    "spillway_flow": ("spillway-1", "flow"),
}


@dataclass(frozen=True)
class DamSpec(PlantSpec):
    head_loss_at_design: float = 1.6

    @property
    def rated_net_head(self) -> float:
        return self.gross_head - self.head_loss_at_design

    def head_loss(self, flow: float) -> float:
        return self.head_loss_at_design * (flow / self.design_flow) ** 2


def tailwater(k, flow: float) -> float:
    x = max(0.0, flow) / k.DESIGN_FLOW
    if x <= 1.5:
        return k.TAILWATER_SILL + k.TAILWATER_RISE * x**k.TAILWATER_EXPONENT
    top = k.TAILWATER_SILL + k.TAILWATER_RISE * 1.5**k.TAILWATER_EXPONENT
    return top + k.TAILWATER_FLOOD_RISE * (x**0.6 - 1.5**0.6)


def spec_of(k=K) -> DamSpec:
    gross = k.NORMAL_LEVEL - tailwater(k, k.DESIGN_FLOW)
    return DamSpec(k.UNITS, k.UNIT_RATED_MW, k.DESIGN_FLOW, gross, head_loss_at_design=k.HEAD_LOSS_AT_DESIGN)


class Reservoir:
    """Stored water and its level, from the level-area-volume curve."""

    def __init__(self, k, level: float):
        self.k = k
        self.to_volume = [(z, v * 1e6) for z, _, v in k.RESERVOIR_CURVE]
        self.to_level = [(v * 1e6, z) for z, _, v in k.RESERVOIR_CURVE]
        self.to_area = [(z, a * 1e6) for z, a, _ in k.RESERVOIR_CURVE]
        self.volume = self.volume_at(level)

    def volume_at(self, level: float) -> float:
        return interp(self.to_volume, level)

    @property
    def level(self) -> float:
        return interp(self.to_level, self.volume)

    @property
    def area(self) -> float:
        return interp(self.to_area, self.level)


class Spillway:
    """Ogee crest in three bays under radial gates. A gate passes orifice flow while it dips
    into the water and free flow once it clears the nappe."""

    def __init__(self, k):
        self.k = k
        self.openings = [0.0] * k.SPILLWAY_BAYS  # m, per bay (bay 1 = left)

    def bay_flow(self, level: float, opening: float) -> float:
        k = self.k
        h = level - k.SPILLWAY_CREST
        if h <= 0 or opening <= 0:
            return 0.0
        b = k.SPILLWAY_BAY_WIDTH
        free = k.SPILLWAY_FREE_COEFFICIENT * b * h**1.5
        if opening >= 0.67 * h:
            return free
        orifice = k.SPILLWAY_GATE_COEFFICIENT * b * opening * math.sqrt(2 * 9.81 * max(0.0, h - opening / 2))
        return min(free, orifice)

    def flow(self, level: float) -> float:
        return sum(self.bay_flow(level, a) for a in self.openings)

    def targets(self, level: float, needed: float) -> list[float]:
        """Openings that pass `needed` m³/s at `level`: bays open one after another."""
        k = self.k
        out = [0.0] * k.SPILLWAY_BAYS
        rest = needed
        for bay in k.SPILLWAY_BAY_ORDER:
            if rest <= 0:
                break
            full = self.bay_flow(level, k.SPILLWAY_GATE_HEIGHT)
            if full <= rest:
                out[bay - 1] = k.SPILLWAY_GATE_HEIGHT
                rest -= full
                continue
            lo, hi = 0.0, k.SPILLWAY_GATE_HEIGHT
            for _ in range(30):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if self.bay_flow(level, mid) < rest else (lo, mid)
            out[bay - 1] = hi
            rest = 0.0
        return out

    def step(self, dt: float, level: float, needed: float) -> float:
        move = self.k.SPILLWAY_GATE_SPEED * dt / 60
        for i, target in enumerate(self.targets(level, needed)):
            a = self.openings[i]
            self.openings[i] = a + max(-move, min(move, target - a))
        return self.flow(level)


class DamOperator:
    """Daily water budget placed in the best-paid hours, with flood and low-level overrides."""

    def __init__(self, k, spec: DamSpec, start: datetime, rng: random.Random, inflow: float):
        self.k = k
        self.spec = spec
        self.rng = rng
        self.inflow_mean = inflow  # m³/s, smoothed over a day
        self.plan: dict[int, float] = {}
        self.plan_day: int | None = None
        self.trip_until: datetime | None = None
        self.next_trip = start + timedelta(days=rng.expovariate(k.GRID_TRIP_PER_YEAR / 365.25))

    def grid_ok(self, at: datetime) -> bool:
        k = self.k
        if self.trip_until is not None and at >= self.trip_until:
            self.trip_until = None
            self.next_trip = at + timedelta(days=self.rng.expovariate(k.GRID_TRIP_PER_YEAR / 365.25))
        if self.trip_until is None and at >= self.next_trip:
            self.trip_until = at + timedelta(hours=self.rng.uniform(*k.GRID_TRIP_HOURS))
        return self.trip_until is None

    def rule_level(self, at: datetime) -> float:
        """Target level on this date: the monthly values sit mid-month, linear in between."""
        k = self.k
        day = at.timetuple().tm_yday - 1 + at.hour / 24
        x = day / 365.25 * 12 - 0.5
        i = math.floor(x)
        f = x - i
        return k.RULE_LEVEL[i % 12] * (1 - f) + k.RULE_LEVEL[(i + 1) % 12] * f

    def _make_plan(self, at: datetime, reservoir: Reservoir, unit: Unit):
        """Flow per local hour for the coming day: the day's water budget shaped by the hourly
        value of energy inside the normal band, or the band minimum in the best hours when the
        budget is below it."""
        k = self.k
        target = reservoir.volume_at(self.rule_level(at + timedelta(days=1)))
        budget = self.inflow_mean - k.ENVIRONMENTAL_FLOW + (reservoir.volume - target) / (k.RULE_DAYS * 86400)
        q = self.spec.design_flow
        budget = max(0.0, min(self.ceiling(unit), budget))
        high = min(self.ceiling(unit), max(k.NORMAL_BAND[1] * q, budget))
        low = min(k.NORMAL_BAND[0] * q, high)
        values = k.HOUR_VALUE
        mean = sum(values) / 24
        if budget < low:
            hours = budget * 24 / low
            best = sorted(range(24), key=lambda h: -values[h])
            self.plan = {h: (low if rank < round(hours) else 0.0) for rank, h in enumerate(best)}
            return
        shape = [1 + k.SHAPE_AMPLITUDE * (v / mean - 1) for v in values]
        scale = budget
        for _ in range(4):  # keep the day's volume after clipping to the band
            plan = [min(high, max(low, scale * f)) for f in shape]
            scale *= budget * 24 / sum(plan)
        self.plan = dict(enumerate(plan))

    def ceiling(self, unit: Unit) -> float:
        """Highest flow the operator dispatches: the unit's maximum, or the licensed
        dispatch ceiling when one is set."""
        limit = getattr(self.k, "DISPATCH_CEILING", None)
        return unit.max_flow if limit is None else min(unit.max_flow, limit * self.spec.design_flow)

    def setpoint(self, at: datetime, dt: float, inflow: float, reservoir: Reservoir, unit: Unit) -> float:
        """Turbine flow wanted now (m³/s); 0 stops the unit."""
        k = self.k
        self.inflow_mean = _lag(self.inflow_mean, inflow, dt, 86400.0)
        local = at + timedelta(hours=k.LOCAL_UTC_OFFSET_HOURS)
        day = local.toordinal()
        if day != self.plan_day:
            self.plan_day = day
            self._make_plan(at, reservoir, unit)
        if not self.grid_ok(at) or not unit.available(at):
            return 0.0
        level = reservoir.level
        if level <= k.MIN_OPERATING_LEVEL:
            return 0.0
        flow = self.plan.get(local.hour, 0.0)
        # At the normal level with more water coming than planned: pass it through the unit
        # (up to its maximum) before the spillway opens.
        if level >= k.NORMAL_LEVEL - 0.1 and inflow - k.ENVIRONMENTAL_FLOW > flow:
            flow = min(self.ceiling(unit), inflow - k.ENVIRONMENTAL_FLOW)
        return flow


class DamPlant:
    """Yeşilırmak HES. Deterministic for a given seed."""

    def __init__(
        self, site_id: str, start: datetime, seed: int = 0, weather=None, k=K, level: float | None = None
    ):
        self.site_id = site_id
        self.k = k
        self.spec = spec = spec_of(k)
        rng = lambda name: random.Random(f"{seed}:{site_id}:{name}")  # noqa: E731
        self.river = River(rng("river"), 1.0, weather=weather, params=k)
        inflow = self.river.step(start, 0.0)
        self.hall = Hall(rng("hall"), self._outdoor())
        self.unit = Unit(1, spec, rng("unit-1"), self.hall.air, start, params=k)
        self.operator = DamOperator(k, spec, start, rng("operator"), inflow)
        level = level if level is not None else self.operator.rule_level(start)
        self.reservoir = Reservoir(k, level)
        self.spillway = Spillway(k)
        self.load = 0.5
        water = self.river.conditions.water_temperature
        self.outflow_temp = water
        self.tail = tailwater(k, inflow)
        self.flow = 0.0  # turbine flow at the last step, for the pressure surge
        self.surge = 0.0
        self.rack_clog = 0.1
        self.noise = {
            "outdoor": AR1(rng("outdoor"), k.OUTDOOR_NOISE_SIGMA, 0.9),
            "water": AR1(rng("water"), k.WATER_TEMP_NOISE_SIGMA, 0.95),
            "level": AR1(rng("level"), 0.01, 0.9),
            "tail": AR1(rng("tail"), 0.015, 0.8),
            "pressure": AR1(rng("pressure"), 0.01, 0.6),
            "outlet": AR1(rng("outlet"), 0.02, 0.9),
            "rack": AR1(rng("rack"), 0.2, 0.8),
            "meter": AR1(rng("meter"), 0.003, 0.9),
        }

    def _outdoor(self) -> float:
        """Outdoor air at the dam: the basin-mean air moved down to the dam's height."""
        k = self.k
        basin = self.river.conditions.air_temperature
        return basin + self.river.catchment.lapse_rate * (k.WEATHER_ELEVATION - k.TAILWATER_SILL) / 1000

    @property
    def capacity_mw(self) -> float:
        return self.spec.units * self.spec.unit_rated_mw

    def package(self, source: str, enterprise: str | None = None) -> dict:
        lon, lat = SITE_COORDINATES
        return installation_package(
            self.site_id,
            enterprise or "Yeşilırmak HES",
            self.catalog(),
            source,
            {"generator-1": self.spec.unit_rated_mw},
            longitude=lon,
            latitude=lat,
        )

    def step(self, at: datetime, dt: float) -> list[Sample]:
        k, site, noise = self.k, self.site_id, self.noise
        inflow = self.river.step(at, dt)
        nature = self.river.conditions
        outdoor = self._outdoor()
        air = self.hall.step(dt, outdoor, self.load)
        res, unit = self.reservoir, self.unit
        level = res.level

        wanted = self.operator.setpoint(at, dt, inflow, res, unit)
        environmental = k.ENVIRONMENTAL_FLOW if level > k.INTAKE_SILL else 0.0
        head = level - self.tail - self.spec.head_loss(wanted) + self.surge
        unit_samples, power, taken = unit.step(site, at, dt, wanted, head, air)

        # Spillway: hold the normal level by passing what the unit and the outlet cannot.
        if level > k.NORMAL_LEVEL - 0.02:
            surplus = (
                inflow - taken - environmental + (level - k.NORMAL_LEVEL) * res.area / k.SPILLWAY_LEVEL_TAU
            )
        else:
            surplus = 0.0
        spill = self.spillway.step(dt, level, max(0.0, surplus))
        res.volume = max(0.0, res.volume + (inflow - taken - spill - environmental) * dt)
        level = res.level

        # Tailwater follows the release; the penstock column surges on flow changes.
        # Spill reaches the tailrace only through backwater when the stilling basin lies below it.
        share = getattr(k, "SPILL_TAIL_SHARE", 1.0)
        self.tail = _lag(self.tail, tailwater(k, taken + share * spill + environmental), dt, 300.0)
        area = math.pi * k.PENSTOCK_DIAMETER**2 / 4
        rigid = 350.0 / (9.81 * area)  # m of head per (m³/s)/s, rigid water column
        self.surge = _lag(-rigid * (taken - self.flow) / dt if dt > 0 else 0.0, 0.0, dt, 20.0)
        self.flow = taken
        loss = self.spec.head_loss(taken)
        velocity = taken / area
        inlet_head = level - k.PENSTOCK_LOSS_SHARE * loss - k.PRESSURE_TAP_LEVEL - velocity**2 / (2 * 9.81)
        inlet_bar = (inlet_head + self.surge) * k.RHO * k.GRAVITY / 1e5
        net_head = level - self.tail - loss + self.surge

        # Outflow water: the river's temperature, slowly; summer outflow partly from the cold deep layer.
        self.outflow_temp = _lag(
            self.outflow_temp, nature.water_temperature, dt, k.RESERVOIR_TEMP_TAU_DAYS * 86400
        )
        month = at.month
        stratified = k.STRATIFIED_SHARE if 5 <= month <= 10 else 0.0
        cooling = (1 - stratified) * self.outflow_temp + stratified * min(
            self.outflow_temp, k.HYPOLIMNION_TEMPERATURE
        )

        # Trash rack: slow fouling, cleaned when the loss passes 15 cm.
        self.rack_clog = min(0.8, self.rack_clog + 0.02 * (taken / self.spec.design_flow) * dt / 86400)
        rack_cm = 6.0 * (taken / self.spec.design_flow) ** 2 / (1 - self.rack_clog) ** 2
        if rack_cm > 15.0:
            self.rack_clog = 0.1

        self.load = power / self.capacity_mw
        meter = max(0.0, power * (1.0 - k.AUXILIARY_FRACTION) * (1.0 + noise["meter"].step(dt)))
        gates = self.spillway.openings
        samples = [
            s for s in unit_samples if s.equipment_id == "generator-1" or s.signal == "guide_vane_opening"
        ]
        samples += [
            Sample(
                site, "turbine-1", "net_head", at, net_head * (1 + 0.001 * noise["pressure"].step(dt)), "m"
            ),
            Sample(site, "turbine-1", "flow", at, taken, "m³/s", derived=True),
            Sample(site, "turbine-1", "inlet_pressure", at, inlet_bar + noise["pressure"].step(dt), "bar"),
            Sample(site, "ambient-1", "air_temperature", at, air, "°C"),
            Sample(
                site, "ambient-1", "outdoor_air_temperature", at, outdoor + noise["outdoor"].step(dt), "°C"
            ),
            Sample(site, "ambient-1", "precipitation", at, nature.precipitation, "mm/h"),
            Sample(site, "reservoir-1", "water_level", at, level + noise["level"].step(dt), "m"),
            Sample(site, "reservoir-1", "inflow", at, inflow, "m³/s", derived=True),
            Sample(site, "reservoir-1", "volume", at, res.volume / 1e6, "hm³", derived=True),
            Sample(site, "reservoir-1", "water_temperature", at, max(0.1, nature.water_temperature), "°C"),
            Sample(site, "spillway-1", "flow", at, spill, "m³/s", derived=True),
            *(Sample(site, "spillway-1", f"gate_{i + 1}_opening", at, a, "m") for i, a in enumerate(gates)),
            Sample(
                site,
                "outlet-1",
                "environmental_flow",
                at,
                environmental * (1 + noise["outlet"].step(dt)),
                "m³/s",
            ),
            Sample(
                site, "intake-1", "rack_differential", at, max(0.0, rack_cm + noise["rack"].step(dt)), "cm"
            ),
            Sample(
                site, "cooling-1", "water_temperature", at, max(0.1, cooling + noise["water"].step(dt)), "°C"
            ),
            Sample(site, "tailrace-1", "water_level", at, self.tail + noise["tail"].step(dt), "m"),
            Sample(site, "meter-1", "active_power", at, meter, "MW"),
        ]
        return samples

    def yont_io_samples(self, samples: list[Sample]) -> list[Sample]:
        """The yont.io hydro reference channels on generator-1, from one step's samples."""
        by_key = {(s.equipment_id, s.signal): s for s in samples}
        out = []
        for name, key in YONT_IO_SIGNALS.items():
            s = by_key[key]
            out.append(
                Sample(s.site_id, "generator-1", name, s.source_time, s.value, s.unit, s.quality, s.derived)
            )
        return out

    def catalog(self) -> list[SignalSpec]:
        """Every signal this plant emits. Normal ranges are the simulator's running envelope."""
        k, spec = self.k, self.spec
        q = spec.design_flow
        top = k.NORMAL_LEVEL
        rows = [
            (
                "ambient-1",
                "air_temperature",
                "°C",
                "Santral içi hava sıcaklığı",
                "Powerhouse air temperature",
                8,
                35,
            ),
            (
                "ambient-1",
                "outdoor_air_temperature",
                "°C",
                "Baraj yeri dış hava sıcaklığı",
                "Outdoor air at the dam",
                -15,
                40,
            ),
            (
                "ambient-1",
                "precipitation",
                "mm/h",
                "Havza ortalaması yağış şiddeti",
                "Catchment-mean precipitation rate",
                0,
                20,
            ),
            (
                "reservoir-1",
                "water_level",
                "m",
                "Rezervuar su kotu",
                "Reservoir water level",
                k.MIN_OPERATING_LEVEL,
                top + 0.5,
            ),
            (
                "reservoir-1",
                "water_temperature",
                "°C",
                "Rezervuara gelen nehir suyu sıcaklığı",
                "River water temperature at the reservoir",
                0,
                25,
            ),
            (
                "spillway-1",
                "gate_1_opening",
                "m",
                "Dolusavak 1. kapak açıklığı",
                "Spillway gate 1 opening",
                0,
                k.SPILLWAY_GATE_HEIGHT,
            ),
            (
                "spillway-1",
                "gate_2_opening",
                "m",
                "Dolusavak 2. kapak açıklığı",
                "Spillway gate 2 opening",
                0,
                k.SPILLWAY_GATE_HEIGHT,
            ),
            (
                "spillway-1",
                "gate_3_opening",
                "m",
                "Dolusavak 3. kapak açıklığı",
                "Spillway gate 3 opening",
                0,
                k.SPILLWAY_GATE_HEIGHT,
            ),
            (
                "outlet-1",
                "environmental_flow",
                "m³/s",
                "Can suyu (dip savak vanası)",
                "Environmental flow (bottom outlet valve)",
                0.9 * k.ENVIRONMENTAL_FLOW,
                1.1 * k.ENVIRONMENTAL_FLOW,
            ),
            (
                "intake-1",
                "rack_differential",
                "cm",
                "Su alma ızgara fark basıncı",
                "Intake trash rack differential",
                0,
                16,
            ),
            (
                "cooling-1",
                "water_temperature",
                "°C",
                "Soğutma suyu sıcaklığı (rezervuardan)",
                "Cooling water temperature (from the reservoir)",
                1,
                22,
            ),
            (
                "tailrace-1",
                "water_level",
                "m",
                "Kuyruk suyu kotu",
                "Tailwater level",
                k.TAILWATER_SILL,
                tailwater(k, 3 * q),
            ),
            (
                "meter-1",
                "active_power",
                "MW",
                "Santral sayacı net aktif güç",
                "Plant meter net active power",
                0,
                1.05 * spec.unit_rated_mw,
            ),
            (
                "generator-1",
                "active_power",
                "MW",
                "Ünite 1 aktif güç",
                "Unit 1 active power",
                0,
                1.05 * spec.unit_rated_mw,
            ),
            (
                "generator-1",
                "bearing_temperature",
                "°C",
                "Ünite 1 jeneratör yatak metal sıcaklığı",
                "Unit 1 generator bearing metal temperature",
                15,
                68,
            ),
            (
                "generator-1",
                "bearing_vibration",
                "mm/s",
                "Ünite 1 yatak titreşimi (RMS)",
                "Unit 1 bearing vibration (RMS)",
                0,
                3.3,
            ),
            (
                "generator-1",
                "stator_temperature",
                "°C",
                "Ünite 1 stator sargı sıcaklığı",
                "Unit 1 stator winding temperature",
                10,
                90,
            ),
            (
                "turbine-1",
                "guide_vane_opening",
                "%",
                "Ünite 1 ayar kanadı açıklığı",
                "Unit 1 guide vane opening",
                0,
                100,
            ),
            (
                "turbine-1",
                "net_head",
                "m",
                "Ünite 1 net düşü",
                "Unit 1 net head",
                k.MIN_OPERATING_LEVEL - tailwater(k, q) - 2,
                top - k.TAILWATER_SILL + 1,
            ),
            (
                "turbine-1",
                "inlet_pressure",
                "bar",
                "Ünite 1 cebri boru / türbin giriş basıncı",
                "Unit 1 penstock (turbine inlet) pressure",
                7.5,
                10.0,
            ),
        ]
        specs = [
            SignalSpec(e, s, u, "measured", tr, en, float(lo), float(hi)) for e, s, u, tr, en, lo, hi in rows
        ]
        specs += [
            SignalSpec(
                "generator-1",
                "unit_state",
                "state",
                "state",
                "Ünite 1 çalışma durumu",
                "Unit 1 operating state",
                states=dict(k.UNIT_STATE),
            ),
            SignalSpec(
                "turbine-1",
                "flow",
                "m³/s",
                "derived",
                "Ünite 1 türbin debisi (hesaplanan)",
                "Unit 1 turbine flow (computed)",
                derivation="Q = P / (rho g H eta(gate)); no flow meter on the unit",
            ),
            SignalSpec(
                "reservoir-1",
                "inflow",
                "m³/s",
                "derived",
                "Rezervuara giren debi (hesaplanan)",
                "Reservoir inflow (computed)",
                derivation="d(volume)/dt + turbine + spillway + environmental flow",
            ),
            SignalSpec(
                "reservoir-1",
                "volume",
                "hm³",
                "derived",
                "Rezervuar hacmi (hesaplanan)",
                "Reservoir volume (computed)",
                derivation="level-volume curve of the reservoir (GLO-30)",
            ),
            SignalSpec(
                "spillway-1",
                "flow",
                "m³/s",
                "derived",
                "Dolusavak debisi (hesaplanan)",
                "Spillway flow (computed)",
                derivation="gate openings and reservoir level through the bay rating",
            ),
        ]
        return specs

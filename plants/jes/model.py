"""JES (binary geothermal plant) physics.

Energy path: three artesian wells (`well-N`) -> brine header and reinjection (`brine-1`) ->
two ORC pressure levels on one shaft (`turbine-1` high pressure with recuperator, `turbine-2`
low pressure) -> one generator (`generator-1`) -> auxiliary loads (feed pumps, condenser fans,
reinjection pumps) -> plant meter (`meter-1`). Each level condenses in its own air-cooled
condenser section (`condenser-1`, `condenser-2`). The site reports the outdoor air on
`ambient-1`.

The air temperature is the plant's main natural input, as the river is for the HES and the
wind for the RES: a warm afternoon raises the condensing pressure and the output falls by
about 1 % per kelvin. In cold weather the fan drives slow down to keep the condensing pressure
above its minimum, and the turbine-generator holds its limit, so the output flattens. The
field moves the brine flow slowly over weeks, wells lose part of their flow for an hour or two,
and the plant trips a few times a year. See plants/jes/calibration.py for sources. Constants:
plants/jes/calibration.py.
"""

import math
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from ..core.catalog import SignalSpec
from ..core.noise import AR1
from ..core.package import installation_package
from ..core.samples import Sample
from ..core.weather import Climate, RecordedWeather, Weather
from . import calibration as c
from .cycle import Level

YEAR_S = 365.25 * 86400

CLIMATE = Climate(
    temperature=c.CLIMATE_TEMPERATURE,
    daily_range=c.CLIMATE_DAILY_RANGE,
    storms_per_day=(0.0,) * 12,
    storm_hours=(1.0,) * 12,
    storm_intensity=(0.0,) * 12,
    utc_offset_hours=c.LOCAL_UTC_OFFSET_HOURS,
    warmest_local_hour=c.CLIMATE_WARMEST_LOCAL_HOUR,
    anomaly_sigma=c.CLIMATE_ANOMALY_SIGMA,
    anomaly_days=c.CLIMATE_ANOMALY_DAYS,
    wet_cooling=0.0,
)


def recorded_weather(path) -> RecordedWeather:
    """Real hourly air temperature of the site, from a CSV (columns time, air_t, precip)."""
    return RecordedWeather(path, "air_t", "precip")


@dataclass(frozen=True)
class PlantSpec:
    brine_scale: float = 1.0  # brine heat relative to the reference plant
    brine_trend_per_year: float = c.BRINE_TREND_PER_YEAR


PRESETS: dict[str, PlantSpec] = {"jes": PlantSpec()}
LOCATIONS = {"jes": (c.LONGITUDE, c.LATITUDE)}


def _lag(state: float, target: float, dt: float, tau_seconds: float) -> float:
    return state + (target - state) * (1.0 - math.exp(-dt / tau_seconds))


def _sun(local_hour: float) -> float:
    """Daytime sun curve, 0 at night, 1 at 13:00 local."""
    if 6.0 <= local_hour <= 20.0:
        return max(0.0, math.sin(math.pi * (local_hour - 6.0) / 14.0))
    return 0.0


class Well:
    """A self-flowing well with a wellhead separator. Flow scales with the field and its own
    wander; an upset shuts it for an hour or two.

    A calcite inhibitor is dosed into the bore. While `inhibitor` is below 1 (0 = pump stopped)
    calcite narrows the bore: `scaling`, the fraction of deliverability lost, grows by
    `scaling_rate` per day and stays until the bore is cleaned. A narrowed bore delivers less at
    the same choke, so the wellhead pressure falls with the flow; a throttled choke or separator
    (an upset) holds the fluid back and the pressure rises instead."""

    def __init__(
        self, number: int, rng: random.Random, start: datetime, dosing_rng: random.Random | None = None
    ):
        self.number = number
        self.rng = rng
        self.share = 1.0 / c.WELLS
        self.wander = AR1(rng, c.WELL_SIGMA, math.exp(-1.0 / c.WELL_TAU_HOURS), 3600)
        self.noise = {k: AR1(rng, 1.0, 0.8) for k in ("whp", "wht", "flow")}
        self.upset_until: datetime | None = None
        self.upset_remaining = 1.0
        self.next_upset = start + self._exp()
        self.flowing = 1.0  # flow kept, 1 normal, 0 shut; eases over minutes
        self.inhibitor = 1.0  # dosing pump, 1 at its set rate, 0 stopped
        self.scaling = 0.0
        self.scaling_rate = c.BORE_SCALING_PER_DAY
        # own stream, so the dosing record leaves the calibrated well draws unchanged
        self.dosing_noise = AR1(dosing_rng or random.Random(f"inhibitor-{number}"), c.INHIBITOR_NOISE, 0.8)

    def _exp(self) -> timedelta:
        return timedelta(seconds=self.rng.expovariate(c.WELL_UPSETS_PER_YEAR / YEAR_S))

    def step(self, at: datetime, dt: float, field: float) -> dict:
        if self.upset_until is None and at >= self.next_upset:
            hours = min(
                c.WELL_UPSET_MAX_HOURS, self.rng.lognormvariate(c.WELL_UPSET_LOG_MU, c.WELL_UPSET_LOG_SIGMA)
            )
            self.upset_until = at + timedelta(hours=max(0.1, hours))
            self.upset_remaining = self.rng.uniform(*c.WELL_UPSET_REMAINING)
        if self.upset_until is not None and at >= self.upset_until:
            self.upset_until = None
            self.next_upset = at + self._exp()
        target = self.upset_remaining if self.upset_until is not None else 1.0
        self.flowing = _lag(self.flowing, target, dt, 60.0 * c.WELL_UPSET_EASE_MINUTES)
        uninhibited = max(0.0, 1.0 - self.inhibitor)
        self.scaling = min(c.BORE_SCALING_MAX, self.scaling + self.scaling_rate * uninhibited * dt / 86400.0)
        relative = max(0.0, field * (1.0 + self.wander.step(dt)) * (1.0 - self.scaling))  # flow / design
        flow = c.BRINE_FLOW_DESIGN * self.share * relative * self.flowing  # kg/s
        # Fixed choke: flow ~ sqrt(wellhead pressure), so the pressure follows the flow squared.
        # A shut well builds up toward its static pressure (ASSUMPTION: 1.5 x flowing).
        flowing_whp = c.WELLHEAD_PRESSURE_DESIGN * relative**2
        whp = self.flowing * flowing_whp + (1.0 - self.flowing) * 1.5 * c.WELLHEAD_PRESSURE_DESIGN
        loss = c.WELLHEAD_TEMPERATURE_LOSS / max(relative * self.flowing, 0.2)
        wht = c.WELLHEAD_TEMPERATURE_RESERVOIR - min(loss, 40.0)
        return {
            "flow_kg_s": flow,
            "temperature": wht,
            "state": c.WELL_STATE["flowing"] if self.flowing > 0.1 else c.WELL_STATE["shut"],
            "samples": {
                "flow": flow * 3.6 + c.SENSOR_NOISE["flow_th"] * self.noise["flow"].step(dt) * self.flowing,
                "wellhead_pressure": whp + c.SENSOR_NOISE["pressure_bar"] * self.noise["whp"].step(dt),
                "wellhead_temperature": wht + c.SENSOR_NOISE["temperature"] * self.noise["wht"].step(dt),
                "inhibitor_dosing": c.INHIBITOR_DOSING_DESIGN
                * self.inhibitor
                * (1.0 + self.dosing_noise.step(dt)),
            },
        }


class Operator:
    """Plant trips and restarts."""

    def __init__(self, start: datetime, rng: random.Random):
        self.rng = rng
        self.trip_until: datetime | None = None
        self.next_trip = start + self._exp()
        self.started_at = start - timedelta(days=1)

    def _exp(self) -> timedelta:
        return timedelta(seconds=self.rng.expovariate(c.TRIPS_PER_YEAR / YEAR_S))

    def state(self, at: datetime) -> tuple[str, float]:
        """Operating state and the fraction of the brine heat the ORC takes (start-up ramp)."""
        if self.trip_until is None and at >= self.next_trip:
            hours = min(c.TRIP_MAX_HOURS, self.rng.lognormvariate(c.TRIP_LOG_MU, c.TRIP_LOG_SIGMA))
            self.trip_until = at + timedelta(hours=max(0.1, hours))
        if self.trip_until is not None:
            if at < self.trip_until:
                return "stopped", 0.0
            self.trip_until = None
            self.next_trip = at + self._exp()
            self.started_at = at
        ramp = (at - self.started_at).total_seconds() / (60.0 * c.STARTUP_MINUTES)
        if ramp < 1.0:
            return "starting", max(0.05, ramp)
        return "running", 1.0


class JesPlant:
    """A binary geothermal plant with air-cooled condensers. Deterministic for a given seed."""

    def __init__(self, site_id: str, spec: PlantSpec, start: datetime, seed: int = 0, weather=None):
        self.site_id = site_id
        self.spec = spec
        self.start = start
        rng = lambda name: random.Random(f"{seed}:{site_id}:{name}")  # noqa: E731
        # weather: None generates it; a RecordedWeather replays a real record (recorded_weather()).
        self.weather = weather if weather is not None else Weather(CLIMATE, rng("weather"))
        self.air = self.weather.step(start.timestamp(), 0.0)[0]
        self.acc_air = self.air
        self.field = AR1(rng("field"), c.FIELD_SIGMA, math.exp(-1.0 / c.FIELD_TAU_DAYS), 86400)
        self.brine_noise = AR1(rng("brine"), c.BRINE_TEMPERATURE_SIGMA, 0.95)
        self.wells = [
            Well(i + 1, rng(f"well-{i + 1}"), start, rng(f"well-{i + 1}-inhibitor")) for i in range(c.WELLS)
        ]
        self.levels = [Level("hp", c.LEVELS["hp"]), Level("lp", c.LEVELS["lp"])]
        self.operator = Operator(start, rng("operator"))
        self.power_noise = AR1(rng("power"), c.POWER_NOISE_SIGMA_PU, 0.7)
        self.sensor = {k: AR1(rng(f"sensor-{k}"), 1.0, 0.8) for k in ("p1", "p2", "t1", "t2", "air", "dp")}
        self.stator = self.air + 20.0
        self.bearing = self.air + c.BEARING_BASE - 10.0
        self.gen_noise = {
            "stator": AR1(rng("stator"), c.STATOR_NOISE_SIGMA, 0.9),
            "bearing": AR1(rng("bearing"), c.BEARING_NOISE_SIGMA, 0.95),
        }
        # Faults the physics carries (0 = clean). Scenarios or tests may set them.
        self.acc_fouling = [0.0, 0.0]  # fraction of condenser NTU lost, per section
        self.exchanger_scaling = 0.0  # fraction of brine heat duty lost
        self.interference = 0.0  # fraction of every well's flow lost to a field-wide change

    @classmethod
    def preset(cls, site_id: str, start: datetime, seed: int = 0, weather=None) -> "JesPlant":
        return cls(site_id, PRESETS[site_id], start, seed, weather)

    @property
    def capacity_mw(self) -> float:
        return c.INSTALLED_MW

    def package(self, source: str, enterprise: str | None = None) -> dict:
        longitude, latitude = LOCATIONS.get(self.site_id, (c.LONGITUDE, c.LATITUDE))
        return installation_package(
            self.site_id,
            enterprise or f"Watt2Work {self.site_id.upper()}",
            self.catalog(),
            source,
            {"generator-1": c.INSTALLED_MW},
            longitude=longitude,
            latitude=latitude,
        )

    def _acc_air(self, at: datetime, dt: float, air: float) -> float:
        """Air at the condenser fans: lagged 2 m air plus the afternoon sun on the bundles."""
        self.acc_air = _lag(self.acc_air, air, dt, 3600.0 * c.ACC_AIR_LAG_HOURS)
        local = (at.astimezone(UTC).hour + at.minute / 60 + c.LOCAL_UTC_OFFSET_HOURS) % 24
        return self.acc_air + c.ACC_SOLAR_GAIN * _sun(local)

    def step(self, at: datetime, dt: float) -> list[Sample]:
        site = self.site_id
        air = self.weather.step(at.timestamp(), dt)[0]
        acc_air = self._acc_air(at, dt, air)

        years = (at - self.start).total_seconds() / YEAR_S
        field = (
            self.spec.brine_scale
            * (1.0 + self.field.step(dt))
            * (1.0 + self.spec.brine_trend_per_year * years)
            * (1.0 - self.interference)
        )
        wells = [w.step(at, dt, field) for w in self.wells]
        flow = sum(w["flow_kg_s"] for w in wells)
        well_t = (
            sum(w["flow_kg_s"] * w["temperature"] for w in wells) / flow
            if flow > 0
            else c.BRINE_TEMPERATURE_DESIGN
        )
        brine_t = well_t - c.PIPELINE_TEMPERATURE_LOSS + self.brine_noise.step(dt)

        state, ramp = self.operator.state(at)
        # Heat the ORC takes, relative to design: brine flow x usable temperature span.
        span = (brine_t - c.REINJECTION_TEMPERATURE_DESIGN) / (
            c.BRINE_TEMPERATURE_DESIGN - c.REINJECTION_TEMPERATURE_DESIGN
        )
        duty = 1.0 - self.exchanger_scaling
        heat = max(0.0, flow / c.BRINE_FLOW_DESIGN * span * duty) * ramp

        levels = [lv.step(dt, acc_air, heat, self.acc_fouling[i]) for i, lv in enumerate(self.levels)]

        gross_kw = sum(x["work_kw"] for x in levels)
        gross = (
            min(c.GROSS_LIMIT_MW, gross_kw / 1000.0) * (1.0 + self.power_noise.step(dt)) if heat > 0 else 0.0
        )
        gross = max(0.0, gross)
        aux_kw = sum(x["pump_kw"] + x["fan_kw"] for x in levels)
        aux_kw += c.OTHER_AUX_KW if state != "stopped" else 0.4 * c.OTHER_AUX_KW
        aux = aux_kw / 1000.0
        net = max(0.0, gross - aux)

        # Brine leaving the plant: the heat taken lowers it to the design mix; a stopped ORC or
        # a scaled exchanger sends it back hotter.
        taken = heat / max(flow / c.BRINE_FLOW_DESIGN, 1e-6) if flow > 0 else 0.0
        reinjection_t = brine_t - taken * (c.BRINE_TEMPERATURE_DESIGN - c.REINJECTION_TEMPERATURE_DESIGN)
        exchanger_dp = c.BRINE_EXCHANGER_DP_DESIGN * (flow / c.BRINE_FLOW_DESIGN) ** 1.8
        exchanger_dp *= 1.0 + c.SCALING_DP_GAIN * self.exchanger_scaling
        brine_p = c.BRINE_PRESSURE_DESIGN * (flow / c.BRINE_FLOW_DESIGN) ** 2 if flow > 0 else 0.0

        load = gross / c.GENERATOR_RATED_MW
        running = state != "stopped"
        stator_target = c.STATOR_BASE + c.STATOR_PER_AIR * air + c.STATOR_PER_LOAD * load if running else air
        bearing_target = (
            c.BEARING_BASE + c.BEARING_PER_AIR * air + c.BEARING_PER_LOAD * load if running else air + 3.0
        )
        self.stator = _lag(self.stator, stator_target, dt, 60.0 * c.STATOR_TAU_MIN)
        self.bearing = _lag(self.bearing, bearing_target, dt, 60.0 * c.BEARING_TAU_MIN)

        s = self.sensor
        n = c.SENSOR_NOISE
        samples = [
            Sample(site, "ambient-1", "air_temperature", at, air + 0.2 * s["air"].step(dt), "°C"),
        ]
        for i, w in enumerate(wells):
            eq = f"well-{i + 1}"
            samples += [
                Sample(site, eq, "unit_state", at, float(w["state"]), "state"),
                Sample(site, eq, "flow", at, max(0.0, w["samples"]["flow"]), "t/h"),
                Sample(site, eq, "wellhead_pressure", at, w["samples"]["wellhead_pressure"], "bar"),
                Sample(site, eq, "wellhead_temperature", at, w["samples"]["wellhead_temperature"], "°C"),
                Sample(site, eq, "inhibitor_dosing", at, max(0.0, w["samples"]["inhibitor_dosing"]), "L/h"),
            ]
        samples += [
            Sample(site, "brine-1", "supply_flow", at, flow * 3.6, "t/h"),
            Sample(
                site, "brine-1", "supply_temperature", at, brine_t + n["temperature"] * s["t1"].step(dt), "°C"
            ),
            Sample(
                site, "brine-1", "supply_pressure", at, brine_p + n["pressure_kpa"] * s["p1"].step(dt), "kPa"
            ),
            Sample(
                site,
                "brine-1",
                "exchanger_differential_pressure",
                at,
                exchanger_dp + 0.5 * s["dp"].step(dt),
                "kPa",
            ),
            Sample(
                site,
                "brine-1",
                "reinjection_temperature",
                at,
                reinjection_t + n["temperature"] * s["t2"].step(dt),
                "°C",
            ),
        ]
        for i, x in enumerate(levels):
            k = i + 1
            samples += [
                Sample(site, f"turbine-{k}", "inlet_pressure", at, x["inlet_pressure"], "kPa"),
                Sample(site, f"turbine-{k}", "inlet_temperature", at, x["inlet_temperature"], "°C"),
                Sample(site, f"turbine-{k}", "working_fluid_flow", at, x["flow"], "kg/s", derived=True),
                Sample(site, f"condenser-{k}", "condensing_pressure", at, x["condensing_pressure"], "kPa"),
                Sample(
                    site,
                    f"condenser-{k}",
                    "condensate_temperature",
                    at,
                    x["condensing_temperature"] - 1.0,
                    "°C",
                ),
                Sample(site, f"condenser-{k}", "fans_running", at, float(x["fans_running"]), "count"),
                Sample(site, f"condenser-{k}", "fan_speed", at, 100.0 * x["fan_speed"], "%"),
            ]
        unit_state = float(c.UNIT_STATE[state])
        samples += [
            Sample(site, "generator-1", "unit_state", at, unit_state, "state"),
            Sample(site, "generator-1", "active_power", at, gross, "MW"),
            Sample(
                site,
                "generator-1",
                "stator_temperature",
                at,
                self.stator + self.gen_noise["stator"].step(dt),
                "°C",
            ),
            Sample(
                site,
                "generator-1",
                "bearing_temperature",
                at,
                self.bearing + self.gen_noise["bearing"].step(dt),
                "°C",
            ),
            Sample(site, "meter-1", "active_power", at, net, "MW"),
            Sample(site, "meter-1", "auxiliary_power", at, aux, "MW"),
        ]
        return samples

    def catalog(self) -> list[SignalSpec]:
        """Every signal with meaning, kind and the simulator's normal running range (about
        p0.1-p99.9 of a calibrated run, not alarm limits)."""
        specs = [
            SignalSpec(
                "ambient-1",
                "air_temperature",
                "°C",
                "measured",
                "Saha dış hava sıcaklığı",
                "Site outdoor air temperature",
                -4.0,
                43.0,
            ),
        ]
        for k in range(1, c.WELLS + 1):
            eq = f"well-{k}"
            specs += [
                SignalSpec(
                    eq,
                    "unit_state",
                    "state",
                    "state",
                    f"Üretim kuyusu {k} durumu",
                    f"Production well {k} state",
                    states=dict(c.WELL_STATE),
                ),
                SignalSpec(
                    eq,
                    "flow",
                    "t/h",
                    "measured",
                    f"Üretim kuyusu {k} debisi",
                    f"Production well {k} flow",
                    210.0,
                    300.0,
                ),
                SignalSpec(
                    eq,
                    "wellhead_pressure",
                    "bar",
                    "measured",
                    f"Üretim kuyusu {k} kuyu başı basıncı",
                    f"Production well {k} wellhead pressure",
                    5.8,
                    11.8,
                ),
                SignalSpec(
                    eq,
                    "wellhead_temperature",
                    "°C",
                    "measured",
                    f"Üretim kuyusu {k} kuyu başı sıcaklığı",
                    f"Production well {k} wellhead temperature",
                    153.5,
                    158.0,
                ),
                SignalSpec(
                    eq,
                    "inhibitor_dosing",
                    "L/h",
                    "measured",
                    f"Üretim kuyusu {k} kalsit inhibitörü dozlama debisi",
                    f"Production well {k} calcite inhibitor dosing flow",
                    1.05,
                    1.35,
                ),
            ]
        specs += [
            SignalSpec(
                "brine-1",
                "supply_flow",
                "t/h",
                "measured",
                "Santrale gelen jeotermal akışkan debisi",
                "Brine flow to the plant",
                560.0,
                875.0,
            ),
            SignalSpec(
                "brine-1",
                "supply_temperature",
                "°C",
                "measured",
                "Santral girişi akışkan sıcaklığı",
                "Brine temperature at the plant inlet",
                153.3,
                156.5,
            ),
            SignalSpec(
                "brine-1",
                "supply_pressure",
                "kPa",
                "measured",
                "Santral girişi akışkan basıncı",
                "Brine pressure at the plant inlet",
                375.0,
                910.0,
            ),
            SignalSpec(
                "brine-1",
                "exchanger_differential_pressure",
                "kPa",
                "measured",
                "Buharlaştırıcı ve ön ısıtıcı hattında akışkan basınç farkı",
                "Brine pressure drop across vaporizers and preheaters",
                80.0,
                185.0,
            ),
            SignalSpec(
                "brine-1",
                "reinjection_temperature",
                "°C",
                "measured",
                "Reenjeksiyon sıcaklığı",
                "Reinjection temperature",
                82.7,
                84.3,
            ),
        ]
        names = {
            1: ("yüksek basınç kademesi", "high-pressure level"),
            2: ("alçak basınç kademesi", "low-pressure level"),
        }
        ranges = {
            1: ((835.0, 1325.0), (116.0, 141.0), (78.0, 245.0), (27.0, 64.0)),
            2: ((455.0, 730.0), (89.0, 110.0), (78.0, 225.0), (27.0, 61.0)),
        }
        for k, (tr, en) in names.items():
            (p_lo, p_hi), (t_lo, t_hi), (pc_lo, pc_hi), (tc_lo, tc_hi) = ranges[k]
            fans = self.levels[k - 1].fans
            specs += [
                SignalSpec(
                    f"turbine-{k}",
                    "inlet_pressure",
                    "kPa",
                    "measured",
                    f"Türbin {k} giriş basıncı ({tr})",
                    f"Turbine {k} inlet pressure ({en})",
                    p_lo,
                    p_hi,
                ),
                SignalSpec(
                    f"turbine-{k}",
                    "inlet_temperature",
                    "°C",
                    "measured",
                    f"Türbin {k} giriş sıcaklığı",
                    f"Turbine {k} inlet temperature",
                    t_lo,
                    t_hi,
                ),
                SignalSpec(
                    f"turbine-{k}",
                    "working_fluid_flow",
                    "kg/s",
                    "derived",
                    f"Türbin {k} n-pentan debisi",
                    f"Turbine {k} n-pentane flow",
                    derivation="design flow x brine heat fraction",
                ),
                SignalSpec(
                    f"condenser-{k}",
                    "condensing_pressure",
                    "kPa",
                    "measured",
                    f"Hava soğutmalı kondenser {k} yoğuşma basıncı",
                    f"Air-cooled condenser {k} condensing pressure",
                    pc_lo,
                    pc_hi,
                ),
                SignalSpec(
                    f"condenser-{k}",
                    "condensate_temperature",
                    "°C",
                    "measured",
                    f"Kondenser {k} yoğuşma sıvısı sıcaklığı",
                    f"Condenser {k} condensate temperature",
                    tc_lo,
                    tc_hi,
                ),
                SignalSpec(
                    f"condenser-{k}",
                    "fans_running",
                    "count",
                    "measured",
                    f"Kondenser {k} çalışan fan sayısı",
                    f"Condenser {k} fans running",
                    float(fans),
                    float(fans),
                ),
                SignalSpec(
                    f"condenser-{k}",
                    "fan_speed",
                    "%",
                    "measured",
                    f"Kondenser {k} fan hızı (hız kontrollü sürücüler)",
                    f"Condenser {k} fan speed (variable-speed drives)",
                    15.0,
                    100.0,
                ),
            ]
        specs += [
            SignalSpec(
                "generator-1",
                "unit_state",
                "state",
                "state",
                "Ünite işletim durumu",
                "Unit operating state",
                states=dict(c.UNIT_STATE),
            ),
            SignalSpec(
                "generator-1",
                "active_power",
                "MW",
                "measured",
                "Jeneratör aktif gücü (brüt)",
                "Generator active power (gross)",
                0.0,
                12.5,
            ),
            SignalSpec(
                "generator-1",
                "stator_temperature",
                "°C",
                "measured",
                "Jeneratör stator sargı sıcaklığı",
                "Generator stator winding temperature",
                38.0,
                79.0,
            ),
            SignalSpec(
                "generator-1",
                "bearing_temperature",
                "°C",
                "measured",
                "Jeneratör yatak sıcaklığı",
                "Generator bearing temperature",
                33.0,
                59.0,
            ),
            SignalSpec(
                "meter-1",
                "active_power",
                "MW",
                "measured",
                "Santral net aktif gücü (sayaç)",
                "Plant net active power (meter)",
                0.0,
                11.5,
            ),
            SignalSpec(
                "meter-1",
                "auxiliary_power",
                "MW",
                "measured",
                "İç ihtiyaç gücü (pompalar, fanlar)",
                "Auxiliary power (pumps, fans)",
                0.05,
                1.55,
            ),
        ]
        return specs

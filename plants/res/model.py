"""RES (wind farm) physics.

Energy path: site wind (`wind.py`) -> twelve turbines (`wtg-N`) -> collection cables and the
main transformer -> plant meter (`meter-1`). The site reports ambient air on `ambient-1`.

Each turbine reports its operating state, active power, nacelle wind speed and direction,
nacelle position, rotor speed, blade pitch, gearbox oil, generator bearing and stator
temperatures, and drivetrain acceleration; its machine behaviour is the Kelmarsh-calibrated
model. All turbines share one farm wind; each sees its own offset and gusts. Grid loss stops
the whole farm; short stops and long repairs hit one turbine. See plants/res/calibration.py for sources. Constants: plants/res/calibration.py.
"""

import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..core.ambient import Ambient
from ..core.catalog import SignalSpec
from ..core.curves import interp
from ..core.noise import AR1
from ..core.package import installation_package
from ..core.samples import Sample
from . import calibration as c
from .wind import SiteWind

YEAR_S = 365.25 * 86400


@dataclass(frozen=True)
class TurbineSpec:
    rated_mw: float = c.TURBINE_RATED_MW


PRESETS: dict[str, list[TurbineSpec]] = {
    # Same layout as the reference farm: twelve 2.0 MW turbines, 24 MW.
    "res-a": [TurbineSpec() for _ in range(c.TURBINES)],
}
# Illustrative coordinates for the map only; the climate is the reference farm's.
LOCATIONS = {"res-a": (26.70, 39.95)}
AIR_RANGE = (1.0, 32.0)  # simulator envelope for calibration.AMBIENT (p0.1-p99.9, four years)


def _lag(state: float, target: float, dt: float, tau_minutes: float) -> float:
    return state + (target - state) * (1.0 - math.exp(-dt / (tau_minutes * 60.0)))


def _lognormal_hours(rng: random.Random, mu: float, sigma: float, cap: float) -> timedelta:
    return timedelta(hours=min(cap, max(0.05, rng.lognormvariate(mu, sigma))))


class WindTurbine:
    def __init__(self, number: int, spec: TurbineSpec, rng: random.Random, air: float, start: datetime):
        self.number = number
        self.spec = spec
        self.rng = rng
        self.offset = rng.gauss(0.0, c.TURBINE_OFFSET_SIGMA)
        self.deviation = AR1(rng, c.TURBINE_DEVIATION_SIGMA, c.TURBINE_DEVIATION_PHI)
        self.wind_error = AR1(rng, c.POWER_WIND_ERROR_SIGMA, c.POWER_WIND_ERROR_PHI)
        self.power_noise = AR1(rng, c.RATED_POWER_SIGMA, 0.5)
        self.vane = AR1(rng, c.VANE_SIGMA_DEG, c.VANE_PHI)
        self.yaw_error = AR1(rng, 1.0, c.YAW_ERROR_PHI)
        self.rotor_noise = AR1(rng, c.ROTOR_NOISE_RPM, 0.5)
        self.pitch_noise = AR1(rng, c.PITCH_NOISE_DEG, 0.5)
        self.drivetrain_factor = max(0.7, rng.gauss(1.0, c.DRIVETRAIN_TURBINE_SIGMA))
        self.drivetrain_noise = AR1(rng, c.DRIVETRAIN_REL_SIGMA, c.DRIVETRAIN_REL_PHI)
        self.drivetrain_idle = AR1(rng, c.DRIVETRAIN_IDLE_SIGMA, 0.5)
        self.thermal_offset, self.thermal_noise, self.temperature = {}, {}, {}
        for signal, k in c.THERMAL.items():
            share = c.THERMAL_OFFSET_SHARE
            self.thermal_offset[signal] = rng.gauss(0.0, k["rmse"] * math.sqrt(share))
            self.thermal_noise[signal] = AR1(rng, k["rmse"] * math.sqrt(1 - share), k["acf10"])
            self.temperature[signal] = self._thermal_target(signal, air, 0.3, True)
        self.mode = "generating"
        self.storm = False
        self.stop_until: datetime | None = None
        self.next_stop = start + self._exp(c.STOPS_PER_YEAR)
        self.repair_until: datetime | None = None
        self.next_repair = start + self._exp(c.MAJOR_REPAIRS_PER_YEAR)
        self.nacelle = c.DIRECTION_MEAN_DEG

    def _exp(self, per_year: float) -> timedelta:
        return timedelta(seconds=self.rng.expovariate(per_year / YEAR_S))

    def _thermal_target(self, signal: str, air: float, load: float, turning: bool) -> float:
        k = c.THERMAL[signal]
        return k["base"] + k["amb"] * air + k["p"] * load + k["p2"] * load**2 + k["running"] * turning

    def _update_mode(self, at: datetime, wind: float, grid_down: bool) -> None:
        if self.stop_until is None and at >= self.next_stop:
            self.stop_until = at + _lognormal_hours(
                self.rng, c.STOP_LOG_MU, c.STOP_LOG_SIGMA, c.STOP_MAX_HOURS
            )
        if self.stop_until is not None and at >= self.stop_until:
            self.stop_until = None
            self.next_stop = at + self._exp(c.STOPS_PER_YEAR)
            self.mode = "ready"
        if self.repair_until is None and at >= self.next_repair:
            self.repair_until = at + _lognormal_hours(
                self.rng, c.MAJOR_REPAIR_LOG_MU, c.MAJOR_REPAIR_LOG_SIGMA, c.MAJOR_REPAIR_MAX_HOURS
            )
        if self.repair_until is not None and at >= self.repair_until:
            self.repair_until = None
            self.next_repair = at + self._exp(c.MAJOR_REPAIRS_PER_YEAR)
            self.mode = "ready"
        # Storm control with hysteresis: pitch out above cut-out, resume below the re-cut-in speed.
        self.storm = wind > c.CUT_OUT_MS or (self.storm and wind > c.CUT_BACK_IN_MS)
        if grid_down or self.stop_until is not None or self.repair_until is not None:
            self.mode = "stopped"
        elif self.storm:
            self.mode = "ready"
        elif self.mode == "generating" and wind < c.CUT_IN_MS - c.CUT_IN_HYSTERESIS_MS:
            self.mode = "ready"
        elif self.mode != "generating" and wind >= c.CUT_IN_MS:
            self.mode = "generating"

    def step(
        self,
        site_id: str,
        at: datetime,
        dt: float,
        farm_wind: float,
        farm_dir: float,
        air: float,
        grid_down: bool,
    ) -> tuple[list[Sample], float]:
        """Samples of this turbine and its active power (MW)."""
        wind = max(0.0, farm_wind * (1.0 + self.offset + self.deviation.step(dt)))
        effective = max(0.0, wind * (1.0 + self.wind_error.step(dt)))
        self._update_mode(at, effective, grid_down)
        generating = self.mode == "generating"

        control = self.power_noise.step(dt)
        if generating:
            curve = interp(c.POWER_CURVE, effective)
            # Near rated, the converter holds power around nameplate with a small control ripple.
            load = min(c.RATED_POWER_MAX, max(0.0, curve + control * min(1.0, curve / 0.98) ** 8))
        else:
            load = 0.0
        if generating:
            rotor = interp(c.ROTOR_CURVE, effective)
            pitch = interp(c.PITCH_CURVE, effective)
        elif self.mode == "ready" and not self.storm:
            rotor, pitch = c.ROTOR_IDLE_RPM, c.PITCH_IDLE_DEG
        else:
            rotor, pitch = 0.0, c.PITCH_FEATHERED_DEG
        rotor = max(0.0, rotor + self.rotor_noise.step(dt))
        pitch = pitch + self.pitch_noise.step(dt)

        direction = (farm_dir + self.vane.step(dt)) % 360
        scale = c.YAW_ERROR_SIGMA_DEG * max(1.0, (6.0 / max(wind, 1.5)) ** c.YAW_LOW_WIND_EXPONENT)
        yaw_error = scale * self.yaw_error.step(dt)
        if self.mode != "stopped":  # a stopped turbine does not yaw
            self.nacelle = (direction - yaw_error) % 360

        temperatures = {}
        for signal, k in c.THERMAL.items():
            target = self._thermal_target(signal, air, load, rotor > 6)
            self.temperature[signal] = _lag(self.temperature[signal], target, dt, k["tau_min"])
            temperatures[signal] = (
                self.temperature[signal] + self.thermal_offset[signal] + self.thermal_noise[signal].step(dt)
            )
        oil = "gearbox_oil_temperature"
        temperatures[oil] = min(temperatures[oil], c.GEARBOX_OIL_MAX - abs(self.rng.gauss(0.0, 0.1)))

        rel = self.drivetrain_noise.step(dt)
        idle = self.drivetrain_idle.step(dt)
        if generating:
            drivetrain = max(5.0, interp(c.DRIVETRAIN_CURVE, load) * self.drivetrain_factor * (1 + rel))
        else:
            drivetrain = max(5.0, c.DRIVETRAIN_IDLE + idle)

        eq = f"wtg-{self.number}"
        power = load * self.spec.rated_mw
        return [
            Sample(site_id, eq, "unit_state", at, float(c.UNIT_STATE[self.mode]), "state"),
            Sample(site_id, eq, "active_power", at, power, "MW"),
            Sample(site_id, eq, "wind_speed", at, wind, "m/s"),
            Sample(site_id, eq, "wind_direction", at, direction, "°"),
            Sample(site_id, eq, "nacelle_position", at, self.nacelle, "°"),
            Sample(site_id, eq, "rotor_speed", at, rotor, "rpm"),
            Sample(site_id, eq, "pitch_angle", at, pitch, "°"),
            *(Sample(site_id, eq, s, at, v, "°C") for s, v in temperatures.items()),
            Sample(site_id, eq, "drivetrain_acceleration", at, drivetrain, "mm/s²"),
        ], power


class ResPlant:
    """A wind farm whose turbines share one wind and one grid connection. Deterministic per seed."""

    def __init__(
        self,
        site_id: str,
        turbines: list[TurbineSpec],
        start: datetime,
        seed: int = 0,
        wind_scale: float = 1.0,
    ):
        if not turbines:
            raise ValueError("A wind farm needs at least one turbine")
        self.site_id = site_id
        rng = random.Random(f"{seed}:{site_id}:farm")
        self.rng = rng
        self.ambient = Ambient(random.Random(f"{seed}:{site_id}:ambient"), **c.AMBIENT)
        self.wind = SiteWind(random.Random(f"{seed}:{site_id}:wind"), wind_scale)
        self.meter_noise = AR1(random.Random(f"{seed}:{site_id}:meter"), 0.002, 0.9)
        air = self.ambient.expected(start)
        self.turbines = [
            WindTurbine(i + 1, spec, random.Random(f"{seed}:{site_id}:wtg-{i + 1}"), air, start)
            for i, spec in enumerate(turbines)
        ]
        self.grid_down_until: datetime | None = None
        self.next_grid_loss = start + timedelta(seconds=rng.expovariate(c.GRID_LOSS_PER_YEAR / YEAR_S))

    @classmethod
    def preset(cls, site_id: str, start: datetime, seed: int = 0) -> "ResPlant":
        return cls(site_id, PRESETS[site_id], start, seed)

    def package(self, source: str, enterprise: str | None = None) -> dict:
        capacity = {f"wtg-{t.number}": t.spec.rated_mw for t in self.turbines}
        longitude, latitude = LOCATIONS.get(self.site_id, (26.70, 39.95))
        return installation_package(
            self.site_id,
            enterprise or f"Watt2Work {self.site_id.upper()}",
            self.catalog(),
            source,
            capacity,
            longitude=longitude,
            latitude=latitude,
        )

    def catalog(self) -> list[SignalSpec]:
        """Every signal with meaning, kind and the normal range seen at the reference farm.

        Machine ranges are about p0.1–p99.9 of the Kelmarsh turbines in operation, air and the
        meter the simulator's own envelope; none are alarm limits, and directions have none.
        """
        specs = [
            SignalSpec(
                "ambient-1",
                "air_temperature",
                "°C",
                "measured",
                "Saha hava sıcaklığı (nasel dışı)",
                "Site air temperature (outside nacelle)",
                AIR_RANGE[0],
                AIR_RANGE[1],
            ),
            SignalSpec(
                "meter-1",
                "active_power",
                "MW",
                "measured",
                "Santral net aktif gücü (sayaç)",
                "Plant net active power (meter)",
                0.0,
                1.02 * self.capacity_mw,
            ),
        ]
        for t in self.turbines:
            n, eq, rated = t.number, f"wtg-{t.number}", t.spec.rated_mw
            specs += [
                SignalSpec(
                    eq,
                    "unit_state",
                    "state",
                    "state",
                    f"Türbin {n} işletim durumu",
                    f"Turbine {n} operating state",
                    states=dict(c.UNIT_STATE),
                ),
                SignalSpec(
                    eq,
                    "active_power",
                    "MW",
                    "measured",
                    f"Türbin {n} aktif güç",
                    f"Turbine {n} active power",
                    0.0,
                    1.015 * rated,
                ),
                SignalSpec(
                    eq,
                    "wind_speed",
                    "m/s",
                    "measured",
                    f"Türbin {n} nasel rüzgâr hızı",
                    f"Turbine {n} nacelle wind speed",
                    0.0,
                    18.0,
                ),
                SignalSpec(
                    eq,
                    "wind_direction",
                    "°",
                    "measured",
                    f"Türbin {n} rüzgâr yönü",
                    f"Turbine {n} wind direction",
                ),
                SignalSpec(
                    eq,
                    "nacelle_position",
                    "°",
                    "measured",
                    f"Türbin {n} nasel konumu (yaw)",
                    f"Turbine {n} nacelle position (yaw)",
                ),
                SignalSpec(
                    eq,
                    "rotor_speed",
                    "rpm",
                    "measured",
                    f"Türbin {n} rotor devri",
                    f"Turbine {n} rotor speed",
                    0.0,
                    15.5,
                ),
                SignalSpec(
                    eq,
                    "pitch_angle",
                    "°",
                    "measured",
                    f"Türbin {n} kanat hatve açısı",
                    f"Turbine {n} blade pitch angle",
                    -1.0,
                    92.0,
                ),
                SignalSpec(
                    eq,
                    "gearbox_oil_temperature",
                    "°C",
                    "measured",
                    f"Türbin {n} dişli kutusu yağ sıcaklığı",
                    f"Turbine {n} gearbox oil temperature",
                    30.0,
                    60.0,
                ),
                SignalSpec(
                    eq,
                    "generator_bearing_temperature",
                    "°C",
                    "measured",
                    f"Türbin {n} jeneratör ön yatak sıcaklığı",
                    f"Turbine {n} generator front bearing temperature",
                    20.0,
                    54.0,
                ),
                SignalSpec(
                    eq,
                    "stator_temperature",
                    "°C",
                    "measured",
                    f"Türbin {n} stator sargı sıcaklığı",
                    f"Turbine {n} stator winding temperature",
                    35.0,
                    95.0,
                ),
                SignalSpec(
                    eq,
                    "drivetrain_acceleration",
                    "mm/s²",
                    "measured",
                    f"Türbin {n} güç aktarma ivmesi (titreşim)",
                    f"Turbine {n} drivetrain acceleration (vibration)",
                    15.0,
                    245.0,
                ),
            ]
        return specs

    def step(self, at: datetime, dt: float) -> list[Sample]:
        if self.grid_down_until is None and at >= self.next_grid_loss:
            self.grid_down_until = at + _lognormal_hours(
                self.rng, c.GRID_LOSS_LOG_MU, c.GRID_LOSS_LOG_SIGMA, c.GRID_LOSS_MAX_HOURS
            )
        if self.grid_down_until is not None and at >= self.grid_down_until:
            self.grid_down_until = None
            self.next_grid_loss = at + timedelta(seconds=self.rng.expovariate(c.GRID_LOSS_PER_YEAR / YEAR_S))
        grid_down = self.grid_down_until is not None

        air = self.ambient.step(at, dt)
        wind, direction = self.wind.step(at, dt)
        samples = [Sample(self.site_id, "ambient-1", "air_temperature", at, air, "°C")]
        total = 0.0
        for turbine in self.turbines:
            turbine_samples, power = turbine.step(self.site_id, at, dt, wind, direction, air, grid_down)
            samples.extend(turbine_samples)
            total += power
        meter = max(0.0, total * (1.0 - c.ELECTRICAL_LOSS) * (1.0 + self.meter_noise.step(dt)))
        samples.append(Sample(self.site_id, "meter-1", "active_power", at, meter, "MW"))
        return samples

    @property
    def capacity_mw(self) -> float:
        return sum(t.spec.rated_mw for t in self.turbines)

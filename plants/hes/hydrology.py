"""Natural conditions at a run-of-river plant: weather, catchment and the river at the weir.

Weather (plants/core/weather.py) drives the catchment (catchment.py); the river flow, its
water temperature and the outdoor air all come out of that chain, so a warm spell melts snow
and raises the river, a storm on wet soil floods it, and a dry autumn lets it sink.

Nature runs on its own fixed clock (NATURE_STEP_SECONDS) and the plant reads values
interpolated in between. That keeps it cheap at 1-second plant steps and makes the weather
the same for a seed whatever step the plant uses. Before the first reading the catchment is
spun up over the previous year on a coarse clock, so snow, soil and groundwater start in a
state that fits the date.
"""

import math
import random
from dataclasses import dataclass
from datetime import datetime

from ..core.weather import Climate, RecordedWeather, Weather, day_of_year
from . import calibration as c
from .catchment import Catchment


def climate_of(k) -> Climate:
    """Generated-weather climate from a calibration parameter set."""
    return Climate(
        temperature=k.CLIMATE_TEMPERATURE,
        daily_range=k.CLIMATE_DAILY_RANGE,
        storms_per_day=k.CLIMATE_STORMS_PER_DAY,
        storm_hours=k.CLIMATE_STORM_HOURS,
        storm_intensity=k.CLIMATE_STORM_INTENSITY,
        utc_offset_hours=k.LOCAL_UTC_OFFSET_HOURS,
        anomaly_sigma=k.CLIMATE_ANOMALY_SIGMA,
        anomaly_days=k.CLIMATE_ANOMALY_DAYS,
        wet_cooling=k.CLIMATE_WET_COOLING,
    )


CLIMATE = climate_of(c)


def recorded_weather(path, params=c) -> RecordedWeather:
    """Real weather for the catchment from a CSV (Open-Meteo archive: air at the weir,
    catchment-mean precipitation), with the precipitation correction of the calibration."""
    column = getattr(params, "RECORD_TEMPERATURE_COLUMN", "weir_t")
    return RecordedWeather(path, column, "basin_p", params.RECORD_PRECIPITATION_SCALE)


@dataclass(frozen=True)
class Conditions:
    """Natural conditions at one instant."""

    river_flow: float  # m³/s at the weir
    air_temperature: float  # °C outdoors, at the weir
    precipitation: float  # mm/h at the weir
    water_temperature: float  # °C, river at the intake
    snow: float  # mm, catchment-mean snow water equivalent
    soil_wetness: float  # 0..1, catchment-mean soil moisture / field capacity


class River:
    """River and weather at the weir. Deterministic for a given random generator."""

    def __init__(
        self, rng: random.Random, scale: float = 1.0, climate: Climate | None = None, weather=None, params=c
    ):
        self.k = params  # calibration constants (a module or namespace)
        climate = climate if climate is not None else climate_of(params)
        self.weather = weather if weather is not None else Weather(climate, rng)
        self.catchment = Catchment(scale, params)
        self.tick = self.k.NATURE_STEP_SECONDS
        self.slow_air = None  # air temperature smoothed over days, drives the water temperature
        self.t_next: float | None = None
        self.prev = self.next = None
        self.conditions: Conditions | None = None

    def _advance(self, ts: float, dt: float) -> tuple:
        temp, rain = self.weather.step(ts, dt)
        local = (ts / 3600 + self.k.LOCAL_UTC_OFFSET_HOURS) % 24.0
        day = day_of_year(ts)
        flow = self.catchment.step(day, local, temp, rain, dt)
        if self.slow_air is None:
            self.slow_air = temp
        self.slow_air += (temp - self.slow_air) * (1 - math.exp(-dt / (3600 * self.k.WATER_TEMP_LAG_HOURS)))
        equilibrium = self.k.WATER_TEMP_BASE + self.k.WATER_TEMP_PER_AIR * self.slow_air
        equilibrium += self.k.WATER_TEMP_DIURNAL * (temp - self.slow_air)
        melt = self.catchment.melt_share
        water = max(0.1, (1 - melt) * equilibrium + melt * self.k.MELTWATER_TEMPERATURE)
        return flow, temp, rain, water

    def _spin_up(self, ts: float):
        """Run the year before the tick at or before `ts` on a coarse clock. Any first reading
        within the same tick gives the same nature."""
        end = math.floor(ts / self.tick) * self.tick
        step = self.k.SPINUP_STEP_SECONDS
        t = end - round(self.k.SPINUP_DAYS * 86400 / step) * step
        while t < end:
            t += step
            self.prev = self._advance(t, step)
        self.t_next = end + self.tick
        self.next = self._advance(self.t_next, self.tick)

    def step(self, at: datetime, dt: float) -> float:
        """River flow at the weir at `at` (m³/s). The plant step `dt` does not change nature."""
        ts = at.timestamp()
        if self.t_next is None:
            self._spin_up(ts)
        while self.t_next < ts:
            self.prev = self.next
            self.t_next += self.tick
            self.next = self._advance(self.t_next, self.tick)
        w = 1.0 - (self.t_next - ts) / self.tick
        p, n = self.prev, self.next
        catchment = self.catchment
        soil = sum(s * a for s, (_, a) in zip(catchment.soil, catchment.bands, strict=True))
        self.conditions = Conditions(
            river_flow=p[0] + w * (n[0] - p[0]),
            air_temperature=p[1] + w * (n[1] - p[1]),
            precipitation=n[2],
            water_temperature=p[3] + w * (n[3] - p[3]),
            snow=catchment.snow_water_equivalent,
            soil_wetness=soil / self.k.SOIL_FIELD_CAPACITY,
        )
        return self.conditions.river_flow

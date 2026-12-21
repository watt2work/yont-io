"""Stochastic weather at one reference point: air temperature and precipitation.

The generator is meant to drive physical models (snow, soil, rivers, buildings), so it keeps
the properties those models react to:

- Temperature: climatological mean and day/night range for the day of year, a synoptic anomaly
  that persists for days (its spread can follow the season), and clouds that damp the day/night cycle and cool wet days.
- Precipitation: storms arrive as a Poisson process with a seasonal rate; each storm has a
  random duration (exponential) and mean intensity (gamma) (rectangular pulses), and rain cells inside it make the
  intensity flicker over an hour or so. Overlapping storms add up.

It advances on whatever step it is given; callers that need results independent of their
own step run it on a fixed clock (see plants/hes/hydrology.py). Times are UNIX seconds, so
the hot path never builds datetimes.
"""

import math
import random
import time
from dataclasses import dataclass

from .noise import AR1

_MID_MONTH_DAYS = [15.5 + 30.44 * m for m in range(12)]


def monthly(day: float, table) -> float:
    """Linear interpolation of a 12-month table between mid-months; `day` is 0-based."""
    if day < _MID_MONTH_DAYS[0]:
        day += 365.25  # early January sits between mid-December and mid-January
    for k in range(12):
        lo = _MID_MONTH_DAYS[k]
        hi = _MID_MONTH_DAYS[k + 1] if k < 11 else _MID_MONTH_DAYS[0] + 365.25
        if lo <= day < hi:
            return table[k] + (day - lo) / (hi - lo) * (table[(k + 1) % 12] - table[k])
    return table[0]  # day 365.x of a leap year


def day_of_year(ts: float) -> float:
    """0-based day of year (UTC) with the fraction of the day."""
    return time.gmtime(ts).tm_yday - 1 + (ts % 86400) / 86400


@dataclass(frozen=True)
class Climate:
    """Monthly climate of the reference point (index 0 = January)."""

    temperature: tuple  # °C, monthly mean air temperature
    daily_range: tuple  # °C, mean day/night range on clear days
    storms_per_day: tuple  # storm arrival rate
    storm_hours: tuple  # mean storm duration
    storm_intensity: tuple  # mm/h, mean intensity of one storm
    utc_offset_hours: float = 0.0
    warmest_local_hour: float = 15.0
    anomaly_sigma: float | tuple = 2.5  # °C, synoptic temperature anomaly; or 12 monthly values
    anomaly_days: float = 3.0  # e-folding time of the anomaly
    wet_cooling: float | tuple = (
        2.0  # °C cooler under full cloud per 10 °C of day range; or 12 monthly values
    )
    cloud_hours: float = 4.0  # cloud cover builds and clears over this time
    storm_shape: float = 2.0  # gamma shape of a storm's mean intensity (1 = exponential)
    cell_sigma: float = 0.6  # log-normal flicker of the intensity inside a storm
    cell_hours: float = 1.0

    def monthly_precipitation(self) -> list[float]:
        """Expected precipitation per month, mm (30.44-day months)."""
        return [
            n * h * i * 30.44
            for n, h, i in zip(self.storms_per_day, self.storm_hours, self.storm_intensity, strict=True)
        ]


class Weather:
    """Weather at the reference point. Deterministic for a given random generator."""

    def __init__(self, climate: Climate, rng: random.Random):
        self.climate = climate
        self.rng = rng
        self._sigma_by_month = isinstance(climate.anomaly_sigma, tuple)
        sigma = climate.anomaly_sigma[0] if self._sigma_by_month else climate.anomaly_sigma
        self.anomaly = AR1(rng, sigma, math.exp(-1 / climate.anomaly_days), 86400)  # °C
        self.cells = AR1(rng, climate.cell_sigma, math.exp(-1 / climate.cell_hours), 3600)
        self.storms: list[list[float]] = []  # [end time, intensity mm/h]
        self.cloud = 0.0
        self._day_key = None
        self._day = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        self.temperature = 0.0
        self.precipitation = 0.0  # mm/h, mean over the last step

    def _climate_today(self, ts: float):
        key = int(ts // 21600)  # tables change slowly: refresh four times a day
        if key != self._day_key:
            day = day_of_year(ts)
            c = self.climate
            self._day = (
                monthly(day, c.temperature),
                monthly(day, c.daily_range),
                monthly(day, c.storms_per_day),
                monthly(day, c.storm_hours),
                monthly(day, c.storm_intensity),
                monthly(day, c.wet_cooling) if isinstance(c.wet_cooling, tuple) else c.wet_cooling,
            )
            if self._sigma_by_month:  # the spread follows the season; the anomaly keeps its value
                self.anomaly.sigma = monthly(day, c.anomaly_sigma)
            self._day_key = key
        return self._day

    def step(self, ts: float, dt: float) -> tuple[float, float]:
        """Advance over the step that ends at `ts` (UNIX seconds). Returns the air temperature
        at `ts` (°C) and the mean precipitation over the step (mm/h)."""
        mean_t, day_range, rate, hours, intensity, wet_cooling = self._climate_today(ts)
        rng, c = self.rng, self.climate
        start = ts - dt
        # New storms in this step (Poisson); a long step can bring several.
        expected = rate * dt / 86400
        while expected > 0 and rng.random() < expected:
            begins = start + rng.random() * dt
            self.storms.append(
                [
                    begins + 3600 * rng.expovariate(1 / hours),
                    rng.gammavariate(c.storm_shape, intensity / c.storm_shape),
                    begins,
                ]
            )
            expected -= 1.0
        rain = 0.0
        if self.storms:
            live = []
            for end, rate_mm, begins in self.storms:
                covered = min(ts, end) - max(start, begins)
                if covered > 0:
                    rain += rate_mm * covered / dt
                if end > ts:
                    live.append([end, rate_mm, begins])
            self.storms = live
        flicker = self.cells.step(dt)
        if rain > 0:
            rain *= math.exp(flicker - 0.5 * c.cell_sigma**2)
        raining = 1.0 if rain > 0.05 else 0.0
        self.cloud += (raining - self.cloud) * (1 - math.exp(-dt / (3600 * c.cloud_hours)))
        hour = (ts / 3600 + c.utc_offset_hours) % 24.0
        diurnal = (
            0.5
            * day_range
            * (1 - 0.7 * self.cloud)
            * math.cos(2 * math.pi * (hour - c.warmest_local_hour) / 24)
        )
        cooling = wet_cooling * self.cloud * day_range / 10.0
        self.temperature = mean_t + self.anomaly.step(dt) + diurnal - cooling
        self.precipitation = rain
        return self.temperature, rain


class RecordedWeather:
    """Weather replayed from an hourly record instead of generated: the same `step` as Weather.

    The record is a CSV with a `time` column (UTC, ISO 8601, hourly, no gaps) and one column
    each for air temperature (°C at the stamp) and precipitation (mm over the hour that ends at
    the stamp), as Open-Meteo's archive gives them. Temperature is interpolated between stamps;
    precipitation is averaged over the step. The record is played as a loop of whole 365-day
    years from its first stamp (a leftover day or two at the end is dropped), so a catchment
    can spin up before it starts and a run can go on past its end.
    """

    def __init__(
        self,
        path,
        temperature: str = "weir_t",
        precipitation: str = "basin_p",
        precipitation_scale: float = 1.0,
    ):
        import csv
        from datetime import UTC, datetime

        times, temps, rains = [], [], []
        with open(path, newline="") as fh:
            for row in csv.DictReader(fh):
                times.append(datetime.fromisoformat(row["time"]).replace(tzinfo=UTC).timestamp())
                temps.append(float(row[temperature]))
                rains.append(float(row[precipitation]) * precipitation_scale)
        years = int((times[-1] - times[0]) // (365 * 86400)) if times else 0
        if years < 1 or any(b - a != 3600 for a, b in zip(times, times[1:], strict=False)):
            raise ValueError(f"{path}: need a gap-free hourly record of at least a year")
        self.start = times[0]
        self.hours = years * 365 * 24  # length of the loop
        self.temps = temps[: self.hours + 1]
        self.cumulative = [0.0]  # mm fallen from the first stamp to each stamp
        for r in rains[1 : self.hours + 1]:
            self.cumulative.append(self.cumulative[-1] + r)
        self.temperature = temps[0]
        self.precipitation = 0.0

    def _fallen(self, x: float) -> float:
        """Precipitation since the first stamp, mm, at `x` hours after it (any `x`, looped)."""
        loops, x = divmod(x, self.hours)
        k = int(x)
        f = x - k
        cum = self.cumulative
        return loops * cum[-1] + cum[k] + f * (cum[k + 1] - cum[k])

    def step(self, ts: float, dt: float) -> tuple[float, float]:
        """Air temperature at `ts` and mean precipitation over the step that ends there (mm/h)."""
        x = (ts - self.start) / 3600
        k_x = x % self.hours
        k = int(k_x)
        self.temperature = self.temps[k] + (k_x - k) * (self.temps[k + 1] - self.temps[k])
        hours = max(dt, 1.0) / 3600
        self.precipitation = max(0.0, self._fallen(x) - self._fallen(x - hours)) / hours
        return self.temperature, self.precipitation

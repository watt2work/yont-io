"""Farm-mean wind at hub height of an onshore wind farm.

The speed is a monthly mean times a mean-one Weibull variable whose shape changes by month,
driven by two Gaussian persistence processes (weather systems over ~2 days, shorter spells
over hours), times a day cycle that changes by season. The direction wanders slowly around one
prevailing direction. Constants and their fit: plants/res/calibration.py.
"""

import math
import random
from datetime import datetime, timedelta

from ..core.noise import AR1
from . import calibration as c

_MID_MONTH_DAYS = [15.5 + 30.44 * m for m in range(12)]
_SEASON_CENTRES = (("DJF", 15.0), ("MAM", 105.0), ("JJA", 196.0), ("SON", 288.0))


def _day_of_year(at: datetime) -> float:
    return at.timetuple().tm_yday - 1 + (at.hour + at.minute / 60) / 24


def monthly(at: datetime, table) -> float:
    """Linear interpolation of a 12-month table between mid-months."""
    day = _day_of_year(at)
    if day < _MID_MONTH_DAYS[0]:
        day += 365.25  # early January sits between mid-December and mid-January
    for k in range(12):
        lo = _MID_MONTH_DAYS[k]
        hi = _MID_MONTH_DAYS[k + 1] if k < 11 else _MID_MONTH_DAYS[0] + 365.25
        if lo <= day < hi:
            t = (day - lo) / (hi - lo)
            return table[k] + t * (table[(k + 1) % 12] - table[k])
    raise AssertionError("day of year outside the seasonal table")


def day_factor(at: datetime) -> float:
    """Wind factor for the local hour, interpolated between hours and between seasons."""
    local = at + timedelta(hours=c.LOCAL_UTC_OFFSET_HOURS)
    hour = local.hour + local.minute / 60

    def by_hour(table) -> float:
        h0 = int(hour) % 24
        t = hour - int(hour)
        return table[h0] + t * (table[(h0 + 1) % 24] - table[h0])

    day = _day_of_year(at)
    if day < _SEASON_CENTRES[0][1]:
        day += 365.25
    for k, (name, lo) in enumerate(_SEASON_CENTRES):
        nxt, hi = _SEASON_CENTRES[(k + 1) % 4]
        if k == 3:
            hi += 365.25
        if lo <= day < hi:
            t = (day - lo) / (hi - lo)
            a, b = by_hour(c.WIND_DAY_FACTOR[name]), by_hour(c.WIND_DAY_FACTOR[nxt])
            return a + t * (b - a)
    raise AssertionError("day of year outside the season table")


def _phi(tau_minutes: float) -> float:
    return math.exp(-10.0 / tau_minutes)


class SiteWind:
    """Farm-mean wind speed (m/s) and direction (°). Deterministic for a given generator."""

    def __init__(self, rng: random.Random, scale: float = 1.0):
        self.scale = scale
        self.slow = AR1(rng, 1.0, _phi(c.WIND_SLOW_TAU_MIN))
        self.fast = AR1(rng, 1.0, _phi(c.WIND_FAST_TAU_MIN))
        self.direction = AR1(rng, 1.0, _phi(c.DIRECTION_TAU_MIN))

    def climate(self, at: datetime) -> float:
        """Mean wind for the time of year and day, without weather."""
        return self.scale * monthly(at, c.WIND_MONTHLY_MEAN) * day_factor(at)

    def step(self, at: datetime, dt: float) -> tuple[float, float]:
        w = c.WIND_SLOW_WEIGHT
        z = math.sqrt(w) * self.slow.step(dt) + math.sqrt(1 - w) * self.fast.step(dt)
        u = min(1 - 1e-9, max(1e-9, 0.5 * (1 + math.erf(z / math.sqrt(2)))))
        k = monthly(at, c.WIND_MONTHLY_WEIBULL_K)
        x = (-math.log(1 - u)) ** (1 / k) / math.gamma(1 + 1 / k)  # Weibull with mean 1
        direction = (c.DIRECTION_MEAN_DEG + c.DIRECTION_SIGMA_DEG * self.direction.step(dt)) % 360
        return self.climate(at) * x, direction

"""Ambient air temperature: season, day/night swing and slow weather noise."""

import math
import random
from datetime import datetime

from .noise import AR1


class Ambient:
    """Air temperature in °C.

    Defaults reproduce the monthly means of the ABB reference unit's air sensor (2015):
    April 18.1, July 28.2, September 18.6, October 16.4, November 12.7 °C, with a median daily
    swing of 2.8 °C. The narrow swing suggests a sensor inside the powerhouse; a site with an
    outdoor sensor needs its own values.
    """

    def __init__(
        self,
        rng: random.Random,
        annual_mean: float = 17.5,
        seasonal_amplitude: float = 9.5,
        warmest_day: int = 200,
        daily_swing: float = 2.8,
        weather_sigma: float = 1.5,
    ):
        self.annual_mean = annual_mean
        self.seasonal_amplitude = seasonal_amplitude
        self.warmest_day = warmest_day
        self.daily_swing = daily_swing
        self.weather = AR1(rng, weather_sigma, phi_ref=0.97, ref_seconds=3600)

    def expected(self, at: datetime) -> float:
        """Climatological value without weather noise."""
        day = at.timetuple().tm_yday + (at.hour + at.minute / 60) / 24
        season = self.seasonal_amplitude * math.cos(2 * math.pi * (day - self.warmest_day) / 365.25)
        hour = at.hour + at.minute / 60
        diurnal = self.daily_swing / 2 * math.cos(2 * math.pi * (hour - 15) / 24)
        return self.annual_mean + season + diurnal

    def step(self, at: datetime, dt: float) -> float:
        return self.expected(at) + self.weather.step(dt)

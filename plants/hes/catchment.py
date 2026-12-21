"""Catchment above the weir: snow, soil and runoff by elevation band (an HBV-type model).

Each band takes the reference weather moved to its own height (seasonal temperature lapse rate,
more precipitation higher up). Precipitation falls as snow below a threshold temperature,
the snowpack melts by degree-days, more under the midday sun, and holds some liquid water, and what leaves the pack wets
the soil. Wet soil passes more water on; dry soil keeps it and loses it to evaporation. The
water passed on feeds a fast upper store (storm runoff and interflow) and a slow lower store
(groundwater), and the outflow is routed through two linear reservoirs to the weir.

So the river answers the weather the way a mountain river does: rain on snow, a warm spell
in May, a dry autumn, the evening peak of the melt season. Constants:
plants/hes/calibration.py ("Weather and catchment").
"""

import math

from ..core.weather import monthly
from . import calibration as c


def _saturation_vapour_density(temp: float) -> float:
    """g/m³, for the Hamon evaporation formula."""
    es = 6.108 * math.exp(17.27 * temp / (temp + 237.3))  # hPa
    return 216.7 * es / (temp + 273.3)


def daylight_fraction(day: float, latitude: float) -> float:
    """Day length / 12 h for a 0-based day of year."""
    decl = 0.409 * math.sin(2 * math.pi * (day + 1) / 365 - 1.39)
    x = -math.tan(math.radians(latitude)) * math.tan(decl)
    return 2 * math.acos(min(1.0, max(-1.0, x))) / math.pi


class Catchment:
    """Water stores in mm over the catchment area; flow out in m³/s."""

    def __init__(self, scale: float = 1.0, params=c):
        k = self.k = params  # calibration constants (a module or namespace)
        self.scale = scale
        self.bands = tuple(zip(k.BAND_ELEVATIONS, k.BAND_AREAS, strict=True))  # (elevation m, area)
        mean_z = sum(z * a for z, a in self.bands)
        self.height = [(z - k.WEATHER_ELEVATION) / 1000 for z, _ in self.bands]  # km above the weir
        self.lapse_rate = monthly(0.0, k.LAPSE_RATE)  # °C per km, this season
        self.precip_factor = [1 + k.PRECIP_GRADIENT * (z - mean_z) / 1000 for z, _ in self.bands]
        self.snow = [0.0] * len(self.bands)
        self.liquid = [0.0] * len(self.bands)
        self.soil = [0.7 * k.SOIL_FIELD_CAPACITY] * len(self.bands)
        self.upper = 0.0
        self.lower = k.LOWER_ZONE_START
        self.route = [0.0, 0.0]  # mm stored in the two routing reservoirs
        self.melt_share = 0.0  # meltwater fraction of the water reaching the soil, smoothed
        self.flow = 0.0  # m³/s at the weir

    def step(self, day: float, local_hour: float, temp: float, rain: float, dt: float) -> float:
        """Advance by `dt` seconds with reference temperature `temp` (°C) and precipitation
        `rain` (mm/h). Returns the river flow at the weir in m³/s."""
        k = self.k
        h = dt / 3600
        lapse = self.lapse_rate = monthly(day, k.LAPSE_RATE)
        height = self.height
        cfmax = (k.MELT_FACTOR_WINTER + (k.MELT_FACTOR_SUMMER - k.MELT_FACTOR_WINTER) * _season(day)) / 24
        tt, tti = k.SNOW_THRESHOLD, k.SNOW_THRESHOLD_RANGE
        sun = math.pi * max(0.0, math.cos(2 * math.pi * (local_hour - 13.0) / 24))  # mean 1 over a day
        cfmax *= 1.0 - k.MELT_SUN_SHARE + k.MELT_SUN_SHARE * sun  # the sun melts by day
        pet_scale = k.HAMON_COEFFICIENT * 0.1651 * daylight_fraction(day, k.LATITUDE) * sun / 24 * h
        recharge = melt_total = input_total = direct = 0.0
        snow, liquid, soil = self.snow, self.liquid, self.soil
        for b, (_, area) in enumerate(self.bands):
            t = temp - lapse * height[b]
            p = rain * self.precip_factor[b] * h
            snow_frac = min(1.0, max(0.0, (tt + 0.5 * tti - t) / tti))
            snow[b] += p * snow_frac * k.SNOWFALL_CORRECTION
            water = p * (1 - snow_frac)
            if t > tt:
                melt = min(snow[b], cfmax * (t - tt) * h)
                snow[b] -= melt
                liquid[b] += melt
                melt_total += melt * area
            elif liquid[b] > 0:
                frozen = min(liquid[b], k.REFREEZE * cfmax * (tt - t) * h)
                liquid[b] -= frozen
                snow[b] += frozen
            liquid[b] += water
            release = liquid[b] - k.SNOW_WATER_HOLDING * snow[b]
            if release > 0:
                liquid[b] -= release
            else:
                release = 0.0
            input_total += release * area
            if release > 0 and snow[b] > 1.0:
                # Water leaving a pack on frozen, saturated ground runs off over it.
                runoff = k.MELT_DIRECT_SHARE * release
                direct += runoff * area
                release -= runoff
            # Soil: wetter soil passes a larger share of the input on.
            sm = soil[b]
            passed = release * (sm / k.SOIL_FIELD_CAPACITY) ** k.SOIL_BETA if release > 0 else 0.0
            sm += release - passed
            if sm > k.SOIL_FIELD_CAPACITY:
                passed += sm - k.SOIL_FIELD_CAPACITY
                sm = k.SOIL_FIELD_CAPACITY
            if pet_scale > 0 and snow[b] < 1.0:
                pet = pet_scale * _saturation_vapour_density(t) if t > 0 else 0.0
                sm -= min(sm, pet * min(1.0, sm / (k.SOIL_ET_LIMIT * k.SOIL_FIELD_CAPACITY)))
            soil[b] = sm
            recharge += passed * area
        # Snow above the cap slides or blows down a band.
        for b in range(len(self.bands) - 1, 0, -1):
            if snow[b] > k.SNOW_CAP:
                moved = (snow[b] - k.SNOW_CAP) * self.bands[b][1]
                snow[b] = k.SNOW_CAP
                snow[b - 1] += moved / self.bands[b - 1][1]

        # Response: upper store (quick flow above a threshold, interflow), lower store (base).
        self.upper += recharge
        perc = min(self.upper, k.PERCOLATION * h)
        self.upper -= perc
        self.lower += perc
        quick = max(0.0, self.upper - k.UPPER_THRESHOLD) * (1 - math.exp(-k.K_QUICK * h))
        self.upper -= quick
        inter = self.upper * (1 - math.exp(-k.K_INTER * h))
        self.upper -= inter
        base = self.lower * (1 - math.exp(-k.K_BASE * h))
        self.lower -= base
        # Routing: two linear reservoirs in series.
        decay = math.exp(-h / k.ROUTING_HOURS)
        r0, r1 = self.route
        out0 = (r0 + direct + quick + inter + base) * (1 - decay)
        r0 = r0 + direct + quick + inter + base - out0
        out1 = (r1 + out0) * (1 - decay)
        self.route = [r0, r1 + out0 - out1]
        if input_total > 0:
            share = melt_total / input_total
            self.melt_share += (share - self.melt_share) * (1 - math.exp(-h / 24))
        else:
            self.melt_share *= math.exp(-h / 24)
        self.flow = self.scale * out1 / h * k.CATCHMENT_AREA_KM2 / 3.6
        return self.flow

    @property
    def snow_water_equivalent(self) -> float:
        """Catchment-mean snow water equivalent, mm."""
        return sum(s * a for s, (_, a) in zip(self.snow, self.bands, strict=True))


def _season(day: float) -> float:
    """0 in late December, 1 in late June: sun-driven part of the melt factor."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * (day - 172 + 182.6) / 365.25)

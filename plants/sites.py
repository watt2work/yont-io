"""Site presets of every plant type, and their demonstration scenarios."""

from datetime import datetime, timedelta

from .core import DataGap, Degradation, StuckSensor
from .hes import PRESETS as HES_PRESETS
from .hes import HesPlant
from .jes import PRESETS as JES_PRESETS
from .jes import JesPlant
from .res import PRESETS as RES_PRESETS
from .res import ResPlant

PLANT_TYPES = {
    "hes": (HesPlant, sorted(HES_PRESETS)),
    "res": (ResPlant, sorted(RES_PRESETS)),
    "jes": (JesPlant, sorted(JES_PRESETS)),
}
SITES = sorted([*HES_PRESETS, *RES_PRESETS, *JES_PRESETS])


def plant_type(site: str) -> str:
    return next(kind for kind, (_, sites) in PLANT_TYPES.items() if site in sites)


def make_plant(site: str, start: datetime, seed: int = 0):
    cls, _ = PLANT_TYPES[plant_type(site)]
    return cls.preset(site, start, seed)


def demo_scenarios(start: datetime, end: datetime, site: str = "hes-a"):
    """A small, readable mix per plant: one developing fault, one frozen channel, one site gap."""
    day, hour = timedelta(days=1), timedelta(hours=1)
    if plant_type(site) == "res":
        candidates = [
            # Gearbox wear: oil about two residuals warmer, drivetrain vibration up ~1.5 residuals.
            Degradation(
                "wtg-2",
                start + 3 * day,
                ramp=2 * day,
                effects={"gearbox_oil_temperature": 6.0, "drivetrain_acceleration": 40.0},
                hold=12 * hour,
            ),
            # Iced or failed anemometer: wind speed freezes while power keeps moving.
            StuckSensor("wtg-4", "wind_speed", start + 1.5 * day, 6 * hour),
            DataGap(start + 5 * day, 2 * hour),
        ]
    elif plant_type(site) == "jes":
        candidates = [
            # Fouled air-cooled condenser section: condensing pressure ~8 kPa up at the same air
            # (~one normal residual); the physics version is JesPlant.acc_fouling.
            Degradation(
                "condenser-1",
                start + 3 * day,
                ramp=2 * day,
                effects={"condensing_pressure": 8.0, "condensate_temperature": 2.0},
                hold=12 * hour,
            ),
            # Frozen instrument (the Paisley operator log has frozen instruments at an injection
            # well): the reinjection temperature stops moving.
            StuckSensor("brine-1", "reinjection_temperature", start + 1.5 * day, 6 * hour),
            DataGap(start + 5 * day, 2 * hour),
        ]
    else:
        candidates = [
            Degradation(
                "generator-1",
                start + 3 * day,
                ramp=2 * day,
                effects={"bearing_temperature": 3.0, "bearing_vibration": 0.6},
                hold=12 * hour,
            ),
            StuckSensor("generator-2", "bearing_vibration", start + 1.5 * day, 4 * hour),
            DataGap(start + 5 * day, 2 * hour),
        ]
    return [s for s in candidates if s.start < end]

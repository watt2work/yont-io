"""Geothermal plant (JES) simulator: a binary ORC plant with air-cooled condensers, calibrated
on a real reference plant."""

from .model import PRESETS, JesPlant, PlantSpec

__all__ = ["PRESETS", "JesPlant", "PlantSpec"]

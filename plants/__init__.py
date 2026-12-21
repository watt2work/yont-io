"""Synthetic plant simulators that feed yont.io with realistic, reproducible telemetry.

`plants.core` holds what every plant type shares: time steps, correlated noise, ambient
weather, fault scenarios with ground-truth labels and the yont.io telemetry message shape.
Plant types (`plants.hes`, later `plants.res`) only describe their own physics.
"""

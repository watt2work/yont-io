"""Independent replay sequence for the anonymous hydro stream exercises."""

import hashlib
import math
from datetime import UTC, datetime
from random import Random

from .hydro_stream_model_c16 import critical_soe_mask
from .hydro_stream_model_catalog import CRITICAL_SOE_MASK_SIGNAL, EXISTING, EXTRA

CADENCE_SECONDS = 5
WINDOW_SAMPLES = 8
GENERATOR_VERSION = 'hydro-stream-replay-v1'
_CASES = tuple(f'C{i:02}' for i in range(1, 18))


def as_utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError('A timestamp with an explicit timezone is required')
    return value.astimezone(UTC)


def _base_channels(rng, group_rng, phase, regime, fault, amplitude):
    load = (0.563, 0.675, 0.783)[regime] + group_rng.uniform(-0.052, 0.052) + rng.gauss(0, 0.006)
    wave = math.asin(max(-1.0, min(1.0, (load - 0.67) / 0.15)))
    if group_rng.random() < 0.5:
        wave = math.pi - wave
    level = 412 + 1.05 * math.sin(wave - 1.0) + 0.06 * math.sin(phase / 7)
    design_flow = 60 / (0.008825985 * 90)
    spill = design_flow * max(0, level - 412.65)**1.5

    def hydraulic_heads(discharge):
        tail = 320 + 0.9 * ((discharge + spill) / design_flow)**1.35
        return tail, level - tail - 1.7 * (discharge / design_flow)**2

    low, high = 0.0, design_flow * 1.1
    for _ in range(16):
        flow = (low + high) / 2
        if 0.008825985 * flow * hydraulic_heads(flow)[1] < 60 * load:
            low = flow
        else:
            high = flow
    flow = (low + high) / 2
    tailwater, head = hydraulic_heads(flow)
    gate = 100 * flow / (design_flow * math.sqrt((level - 320) / 92))
    if fault == 'C12':
        factor = 1 - 0.41 * amplitude
        flow, gate = flow * factor, gate * factor
        tailwater, head = hydraulic_heads(flow)
        tailwater -= 0.85 * amplitude
        head += 0.85 * amplitude
        load = 0.008825985 * flow * head / 60
    power = 60 * load * (1 + rng.gauss(0, 0.006))
    if fault == 'C11':
        power *= 1 - 0.095 * amplitude
    return {
        'active_power': power, 'net_head': head, 'turbine_flow': flow, 'guide_vane_position': gate,
        'headwater_level': level, 'tailwater_level': tailwater, 'spillway_flow': spill,
        'penstock_pressure': 0.0980665 * head + rng.gauss(0, 0.03),
        'bearing_temperature': 41 + 24 * load + group_rng.uniform(-1.2, 1.2) + rng.gauss(0, 0.3),
    }


def sample_values(seed, step, regime, fault=None, amplitude=0.0, existing=None, *, include_critical_soe=False):
    """Build one aligned raw frame from a sequence seed; perturb only the intervened equipment."""
    rng = Random(seed * 1009 + step)
    group_rng = Random(seed)
    values = _base_channels(rng, group_rng, step, regime, fault, amplitude)
    if existing is not None:
        values.update({tag: value for tag, value in existing.items() if tag in EXISTING})
    load = values['active_power'] / 60.0
    bearing = values['bearing_temperature']
    temp_offset = group_rng.uniform(-1.1, 1.1)
    flow_offset = group_rng.uniform(-0.5, 0.5)
    q_reactive = 5.5 + 5 * load + group_rng.uniform(-1.6, 1.6) + rng.gauss(0, 0.35)
    terminal_voltage = 10.5 + rng.gauss(0, 0.025)
    cold_air = 25 + temp_offset + 9 * load + rng.gauss(0, 0.30)
    stator_mean = cold_air + 22 + 31 * load + rng.gauss(0, 0.35)
    pressure_phase = (step + seed) % 6
    pit_phase = (step + seed) % 7
    quality_reference = 100 + 0.8 * (step % 19) + 2.0 * math.sin(step / 4)
    values.update({
        'hm_pad_a_temperature': bearing + 1.2 + rng.gauss(0, 0.35),
        'hm_pad_b_temperature': bearing + rng.gauss(0, 0.35),
        'hm_pad_c_temperature': bearing - 0.7 + rng.gauss(0, 0.35),
        'hm_bearing_coolant_flow': 8 + 3 * load + flow_offset + rng.gauss(0, 0.16),
        'hm_backwash_active': float((step + seed) % 27 == 0),
        'hm_cooling_pump_active': 1.0,
        'hm_cooling_header_flow': 22 + 6 * load + flow_offset + rng.gauss(0, 0.40),
        'hm_cooler_hot_air_temperature': cold_air + 10 + 7 * load + rng.gauss(0, 0.35),
        'hm_cooler_cold_air_temperature': cold_air,
        'hm_cooler_outlet_water_temperature': 24 + temp_offset + 6 * load + rng.gauss(0, 0.35),
        'hm_cooler_water_flow': 14 + 4 * load + flow_offset + rng.gauss(0, 0.35),
        'hm_reactive_power': q_reactive,
        'hm_stator_rtd_a': stator_mean + 1.2 + rng.gauss(0, 0.5),
        'hm_stator_rtd_b': stator_mean + 0.4 + rng.gauss(0, 0.5),
        'hm_stator_rtd_c': stator_mean - 0.4 + rng.gauss(0, 0.5),
        'hm_stator_rtd_d': stator_mean - 0.7 + rng.gauss(0, 0.5),
        'hm_excitation_current': 160 + 5.3 * values['active_power'] + 2.8 * q_reactive + rng.gauss(0, 3.0),
        'hm_excitation_voltage': 47 + 18 * load + temp_offset + rng.gauss(0, 0.6),
        'hm_terminal_voltage': terminal_voltage,
        'hm_governor_accumulator_pressure': 115 - 0.72 * pressure_phase + 2.3 * load + rng.gauss(0, 0.20),
        'hm_governor_pump_active': float(pressure_phase in (0, 1)),
        'hm_governor_oil_temperature': 36 + 11 * load + temp_offset + rng.gauss(0, 0.25),
        'hm_governor_coolant_flow': 3.5 + 1.2 * load + flow_offset / 2 + rng.gauss(0, 0.14),
        'hm_governor_cooling_active': 1.0,
        'hm_inlet_valve_position': max(0.0, 100.0 - abs(rng.gauss(0, 0.24))),
        'hm_inlet_valve_open_time': 24 + 2 * load + group_rng.uniform(-1.8, 1.8) + rng.gauss(0, 0.45),
        'hm_inlet_valve_close_time': 19 + 3 * load + group_rng.uniform(-1.4, 1.4) + rng.gauss(0, 0.4),
        'hm_inlet_valve_completed': float(10 <= step % 24 <= 17),
        'hm_sequence_step_elapsed': 14 + 3 * (seed % 2) + temp_offset + rng.gauss(0, 0.5),
        'hm_sequence_elapsed': 55 + 6 * (seed % 2) + temp_offset + rng.gauss(0, 0.75),
        'hm_sequence_completed': float(10 <= step % 24 <= 17),
        'hm_sequence_direction': float(1 + seed % 2),
        'hm_rack_head_difference': 0.000085 * values['turbine_flow']**2 + rng.gauss(0, 0.018),
        'hm_shaft_displacement_x': 24 + 16 * load + temp_offset + rng.gauss(0, 1.5),
        'hm_shaft_displacement_y': 21 + 14 * load + temp_offset + rng.gauss(0, 1.5),
        'hm_shaft_speed': 250 + rng.gauss(0, 0.35),
        'hm_drain_pit_level': 228 + 4 * pit_phase + 10 * load + 3.0 * temp_offset + rng.gauss(0, 0.8),
        'hm_drain_pump_active': float(pit_phase in (0, 1)),
        'hm_seal_water_supply_flow': 7.3 + 1.4 * load + flow_offset / 2 + rng.gauss(0, 0.15),
        'hm_seal_prefilter_drain_active': float((step + seed) % 23 == 0),
        'hm_soe_trip_present': float(15 <= step % 24 <= 17),
        'hm_soe_first_offset': 28 + rng.gauss(0, 18),
        'hm_soe_second_offset': 80 + rng.gauss(0, 14),
        'hm_soe_clock_uncertainty': 14 + rng.random() * 9,
        'hm_soe_coverage': 0.94 + 0.06 * rng.random(),
        'hm_quality_test_channel': quality_reference + rng.gauss(0, 0.15),
        'hm_quality_expected_channel': quality_reference,
        'hm_quality_unit_match': 1.0,
        'hm_quality_mapping_match': 1.0,
        'hm_quality_activity_expected': 1.0,
    })
    shifts = {
        'C01': {'hm_pad_a_temperature': 7.5, 'hm_pad_b_temperature': 1.6, 'hm_bearing_coolant_flow': -2.0},
        'C02': {'hm_cooling_header_flow': -5.5, 'bearing_temperature': 3.5},
        'C03': {'hm_cooler_hot_air_temperature': 4.8, 'hm_cooler_outlet_water_temperature': 2.9,
                'hm_cooler_water_flow': -1.1},
        'C04': {'hm_stator_rtd_a': 7.4, 'hm_stator_rtd_b': 5.8, 'hm_stator_rtd_c': 1.7},
        'C05': {'hm_excitation_current': 53, 'hm_excitation_voltage': 5.6},
        'C06': {'hm_governor_accumulator_pressure': -4.8 - 0.8 * pressure_phase},
        'C07': {'hm_governor_oil_temperature': 5.9 + 0.24 * (step % 8), 'hm_governor_coolant_flow': -1.2},
        'C08': {'hm_inlet_valve_open_time': 7.0, 'hm_inlet_valve_close_time': 4.0, 'hm_inlet_valve_position': -2.1},
        'C09': {'hm_sequence_step_elapsed': 8.8, 'hm_sequence_elapsed': 12.0},
        'C10': {'hm_rack_head_difference': 0.17 + 0.008 * (step % 8)},
        'C13': {'hm_shaft_displacement_x': 13.0, 'hm_shaft_displacement_y': 8.0},
        'C14': {'hm_drain_pit_level': 35 + 2.8 * pit_phase},
        'C15': {'hm_seal_water_supply_flow': -2.0},
    }
    for tag, delta in shifts.get(fault, {}).items():
        if existing is None or tag not in EXISTING:
            values[tag] += amplitude * delta
    if fault == 'C02' and amplitude >= 0.42:
        values['hm_backwash_active'] = float((step + seed) % 4 < 2)
    if fault == 'C06' and amplitude >= 0.42:
        values['hm_governor_pump_active'] = float(pressure_phase < 4)
    if fault == 'C14' and amplitude >= 0.42:
        values['hm_drain_pump_active'] = float(pit_phase < 4)
    if fault == 'C15' and amplitude >= 0.42:
        values['hm_seal_prefilter_drain_active'] = float((step + seed) % 5 < 2)
    if fault == 'C16':
        values['hm_soe_first_offset'] = -170 * amplitude + rng.gauss(0, 13)
        values['hm_soe_second_offset'] = values['hm_soe_first_offset'] + 120 * amplitude
        values['hm_soe_coverage'] = min(1.0, 0.82 + 0.13 * amplitude)
    if fault == 'C17':
        fault_type = seed % 5
        if fault_type == 0:
            values['hm_quality_unit_match'] = 0.0
        elif fault_type == 1:
            values['hm_quality_mapping_match'] = 0.0
        elif fault_type == 2:
            values['hm_quality_test_channel'] *= 1 + 2.4 * amplitude
        elif fault_type == 3:
            values['hm_quality_test_channel'] = 106
        elif (amplitude < 0.42 and (step + seed) % 8 == 0) or (amplitude >= 0.42 and (step + seed) % 4 < 2):
            values.pop('hm_quality_test_channel')
    if include_critical_soe:
        values[CRITICAL_SOE_MASK_SIGNAL] = critical_soe_mask(seed, step // 24) if values['hm_soe_trip_present'] else 0
    return {tag: round(value, 6) for tag, value in values.items()}


def synthetic_readings(at, *, site_key='reference', cadence_seconds=CADENCE_SECONDS, existing=None):
    """Emit a deterministic independent synthetic frame, with installed inputs optionally supplied."""
    timestamp = as_utc(at)
    if type(cadence_seconds) is not int or not 1 <= cadence_seconds <= 300:
        raise ValueError('Synthetic stream cadence must be a whole number of seconds from 1 to 300')
    step_index = int(timestamp.timestamp()) // cadence_seconds
    group, step = divmod(step_index, 24)
    site_seed = int.from_bytes(hashlib.sha256(str(site_key).encode()).digest()[:4], 'big')
    seed = group * 5303 + site_seed
    fault = _CASES[(group // 2 + site_seed) % len(_CASES)] if group % 2 else None
    values = sample_values(seed, step, (group + site_seed) % 3, fault, 0.9 + 0.08 * (seed % 4), existing,
                           include_critical_soe=True)
    if existing is not None:
        values.update({tag: value for tag, value in existing.items() if tag in EXISTING})
    iso = timestamp.isoformat()
    rows = []
    for tag, value in values.items():
        source = 'existing-hydro' if tag in EXISTING else 'synthetic-hydro-extension'
        unit = (EXISTING.get(tag) or EXTRA[tag])[1]
        rows.append({'tag': tag, 'signal': tag, 'value': value, 'unit': unit, 'source': source,
                     'timestamp': iso, 'source_time': iso, 'quality': 'good'})
    return rows

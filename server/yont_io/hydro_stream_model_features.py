"""Window features computed from anonymous instrument values."""

import math
from statistics import fmean, median

from .hydro_stream_model_catalog import C16_LEGACY_CHANNELS, COMMON, FEATURES, case_channels


class NotApplicable(ValueError):
    pass


class InsufficientData(ValueError):
    pass


def _mean_off_change(values, pump):
    changes = [later - earlier for earlier, later, active, next_active
               in zip(values, values[1:], pump, pump[1:], strict=False) if active == next_active == 0]
    return fmean(changes) if changes else 0.0


def model_window(case_id, frames):
    if any(tag not in frame for frame in frames for tag in case_channels(case_id)):
        raise InsufficientData('required_channel_missing')
    signals = {tag: [frame[tag] for frame in frames] for tag in case_channels(case_id)}
    mean = {tag: fmean(series) for tag, series in signals.items()}
    context = tuple(mean[tag] for tag in COMMON)
    power, head, gate = context
    if power <= 2 or head <= 2 or gate <= 1:
        raise NotApplicable('outside_generating_envelope')

    if case_id == 'C01':
        pads = [mean[f'hm_pad_{pad}_temperature'] for pad in ('a', 'b', 'c')]
        values = max(pads) - median(pads), fmean(pads) - mean['bearing_temperature'], mean['hm_bearing_coolant_flow']
    elif case_id == 'C02':
        if mean['hm_cooling_pump_active'] < 0.5:
            raise NotApplicable('cooling_pump_inactive')
        values = mean['hm_backwash_active'], mean['hm_cooling_header_flow'], mean['bearing_temperature']
    elif case_id == 'C03':
        values = (mean['hm_cooler_hot_air_temperature'] - mean['hm_cooler_cold_air_temperature'],
                  mean['hm_cooler_outlet_water_temperature'], mean['hm_cooler_water_flow'], mean['hm_reactive_power'])
    elif case_id == 'C04':
        rtd = [mean[f'hm_stator_rtd_{position}'] for position in ('a', 'b', 'c', 'd')]
        adjacent_peak = max((left + right) / 2 for left, right in zip(rtd, rtd[1:], strict=False))
        values = max(rtd) - median(rtd), adjacent_peak - fmean(rtd), fmean(rtd) - mean['hm_cooler_cold_air_temperature']
    elif case_id == 'C05':
        apparent_mva = math.hypot(power, mean['hm_reactive_power'])
        values = (mean['hm_excitation_current'] / apparent_mva, mean['hm_excitation_voltage'],
                  mean['hm_terminal_voltage'])
    elif case_id == 'C06':
        pressure = signals['hm_governor_accumulator_pressure']
        pump = signals['hm_governor_pump_active']
        values = mean['hm_governor_accumulator_pressure'], mean['hm_governor_pump_active'], -_mean_off_change(pressure, pump)
    elif case_id == 'C07':
        if mean['hm_governor_cooling_active'] < 0.5:
            raise NotApplicable('governor_cooling_inactive')
        temperature = signals['hm_governor_oil_temperature']
        values = (mean['hm_governor_oil_temperature'], mean['hm_governor_coolant_flow'],
                  fmean(temperature[-3:]) - fmean(temperature[:3]))
    elif case_id == 'C08':
        if not signals['hm_inlet_valve_completed'][-1]:
            raise NotApplicable('completed_valve_cycle_unavailable')
        values = (mean['hm_inlet_valve_open_time'], mean['hm_inlet_valve_close_time'],
                  100 - max(mean['hm_inlet_valve_position'], 0.0))
    elif case_id == 'C09':
        if not signals['hm_sequence_completed'][-1] or signals['hm_sequence_direction'][-1] not in (1, 2):
            raise NotApplicable('completed_operating_sequence_unavailable')
        step, total = mean['hm_sequence_step_elapsed'], mean['hm_sequence_elapsed']
        if total <= 0:
            raise InsufficientData('sequence_duration_invalid')
        values = step, total, step / total
    elif case_id == 'C10':
        flow = mean['turbine_flow']
        if flow <= 8:
            raise NotApplicable('flow_below_rack_loss_envelope')
        rack = signals['hm_rack_head_difference']
        values = mean['hm_rack_head_difference'] / (flow * flow), fmean(rack[-3:]) - fmean(rack[:3]), mean['headwater_level']
    elif case_id == 'C11':
        flow = mean['turbine_flow']
        if flow <= 8:
            raise NotApplicable('flow_below_efficiency_envelope')
        hydraulic_power = 0.00980665 * flow * head
        conveyance_loss = 1.7 * (flow / 75.53)**2
        static_head = mean['headwater_level'] - mean['tailwater_level'] - conveyance_loss
        head_estimate = (static_head + mean['penstock_pressure'] / 0.0980665) / 2
        values = power / hydraulic_power, power - 0.90 * hydraulic_power, head - head_estimate
    elif case_id == 'C12':
        if min(signals['net_head']) <= 2:
            raise NotApplicable('head_below_exposure_envelope')
        # A demonstration operating map uses dimensionless unit flow above the upper rough-region boundary.
        margin = [flow * math.sqrt(90 / sample_head) / 76.5 - 0.47
                  for flow, sample_head in zip(signals['turbine_flow'], signals['net_head'], strict=True)]
        discharge = max(0, mean['turbine_flow'] + mean['spillway_flow'])
        minimum_tailwater = 320 + 0.9 * (discharge / 75.53)**1.35 - 0.12
        values = max(0, -min(margin)), fmean(item < 0 for item in margin), max(0, minimum_tailwater - mean['tailwater_level'])
    elif case_id == 'C13':
        if mean['hm_shaft_speed'] <= 50:
            raise NotApplicable('shaft_speed_below_displacement_envelope')
        x, y = mean['hm_shaft_displacement_x'], mean['hm_shaft_displacement_y']
        values = x, y, x - y
    elif case_id == 'C14':
        level, pump = signals['hm_drain_pit_level'], signals['hm_drain_pump_active']
        values = mean['hm_drain_pump_active'], _mean_off_change(level, pump), mean['hm_drain_pit_level']
    elif case_id == 'C15':
        values = mean['hm_seal_water_supply_flow'], min(signals['hm_seal_water_supply_flow']), mean['hm_seal_prefilter_drain_active']
    else:
        raise ValueError('Unrecognized hydro stream feature contract')
    if not all(math.isfinite(value) for value in values):
        raise InsufficientData('finite_feature_unavailable')
    return context, tuple(round(value, 8) for value in values)


def rule_window(case_id, frames):
    last = frames[-1]
    if case_id == 'C16':
        if any(tag not in last for tag in C16_LEGACY_CHANNELS):
            raise InsufficientData('required_soe_channel_missing')
        if not last['hm_soe_trip_present']:
            raise NotApplicable('trip_evidence_unavailable')
        first, second = last['hm_soe_first_offset'], last['hm_soe_second_offset']
        return {
            'candidate_lead_ms': -first, 'candidate_margin_ms': max(0, second - first),
            'clock_uncertainty_ms': last['hm_soe_clock_uncertainty'], 'evidence_coverage': last['hm_soe_coverage'],
        }

    test_tag = 'hm_quality_test_channel'
    if any(tag not in last for tag in case_channels(case_id) if tag != test_tag):
        raise InsufficientData('required_quality_context_missing')
    valid = [(i, frame[test_tag]) for i, frame in enumerate(frames) if test_tag in frame]
    expected_tag = 'hm_quality_expected_channel'
    ratios = [value / frames[i][expected_tag] for i, value in valid
              if value > 0 and frames[i].get(expected_tag, 0) > 0]
    largest_gap = max((right[0] - left[0] for left, right in zip(valid, valid[1:], strict=False)), default=1)
    if valid:
        largest_gap = max(largest_gap, valid[0][0] + 1, len(frames) - valid[-1][0])
    else:
        largest_gap = len(frames)
    unchanged = sum(abs(right[1] - left[1]) < 1e-6 for left, right in zip(valid, valid[1:], strict=False))
    return {
        'unit_match': last['hm_quality_unit_match'], 'mapping_match': last['hm_quality_mapping_match'],
        'scale_log10_error': math.log10(median(ratios)) if ratios else 0.0,
        'expected_activity': last['hm_quality_activity_expected'],
        'unchanged_ratio': unchanged / (len(valid) - 1) if len(valid) > 1 else 0.0,
        'missing_ratio': 1 - len(valid) / len(frames), 'max_gap_ratio': largest_gap,
    }


def feature_inventory(case_id):
    return [{'key': key, 'unit': unit} for key, unit in FEATURES.get(case_id, ())]

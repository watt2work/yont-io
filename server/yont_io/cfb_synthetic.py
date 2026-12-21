"""Deterministic anonymous CFB operation and archive replay observations."""

import math
from bisect import bisect_left
from random import Random

CADENCE_SECONDS = 15
CASES = tuple(f'TC-{number:02}' for number in range(1, 13))
GENERATOR_VERSION = 'cfb-physics-replay-v2'
WATER_CP = 4.22  # kJ/(kg K), illustrative compressed hot-water approximation
WATER_RHO = 940.0  # kg/m³, representative feedwater density at the modeled operating conditions
WATER_EXPANSION = 0.00075  # 1/K, local illustrative expansion coefficient
COOLING_CP = 4.18  # kJ/(kg K)
RATED_POWER = 235.0  # MW, anonymous generator design setting
BOILER_BLOWDOWN_FRACTION = 0.02  # Synthetic mass balance assumption
REPLAY_ORIGIN = 1_800_000_000
_EVENT_TIMES = ('cfb_fgd_alert_opened_at', 'cfb_fgd_alert_closed_at', 'cfb_circ_pump_shutdown_at',
                'cfb_operations_stop_at', 'cfb_qc_sample_timestamp')


def saturation_kpa(celsius):
    """Water saturation pressure in kPa over the generated condenser operating range."""
    return 0.133322368 * 10 ** (8.07131 - 1730.63 / (233.426 + celsius))


def cooling_state(ambient, power, wind, louver, deluge, mass_flow, surface):
    """Indirection through circulating water, with sensible heat rejection in dry bundles."""
    rejection_mw = 118 + 1.68 * power if power > 0 else 17.0
    conductance = 58 * surface * max(0.35, louver) * (1 - 0.022 * wind)
    approach = rejection_mw / conductance - 1.1 * deluge
    supply = ambient + max(2.5, approach)
    returned = supply + rejection_mw * 1000 / (COOLING_CP * mass_flow)
    return supply, returned, saturation_kpa(returned + 1.6)


def pump_hydraulic_kw(mass_flow, pressure_difference):
    return mass_flow * pressure_difference / WATER_RHO


def pump_enthalpy_rise(inlet_c, outlet_c, pressure_difference):
    """Local compressed-liquid dh approximation in kJ/kg."""
    thermal = WATER_CP * (outlet_c - inlet_c)
    pressure_term = pressure_difference * (1 - WATER_EXPANSION * (inlet_c + 273.15)) / WATER_RHO
    return thermal + pressure_term


def rebase_event_times(frame, episode_origin):
    """Place valid within-episode event records on the same clock as their samples."""
    for tag in _EVENT_TIMES:
        if frame[tag] is not None:
            frame[tag] += episode_origin - REPLAY_ORIGIN


def _alert_register(step, transition_rate):
    # A rising/falling edge updates the same cumulative source record.
    count = transition_rate * step + step // 13

    def observed_time(index):
        if index <= 0:
            return None
        slot = bisect_left(range(step + 1), index, key=lambda n: transition_rate * n + n // 13)
        following_edges = transition_rate * slot + slot // 13 - index
        return REPLAY_ORIGIN + slot * CADENCE_SECONDS - 1 - 2 * following_edges

    active = count % 2
    return count, active, observed_time(count - (not active)), observed_time(count - active)


def sample_values(seed, step, regime, case_id=None, strength=0.0, control='matched'):
    """Generate raw observations from common load, energy and flow balances."""
    base = Random(seed)
    noise = Random(seed * 5147 + step)
    stopped = control == 'stopped'
    load = (0.48, 0.69, 0.87)[regime] + base.uniform(-0.046, 0.046) + noise.gauss(0, 0.008)
    if control == 'low_load':
        load -= 0.08
    if control == 'ramp':
        load += 0.021 * (step % 8)
    power = 0.0 if stopped else RATED_POWER * load
    pump_trip = (case_id == 'TC-07' or control == 'mechanical_event') and step >= 6
    ambient = 13 + base.uniform(-5, 14) + noise.gauss(0, 0.16)
    wind = base.uniform(1.0, 9.0) + noise.gauss(0, 0.20)
    louver = 0.62 if control == 'louvers_restricted' else 0.93 + base.uniform(-0.035, 0.035)
    deluge = float(control == 'deluge' or ambient > 26)
    coolant_mass = 3250 + 2900 * load + noise.gauss(0, 42)
    if pump_trip:
        coolant_mass *= 1.0 - 0.12 * min(1, (step - 5) / 4)
    # Modest ordinary changes in available radiator banks and thermal condition complicate classification.
    surface = 0.99 - base.uniform(0, 0.038)
    if control == 'surface_change':
        surface -= 0.035
    if case_id == 'TC-02':
        surface -= 0.17 * strength
    hydraulic_surface = surface * (1 + base.uniform(-0.045, 0.045))
    if case_id == 'TC-01':
        hydraulic_surface *= 1 - 0.19 * strength
    supply, returned, cond = cooling_state(ambient, power, wind, louver, deluge, coolant_mass, hydraulic_surface)
    cond += noise.gauss(0, 0.07)
    boiler_flow = 95 + 213 * load + noise.gauss(0, 1.35)
    spray_flow = 4.3 + 9 * load + noise.gauss(0, 0.42)
    return_branch = 0.8 + max(0, 0.59 - load) * 99 + base.uniform(0, 4.4)
    if case_id == 'TC-03':
        return_branch += 33 * strength
    physical_feed_flow = boiler_flow + spray_flow + return_branch
    suction_pressure = 915 + 235 * load + noise.gauss(0, 14)
    pressure_rise = 13_100 + 2750 * load + noise.gauss(0, 120)
    suction_temp = 123 + 12 * load + noise.gauss(0, 0.16)
    mechanical_efficiency = 0.83 - 0.27 * (load - 0.70)**2 + base.uniform(-0.022, 0.022)
    if case_id == 'TC-04' and control != 'range_limit':
        mechanical_efficiency -= 0.095 * strength
    motor_efficiency = 0.945 + 0.022 * load + base.uniform(-0.006, 0.006)
    electric = pump_hydraulic_kw(physical_feed_flow, pressure_rise) / (mechanical_efficiency * motor_efficiency)
    delta_p_volume = pressure_rise / WATER_RHO
    isothermal_part = delta_p_volume * (1 - WATER_EXPANSION * (suction_temp + 273.15))
    discharge_temp = suction_temp + (delta_p_volume / mechanical_efficiency - isothermal_part) / WATER_CP
    meter_limit = 185 if control == 'range_limit' else 385
    slurry_density = 1085 + 145 * load + base.uniform(-35, 35) + noise.gauss(0, 3)
    slurry_level = 4.8 + 0.9 * load + base.uniform(-0.42, 0.42)
    rating = float((135, 155, 170)[seed % 3])
    current_fraction = 0.63 + 0.18 * load + (slurry_density - 1170) * 0.00055 + base.uniform(-0.032, 0.032)
    if case_id == 'TC-05':
        current_fraction += 0.23 * strength
    winding_temperature = ambient + 28 + current_fraction * 43 + noise.gauss(0, 0.70)
    vibration_de = 1.25 + 0.62 * load + noise.gauss(0, 0.09)
    vibration_nde = 1.10 + 0.63 * load + noise.gauss(0, 0.10)
    if case_id == 'TC-06':
        vibration_de += 0.62 * strength
    if control == 'mechanical_event':
        vibration_de += 1.45
        vibration_nde += 1.20
    rotor_speed = 3000 + noise.gauss(0, 1.8)
    stop_depth = 0.0
    stop_known = control in ('planned_stop', 'recorded_stop')
    if case_id == 'TC-10' or stop_known:
        stop_depth = 465 * strength if case_id == 'TC-10' else 600
        rotor_speed -= stop_depth * min(1.0, max(0, step - 6) / 5)
    unit_running = not stopped and rotor_speed >= 2850
    if stopped:
        rotor_speed = 0.0
    transition_rate = int(strength * 2.8 + 0.5) if case_id == 'TC-06' else 0
    archive_changes, alert_active, alert_opened, alert_closed = _alert_register(step, transition_rate)
    temp_ref = 56.0 + power * 0.035
    archive_review = float(control != 'archive_unavailable')
    # Keep the established core sensor noise stream independent of newly added instruments.
    noise.gauss(0, 0.05)
    instruments = Random(seed * 10343 + step)
    thrust_metal = 56 + 17 * load + 2.4 * math.sin(step / 3) + instruments.gauss(0, 0.33)
    generator_bearing = 50 + 15 * load + instruments.gauss(0, 0.28)
    generator_vibration = 0.8 + 0.58 * load + instruments.gauss(0, 0.08)
    if not unit_running:
        thrust_metal, generator_bearing = ambient + 8, ambient + 6
        generator_vibration = abs(instruments.gauss(0, 0.025))
    thermal_event = strength if case_id == 'TC-09' else float(control == 'archive_event')
    thrust_metal += 8.8 * thermal_event
    generator_bearing += 1.1 * thermal_event
    generator_vibration += 0.18 * thermal_event
    actual_load = power / RATED_POWER if unit_running else 0.0
    thrust_component = max(0.0, (thrust_metal - (56 + 17 * actual_load)) / 10)
    bearing_component = max(0.0, (generator_bearing - (50 + 15 * actual_load)) / 12)
    vibration_component = max(0.0, (generator_vibration - (0.8 + 0.58 * actual_load)) / 1.5)
    replay_variable = 1.05 + max(thrust_component, bearing_component, vibration_component)
    archive_release = 2 if case_id == 'TC-09' else 1
    # The suspect archive revision requires concurrence from a separate bearing family.
    archive_decision = (replay_variable >= 1.65 if archive_release == 1
                        else thrust_component >= 0.60 and max(bearing_component, vibration_component) >= 0.60)
    fan_vibration = 1.35 + 0.5 * load + noise.gauss(0, 0.07)
    if case_id == 'TC-11' or control == 'mechanical_event':
        fan_vibration += 1.7 * (strength if case_id == 'TC-11' else 1)
    qc_phase = seed % 5
    qc_fault = case_id == 'TC-12'
    qc_a = cond + noise.gauss(0, 0.025)
    if qc_fault and qc_phase == 2:
        qc_a += 0.82 * strength
    if qc_fault and qc_phase == 3:
        qc_a = 9.50
    result = {
        'cfb_active_power': power if unit_running else 0.0,
        'cfb_unit_running': int(unit_running), 'cfb_ambient_temperature': ambient, 'cfb_crosswind_speed': wind,
        'cfb_cooling_louver_open': louver, 'cfb_deluge_active': deluge,
        'cfb_cooling_water_flow': coolant_mass, 'cfb_cooling_supply_temp': supply + noise.gauss(0, 0.045),
        'cfb_cooling_return_temp': returned + noise.gauss(0, 0.045),
        'cfb_cond_pressure_abs': cond,
        'cfb_active_dry_surface': surface,
        'cfb_feed_pump_flow': 0.0 if stopped else min(physical_feed_flow + noise.gauss(0, 0.95), meter_limit),
        'cfb_feed_meter_range': meter_limit, 'cfb_boiler_feed_flow': 0.0 if stopped else boiler_flow,
        'cfb_spray_water_flow': 0.0 if stopped else spray_flow,
        'cfb_feed_suction_pressure': suction_pressure,
        'cfb_feed_discharge_pressure': suction_pressure if stopped else suction_pressure + pressure_rise + noise.gauss(0, 7),
        'cfb_feed_suction_temp': suction_temp,
        'cfb_feed_discharge_temp': suction_temp if stopped else discharge_temp + noise.gauss(0, 0.037),
        'cfb_feed_motor_power': 0.0 if stopped else electric * (1 + noise.gauss(0, 0.004)),
        'cfb_feed_motor_efficiency': motor_efficiency,
        'cfb_fgd_slurry_density': slurry_density, 'cfb_fgd_absorber_level': slurry_level,
        'cfb_fgd_motor_rating': rating,
        'cfb_fgd_motor_current': 0.0 if stopped else rating * (current_fraction + noise.gauss(0, 0.006)),
        'cfb_fgd_winding_temp': ambient + 3.0 if stopped else winding_temperature,
        'cfb_fgd_vibration_de': vibration_de, 'cfb_fgd_vibration_nde': vibration_nde,
        'cfb_archive_alert_changes': archive_changes,
        'cfb_circ_pump_trip_record': int(pump_trip), 'cfb_circ_temp_a_quality': int(case_id != 'TC-07'),
        'cfb_circ_temp_a': temp_ref + noise.gauss(0, 0.27) + (12 * strength if case_id == 'TC-07' else 10 * pump_trip),
        'cfb_circ_temp_b': temp_ref + noise.gauss(0, 0.29) + (10 if control == 'mechanical_event' else 0),
        'cfb_circ_temp_c': temp_ref + noise.gauss(0, 0.29) + (10 if control == 'mechanical_event' else 0),
        'cfb_archive_expected_binding': 1 + seed % 4,
        'cfb_archive_observed_binding': 1 + ((seed + (1 if case_id == 'TC-08' else 0)) % 4),
        'cfb_archive_review_available': archive_review, 'cfb_replay_variable': replay_variable,
        'cfb_replay_archive_alert': int(archive_decision and unit_running and archive_review),
        'cfb_rotor_speed': rotor_speed, 'cfb_historian_trip_alert': int(control == 'recorded_stop' and step >= 10),
        'cfb_planned_stop': int(control == 'planned_stop'),
        'cfb_fan_bearing_vibration': noise.uniform(0.0, 0.09) if stopped else fan_vibration,
        'cfb_fan_archived_alert': int(control == 'mechanical_event' and fan_vibration >= 2.45),
        'cfb_fan_sample_age': 120.0 if control == 'stale_fan_data' else 0.0,
        'cfb_qc_pressure_a': None if qc_fault and qc_phase == 4 and step % 3 == 0 else qc_a,
        'cfb_qc_pressure_b': cond + noise.gauss(0, 0.025), 'cfb_qc_pressure_c': cond + noise.gauss(0, 0.025),
        'cfb_qc_unit_match': int(not (qc_fault and qc_phase == 0)),
        'cfb_qc_scale_match': int(not (qc_fault and qc_phase == 1)),
        'cfb_episode_continuous': 1,
    }
    meter_clipped = result['cfb_feed_pump_flow'] >= meter_limit
    feed_speed = 5700 * math.sqrt(pressure_rise / 16_000) if not stopped else 0.0
    # The recirculation leg returns to the feed suction reservoir. The two flow instruments have separate noise.
    return_flow = max(0.0, return_branch + instruments.gauss(0, 0.18))
    suction_flow = physical_feed_flow + instruments.gauss(0, 0.38)
    # In the absence of a flowmeter, an illustrative pump/system-curve intersection gives a volume-flow estimate.
    # The estimate depends on head and slurry conditions, never on the target current or temperature.
    pump_head_zero = 34.0
    static_head = 10.5 + 0.68 * (slurry_level - 5)
    slurry_resistance = 4.4 * (slurry_density / 1170) ** 0.65
    slurry_flow = math.sqrt(max(0.0, pump_head_zero - static_head) / slurry_resistance)
    feed_balance = boiler_flow + spray_flow - BOILER_BLOWDOWN_FRACTION * boiler_flow
    storage = 4 * math.cos(step / 7) if control == 'ramp' else 0.0
    imbalance = control in ('steam_archive_imbalance', 'steam_archive_logged_imbalance')
    boiler_steam = feed_balance - storage - (28.0 if imbalance else 0.0) + instruments.gauss(0, 0.35)
    # Auxiliary steam and seal services consume a small share upstream of the turbine admission point.
    turbine_steam = 0.98 * boiler_steam - 1.8 if unit_running else 0.0
    operations_stop = not unit_running and not stopped and stop_depth > 0
    operations_kind = (1 if control == 'planned_stop' else 2) if operations_stop else 0
    operations_time = (REPLAY_ORIGIN + round(CADENCE_SECONDS * (6 + 5 * 150 / stop_depth))
                       if operations_stop else None)
    inspected_bank = 1 + seed % 4
    # A linked work record describes intentional availability loss; it is evidential context only.
    work_order_open = case_id == 'TC-02' or control == 'surface_change'
    archive_binding = int(result['cfb_archive_observed_binding'])
    # Expected and observed references are already normalized to the same canonical inventory.
    shared_approved = archive_binding == result['cfb_archive_expected_binding'] == 4
    drive_end_quality = 2 if (seed + step // 3) % 13 == 0 and step % 3 < 2 else 1
    qc_present = result['cfb_qc_pressure_a'] is not None
    qc_timestamp = REPLAY_ORIGIN + CADENCE_SECONDS * step
    if qc_fault and qc_phase == 3:
        # A held value can retain its old source timestamp even as the historian emits new rows.
        qc_timestamp = REPLAY_ORIGIN
    fan_running = unit_running and control != 'fan_idle'
    result.update({
        'cfb_steam_load': turbine_steam,
        'cfb_dry_cooling_bank': inspected_bank,
        'cfb_dry_cooling_work_order': 1 + seed % 997 if work_order_open else None,
        'cfb_dry_cooling_work_state': int(work_order_open),
        'cfb_feed_suction_flow': 0.0 if stopped else suction_flow,
        'cfb_feed_return_flow': 0.0 if stopped else return_flow,
        'cfb_feed_return_valve_position': 0.0 if stopped else min(1.0, return_branch / 53),
        'cfb_feed_pump_running': int(not stopped),
        'cfb_feed_flow_quality': 2 if meter_clipped else 1,
        'cfb_feed_pump_speed': feed_speed,
        'cfb_feed_flow_raw_current': 4 + 16 * result['cfb_feed_pump_flow'] / meter_limit,
        'cfb_feed_flow_range_state': int(meter_clipped),
        'cfb_fgd_pump_running': int(not stopped),
        'cfb_fgd_bearing_temp_de': ambient + 6 if stopped else ambient + 24 + 20 * load + 5 * vibration_de,
        'cfb_fgd_bearing_temp_nde': ambient + 5 if stopped else ambient + 22 + 18 * load + 4 * vibration_nde,
        'cfb_fgd_slurry_flow_estimate': 0.0 if stopped else slurry_flow,
        'cfb_fgd_alert_active': alert_active,
        'cfb_fgd_alert_opened_at': alert_opened,
        'cfb_fgd_alert_closed_at': alert_closed,
        'cfb_fgd_vibration_de_quality': drive_end_quality,
        'cfb_fgd_vibration_nde_quality': 1,
        'cfb_fgd_archive_binding': 1 + (seed % 5 == 0),
        'cfb_circ_pump_running': int(not stopped and not pump_trip),
        'cfb_circ_pump_shutdown_at': REPLAY_ORIGIN + 6 * CADENCE_SECONDS if pump_trip else None,
        'cfb_archive_asset_family': archive_binding,
        'cfb_archive_measurement_point': archive_binding,
        'cfb_archive_shared_sensor_approved': int(shared_approved),
        'cfb_archive_config_revision': 2 if case_id == 'TC-08' else 1,
        'cfb_thrust_metal_temp': thrust_metal,
        'cfb_generator_bearing_temp': generator_bearing,
        'cfb_generator_bearing_vibration': generator_vibration,
        'cfb_replay_archive_release': archive_release,
        'cfb_operations_stop_kind': operations_kind,
        'cfb_operations_stop_at': operations_time,
        'cfb_trip_status': int(operations_kind == 2),
        'cfb_trip_archive_coverage': int(seed % 11 != 0),
        'cfb_fan_running': int(fan_running),
        'cfb_fan_vibration_quality': 2 if control == 'stale_fan_data' else 1,
        'cfb_boiler_steam_flow': 0.0 if stopped else boiler_steam,
        'cfb_boiler_steam_archive_alert': int(control == 'steam_archive_logged_imbalance'),
        'cfb_qc_operating_state': 9 if control == 'qc_state_alias' else (2 if control == 'ramp' else int(unit_running)),
        'cfb_qc_sample_timestamp': qc_timestamp if qc_present else None,
        'cfb_qc_pressure_a_quality': 1 if qc_present else 0,
        'cfb_boiler_steam_balance_residual': 0.0 if stopped else feed_balance - boiler_steam,
    })
    if control == 'fan_idle':
        result['cfb_fan_bearing_vibration'] = 0.04
    return {key: round(value, 6) if value is not None else None for key, value in result.items()}


def synthetic_frame(tick):
    """Render one public trial frame at a Unix-second slot, without scenario labels."""
    if type(tick) is not int or tick < 0:
        raise ValueError('CFB synthetic frames require Unix seconds as a nonnegative integer')
    episode, step = divmod(tick // CADENCE_SECONDS, 48)
    cycle, slot = divmod(episode, 3 * len(CASES))
    case_index, phase = divmod(slot, 3)
    seed = 619903 + episode * 10709
    case_id = CASES[case_index] if phase == 1 else None
    regime = (case_index + cycle + phase) % 3
    control = 'matched'
    if case_id == 'TC-04':
        control = 'range_limit'
    elif case_id is None and (episode + cycle) % 19 == 0:
        control = 'stopped'
    elif phase != 1 and CASES[case_index] == 'TC-10':
        control = 'recorded_stop' if phase == 0 else 'planned_stop'
    elif phase == 2 and CASES[case_index] == 'TC-11':
        control = 'steam_archive_imbalance' if cycle % 2 else 'steam_archive_logged_imbalance'
    elif phase == 2 and CASES[case_index] == 'TC-12':
        control = 'qc_state_alias'
    values = sample_values(seed, step, regime, case_id, 0.86 + 0.12 * (seed % 4), control)
    rebase_event_times(values, episode * CADENCE_SECONDS * 48)
    # Independent staged episodes have a visible sample gap rather than a fictitious continuous ramp.
    if step < 3:
        values = dict.fromkeys(values)
        values['cfb_episode_continuous'] = 0
    return values

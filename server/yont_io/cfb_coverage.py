"""Trace the measurement roles on the anonymous thermal cards to synthetic historian tags."""

from .anomaly_library import cases_for

# Keys are the published English role names. The UI uses the corresponding localized
# source text. Sharing a role across cards preserves the same instrument identity.
ROLE_TAGS = {
    'Condenser absolute pressure': ('cond_pressure_abs',),
    'Outdoor temperature and wind': ('ambient_temperature', 'crosswind_speed'),
    'Turbine load': ('active_power',),
    'Cooling-water flow and temperature': ('cooling_water_flow', 'cooling_supply_temp', 'cooling_return_temp'),
    'Louver and auxiliary cooling state': ('cooling_louver_open', 'deluge_active'),
    'Available heat-transfer area': ('active_dry_surface',),
    'Work orders and section status': ('dry_cooling_bank', 'dry_cooling_work_order', 'dry_cooling_work_state'),
    'Condenser pressure': ('cond_pressure_abs',),
    'Steam load': ('steam_load',),
    'Pump suction flows': ('feed_suction_flow',),
    'Boiler feedwater flow': ('boiler_feed_flow',),
    'Spray branch flows': ('spray_water_flow',),
    'Pump state and motor power': ('feed_pump_running', 'feed_motor_power'),
    'Flowmeter range and data quality': ('feed_meter_range', 'feed_flow_quality'),
    'Raw flow transmitter and range status': ('feed_flow_raw_current', 'feed_flow_range_state', 'feed_meter_range'),
    'Suction and discharge pressure': ('feed_suction_pressure', 'feed_discharge_pressure'),
    'Suction and discharge temperature': ('feed_suction_temp', 'feed_discharge_temp'),
    'Motor electrical power': ('feed_motor_power',),
    'Pump speed and operating state': ('feed_pump_speed', 'feed_pump_running'),
    'Motor current and rated current': ('fgd_motor_current', 'fgd_motor_rating'),
    'Winding and bearing temperature': ('fgd_winding_temp', 'fgd_bearing_temp_de', 'fgd_bearing_temp_nde'),
    'Drive-end and non-drive-end vibration': ('fgd_vibration_de', 'fgd_vibration_nde'),
    'Absorber density and level': ('fgd_slurry_density', 'fgd_absorber_level'),
    'Pump operating state': ('fgd_pump_running',),
    'Event open and close times': ('fgd_alert_opened_at', 'fgd_alert_closed_at'),
    'Drive-end and non-drive-end bearing readings': ('fgd_vibration_de', 'fgd_vibration_nde'),
    'Individual channel quality': ('fgd_vibration_de_quality', 'fgd_vibration_nde_quality'),
    'Archived analysis input mapping': ('fgd_archive_binding',),
    'Bearing temperature and channel quality': ('circ_temp_a', 'circ_temp_a_quality'),
    'Independent bearing temperature readings': ('circ_temp_b', 'circ_temp_c'),
    'Pump running and shutdown state': ('circ_pump_running', 'circ_pump_trip_record'),
    'Turbine speed': ('rotor_speed',),
    'Timestamped event records': ('circ_pump_shutdown_at',),
    'Analysis input references': ('archive_observed_binding',),
    'Approved equipment and measurement inventory': ('archive_expected_binding',),
    'Asset family and measurement point identity': ('archive_asset_family', 'archive_measurement_point'),
    'Approved shared measurements': ('archive_shared_sensor_approved',),
    'Configuration version': ('archive_config_revision',),
    'Archived expression and version': ('replay_archive_release', 'replay_variable'),
    'Thrust-bearing metal temperature': ('thrust_metal_temp',),
    'Generator bearing and vibration readings': ('generator_bearing_temp', 'generator_bearing_vibration'),
    'Load and shutdown state': ('active_power', 'unit_running'),
    'Historian analysis output': ('replay_archive_alert',),
    'Unit generation state': ('active_power', 'unit_running'),
    'Trip status signal': ('trip_status',),
    'Independent operations and event records': ('operations_stop_kind', 'operations_stop_at'),
    'Alarm archive coverage': ('trip_archive_coverage',),
    'Fan bearing vibration': ('fan_bearing_vibration',),
    'Fan operating state': ('fan_running',),
    'Boiler feedwater and steam flows': ('boiler_feed_flow', 'spray_water_flow', 'boiler_steam_flow', 'boiler_steam_balance_residual'),
    'Input quality and freshness': ('fan_vibration_quality', 'fan_sample_age'),
    'Archived analysis output': ('fan_archived_alert', 'boiler_steam_archive_alert'),
    'Redundant pressure measurements': ('qc_pressure_a', 'qc_pressure_b', 'qc_pressure_c'),
    'Raw feedwater flow and range status': ('feed_flow_raw_current', 'feed_meter_range', 'feed_flow_range_state'),
    'Equipment state dictionary': ('qc_operating_state',),
    'Unit and scale metadata': ('qc_unit_match', 'qc_scale_match'),
    'Timestamp and quality code': ('qc_sample_timestamp', 'qc_pressure_a_quality'),
}


def signal_groups(case_id):
    card = next(card for card in cases_for('cfb') if card['id'] == case_id)
    return [
        {'tr': tr, 'en': en, 'tags': [f'cfb_{channel}' for channel in ROLE_TAGS[en]]}
        for tr, en in zip(card['tr']['signals'], card['en']['signals'], strict=True)
    ]

from datetime import UTC, datetime

import pytest
from yont_io import cfb_models, cfb_synthetic
from yont_io.cfb_features import operational_window
from yont_io.cfb_models import (
    CADENCE_SECONDS,
    CASES,
    case_channels,
    channel_inventory,
    predict_case_window,
    prepare_model,
    reference_model,
    synthetic_frame,
)
from yont_io.cfb_synthetic import sample_values


def test_channels_are_unique_complete_and_emit_reproducible_finite_frames():
    inventory = channel_inventory()
    tags = {row['tag'] for row in inventory}
    assert len(tags) == len(inventory) == len({row['sensor_id'] for row in inventory})
    assert CASES == tuple(f'TC-{i:02}' for i in range(1, 13))
    for case_id in CASES:
        assert set(case_channels(case_id)) <= tags
    tick = 1_800_000_180
    frame = synthetic_frame(tick)
    assert frame == synthetic_frame(tick)
    assert set(frame) == tags
    assert not any('label' in tag or 'fault' in tag for tag in frame)
    assert frame['cfb_cond_pressure_abs'] > 0
    assert frame['cfb_cooling_return_temp'] > frame['cfb_cooling_supply_temp']
    assert frame['cfb_feed_discharge_pressure'] > frame['cfb_feed_suction_pressure']


@pytest.mark.parametrize('case_id', [f'TC-{i:02}' for i in range(1, 13)])
def test_saved_models_rebuild_and_preserve_holdout_scope(case_id):
    model = reference_model(case_id)
    assert prepare_model(case_id) == model
    assert model['scope'] == 'synthetic-shadow'
    assert model['channels'] == list(case_channels(case_id))
    split = model['split']
    metrics = model['metrics']
    assert metrics['positive_support'] > 0 and metrics['negative_support'] > 0
    assert sum(metrics['status_counts'].values()) == split['test']
    assert sum(metrics['confusion'].values()) == metrics['status_counts']['ok']
    if case_id in CASES[:5]:
        assert model['kind'] == 'anomaly_model'
        assert len(model['clusters']) == 3
        assert split['positive_counts']['train'] == split['positive_counts']['calibration'] == 0
        assert split['time_ranges']['train'][1] < split['time_ranges']['calibration'][0] < split['time_ranges']['test'][0]
        assert -1 <= metrics['silhouette'] <= 1
    else:
        assert model['kind'] == 'archive_check'
        assert split['train'] == split['calibration'] == 0
        assert model['clusters'] == []


def test_scoring_preserves_missing_samples_and_reports_stopped_equipment():
    end = 1_800_000_180
    rows = [
        {'tag': tag, 'value': value, 'timestamp': datetime.fromtimestamp(tick, UTC).isoformat()}
        for tick in range(end - 7 * CADENCE_SECONDS, end + 1, CADENCE_SECONDS)
        for tag, value in synthetic_frame(tick).items()
    ]
    assert predict_case_window('TC-01', rows)['status'] == 'ok'
    stopped = [{**row, 'value': 0} if row['tag'] == 'cfb_unit_running' else row for row in rows]
    assert predict_case_window('TC-01', stopped)['status'] == 'not_applicable'
    missing = [row for row in rows if row['tag'] != 'cfb_cond_pressure_abs']
    assert predict_case_window('TC-01', missing)['status'] == 'insufficient_data'


def _replay_rows(case_id, *, control='matched', seed=25, end=13):
    return [{'tag': tag, 'value': value, 'timestamp': 1_800_000_000 + CADENCE_SECONDS * step}
            for step in range(end - 7, end + 1) for tag, value in sample_values(seed, step, 2, case_id, 1, control).items()]


def test_dry_cooling_has_distinct_thermal_degradation_and_surface_loss_inputs():
    control = sample_values(19, 8, 2)
    degradation = sample_values(19, 8, 2, 'TC-01', 1)
    surface_loss = sample_values(19, 8, 2, 'TC-02', 1)
    assert degradation['cfb_active_dry_surface'] == control['cfb_active_dry_surface']
    assert surface_loss['cfb_active_dry_surface'] < control['cfb_active_dry_surface']
    for changed in (degradation, surface_loss):
        assert changed['cfb_cond_pressure_abs'] > control['cfb_cond_pressure_abs']
        assert changed['cfb_cooling_return_temp'] > changed['cfb_cooling_supply_temp']
    result = predict_case_window('TC-01', _replay_rows(None, control='louvers_restricted'))
    assert result['status'] == 'not_applicable'


def test_feedwater_boundaries_require_valid_in_range_meter_and_separate_electric_input():
    normal = [sample_values(25, step, 2) for step in range(6, 14)]
    loss = [sample_values(25, step, 2, 'TC-04', 1) for step in range(6, 14)]
    _, (shaft, enthalpy, disagreement, electric) = operational_window('TC-04', normal)
    _, (degraded, _, _, _) = operational_window('TC-04', loss)
    assert electric < shaft and abs(disagreement) < 0.015
    assert enthalpy == pytest.approx(shaft, abs=0.015) and degraded < shaft
    result = predict_case_window('TC-04', _replay_rows('TC-04', control='range_limit'))
    assert result['status'] == 'ok' and result['anomaly']
    assert result['assessment'] == 'flowmeter_clipping' and result['efficiency_status'] == 'insufficient_data'
    assert result['reasons'] == ['feed_flowmeter_range_reached']
    assert result['features']['feed_meter_clipped_samples'] == 8
    assert 'pump_efficiency_from_flow' not in result['features']
    assert result['features']['pump_efficiency_from_enthalpy'] == pytest.approx(enthalpy, abs=0.015)


def test_historian_stop_check_abstains_on_planned_stop_and_does_not_restore_power():
    raw = sample_values(25, 13, 2, 'TC-10', 1)
    assert raw['cfb_rotor_speed'] < 2790 and raw['cfb_active_power'] == 0
    assert raw['cfb_unit_running'] == 0
    missing = predict_case_window('TC-10', _replay_rows('TC-10'))
    planned = predict_case_window('TC-10', _replay_rows(None, control='planned_stop'))
    logged = predict_case_window('TC-10', _replay_rows(None, control='recorded_stop'))
    subsequent = predict_case_window('TC-10', _replay_rows('TC-10', end=29))
    assert missing['anomaly'] and missing['reasons'] == ['historian_trip_alert_missing']
    assert planned['status'] == 'not_applicable'
    assert logged['status'] == 'ok' and not logged['anomaly']
    assert subsequent['status'] == 'not_applicable'
    assert subsequent['reasons'] == ['no_observed_stop_transition']


@pytest.mark.parametrize('case_id', CASES)
def test_every_frozen_package_scores_its_own_independent_raw_known_scenario(case_id):
    readings = _replay_rows(case_id)
    package = reference_model(case_id)
    result = predict_case_window(case_id, readings, model=package)
    assert result['status'] == 'ok'
    assert result['version'] == package['version']
    assert result == predict_case_window(case_id, list(reversed(readings)), model=package)
    assert set(result['features']) <= {feature['key'] for feature in package['features']}


def test_public_demo_fault_schedule_covers_all_regimes_and_marks_episode_discontinuities(monkeypatch):
    original = cfb_synthetic.sample_values
    seen = {case_id: set() for case_id in CASES}

    def observe(seed, step, regime, case_id, strength, control):
        frame = original(seed, step, regime, case_id, strength, control)
        if case_id:
            seen[case_id].add(regime)
        return frame

    monkeypatch.setattr(cfb_synthetic, 'sample_values', observe)
    episode_length = 48 * CADENCE_SECONDS
    for episode in range(3 * 3 * len(CASES)):
        synthetic_frame(episode * episode_length + 13 * CADENCE_SECONDS)
    assert all(regimes == {0, 1, 2} for regimes in seen.values())
    readings = [{'tag': tag, 'value': value, 'timestamp': tick}
                for tick in range(episode_length - 5 * CADENCE_SECONDS, episode_length + 3 * CADENCE_SECONDS,
                                  CADENCE_SECONDS)
                for tag, value in synthetic_frame(tick).items()]
    gap = predict_case_window('TC-01', readings)
    assert gap['status'] == 'not_applicable' and gap['reasons'] == ['synthetic_episode_boundary']
    assert synthetic_frame(episode_length)['cfb_active_power'] is None


def test_public_tc04_actually_clips_in_three_regimes_and_planned_demo_idle_loads_are_zero():
    episode_length = 48 * CADENCE_SECONDS
    for cycle in range(3):
        tc04_episode = 3 * len(CASES) * cycle + 3 * CASES.index('TC-04') + 1
        first = tc04_episode * episode_length
        frames = [(tick, synthetic_frame(tick)) for tick in
                  range(first + 6 * CADENCE_SECONDS, first + 14 * CADENCE_SECONDS, CADENCE_SECONDS)]
        assert all(frame['cfb_feed_pump_flow'] == frame['cfb_feed_meter_range'] for _, frame in frames)
        result = predict_case_window('TC-04', [{'tag': tag, 'value': value, 'timestamp': tick}
                                               for tick, frame in frames for tag, value in frame.items()])
        assert result['assessment'] == 'flowmeter_clipping'
    stopped = synthetic_frame(13 * CADENCE_SECONDS)
    for tag in ('cfb_unit_running', 'cfb_active_power', 'cfb_feed_pump_flow', 'cfb_feed_motor_power',
                'cfb_boiler_feed_flow', 'cfb_fgd_motor_current'):
        assert stopped[tag] == 0


def test_test_labels_never_change_scaling_centers_or_calibration_cutoff(monkeypatch):
    replay = cfb_models._replay
    original = prepare_model('TC-02')

    def alternate(case_id):
        groups = replay(case_id)
        groups['test'] = [(group, at, frames, not positive) for group, at, frames, positive in groups['test']]
        return groups

    monkeypatch.setattr(cfb_models, '_replay', alternate)
    flipped = prepare_model('TC-02')
    assert original['clusters'] == flipped['clusters']
    assert original['context_normalization'] == flipped['context_normalization']
    assert original['metrics']['confusion'] != flipped['metrics']['confusion']


@pytest.mark.parametrize(('case_id', 'support'), (
    ('TC-01', {'cfb_steam_load'}),
    ('TC-02', {'cfb_steam_load', 'cfb_dry_cooling_bank', 'cfb_dry_cooling_work_order', 'cfb_dry_cooling_work_state'}),
    ('TC-03', {'cfb_feed_suction_flow', 'cfb_feed_return_flow', 'cfb_feed_return_valve_position',
               'cfb_feed_pump_running', 'cfb_feed_flow_quality'}),
    ('TC-04', {'cfb_feed_pump_speed', 'cfb_feed_flow_raw_current', 'cfb_feed_flow_range_state'}),
    ('TC-05', {'cfb_fgd_pump_running', 'cfb_fgd_bearing_temp_de', 'cfb_fgd_bearing_temp_nde',
               'cfb_fgd_slurry_flow_estimate', 'cfb_fgd_vibration_de', 'cfb_fgd_vibration_nde'}),
    ('TC-06', {'cfb_fgd_alert_active', 'cfb_fgd_alert_opened_at', 'cfb_fgd_alert_closed_at',
               'cfb_fgd_vibration_de_quality', 'cfb_fgd_vibration_nde_quality', 'cfb_fgd_archive_binding'}),
    ('TC-07', {'cfb_circ_pump_running', 'cfb_circ_pump_shutdown_at', 'cfb_rotor_speed'}),
    ('TC-08', {'cfb_archive_asset_family', 'cfb_archive_measurement_point',
               'cfb_archive_shared_sensor_approved', 'cfb_archive_config_revision'}),
    ('TC-09', {'cfb_thrust_metal_temp', 'cfb_generator_bearing_temp', 'cfb_generator_bearing_vibration',
               'cfb_replay_archive_release', 'cfb_active_power'}),
    ('TC-10', {'cfb_operations_stop_kind', 'cfb_operations_stop_at', 'cfb_trip_status',
               'cfb_trip_archive_coverage', 'cfb_unit_running', 'cfb_active_power'}),
    ('TC-11', {'cfb_fan_running', 'cfb_fan_vibration_quality', 'cfb_boiler_feed_flow', 'cfb_boiler_steam_flow',
               'cfb_boiler_steam_archive_alert', 'cfb_boiler_steam_balance_residual'}),
    ('TC-12', {'cfb_qc_operating_state', 'cfb_qc_sample_timestamp', 'cfb_qc_pressure_a_quality',
               'cfb_feed_pump_flow', 'cfb_feed_flow_range_state', 'cfb_feed_flow_raw_current'}),
))
def test_each_cfb_card_publishes_support_channels_without_gating_existing_scores(case_id, support):
    package = reference_model(case_id)
    context = cfb_models.case_context_channels(case_id)
    assert support <= set(context)
    assert not set(context) & set(case_channels(case_id))
    assert set(cfb_models.case_display_channels(case_id)) == {*case_channels(case_id), *context}
    assert package['context_channels'] == list(context)
    inventory = {row['tag']: row for row in channel_inventory()}
    assert all(case_id in inventory[tag]['context_cases'] for tag in context)
    assert all(case_id in inventory[tag]['scoring_cases'] for tag in case_channels(case_id))
    readings = _replay_rows(case_id)
    scored = predict_case_window(case_id, readings)
    legacy = predict_case_window(case_id, [row for row in readings if row['tag'] in case_channels(case_id)])
    for field in ('status', 'anomaly', 'score', 'reasons', 'features'):
        assert scored[field] == legacy[field]


@pytest.mark.parametrize('regime', range(3))
def test_cfb_new_process_tags_follow_mass_and_equipment_boundaries(regime):
    ordinary = sample_values(13, 13, regime)
    area = sample_values(13, 13, regime, 'TC-02', 1)
    recirculation = sample_values(13, 13, regime, 'TC-03', 1)
    clipped = sample_values(13, 13, regime, 'TC-04', 1, 'range_limit')
    stopped = sample_values(13, 13, regime, control='stopped')
    assert ordinary['cfb_dry_cooling_work_state'] == 0 and ordinary['cfb_dry_cooling_work_order'] is None
    assert area['cfb_dry_cooling_work_state'] == 1 and area['cfb_dry_cooling_work_order'] is not None
    assert area['cfb_active_dry_surface'] < ordinary['cfb_active_dry_surface']
    assert area['cfb_steam_load'] == ordinary['cfb_steam_load']
    assert recirculation['cfb_feed_return_flow'] > ordinary['cfb_feed_return_flow']
    assert recirculation['cfb_feed_return_valve_position'] > ordinary['cfb_feed_return_valve_position']
    for frame in (ordinary, recirculation):
        accounted = frame['cfb_boiler_feed_flow'] + frame['cfb_spray_water_flow'] + frame['cfb_feed_return_flow']
        assert frame['cfb_feed_suction_flow'] == pytest.approx(accounted, abs=2)
        assert 0 < frame['cfb_fgd_slurry_flow_estimate'] < 10
        assert frame['cfb_fgd_pump_running'] == frame['cfb_feed_pump_running'] == frame['cfb_fan_running'] == 1
        assert frame['cfb_boiler_steam_flow'] < frame['cfb_boiler_feed_flow'] + frame['cfb_spray_water_flow']
    assert clipped['cfb_feed_flow_raw_current'] == 20
    assert clipped['cfb_feed_flow_range_state'] == 1
    assert clipped['cfb_feed_suction_flow'] > clipped['cfb_feed_pump_flow']
    for tag in ('cfb_feed_pump_speed', 'cfb_steam_load', 'cfb_feed_return_flow', 'cfb_fgd_slurry_flow_estimate',
                'cfb_feed_pump_running', 'cfb_fgd_pump_running', 'cfb_fan_running', 'cfb_boiler_steam_flow'):
        assert stopped[tag] == 0


def test_context_events_are_ordered_and_operation_records_are_independent():
    episode_seconds = 48 * CADENCE_SECONDS
    fgd = synthetic_frame((3 * CASES.index('TC-06') + 1) * episode_seconds + 13 * CADENCE_SECONDS)
    assert fgd['cfb_fgd_alert_opened_at'] < fgd['cfb_fgd_alert_closed_at']
    cooling = sample_values(31, 13, 2, 'TC-07', 1)
    assert cooling['cfb_circ_pump_running'] == 0
    assert cooling['cfb_circ_pump_shutdown_at'] is not None
    assert cooling['cfb_rotor_speed'] > 2900
    stop = sample_values(31, 13, 2, 'TC-10', 1)
    assert stop['cfb_historian_trip_alert'] == 0 and stop['cfb_trip_status'] == 1
    assert stop['cfb_operations_stop_kind'] == 2
    assert stop['cfb_operations_stop_at'] is not None
    assert stop['cfb_trip_archive_coverage'] == 1
    assert stop['cfb_unit_running'] == 0


def test_cfb_replay_and_steam_archive_comparison_have_independent_evidence():
    normal = sample_values(31, 13, 2)
    changed = sample_values(31, 13, 2, 'TC-09', 1)
    assert changed['cfb_thrust_metal_temp'] > normal['cfb_thrust_metal_temp']
    assert changed['cfb_replay_variable'] > normal['cfb_replay_variable']
    assert changed['cfb_replay_archive_release'] != normal['cfb_replay_archive_release']
    assert changed['cfb_replay_archive_alert'] == 0
    ordinary = sample_values(31, 13, 2)
    imbalance = sample_values(31, 13, 2, control='steam_archive_imbalance')
    archived = sample_values(31, 13, 2, control='steam_archive_logged_imbalance')
    residual = ordinary['cfb_boiler_steam_balance_residual']
    assert residual == pytest.approx(
        0.98 * ordinary['cfb_boiler_feed_flow'] + ordinary['cfb_spray_water_flow'] - ordinary['cfb_boiler_steam_flow'],
        abs=2e-6,
    )
    assert imbalance['cfb_boiler_steam_balance_residual'] == pytest.approx(residual + 28.0)
    assert archived['cfb_boiler_steam_balance_residual'] == imbalance['cfb_boiler_steam_balance_residual']
    assert imbalance['cfb_boiler_steam_archive_alert'] == 0
    assert archived['cfb_boiler_steam_archive_alert'] == 1
    forecast = predict_case_window('TC-11', _replay_rows(None, control='steam_archive_imbalance'))
    assert forecast['status'] == 'ok' and not forecast['anomaly']
    assert 'steam_balance' not in forecast


def test_shared_archive_binding_has_canonical_identity_only_when_approved():
    matched = sample_values(7, 13, 2)
    wrong = sample_values(7, 13, 2, 'TC-08', 1)
    assert matched['cfb_archive_shared_sensor_approved'] == 1
    assert matched['cfb_archive_expected_binding'] == matched['cfb_archive_observed_binding'] == 4
    assert wrong['cfb_archive_shared_sensor_approved'] == 0
    assert wrong['cfb_archive_expected_binding'] == 4 != wrong['cfb_archive_observed_binding']
    assert not predict_case_window('TC-08', _replay_rows(None, seed=7))['anomaly']
    assert predict_case_window('TC-08', _replay_rows('TC-08', seed=7))['anomaly']


def test_intermittent_channel_absence_and_timeline_follow_source_events():
    inventory = {row['tag']: row for row in channel_inventory()}
    timestamp = inventory['cfb_qc_sample_timestamp']
    opened = inventory['cfb_fgd_alert_opened_at']
    assert timestamp['intermittent'] and timestamp['absence'] == 'no_observation'
    assert opened['intermittent'] and opened['absence'] == 'no_event'
    missing = sample_values(14, 12, 2, 'TC-12', 1)
    assert missing['cfb_qc_pressure_a'] is None and missing['cfb_qc_sample_timestamp'] is None
    assert missing['cfb_qc_pressure_a_quality'] == 0
    assert sample_values(14, 12, 2)['cfb_fgd_alert_opened_at'] is None
    seconds = 48 * CADENCE_SECONDS
    origin = 2_500_000 * seconds + (3 * CASES.index('TC-06') + 1) * seconds
    previous = None
    for step in range(3, 18):
        tick = origin + step * CADENCE_SECONDS
        frame = synthetic_frame(tick)
        assert frame['cfb_qc_sample_timestamp'] == tick
        times = tuple(frame[tag] for tag in ('cfb_fgd_alert_opened_at', 'cfb_fgd_alert_closed_at'))
        assert all(value is None or origin <= value <= tick for value in times)
        if None not in times:
            assert frame['cfb_fgd_alert_active'] == int(times[0] > times[1])
        if previous is not None and frame['cfb_archive_alert_changes'] == previous['cfb_archive_alert_changes']:
            assert frame['cfb_fgd_alert_opened_at'] == previous['cfb_fgd_alert_opened_at']
            assert frame['cfb_fgd_alert_closed_at'] == previous['cfb_fgd_alert_closed_at']
        previous = frame


def test_support_only_readings_cannot_move_scoring_window_clock():
    readings = _replay_rows('TC-01')
    forecast = predict_case_window('TC-01', readings)
    future_steam = {'tag': 'cfb_steam_load', 'value': 1.2, 'timestamp': 1_800_001_000}
    assert forecast == predict_case_window('TC-01', [*readings, future_steam])


def test_equipment_state_dictionary_has_independent_run_state_for_unmapped_codes():
    dictionary = next(row['codes'] for row in channel_inventory() if row['tag'] == 'cfb_qc_operating_state')
    valid = sample_values(31, 13, 2)
    miscoded = sample_values(31, 13, 2, control='qc_state_alias')
    assert str(valid['cfb_qc_operating_state']) in dictionary
    assert str(miscoded['cfb_qc_operating_state']) not in dictionary
    assert valid['cfb_unit_running'] == miscoded['cfb_unit_running'] == 1
    assert valid['cfb_qc_pressure_a'] == miscoded['cfb_qc_pressure_a']

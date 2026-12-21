import json

import pytest
from yont_io.hydro_models import predict_case, reference_run, train_case


@pytest.mark.parametrize('case_id', [f'C{index:02d}' for index in range(1, 18)])
def test_reference_roundtrips_and_retraining_reproduces_the_held_out_result(case_id):
    reference = reference_run(case_id)
    assert train_case(case_id) == reference
    model = json.loads(json.dumps(reference['model'], allow_nan=False))
    assert set(reference['examples']['normal']) == {feature['key'] for feature in reference['features']}
    assert reference['split']['test'] > 0
    counts = reference['metrics']['confusion']
    assert sum(counts.values()) == reference['split']['test']
    assert counts['tp'] + counts['fn'] == reference['metrics']['positive_support']
    assert counts['tn'] + counts['fp'] == reference['metrics']['negative_support']
    assert reference['metrics']['f1'] == round(2 * counts['tp'] / (2 * counts['tp'] + counts['fp'] + counts['fn']), 6)
    for partition in ('train', 'calibration', 'test'):
        assert reference['split']['group_counts'][partition] <= reference['split'][partition]
    for example in reference['examples'].values():
        prediction = predict_case(case_id, model, example)
        assert isinstance(prediction['score'], (int, float))
        assert isinstance(prediction['anomaly'], bool)
    assert reference['dataset']['kind'] in {'synthetic', 'public-bench', 'public-plant-injected'}


def test_inference_rejects_incomplete_mislabeled_and_nonfinite_inputs():
    reference = reference_run('C01')
    example = reference['examples']['normal']
    field = next(iter(example))
    for value in (float('nan'), float('inf'), True, '12', 10**1000):
        with pytest.raises(ValueError):
            predict_case('C01', reference['model'], {**example, field: value})
    with pytest.raises(ValueError):
        predict_case('C01', reference['model'], {})
    with pytest.raises(ValueError):
        predict_case('C02', reference['model'], example)


def test_reference_reports_bench_provenance_and_replay_explanations():
    for case_id in ('C06', 'C07', 'C08'):
        reference = reference_run(case_id)
        assert reference['dataset']['kind'] == 'public-bench'
        assert len(reference['dataset']['raw_sha256']) == 64
        assert reference['split']['grouping']
        assert reference['split']['train'] and reference['split']['calibration']
    for case_id in ('C16', 'C17'):
        reference = reference_run(case_id)
        prediction = predict_case(case_id, reference['model'], reference['examples']['anomaly'])
        assert prediction['reasons']
        assert reference['split']['train'] == 0
    assert reference_run('C17')['dataset']['kind'] == 'public-plant-injected'


def test_reference_cache_returns_detached_snapshots():
    first = reference_run('C01')
    first['model']['threshold'] = 9
    assert reference_run('C01')['model']['threshold'] < 1


def test_first_out_abstains_if_events_are_too_close_for_the_clock_resolution():
    reference = reference_run('C16')
    result = predict_case('C16', reference['model'], {
        'candidate_lead_ms': 450,
        'candidate_margin_ms': 9,
        'clock_uncertainty_ms': 15,
        'evidence_coverage': 0.97,
    })
    assert result['assessment'] == 'unresolved'
    assert result['reasons'] == ['competing_pre_trip_candidate']
    resolved = predict_case('C16', reference['model'], {
        'candidate_lead_ms': 450,
        'candidate_margin_ms': 90,
        'clock_uncertainty_ms': 15,
        'evidence_coverage': 0.97,
    })
    assert resolved['event_sequence'] == [
        {'event': 'first_out_candidate', 'relative_to_trip_ms': -450},
        {'event': 'trip', 'relative_to_trip_ms': 0},
    ]


def test_cooler_fouling_model_increases_score_with_positive_air_and_outlet_temperature_residuals():
    reference = reference_run('C03')
    base = {feature['key']: 0.0 for feature in reference['features']}
    score = predict_case('C03', reference['model'], base)['score']
    for signal in ('cooler_air_delta_residual', 'water_outlet_residual'):
        assert predict_case('C03', reference['model'], {**base, signal: 3.0})['score'] > score


@pytest.mark.parametrize(('case_id', 'fields'), [
    ('C12', {'rough_region_dwell': '%', 'rough_boundary_signed_distance': 'ratio', 'tailwater_margin_residual': 'm'}),
    ('C13', {'x_displacement_residual': 'µm RMS', 'y_displacement_residual': 'µm RMS',
             'xy_displacement_amplitude_difference': 'µm RMS'}),
    ('C15', {'seal_supply_flow_residual': 'L/s', 'seal_supply_flow_p10_ratio': 'ratio',
             'seal_supply_flow_slope': '(L/s)/min'}),
])
def test_case_feature_contract_matches_available_plant_signal_types(case_id, fields):
    reference = reference_run(case_id)
    assert {feature['key']: feature['unit'] for feature in reference['features']} == fields
    assert set(reference['examples']['anomaly']) == set(fields)


@pytest.mark.parametrize(('case_id', 'setting', 'changed_value', 'features'), [
    ('C16', 'minimum_evidence_coverage', 0.99,
     {'candidate_lead_ms': 450, 'candidate_margin_ms': 80, 'clock_uncertainty_ms': 15, 'evidence_coverage': 0.95}),
    ('C17', 'scale_error_threshold', 0.5,
     {'unit_match': 1, 'mapping_match': 1, 'scale_log10_error': 0.4, 'expected_activity': 1,
      'unchanged_ratio': 0.8, 'missing_ratio': 0.0, 'max_gap_ratio': 1.0}),
])
def test_fixed_rule_model_dispatches_stored_settings_and_legacy_defaults(case_id, setting, changed_value, features):
    reference = reference_run(case_id)
    model = reference['model']
    assert model['schema_version'] == 2
    assert predict_case(case_id, model, features)['anomaly'] is True
    changed = {**model, 'rule_settings': {**model['rule_settings'], setting: changed_value}}
    assert predict_case(case_id, changed, features)['anomaly'] is False
    legacy = {key: value for key, value in changed.items() if key != 'rule_settings'}
    assert predict_case(case_id, {**legacy, 'schema_version': 1}, features)['anomaly'] is True
    with pytest.raises(ValueError):
        predict_case(case_id, {**changed, 'schema_version': 3}, features)
    with pytest.raises(ValueError):
        predict_case(case_id, {**model, 'rule_settings': {}}, features)


@pytest.mark.parametrize(('case_id', 'signal'), [('C01', 'hottest_pad_residual'), ('C04', 'highest_rtd_residual')])
def test_dominant_local_temperature_residual_has_a_pattern_cue(case_id, signal):
    reference = reference_run(case_id)
    elevated = {**reference['examples']['normal'], signal: 100}
    prediction = predict_case(case_id, reference['model'], elevated)
    assert prediction['reasons'] == ['single_temperature_signal_dominates']

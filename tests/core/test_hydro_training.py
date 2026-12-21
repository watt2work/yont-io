import json

import pytest
from yont_io.hydro_models import predict_case, reference_run, site_feature_schema, train_uploaded_case


def _upload(case_id='C01', episodes=20, windows=4):
    schema = site_feature_schema(case_id)
    rows = [','.join(['episode', 'start', 'end', 'label', *(feature['key'] for feature in schema)])]
    for episode in range(episodes):
        label = episode % 2
        for window in range(windows):
            start = (episode * windows + window) * 60
            values = [f'{(min(2.0, feature.get("max", 100) * 0.8) if label else 0.1) + window / 100:.4f}'
                      for feature in schema]
            rows.append(','.join([str(812241 + episode), str(start), str(start + 60), str(label), *values]))
    return '\n'.join(rows) + '\n'


def test_upload_fits_shared_window_model_and_keeps_only_derived_evidence():
    csv_text = _upload()
    result = train_uploaded_case('C01', csv_text, 'site-history')
    assert result == train_uploaded_case('C01', csv_text, 'site-history')
    assert result['version'] != reference_run('C01')['version']
    assert result['dataset']['kind'] == 'uploaded-replay'
    assert result['dataset']['declared_source'] == 'site-history'
    assert result['dataset']['rows'] == 80
    assert len(result['dataset']['raw_sha256']) == 64
    assert result['split']['group_counts'] == {'train': 12, 'calibration': 4, 'test': 4}
    assert result['split']['test'] == 16
    assert result['metrics']['confusion'] == {'tp': 8, 'tn': 8, 'fp': 0, 'fn': 0}
    assert result['eligible'] is False  # Support stays below 12 per class.
    assert '812241' not in json.dumps(result)
    assert predict_case('C01', result['model'], result['examples']['anomaly'])['anomaly'] is True


def test_late_holdout_changes_do_not_change_parameters_or_calibration_threshold():
    original = _upload()
    lines = original.splitlines()
    for i in range(65, len(lines)):
        row = lines[i].split(',')
        lines[i] = ','.join([*row[:4], *(['0.11' if row[3] == '1' else '2.00'] * 3)])
    changed = '\n'.join(lines) + '\n'
    baseline = train_uploaded_case('C01', original, 'bench')
    different = train_uploaded_case('C01', changed, 'bench')
    assert baseline['model'] == different['model']
    assert baseline['metrics'] != different['metrics']
    assert baseline['dataset']['evidence_sha256'] != different['dataset']['evidence_sha256']


@pytest.mark.parametrize(('case_id', 'names'), [
    ('C06', {'pump_cycle_rate_residual', 'pressure_decay_rate_residual', 'actuator_duty_ratio'}),
    ('C07', {'oil_temperature_residual', 'oil_temperature_trend', 'coolant_flow_residual'}),
    ('C08', {'open_travel_time_ratio', 'close_travel_time_ratio', 'slowest_stroke_time_ratio'}),
])
def test_site_hydraulic_schema_uses_hydro_channels_and_fits_separately_from_bench(case_id, names):
    result = train_uploaded_case(case_id, _upload(case_id), 'synthetic')
    assert {item['key'] for item in result['features']} == names
    with pytest.raises(ValueError):
        predict_case(case_id, reference_run(case_id)['model'], result['examples']['anomaly'])


@pytest.mark.parametrize(('mutation', 'error'), [
    (lambda lines: lines[0].replace('cooling_flow_residual', 'hottest_pad_residual'), 'header'),
    (lambda lines: lines[0].replace('cooling_flow_residual', 'different_feature'), 'header'),
    (lambda lines: lines[0].rsplit(',', 1)[0], 'header'),
    (lambda lines: lines[1].replace('812241', 'site-sensitive-episode'), 'Line 2'),
    (lambda lines: lines[1].replace(',0,60,0,', ',0,60,2,'), 'Line 2'),
    (lambda lines: lines[1].replace(',0,60,0,', ',-1,60,0,'), 'Line 2'),
    (lambda lines: lines[1].replace(',0,60,0,', ',0,0,0,'), 'Line 2'),
    (lambda lines: lines[1].rsplit(',', 1)[0] + ',NaN', 'Line 2'),
    (lambda lines: lines[1].rsplit(',', 1)[0] + ',1e99', 'Line 2'),
])
def test_reject_invalid_columns_labels_values_or_time_without_exposing_row_data(mutation, error):
    lines = _upload().splitlines()
    index = 0 if error == 'header' else 1
    lines[index] = mutation(lines)
    with pytest.raises(ValueError, match=error) as failure:
        train_uploaded_case('C01', '\n'.join(lines), 'site-history')
    assert 'site-sensitive-episode' not in str(failure.value)


def test_reject_reappearing_episode_or_overlapping_or_duplicate_windows():
    lines = _upload().splitlines()
    for index, replacement in ((9, lines[9].replace('812243', '812241')),
                               (5, lines[5].replace(',240,', ',239,')), (2, lines[1])):
        changed = list(lines)
        changed[index] = replacement
        with pytest.raises(ValueError, match=fr'Line {index + 1}'):
            train_uploaded_case('C01', '\n'.join(changed), 'site-history')


def test_reject_splits_without_sufficient_classes_or_independent_episode_groups():
    lines = _upload().splitlines()
    for interval, name in (((1, 49), 'Train'), ((49, 65), 'Calibration'), ((65, 81), 'Test')):
        changed = list(lines)
        for index in range(*interval):
            parts = changed[index].split(',')
            parts[3] = '0'
            changed[index] = ','.join(parts)
        with pytest.raises(ValueError, match=name):
            train_uploaded_case('C01', '\n'.join(changed), 'site-history')
    with pytest.raises(ValueError, match='10 independent episodes'):
        train_uploaded_case('C01', _upload(episodes=9), 'site-history')


def test_reject_upload_resource_limits_and_fixed_rule_cases():
    with pytest.raises(ValueError, match='1 MiB'):
        train_uploaded_case('C01', ' ' * (1024 * 1024 + 1), 'site-history')
    with pytest.raises(ValueError, match='4096'):
        train_uploaded_case('C01', _upload(episodes=4097, windows=1), 'site-history')
    with pytest.raises(ValueError, match='source'):
        train_uploaded_case('C01', _upload(), 'unknown')
    with pytest.raises(ValueError, match='C01'):
        train_uploaded_case('C16', _upload(), 'site-history')

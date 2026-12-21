import json
import math
from collections import deque
from datetime import UTC, datetime, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
from yont_io import hydro_stream_models
from yont_io.hydro_stream_models import (
    channel_inventory,
    predict_case_window,
    prepare_model,
    reference_model,
    summary_indicators,
    synthetic_readings,
)

BASE = datetime(2026, 3, 5, tzinfo=UTC)


def test_catalog_reuses_existing_channels_and_adds_unique_versioned_instruments():
    catalog = channel_inventory()
    assert {item['tag'] for item in catalog if item['source'] == 'existing-hydro'} == {
        'headwater_level', 'turbine_flow', 'penstock_pressure', 'net_head', 'guide_vane_position',
        'active_power', 'bearing_temperature', 'tailwater_level', 'spillway_flow',
    }
    assert len({row['tag'] for row in catalog}) == len({row['sensor_id'] for row in catalog}) == len(catalog)
    reference = Path(__file__).resolve().parents[2] / 'web/src/plants/hydro/reference.json'
    installed = json.loads(reference.read_text(encoding='utf-8'))['sensors']
    assert {row['tag']: (row['sensor_id'], row['unit']) for row in catalog if row['tag'] in installed} == {
        tag: (row['tag'], row['unit']) for tag, row in installed.items()
    }
    assert all(row['unit'] and row['version'] and row['tr'] and row['en'] for row in catalog)
    for number in range(1, 18):
        assert any(f'C{number:02}' in row['cases'] for row in catalog)


@pytest.mark.parametrize('case_id', [f'C{i:02}' for i in range(1, 16)])
def test_regime_models_have_disjoint_normal_fit_and_independent_labeled_test(case_id):
    model = prepare_model(case_id)
    assert model['algorithm'] == 'regime-kmeans-robust-distance'
    assert model['dataset']['kind'] == 'synthetic-hydro-stream'
    assert model['splits']['positive_counts']['train'] == model['splits']['positive_counts']['calibration'] == 0
    assert model['metrics']['positive_support'] > 0
    assert model['metrics']['negative_support'] > 0
    assert len(model['regimes']) == 3
    assert all(regime['count'] > 0 and regime['threshold'] > 0 for regime in model['regimes'])
    assert -1 <= model['metrics']['silhouette'] <= 1
    assert sum(model['metrics']['confusion'].values()) == model['splits']['test']
    assert model == prepare_model(case_id)


def test_timestamped_stream_is_independent_repeatable_and_scores_from_recorded_measurements():
    at = BASE + timedelta(seconds=300)
    actual = synthetic_readings(at, site_key='field-a')
    assert actual == synthetic_readings(at.isoformat(), site_key='field-a')
    assert actual != synthetic_readings(at, site_key='field-b')
    readings = [item for i in range(8) for item in synthetic_readings(at + timedelta(seconds=5*i))]
    result = predict_case_window('C11', readings)
    assert result['status'] == 'ok' and result['regime'] in {'R1', 'R2', 'R3'}
    assert result == predict_case_window('C11', list(reversed(readings)))
    assert predict_case_window('C11', [row for row in readings if row['tag'] != 'turbine_flow'])['status'] == 'insufficient_data'
    assert summary_indicators('C11', [result])['scored'] == 1


def test_fleet_existing_measurements_are_preserved_with_extensions():
    original = {row['tag']: row['value'] for row in synthetic_readings(BASE) if row['source'] == 'existing-hydro'}
    updated = {**original, 'active_power': 41.25, 'bearing_temperature': 63.0}
    frame = synthetic_readings(BASE, existing=updated)
    assert {row['tag']: row['value'] for row in frame if row['source'] == 'existing-hydro'} == updated
    assert any(row['source'] == 'synthetic-hydro-extension' for row in frame)


@pytest.mark.parametrize(('case_id', 'algorithm'), [('C16', 'first-out-rules'), ('C17', 'data-quality-rules')])
def test_fixed_rule_packages_keep_rule_semantics(case_id, algorithm):
    model = prepare_model(case_id)
    assert model['algorithm'] == algorithm
    assert model['splits']['train'] == model['splits']['calibration'] == 0
    assert model['rule_model']['rule_settings']


def test_all_fifteen_second_packages_rebuild_and_score_independent_recorded_frames():
    cadence = 15
    tick = 24 * cadence
    episode_start = datetime.fromtimestamp(int(BASE.timestamp()) // tick * tick, UTC)
    frames = [row for index in range(9, 17)
              for row in synthetic_readings(episode_start + timedelta(seconds=cadence * index),
                                            cadence_seconds=cadence, site_key='untouched-replay')]
    for index in range(1, 18):
        case_id = f'C{index:02}'
        release = reference_model(case_id, cadence_seconds=cadence)
        assert prepare_model(case_id, cadence_seconds=cadence) == release
        assert release['version'] != reference_model(case_id)['version']
        split = release['splits']['time_ranges']
        if index < 16:
            assert split['train'][1] < split['calibration'][0] < split['test'][0]
            assert predict_case_window(case_id, frames)['status'] == 'insufficient_data'
        result = predict_case_window(case_id, frames, release)
        assert result['status'] == 'ok', (case_id, result)
        assert result['version'] == release['version']


def test_holdout_label_changes_cannot_affect_regime_fit_or_calibrated_distance(monkeypatch):
    model = prepare_model('C06')
    actual_replay = hydro_stream_models._replay

    def flips_test_labels(case_id, cadence_seconds):
        replay = actual_replay(case_id, cadence_seconds)
        replay['test'] = [(group, at, frames, not positive) for group, at, frames, positive in replay['test']]
        return replay

    monkeypatch.setattr(hydro_stream_models, '_replay', flips_test_labels)
    replaced = hydro_stream_models._build_package('C06', 5)
    assert replaced['regimes'] == model['regimes']
    assert replaced['context_normalization'] == model['context_normalization']
    assert replaced['metrics']['confusion'] != model['metrics']['confusion']


def test_installed_hydro_operating_cycle_scores_without_efficiency_or_exposure_false_alerts():
    path = Path(__file__).resolve().parents[2] / 'ops/demo/hydro.py'
    spec = spec_from_file_location('installed_fleet_hydro', path)
    demo = module_from_spec(spec)
    spec.loader.exec_module(demo)
    cadence = 15
    cases = {case_id: reference_model(case_id, cadence_seconds=cadence) for case_id in ('C11', 'C12')}
    window = deque(maxlen=8)
    counters = {case_id: 0 for case_id in cases}
    for tick in range(0, 1800, cadence):
        phase = math.tau * tick / 1800
        duty = 0.67 + 0.15 * math.sin(phase + 0.65)
        installed = {tag: value for tag, value, _ in demo.hydro_readings(60, duty, phase)}
        installed['active_power'] = 60 * duty
        window.append(synthetic_readings(datetime.fromtimestamp(tick, UTC), cadence_seconds=cadence, existing=installed))
        for case_id, model in cases.items():
            prediction = predict_case_window(case_id, [row for frame in window for row in frame], model)
            assert not prediction['anomaly'], (case_id, tick, prediction)
            counters[case_id] += prediction['status'] == 'ok'
    assert counters == {'C11': 113, 'C12': 113}

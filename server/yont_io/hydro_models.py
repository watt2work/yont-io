"""Local, reproducible window classifiers and offline evidence rules for the hydro Artifacts."""

import csv
import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from random import Random
from statistics import fmean, median, pstdev

from .hydro_training import parse_replay_csv

_DATA_DIR = Path(__file__).with_name('hydro_data')
_RELEASE_VERSION = 'hydro-models-v1'
_DATASET_VERSION = 'synthetic-windows-v1'
_REVISED_SYNTHETIC_CASES = frozenset({'C03', 'C12', 'C13', 'C15'})
_MIN_PRECISION = 0.70
_MIN_RECALL = 0.65
_MIN_SUPPORT = 12
_LOGISTIC = 'Standardized L2 logistic regression'
_FIRST_OUT = 'First-out evidence rules'
_QUALITY = 'Data-quality rules'


@dataclass(frozen=True)
class Signal:
    key: str
    unit: str
    baseline: float = 0.0
    noise: float = 1.0
    shift: float = 0.0
    nonnegative: bool = False

    def schema(self):
        feature = {'key': self.key, 'unit': self.unit}
        if self.nonnegative:
            feature['min'] = 0
        return feature


_SYNTHETIC_SIGNALS = {
    'C01': (
        Signal('hottest_pad_residual', '°C', 2.0, 1.6, 4.9),
        Signal('pad_group_mean_residual', '°C', 0.0, 1.1, 2.4),
        Signal('cooling_flow_residual', 'L/s', 0.0, 0.9, -0.8),
    ),
    'C02': (
        Signal('backwash_count_per_hour', '1/h', 2.0, 0.7, 1.7, True),
        Signal('cooling_flow_residual', 'L/s', 0.0, 1.4, -2.8),
        Signal('cooling_water_temperature_residual', '°C', 0.0, 0.9, 0.8),
    ),
    'C03': (
        Signal('cooler_air_delta_residual', '°C', 0.0, 0.9, 2.1),
        Signal('water_outlet_residual', '°C', 0.0, 0.8, 1.6),
        Signal('generator_hot_air_residual', '°C', 0.0, 1.2, 2.4),
    ),
    'C04': (
        Signal('highest_rtd_residual', '°C', 2.0, 1.4, 4.8),
        Signal('rtd_cluster_residual', '°C', 0.4, 1.2, 2.1),
        Signal('rtd_group_mean_residual', '°C', 0.0, 1.0, 1.5),
    ),
    'C05': (
        Signal('field_current_residual', 'A', 0.0, 14.0, 38.0),
        Signal('field_current_residual_slope', 'A/min', 0.0, 2.5, 2.4),
        Signal('terminal_voltage_residual', '%', 0.0, 0.5, -0.25),
    ),
    'C09': (
        Signal('longest_step_duration_ratio', 'ratio', 1.0, 0.12, 0.38, True),
        Signal('sequence_duration_ratio', 'ratio', 1.0, 0.08, 0.16, True),
        Signal('unexpected_transition_count', 'count', 0.1, 0.3, 0.45, True),
    ),
    'C10': (
        Signal('head_loss_per_flow_squared', 's²/m⁵', 0.005, 0.0009, 0.0028, True),
        Signal('head_loss_coefficient_trend', 's²/(m⁵·h)', 0.0, 0.0003, 0.00065),
        Signal('net_head_residual', 'm', 0.0, 0.27, -0.3),
    ),
    'C11': (
        Signal('power_residual', 'MW', 0.0, 0.45, -1.04),
        Signal('efficiency_residual', 'pp', 0.0, 0.7, -1.6),
        Signal('gate_opening_residual', 'pp', 0.0, 1.6, 0.8),
    ),
    'C12': (
        Signal('rough_region_dwell', '%', 8.0, 7.0, 16.0, True),
        Signal('rough_boundary_signed_distance', 'ratio', 0.16, 0.09, -0.17),
        Signal('tailwater_margin_residual', 'm', 0.0, 0.45, -0.55),
    ),
    'C13': (
        Signal('x_displacement_residual', 'µm RMS', 0.0, 5.0, 13.0),
        Signal('y_displacement_residual', 'µm RMS', 0.0, 5.5, 11.5),
        Signal('xy_displacement_amplitude_difference', 'µm RMS', 0.0, 3.0, 4.0),
    ),
    'C14': (
        Signal('pump_duty_residual', 'pp', 0.0, 5.5, 12.5),
        Signal('pit_fill_rate_residual', 'mm/min', 0.0, 1.3, 3.8),
        Signal('pump_start_count_per_hour', '1/h', 3.0, 1.2, 1.65, True),
    ),
    'C15': (
        Signal('seal_supply_flow_residual', 'L/s', 0.0, 0.45, -1.2),
        Signal('seal_supply_flow_p10_ratio', 'ratio', 0.98, 0.09, -0.19, True),
        Signal('seal_supply_flow_slope', '(L/s)/min', 0.0, 0.10, -0.12),
    ),
}

_BENCH_SIGNALS = {
    'C06': (
        Signal('primary_flow_at_load', 'L/min', nonnegative=True),
        Signal('pump_motor_power_at_load', 'W', nonnegative=True),
        Signal('supply_pressure_range', 'bar', nonnegative=True),
    ),
    'C07': (
        Signal('temperature_channel_3_mean', '°C'),
        Signal('temperature_channel_4_mean', '°C'),
        Signal('cooling_circuit_flow_mean', 'L/min', nonnegative=True),
    ),
    'C08': (
        Signal('pressure_channel_1_transition_std', 'bar', nonnegative=True),
        Signal('pressure_channel_2_transition_mean', 'bar', nonnegative=True),
        Signal('pressure_channel_3_transition_mean', 'bar', nonnegative=True),
    ),
}

_SITE_HYDRAULIC_SIGNALS = {
    'C06': (
        Signal('pump_cycle_rate_residual', '1/h'),
        Signal('pressure_decay_rate_residual', 'kPa/s'),
        Signal('actuator_duty_ratio', 'ratio', nonnegative=True),
    ),
    'C07': (
        Signal('oil_temperature_residual', '°C'),
        Signal('oil_temperature_trend', '°C/min'),
        Signal('coolant_flow_residual', 'L/s'),
    ),
    'C08': (
        Signal('open_travel_time_ratio', 'ratio', nonnegative=True),
        Signal('close_travel_time_ratio', 'ratio', nonnegative=True),
        Signal('slowest_stroke_time_ratio', 'ratio', nonnegative=True),
    ),
}

_BENCH_LABELS = {
    'C06': ('pump_leakage', 0, 'Injected internal pump leakage severity > 0'),
    'C07': ('cooler_condition', 100, 'Experimentally reduced hydraulic cooler condition < 100%'),
    'C08': ('valve_condition', 100, 'Experimentally degraded switching condition < 100%'),
}

_BENCH_LIMITS = {
    'C06': 'Uses pump leakage labels, flow, motor power and pressure range from a hydraulic bench. '
    'A governor installation requires separate cycle-count and pressure-decay inputs and its own validation.',
    'C07': 'Uses reduced bench oil cooling, two measured temperature channels and secondary flow. '
    'A governor sump requires a load-conditioned baseline and its own sensor placement verification.',
    'C08': 'Uses bench hydraulic switching labels and pressure transients around seconds 10–15. '
    'An inlet valve requires separate command and travel endpoint evidence by direction and actuator.',
}

_RULE_SIGNALS = {
    'C16': (
        Signal('candidate_lead_ms', 'ms'),
        Signal('candidate_margin_ms', 'ms', nonnegative=True),
        Signal('clock_uncertainty_ms', 'ms', nonnegative=True),
        Signal('evidence_coverage', 'ratio', nonnegative=True),
    ),
    'C17': (
        Signal('unit_match', '0/1', nonnegative=True),
        Signal('mapping_match', '0/1', nonnegative=True),
        Signal('scale_log10_error', 'decades'),
        Signal('expected_activity', '0/1', nonnegative=True),
        Signal('unchanged_ratio', 'ratio', nonnegative=True),
        Signal('missing_ratio', 'ratio', nonnegative=True),
        Signal('max_gap_ratio', 'ratio', nonnegative=True),
    ),
}

# Schema 1 snapshots shipped the evaluator settings implicitly. Keep these defaults frozen.
_LEGACY_RULE_SETTINGS = {
    'C16': {'minimum_evidence_coverage': 0.9, 'lead_uncertainty_multiplier': 1.0,
            'margin_uncertainty_multiplier': 2.0},
    'C17': {'scale_error_threshold': 0.30, 'frozen_ratio_threshold': 0.98,
            'missing_ratio_threshold': 0.15, 'max_gap_ratio_threshold': 3.0},
}
_RULE_SETTING_LIMITS = {
    'minimum_evidence_coverage': (0, 1),
    'lead_uncertainty_multiplier': (0, 100),
    'margin_uncertainty_multiplier': (0, 100),
    'scale_error_threshold': (1e-9, 12),
    'frozen_ratio_threshold': (1e-9, 1),
    'missing_ratio_threshold': (1e-9, 1),
    'max_gap_ratio_threshold': (1, 1e6),
}

_TEMPERATURE_PATTERN_REASONS = {
    'hottest_pad_residual': 'single_temperature_signal_dominates',
    'highest_rtd_residual': 'single_temperature_signal_dominates',
    'pad_group_mean_residual': 'temperature_group_signal_dominates',
    'rtd_cluster_residual': 'temperature_cluster_signal_dominates',
    'rtd_group_mean_residual': 'temperature_group_signal_dominates',
    'cooling_flow_residual': 'cooling_flow_signal_dominates',
}


@dataclass(frozen=True)
class Observation:
    group: str
    values: tuple[float, ...]
    positive: bool


def _feature_schema(signals):
    features = [signal.schema() for signal in signals]
    for feature in features:
        if feature['unit'] in ('%', 'ratio') and feature['key'] in {
            'rough_region_dwell', 'evidence_coverage', 'unchanged_ratio', 'missing_ratio', 'actuator_duty_ratio',
        }:
            feature['max'] = 100 if feature['unit'] == '%' else 1
        if feature['unit'] == '0/1':
            feature['choices'] = [0, 1]
    return features


def _synthetic_samples(case_id):
    signals = _SYNTHETIC_SIGNALS[case_id]
    splits = [[], [], []]
    for session in range(16):
        rng = Random(13007 * int(case_id[1:]) + 9173 * session)
        offsets = [rng.gauss(0.0, 0.38) for signal in signals]
        observations = splits[0 if session < 8 else 1 if session < 12 else 2]
        for _ in range(48):
            scenario = rng.choices(('normal', 'lookalike', 'fault'), weights=(0.52, 0.16, 0.32))[0]
            positive = scenario == 'fault'
            severity = max(0.12, rng.gauss(1.0, 0.42)) if positive else 0.0
            lookalike_index = rng.randrange(len(signals)) if scenario == 'lookalike' else -1
            context = rng.gauss(0.0, 1.0)
            values = []
            for index, signal in enumerate(signals):
                # A load/context effect, sensor noise and session offsets also affect normal windows.
                apparent_shift = severity if lookalike_index != index else rng.uniform(0.55, 1.35)
                baseline = signal.baseline + signal.noise * (offsets[index] + 0.18 * context)
                value = baseline + signal.shift * apparent_shift + rng.gauss(0.0, signal.noise)
                if signal.nonnegative:
                    value = max(0.0, value)
                if signal.unit == '%':
                    value = min(100, value)
                values.append(round(value, 9))
            observations.append(Observation(f'session-{session + 1:02d}', tuple(values), positive))
    metadata = {
        'kind': 'synthetic',
        'name': f'Synthetic hydro windows ({case_id})',
        'source': 'yont.io deterministic engineering scenario generator',
        'generator_version': 'synthetic-windows-v2' if case_id in _REVISED_SYNTHETIC_CASES else _DATASET_VERSION,
        'label': 'Scenario assignment before feature perturbation',
        'limitations': 'Synthetic feature windows with session drift, noise and benign look-alikes. '
        'A facility-specific historian baseline, labeling and shadow evaluation are still required.',
    }
    return metadata, 'Sequential synthetic sessions. All windows from each session stay together.', splits


def _bench_samples(case_id):
    metadata = _load_json('bench-provenance.json')
    asset = _DATA_DIR / 'uci447-cycle-features.csv'
    if hashlib.sha256(asset.read_bytes()).hexdigest() != metadata['derived_sha256']:
        raise ValueError('Hydraulic bench feature data failed its integrity check')
    label, nominal, meaning = _BENCH_LABELS[case_id]
    splits = [[], [], []]
    with asset.open(encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle):
            # Keep the entire controlled physical configuration together, even if revisited.
            group = '/'.join(row[field] for field in ('cooler_condition', 'valve_condition',
                                                      'pump_leakage', 'accumulator_pressure'))
            bucket = int(hashlib.sha256(f'uci447.group.v1/{group}'.encode()).hexdigest()[:8], 16) % 10
            partition = 0 if bucket < 6 else 1 if bucket < 8 else 2
            values = tuple(float(row[signal.key]) for signal in _BENCH_SIGNALS[case_id])
            splits[partition].append(Observation(group, values, int(row[label]) != nominal))
    metadata.update(label=meaning, limitations=_BENCH_LIMITS[case_id])
    grouping = 'Cycle-wise UCI 447 data split by all four controlled component conditions as one group. '
    grouping += 'Public source documents one bench campaign; no independent site or campaign validation.'
    return metadata, grouping, splits


def _sigmoid(x):
    return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, x))))


def _linear_score(values, centers, scales, weights, bias):
    linear = bias + sum((value - center) / scale * weight
                        for value, center, scale, weight in zip(values, centers, scales, weights, strict=True))
    return round(_sigmoid(linear), 10)


def _fit_logistic(case_id, features, train, calibration):
    columns = tuple(zip(*(row.values for row in train), strict=True))
    centers = [round(fmean(column), 12) for column in columns]
    scales = [round(max(pstdev(column), 1e-9), 12) for column in columns]
    normalized = [tuple((v - c) / s for v, c, s in zip(row.values, centers, scales, strict=True))
                  for row in train]
    weights = [0.0] * len(features)
    intercept = 0.0
    for _ in range(250):
        gradient = [0.0] * len(features)
        intercept_gradient = 0.0
        for row, observed in zip(normalized, train, strict=True):
            error = _sigmoid(intercept + sum(w * x for w, x in zip(weights, row, strict=True))) - observed.positive
            intercept_gradient += error
            for column, value in enumerate(row):
                gradient[column] += error * value
        intercept -= 0.24 * intercept_gradient / len(train)
        weights = [weight - 0.24 * (slope / len(train) + 0.024 * weight)
                   for weight, slope in zip(weights, gradient, strict=True)]
    weights = [round(weight, 12) for weight in weights]
    intercept = round(intercept, 12)
    calibration_scores = [(_linear_score(row.values, centers, scales, weights, intercept), row.positive)
                          for row in calibration]
    thresholds = [percent / 100 for percent in range(5, 96)]

    def calibration_objective(threshold):
        metrics = _metrics((score >= threshold, positive) for score, positive in calibration_scores)
        return metrics['f1'] or 0.0, metrics['precision'] or 0.0, threshold

    return {
        'case_id': case_id, 'schema_version': 1, 'algorithm': _LOGISTIC, 'features': features,
        'centers': centers, 'scales': scales, 'weights': weights, 'intercept': intercept,
        'threshold': max(thresholds, key=calibration_objective),
    }


def _number(value, name, minimum=-1e12, maximum=1e12):
    if type(value) not in (int, float) or not minimum <= value <= maximum or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number between {minimum} and {maximum}')
    return float(value)


def _features(model, features):
    schema = model.get('features')
    if not isinstance(schema, list) or not 1 <= len(schema) <= 24:
        raise ValueError('Invalid hydro model feature schema')
    if not all(isinstance(item, dict) and isinstance(item.get('key'), str) for item in schema):
        raise ValueError('Invalid hydro model features')
    names = [item['key'] for item in schema]
    if not isinstance(features, Mapping) or len(set(names)) != len(names) or set(features) != set(names):
        raise ValueError(f'Expected exactly these features: {", ".join(names)}')
    values = []
    for item in schema:
        key = item['key']
        minimum = _number(item.get('min', -1e12), f'{key} model minimum')
        maximum = _number(item.get('max', 1e12), f'{key} model maximum')
        value = _number(features[key], key, minimum, maximum)
        if 'choices' in item and (item['choices'] != [0, 1] or value not in (0.0, 1.0)):
            raise ValueError(f'{key} must be 0 or 1')
        values.append(value)
    return names, values


def _vector(model, key, length, minimum=-1e12):
    numbers = model.get(key)
    if not isinstance(numbers, list) or len(numbers) != length:
        raise ValueError(f'Invalid model {key}')
    return [_number(value, f'model {key}', minimum) for value in numbers]


def _evaluate_first_out_v1(features, settings):
    lead = features['candidate_lead_ms']
    margin = features['candidate_margin_ms']
    uncertainty = features['clock_uncertainty_ms']
    reasons = []
    if features['evidence_coverage'] < settings['minimum_evidence_coverage']:
        reasons.append('incomplete_event_evidence')
    if lead <= settings['lead_uncertainty_multiplier'] * uncertainty:
        reasons.append('order_before_trip_unresolved')
    if margin <= settings['margin_uncertainty_multiplier'] * uncertainty:
        reasons.append('competing_pre_trip_candidate')
    if reasons:
        return {'score': 0.0, 'anomaly': False, 'assessment': 'unresolved', 'reasons': reasons}
    return {
        'score': 1.0, 'anomaly': True, 'assessment': 'first_out_candidate',
        'reasons': ['candidate_precedes_trip', 'candidate_distinguishable_within_clock_resolution'],
        'event_sequence': [{'event': 'first_out_candidate', 'relative_to_trip_ms': -lead},
                           {'event': 'trip', 'relative_to_trip_ms': 0}],
        'candidate_margin_ms': margin,
        'clock_uncertainty_ms': uncertainty,
    }


def _evaluate_quality_v1(features, settings):
    checks = (
        (features['unit_match'] == 0, 'unit_mismatch'),
        (features['mapping_match'] == 0, 'mapping_mismatch'),
        (abs(features['scale_log10_error']) >= settings['scale_error_threshold'], 'scale_mismatch'),
        (features['expected_activity'] == 1 and features['unchanged_ratio'] >= settings['frozen_ratio_threshold'],
         'frozen_signal'),
        (features['missing_ratio'] >= settings['missing_ratio_threshold']
         or features['max_gap_ratio'] > settings['max_gap_ratio_threshold'], 'signal_gap'),
    )
    reasons = [reason for failed, reason in checks if failed]
    return {'score': len(reasons) / len(checks), 'anomaly': bool(reasons), 'reasons': reasons}


_RULE_EVALUATORS = {
    ('C16', _FIRST_OUT, 1): _evaluate_first_out_v1,
    ('C16', _FIRST_OUT, 2): _evaluate_first_out_v1,
    ('C17', _QUALITY, 1): _evaluate_quality_v1,
    ('C17', _QUALITY, 2): _evaluate_quality_v1,
}


def _rule_settings(case_id, model):
    legacy = _LEGACY_RULE_SETTINGS[case_id]
    if model['schema_version'] == 1:
        return legacy
    settings = model.get('rule_settings')
    if model['schema_version'] != 2 or not isinstance(settings, Mapping) or set(settings) != set(legacy):
        raise ValueError('Invalid hydro rule model schema or settings')
    return {key: _number(settings[key], f'model {key}', *_RULE_SETTING_LIMITS[key]) for key in legacy}


def predict_case(case_id, model, features):
    """Evaluate a JSON model snapshot against one complete window of finite numeric features."""
    if not isinstance(model, Mapping) or not isinstance(case_id, str) or model.get('case_id') != case_id:
        raise ValueError('Model does not match this hydro case or schema version')
    schema_version = model.get('schema_version')
    algorithm = model.get('algorithm')
    if type(schema_version) is not int or schema_version not in (1, 2) or not isinstance(algorithm, str):
        raise ValueError('Invalid hydro model schema or algorithm')
    names, values = _features(model, features)
    if case_id in _RULE_SIGNALS:
        required = [signal.key for signal in _RULE_SIGNALS[case_id]]
        if names != required:
            raise ValueError('Model features do not match the rule evaluator')
        evaluator = _RULE_EVALUATORS.get((case_id, algorithm, schema_version))
        if evaluator is None:
            raise ValueError('Model does not match the rule evaluator')
        mapped = dict(zip(names, values, strict=True))
        return evaluator(mapped, _rule_settings(case_id, model))
    if schema_version != 1 or algorithm != _LOGISTIC or case_id not in (_SYNTHETIC_SIGNALS | _BENCH_SIGNALS):
        raise ValueError('Unknown hydro case or model algorithm')
    centers = _vector(model, 'centers', len(names))
    scales = _vector(model, 'scales', len(names), 1e-9)
    weights = _vector(model, 'weights', len(names))
    intercept = _number(model.get('intercept'), 'model intercept')
    threshold = _number(model.get('threshold'), 'model threshold', 0, 1)
    score = _linear_score(values, centers, scales, weights, intercept)
    contributions = [(key, (x - center) / scale * weight)
                     for key, x, center, scale, weight in zip(names, values, centers, scales, weights, strict=True)]
    contributions.sort(key=lambda pair: abs(pair[1]), reverse=True)
    result = {
        'score': score, 'anomaly': score >= threshold, 'threshold': threshold,
        'contributions': [{'feature': key, 'log_odds': round(value, 8)} for key, value in contributions],
    }
    if case_id in ('C01', 'C04') and result['anomaly']:
        key, contribution = max(contributions, key=lambda pair: pair[1])
        if contribution > 0 and key in _TEMPERATURE_PATTERN_REASONS:
            result['reasons'] = [_TEMPERATURE_PATTERN_REASONS[key]]
    return result


def _first_out_samples():
    test = []
    rng = Random(460227)
    for sequence in range(144):
        # Scenario truth is assigned before perturbing observed order, timing and source coverage.
        scenario = rng.choices(('independent_pretrip', 'chain_consequence', 'undocumented_competitor'),
                               weights=(0.48, 0.31, 0.21))[0]
        positive = scenario == 'independent_pretrip'
        uncertainty = rng.uniform(3, 34)
        if positive:
            lead, margin, coverage = rng.gauss(138, 54), rng.gauss(122, 51), rng.uniform(0.83, 1.0)
        elif scenario == 'chain_consequence':
            lead, margin, coverage = rng.gauss(-39, 34), rng.gauss(112, 48), rng.uniform(0.88, 1.0)
        else:
            lead, margin, coverage = rng.gauss(112, 48), rng.gauss(18, 22), rng.uniform(0.78, 1.0)
        values = (lead + rng.uniform(-uncertainty, uncertainty), max(0.0, margin), uncertainty, coverage)
        test.append(Observation(f'trip-sequence-{sequence + 1:03d}', tuple(round(n, 6) for n in values), positive))
    metadata = {
        'kind': 'synthetic', 'name': 'Synthetic first-out trip sequences (C16)',
        'source': 'yont.io deterministic synthetic sequence replay', 'generator_version': _DATASET_VERSION,
        'label': 'Independently authored pre-trip candidate versus a follower or competing trigger',
        'limitations': 'Replay checks candidate ordering, clock uncertainty and coverage. A candidate points '
        'to evidence for review. It cannot establish the physical cause of a trip.',
    }
    return metadata, 'One complete synthetic trip sequence per test group. Fixed rules have no fitting.', [[], [], test]


def _quality_samples():
    from .hydro_quality import load_quality_test

    dataset, records = load_quality_test()
    names = tuple(signal.key for signal in _RULE_SIGNALS['C17'])
    test = [Observation(group, tuple(features[name] for name in names), positive)
            for group, features, positive in records]
    grouping = 'Disjoint public SCADA source windows. Injection truth is stored separately from rule inputs. '
    grouping += 'Fixed rules have no fitting or calibration.'
    return dataset, grouping, [[], [], test]


def _metrics(results):
    tp = tn = fp = fn = 0
    for prediction, expected in results:
        if prediction and expected:
            tp += 1
        elif prediction:
            fp += 1
        elif expected:
            fn += 1
        else:
            tn += 1

    def rate(numerator, denominator):
        return round(numerator / denominator, 6) if denominator else None

    return {
        'confusion': {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn},
        'positive_support': tp + fn, 'negative_support': tn + fp,
        'precision': rate(tp, tp + fp), 'recall': rate(tp, tp + fn), 'f1': rate(2 * tp, 2 * tp + fp + fn),
        'false_positive_rate': rate(fp, fp + tn),
    }


def _split_details(grouping, partitions):
    names = ('train', 'calibration', 'test')
    train_groups, calibration_groups, test_groups = [{row.group for row in rows} for rows in partitions]
    if train_groups & calibration_groups or train_groups & test_groups or calibration_groups & test_groups:
        raise ValueError('Hydro model evidence contains a group shared between partitions')
    return {
        **dict(zip(names, (len(rows) for rows in partitions), strict=True)),
        'grouping': grouping,
        'group_counts': dict(zip(names, map(len, (train_groups, calibration_groups, test_groups)), strict=True)),
        'positive_counts': dict(zip(names, (sum(row.positive for row in rows) for rows in partitions), strict=True)),
    }


def _digest(payload):
    data = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def _acceptance(metrics):
    eligible = (
        metrics['precision'] is not None and metrics['precision'] >= _MIN_PRECISION
        and metrics['recall'] is not None and metrics['recall'] >= _MIN_RECALL
        and min(metrics['positive_support'], metrics['negative_support']) >= _MIN_SUPPORT
    )
    return eligible, {
        'minimum_precision': _MIN_PRECISION, 'minimum_recall': _MIN_RECALL, 'minimum_class_support': _MIN_SUPPORT,
        'status': 'eligible' if eligible else 'below-threshold', 'scope': 'offline-replay-and-shadow-review',
    }


def train_case(case_id):
    """Rebuild the case's baseline from its packaged source and score its held-out evidence."""
    if case_id in _SYNTHETIC_SIGNALS:
        dataset, grouping, partitions = _synthetic_samples(case_id)
        schema = _feature_schema(_SYNTHETIC_SIGNALS[case_id])
    elif case_id in _BENCH_SIGNALS:
        dataset, grouping, partitions = _bench_samples(case_id)
        schema = _feature_schema(_BENCH_SIGNALS[case_id])
    elif case_id == 'C16':
        dataset, grouping, partitions = _first_out_samples()
        schema = _feature_schema(_RULE_SIGNALS[case_id])
    elif case_id == 'C17':
        dataset, grouping, partitions = _quality_samples()
        schema = _feature_schema(_RULE_SIGNALS[case_id])
    else:
        raise ValueError(f'Unknown hydro case: {case_id}')
    return _build_run(case_id, schema, dataset, grouping, partitions)


def site_feature_schema(case_id):
    """Return the features accepted in an uploaded replay for this hydro case."""
    if not isinstance(case_id, str):
        raise ValueError('Unknown hydro replay case')
    if case_id in _RULE_SIGNALS:
        return []
    signals = _SITE_HYDRAULIC_SIGNALS.get(case_id) or _SYNTHETIC_SIGNALS.get(case_id)
    if not signals:
        raise ValueError('Unknown hydro replay case')
    return _feature_schema(signals)


def train_uploaded_case(case_id, csv_text, source_kind):
    """Fit and evaluate a model on disjoint chronological groups from a labeled replay CSV."""
    schema = site_feature_schema(case_id)
    if not schema:
        raise ValueError('Labeled replay training is available for C01 through C15')
    if not isinstance(source_kind, str) or source_kind not in ('synthetic', 'bench', 'site-history'):
        raise ValueError('Replay source must be synthetic, bench or site-history')
    feature_names = [feature['key'] for feature in schema]
    checksum, episode_groups = parse_replay_csv(csv_text, feature_names)
    episodes = []
    feature_contract = {'features': schema}
    for index, group in enumerate(episode_groups, start=1):
        observations = []
        for row in group:
            try:
                features = dict(zip(feature_names, row.fields, strict=True))
                _, values = _features(feature_contract, features)
            except ValueError as error:
                raise ValueError(f'Line {row.line}: {error}') from None
            observations.append(Observation(f'episode-{index:04}', tuple(values), row.label))
        episodes.append(observations)

    train_end = len(episodes) * 3 // 5
    calibration_end = len(episodes) * 4 // 5
    episode_partitions = (episodes[:train_end], episodes[train_end:calibration_end], episodes[calibration_end:])
    partitions = [[item for episode in partition for item in episode] for partition in episode_partitions]
    for name, rows, minimum in zip(('Train', 'Calibration', 'Test'), partitions, (2, 2, 1), strict=True):
        positives = sum(row.positive for row in rows)
        if min(positives, len(rows) - positives) < minimum:
            raise ValueError(f'{name} split requires at least {minimum} window(s) per label')

    dataset = {
        'kind': 'uploaded-replay', 'name': f'Labeled hydro replay ({case_id})',
        'source': 'User supplied labeled replay', 'declared_source': source_kind,
        'label': 'Binary label supplied by the uploader', 'raw_sha256': checksum,
        'rows': sum(len(rows) for rows in partitions),
        'example_kind': 'class-wise held-out feature medians',
        'limitations': 'Source classification and labels are uploader declarations. '
        'The split measures performance on later uploaded episodes. Site operation requires local validation.',
    }
    grouping = 'Chronological nonoverlapping replay windows. Complete episode groups split 60/20/20 by group count.'
    return _build_run(case_id, schema, dataset, grouping, partitions)


def _build_run(case_id, schema, dataset, grouping, partitions):
    split = _split_details(grouping, partitions)
    dataset = {
        **dataset, 'evidence_sha256': _digest([
            [(row.group, row.values, row.positive) for row in rows] for rows in partitions
        ]),
    }
    train, calibration, test = partitions
    if case_id in _RULE_SIGNALS:
        algorithm = _FIRST_OUT if case_id == 'C16' else _QUALITY
        model = {'case_id': case_id, 'schema_version': 2, 'algorithm': algorithm, 'features': schema,
                 'rule_settings': dict(_LEGACY_RULE_SETTINGS[case_id])}
    else:
        model = _fit_logistic(case_id, schema, train, calibration)
        algorithm = _LOGISTIC
    names = [feature['key'] for feature in schema]
    windows = [dict(zip(names, row.values, strict=True)) for row in test]
    predictions = [predict_case(case_id, model, window) for window in windows]
    metrics = _metrics((result['anomaly'], row.positive) for result, row in zip(predictions, test, strict=True))
    if case_id == 'C16':
        metrics['unresolved_count'] = sum(result['assessment'] == 'unresolved' for result in predictions)
    examples = {}
    for label, positive in (('normal', False), ('anomaly', True)):
        if dataset['kind'] == 'uploaded-replay':
            rows = [row.values for row in test if row.positive == positive]
            columns = zip(*rows, strict=True)
            examples[label] = dict(zip(names, map(median, columns), strict=True))
            continue
        examples[label] = next(window for window, row in zip(windows, test, strict=True) if row.positive == positive)
        for window, row, prediction in zip(windows, test, predictions, strict=True):
            if row.positive == positive and prediction['anomaly'] == positive:
                examples[label] = window
                break
    eligible, acceptance = _acceptance(metrics)
    evidence = {
        'model': model, 'metrics': metrics, 'dataset': dataset, 'split': split, 'algorithm': algorithm,
        'features': schema, 'examples': examples, 'eligible': eligible, 'acceptance': acceptance,
    }
    return {**evidence, 'version': f'{_RELEASE_VERSION}-{_digest(evidence)}'}


def _load_json(filename):
    return json.loads((_DATA_DIR / filename).read_text(encoding='utf-8'))


@lru_cache(maxsize=1)
def _reference_payload():
    return _load_json('reference-runs.json')


def reference_run(case_id):
    """Return a detached copy of the published reference evidence after checking its digest."""
    evidence = _reference_payload().get(case_id)
    if evidence is None:
        raise ValueError(f'Unknown hydro case: {case_id}')
    payload = {key: value for key, value in evidence.items() if key != 'version'}
    if evidence['version'] != f'{_RELEASE_VERSION}-{_digest(payload)}':
        raise ValueError('Hydro reference evidence failed its integrity check')
    return json.loads(json.dumps(evidence, allow_nan=False))

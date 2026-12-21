"""Versioned normal-only operating-regime models and hydro stream evaluation."""

import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Mapping
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from random import Random
from statistics import fmean, median, pstdev

from .hydro_stream_model_c16 import C16_STREAM_SCHEMA, c16_rule_package, evaluate_c16, packet_provenance
from .hydro_stream_model_c16 import FEATURES as C16_FEATURES
from .hydro_stream_model_catalog import (
    C16_CATALOG_VERSION,
    CATALOG_VERSION,
    COMMON,
    EXISTING,
    EXTRA,
    SIGNALS,
    case_channels,
    channel_inventory,
)
from .hydro_stream_model_features import (
    InsufficientData,
    NotApplicable,
    feature_inventory,
    model_window,
    rule_window,
)
from .hydro_stream_model_synthetic import (
    CADENCE_SECONDS,
    GENERATOR_VERSION,
    WINDOW_SAMPLES,
    as_utc,
    sample_values,
    synthetic_readings,
)

__all__ = ['channel_inventory', 'predict_case_window', 'prepare_model', 'reference_model',
           'summary_indicators', 'synthetic_readings']

_BASE = datetime(2026, 1, 12, tzinfo=UTC)
_SCHEMA_VERSION = 1
_REGIME_NAMES = ('R1', 'R2', 'R3')
_ALGORITHM = 'regime-kmeans-robust-distance'
_RULE_ALGORITHMS = {'C16': 'first-out-rules', 'C17': 'data-quality-rules'}
_CALIBRATION_QUANTILE = 0.95
_ENVELOPE = (0.7, 0.65, 12)
_SUPPORTED_CADENCES = (CADENCE_SECONDS, 15)
REFERENCE_PACKAGES = Path(__file__).with_name('hydro_data') / 'stream-reference-models.json'


def _hash(payload):
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(text.encode()).hexdigest()


def _dist_squared(left, right):
    return sum((a - b)**2 for a, b in zip(left, right, strict=True))


def _nearest(point, centers):
    return min(range(len(centers)), key=lambda index: _dist_squared(point, centers[index]))


def _normalize(context, normalization):
    return [(value - center) / scale
            for value, center, scale in zip(context, normalization['center'], normalization['scale'], strict=True)]


def _replay(case_id, cadence_seconds):
    """Generate nonoverlapping windows from isolated chronological episodes."""
    id_number = int(case_id[1:])
    partitions = {'train': [], 'calibration': [], 'test': []}
    end_groups = (36, 60, 96)
    for group in range(end_groups[-1]):
        partition = 'train' if group < end_groups[0] else 'calibration' if group < end_groups[1] else 'test'
        if case_id in _RULE_ALGORITHMS and partition != 'test':
            continue
        seed = 37817 * id_number + group * 6101
        rng = Random(seed)
        positive = partition == 'test' and (group // 3) % 2 == 0
        # Some independently labeled interventions are near the normal operating envelope.
        severity = rng.uniform(0.06, 0.22) if group % 5 == 0 else rng.uniform(0.27, 1.25)
        start = _BASE + timedelta(hours=4 * group)
        for last in (16, 40, 64):
            frames = [sample_values(seed, index, (group + id_number) % 3,
                                    case_id if positive else None, severity if positive else 0.0,
                                    include_critical_soe=case_id == 'C16')
                      for index in range(last - WINDOW_SAMPLES + 1, last + 1)]
            observed_at = start + timedelta(seconds=last * cadence_seconds)
            partitions[partition].append((group, observed_at.isoformat(), frames, positive))
    return partitions


def _fit_centers(contexts):
    columns = tuple(zip(*contexts, strict=True))
    normalization = {'center': [round(fmean(col), 10) for col in columns],
                     'scale': [round(max(1e-8, pstdev(col)), 10) for col in columns]}
    # Power and guide vane opening distinguish load regimes; net head contributes at lower weight.
    normalization['scale'][1] *= 2.0
    points = [_normalize(context, normalization) for context in contexts]
    ordered = sorted(points, key=lambda point: point[0])
    centers = [ordered[len(ordered) * i // 6] for i in (1, 3, 5)]
    for _ in range(60):
        groups = [[] for _ in centers]
        for point in points:
            groups[_nearest(point, centers)].append(point)
        updated = [[round(fmean(col), 10) for col in zip(*group, strict=True)] if group else previous
                   for group, previous in zip(groups, centers, strict=True)]
        if updated == centers:
            break
        centers = updated
    return normalization, sorted(centers, key=lambda point: point[0])


def _group_features(contexts_and_features, normalization, centers):
    grouped = [[] for _ in centers]
    for context, features in contexts_and_features:
        grouped[_nearest(_normalize(context, normalization), centers)].append(features)
    return grouped


def _scales(columns, pooled_columns):
    result = []
    for column, pooled in zip(columns, pooled_columns, strict=True):
        center = median(column)
        dev = 1.4826 * median(abs(x - center) for x in column)
        floor = max(1e-8, pstdev(pooled) * 0.15)
        # Discrete duty fractions and dwell counters can have a zero median absolute deviation.
        result.append(round(max(dev or pstdev(column), floor), 12))
    return result


def _distance(features, regime):
    deviations = tuple(min(1e9, abs(value - center) / scale)
                       for value, center, scale in zip(features, regime['feature_center'],
                                                       regime['feature_scale'], strict=True))
    score = 0.65 * max(deviations) + 0.35 * math.sqrt(fmean(value * value for value in deviations))
    return round(score, 8), deviations


def _quantile(values, quantile):
    ordered = sorted(values)
    if not ordered:
        raise ValueError('A hydro regime has no independent calibration support')
    return ordered[min(len(ordered) - 1, math.ceil(quantile * len(ordered)) - 1)]


def _fit_regimes(train, calibration):
    normalization, centers = _fit_centers([context for context, _ in train])
    fit_groups = _group_features(train, normalization, centers)
    calibration_groups = _group_features(calibration, normalization, centers)
    context_distances = [[] for _ in centers]
    for context, _ in calibration:
        point = _normalize(context, normalization)
        nearest = _nearest(point, centers)
        context_distances[nearest].append(math.sqrt(_dist_squared(point, centers[nearest])))
    pooled = tuple(zip(*(values for _, values in train), strict=True))
    regimes = []
    for index, (name, center, values, calibrations) in enumerate(
        zip(_REGIME_NAMES, centers, fit_groups, calibration_groups, strict=True),
    ):
        if not values or not calibrations:
            raise ValueError(f'Operating regime {index + 1} requires train and calibration observations')
        columns = tuple(zip(*values, strict=True))
        regime = {
            'id': name, 'count': len(values), 'calibration_count': len(calibrations),
            'normalized_center': center,
            'center': {key: round(coordinate * scale + shift, 6)
                       for key, coordinate, scale, shift in zip(COMMON, center, normalization['scale'],
                                                                 normalization['center'], strict=True)},
            'feature_center': [round(median(column), 10) for column in columns],
            'feature_scale': _scales(columns, pooled),
        }
        regime['threshold'] = max(1.0, _quantile([_distance(item, regime)[0] for item in calibrations],
                                                _CALIBRATION_QUANTILE))
        regime['context_radius'] = round(max(context_distances[index]), 8)
        regimes.append(regime)
    return normalization, regimes


def _classification_metrics(observations):
    counts = {'tp': 0, 'tn': 0, 'fp': 0, 'fn': 0}
    for positive, anomaly in observations:
        counts[('t' if positive == anomaly else 'f') + ('p' if anomaly else 'n')] += 1
    tp, tn, fp, fn = (counts[key] for key in ('tp', 'tn', 'fp', 'fn'))

    def ratio(num, den):
        return round(num / den, 6) if den else None

    return {'confusion': counts, 'positive_support': tp + fn, 'negative_support': tn + fp,
            'precision': ratio(tp, tp + fp), 'recall': ratio(tp, tp + fn), 'f1': ratio(2 * tp, 2 * tp + fp + fn),
            'false_positive_rate': ratio(fp, fp + tn)}


def _silhouette(test_samples, model):
    normal_contexts = [_normalize(context, model['context_normalization'])
                       for context, positive in test_samples if not positive]
    centers = [regime['normalized_center'] for regime in model['regimes']]
    labels = [_nearest(point, centers) for point in normal_contexts]
    groups = [[point for point, label in zip(normal_contexts, labels, strict=True) if label == index]
              for index in range(len(centers))]
    scores = []
    for point, label in zip(normal_contexts, labels, strict=True):
        peers = groups[label]
        if len(peers) < 2:
            scores.append(0)
            continue
        same = sum(math.sqrt(_dist_squared(point, peer)) for peer in peers) / (len(peers) - 1)
        other = min(fmean(math.sqrt(_dist_squared(point, peer)) for peer in group)
                    for index, group in enumerate(groups) if index != label and group)
        scores.append((other - same) / max(same, other) if max(same, other) else 0.0)
    return round(fmean(scores), 6) if scores else None


def _predict_frames(case_id, frames, model):
    if case_id == 'C16' and model['schema_version'] == C16_STREAM_SCHEMA:
        return evaluate_c16(frames[-1], model['rule_model'])
    if case_id in _RULE_ALGORITHMS:
        from .hydro_models import predict_case

        inputs = rule_window(case_id, frames)
        result = predict_case(case_id, model['rule_model'], inputs)
        return {'regime': None, 'threshold': None, 'features': inputs, **result}
    context, features = model_window(case_id, frames)
    point = _normalize(context, model['context_normalization'])
    closest = _nearest(point, [item['normalized_center'] for item in model['regimes']])
    regime = model['regimes'][closest]
    score, deviations = _distance(features, regime)
    context_distance = round(math.sqrt(_dist_squared(point, regime['normalized_center'])), 8)
    contributions = [{'feature': field['key'], 'distance': round(value, 6)}
                     for field, value in zip(model['features'], deviations, strict=True)]
    contributions.sort(key=lambda item: item['distance'], reverse=True)
    return {'score': score, 'anomaly': score > regime['threshold'], 'regime': regime['id'],
            'threshold': regime['threshold'], 'reasons': [],
            'context_distance': context_distance, 'context_outlier': context_distance > regime['context_radius'],
            'features': dict(zip((field['key'] for field in model['features']), features, strict=True)),
            'contributions': contributions}


def _build_package(case_id, cadence_seconds):
    batches = _replay(case_id, cadence_seconds)
    splits = {name: len(rows) for name, rows in batches.items()}
    splits.update(group_counts={name: len({entry[0] for entry in rows}) for name, rows in batches.items()},
                  positive_counts={name: sum(entry[3] for entry in rows) for name, rows in batches.items()},
                  time_ranges={name: [rows[0][1], rows[-1][1]] if rows else None for name, rows in batches.items()},
                  grouping='Chronological group split. Train and calibration contain normal episodes only.')
    model = {
        'case_id': case_id, 'schema_version': C16_STREAM_SCHEMA if case_id == 'C16' else _SCHEMA_VERSION,
        'algorithm': _RULE_ALGORITHMS.get(case_id, _ALGORITHM), 'channels': list(case_channels(case_id)),
        'features': feature_inventory(case_id), 'splits': splits,
        'window': {'samples': 1 if case_id == 'C16' else WINDOW_SAMPLES, 'cadence_seconds': cadence_seconds},
        'dataset': {
            'kind': 'synthetic-hydro-stream', 'name': 'Independent anonymous hydro instrument episodes',
            'source': 'yont.io deterministic hydro stream scenario generator', 'version': GENERATOR_VERSION,
            'channel_version': CATALOG_VERSION,
            'label': 'Controlled physical intervention of mixed severity on independent test episodes only',
            'limitations': 'Synthetic replay evidence for the reference instrument model. Case mapping and '
                           'plant baselines require separate field verification.',
            'first_observation': next(rows[0][1] for rows in batches.values() if rows),
            'last_observation': batches['test'][-1][1],
        },
    }
    if case_id == 'C16':
        model.update(features=[{'key': key, 'unit': unit} for key, unit in C16_FEATURES],
                     rule_model=c16_rule_package(), regimes=[])
        model['dataset'].update(channel_version=C16_CATALOG_VERSION, critical_soe_delivery=packet_provenance(),
                                experimental_unit='Observation windows grouped by episode. A window score '
                                'does not represent an independent site trip.')
    elif case_id in _RULE_ALGORITHMS:
        from .hydro_models import reference_run

        rule_reference = reference_run(case_id)
        model['features'] = rule_reference['features']
        model['rule_model'] = rule_reference['model']
        model['regimes'] = []
        model['dataset']['rule_reference_version'] = rule_reference['version']
    else:
        train = [model_window(case_id, frames) for _, _, frames, _ in batches['train']]
        calibration = [model_window(case_id, frames) for _, _, frames, _ in batches['calibration']]
        normalization, regimes = _fit_regimes(train, calibration)
        model.update(context_normalization=normalization, regimes=regimes, calibration_quantile=_CALIBRATION_QUANTILE)
        if case_id == 'C12':
            model['operating_envelope'] = {'kind': 'demonstration', 'reference_head_m': 90,
                                           'reference_flow_m3_per_s': 76.5, 'upper_rough_boundary': 0.47}
    measured = [(positive, _predict_frames(case_id, frames, model)) for _, _, frames, positive in batches['test']]
    metrics = _classification_metrics((positive, result['anomaly']) for positive, result in measured)
    if case_id == 'C16':
        metrics['status_counts'] = dict(Counter(result['status'] for _, result in measured))
        metrics['unresolved_count'] = sum(result.get('assessment') == 'unresolved' for _, result in measured)
    metrics['silhouette'] = None if case_id in _RULE_ALGORITHMS else _silhouette([
        (model_window(case_id, frames)[0], positive) for _, _, frames, positive in batches['test']
    ], model)
    min_precision, min_recall, min_support = _ENVELOPE
    model['metrics'] = metrics
    model['eligible'] = ((metrics['precision'] or 0) >= min_precision and (metrics['recall'] or 0) >= min_recall
                         and min(metrics['positive_support'], metrics['negative_support']) >= min_support)
    model['acceptance'] = {'scope': 'synthetic-shadow', 'minimum_precision': min_precision,
                           'minimum_recall': min_recall, 'minimum_class_support': min_support}
    model['dataset']['split_sha256'] = _hash({name: [(group, at, positive) for group, at, _, positive in rows]
                                              for name, rows in batches.items()})
    model['dataset']['evidence_sha256'] = _hash(batches)
    model['version'] = _model_version(model)
    return model


def _model_version(evidence):
    return f'hydro-stream-v{evidence["schema_version"]}-{_hash(evidence)}'


def _case_and_cadence(case_id, cadence_seconds):
    if not isinstance(case_id, str) or case_id not in SIGNALS:
        raise ValueError('Unknown hydro stream case')
    if type(cadence_seconds) is not int or cadence_seconds not in _SUPPORTED_CADENCES:
        raise ValueError('Hydro stream packages are available at 5- or 15-second cadence')


@lru_cache(maxsize=34)
def _trained_model(case_id, cadence_seconds):
    return _build_package(case_id, cadence_seconds)


def prepare_model(case_id, *, cadence_seconds=CADENCE_SECONDS):
    """Fit an independently calibrated case package and return a serializable copy."""
    _case_and_cadence(case_id, cadence_seconds)
    return deepcopy(_trained_model(case_id, cadence_seconds))


def rebuild_model(case_id, *, cadence_seconds=CADENCE_SECONDS):
    """Repeat the fit and held-out evaluation without using a prior computation."""
    _case_and_cadence(case_id, cadence_seconds)
    return _build_package(case_id, cadence_seconds)


@lru_cache(maxsize=1)
def _read_reference_packages():
    payload = json.loads(REFERENCE_PACKAGES.read_text(encoding='utf-8'))
    if set(payload) != {str(cadence) for cadence in _SUPPORTED_CADENCES}:
        raise ValueError('Complete hydro stream cadence evidence is required')
    for cadence, packages in payload.items():
        if set(packages) != set(SIGNALS):
            raise ValueError('Complete hydro stream case evidence is required')
        for case_id, package in packages.items():
            evidence = {key: value for key, value in package.items() if key != 'version'}
            if (case_id != package['case_id'] or cadence != str(package['window']['cadence_seconds'])
                    or package['version'] != _model_version(evidence)):
                raise ValueError('Stored hydro stream reference evidence failed integrity verification')
    return payload


def _reference_model(case_id, cadence_seconds):
    _case_and_cadence(case_id, cadence_seconds)
    return _read_reference_packages()[str(cadence_seconds)][case_id]


def reference_model(case_id, *, cadence_seconds=CADENCE_SECONDS):
    """Return the frozen, digest-checked model package served by default."""
    return deepcopy(_reference_model(case_id, cadence_seconds))


def _reading_value(reading, expected_unit):
    value = reading.get('value')
    if (reading.get('quality', 'good') != 'good' or reading.get('unit', expected_unit) != expected_unit
            or type(value) not in (int, float) or not -1e12 <= value <= 1e12 or not math.isfinite(value)):
        return None
    return float(value)


def _reading_windows(readings, channels, sample_count, *, single_soe_source=False):
    frames = defaultdict(dict)
    conflicts = set()
    scopes = set()
    soe_sources = defaultdict(set)
    invalid_soe_tags = defaultdict(set)
    for reading in readings:
        if not isinstance(reading, Mapping):
            continue
        tag = reading.get('tag') or reading.get('signal')
        if not isinstance(tag, str) or (tag not in EXISTING and tag not in EXTRA):
            continue
        scope = reading.get('site_id'), reading.get('equipment_id')
        if all(isinstance(value, str) for value in scope):
            scopes.add(scope)
        try:
            timestamp = as_utc(reading.get('timestamp') or reading.get('source_time'))
        except (TypeError, ValueError):
            continue
        frame = frames[timestamp]
        if tag not in channels:
            continue
        expected_unit = (EXISTING.get(tag) or EXTRA[tag])[1]
        value = _reading_value(reading, expected_unit)
        if value is None:
            if single_soe_source:
                invalid_soe_tags[timestamp].add(tag)
            continue
        if single_soe_source:
            source = reading.get('source')
            soe_sources[timestamp].add(source if isinstance(source, str) else None)
        if tag in frame and value != frame[tag]:
            conflicts.add((timestamp, tag))
        frame[tag] = value
    if len(scopes) > 1:
        raise ValueError('A hydro stream window must be scoped to one unit')
    for timestamp, tag in conflicts:
        frames[timestamp].pop(tag, None)
        if single_soe_source:
            invalid_soe_tags[timestamp].add(tag)
    timestamps = sorted(frames)[-sample_count:]
    if single_soe_source:
        for timestamp in timestamps:
            for tag in invalid_soe_tags[timestamp]:
                frames[timestamp].setdefault(tag, None)
            if len(soe_sources[timestamp]) > 1:
                frames[timestamp]['_soe_source_conflict'] = True
    return timestamps, [frames[timestamp] for timestamp in timestamps]


def predict_case_window(case_id, readings, model=None):
    """Score recorded raw channels using this case's pinned model and trailing synchronized window."""
    model = _reference_model(case_id, CADENCE_SECONDS) if model is None else model
    if (not isinstance(model, Mapping) or not isinstance(case_id, str) or case_id not in SIGNALS
            or model.get('case_id') != case_id):
        raise ValueError('Hydro stream package does not match the requested case and schema')
    schema_version = model.get('schema_version')
    c16_v2 = case_id == 'C16' and schema_version == C16_STREAM_SCHEMA
    if type(schema_version) is not int or (schema_version != _SCHEMA_VERSION and not c16_v2):
        raise ValueError('Hydro stream package does not match the requested case and schema')
    channels = set(model['channels'])
    sample_count = model['window']['samples']
    cadence = model['window']['cadence_seconds']
    timestamps, frames = _reading_windows(readings, channels, sample_count, single_soe_source=c16_v2)
    empty = {'score': None, 'anomaly': False, 'regime': None, 'threshold': None}
    envelope = {'case_id': case_id, 'version': model['version'],
                'observed_at': timestamps[-1].isoformat() if timestamps else None}
    if c16_v2:
        return {**envelope, **_predict_frames(case_id, frames or [{}], model)}
    if len(frames) < sample_count:
        return {**envelope, **empty, 'status': 'insufficient_data', 'reasons': ['window_samples_missing']}
    if any((b - a).total_seconds() > cadence * 1.5 for a, b in zip(timestamps, timestamps[1:], strict=False)):
        return {**envelope, **empty, 'status': 'insufficient_data', 'reasons': ['window_cadence_gap']}
    try:
        result = _predict_frames(case_id, frames, model)
    except InsufficientData as error:
        return {**envelope, **empty, 'status': 'insufficient_data', 'reasons': [str(error)]}
    except NotApplicable as error:
        return {**envelope, **empty, 'status': 'not_applicable', 'reasons': [str(error)]}
    return {**envelope, 'status': 'ok', 'reasons': [], **result}


def summary_indicators(case_id, predictions):
    """Aggregate bare prediction results selected by the caller's site and time scope."""
    rows = list(predictions)
    states = Counter(row.get('status') for row in rows)
    scored = [row for row in rows if row.get('status') == 'ok']
    regimes = Counter(row.get('regime') for row in scored)
    anomalies = sum(bool(row.get('anomaly')) for row in scored)
    times = [row['observed_at'] for row in rows if row.get('observed_at')]
    return {
        'case_id': case_id, 'observations': len(rows), 'scored': len(scored), 'anomalies': anomalies,
        'context_outliers': sum(bool(row.get('context_outlier')) for row in scored),
        'insufficient': states['insufficient_data'], 'not_applicable': states['not_applicable'],
        'anomaly_rate': round(anomalies / len(scored), 6) if scored else None,
        'mean_score': round(fmean(row['score'] for row in scored), 6) if scored else None,
        'max_score': max((row['score'] for row in scored), default=None),
        'latest_observed_at': max(times, default=None), 'regimes': {name: regimes[name] for name in _REGIME_NAMES},
        'status_counts': {name: states[name] for name in ('ok', 'insufficient_data', 'not_applicable')},
    }

"""Offline-fitted CFB anomaly packages and bounded chronological inference."""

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

from .cfb_features import (
    CATALOG_VERSION,
    CLIP_FRACTION,
    CLIP_MIN_SAMPLES,
    CONTEXT_TAGS,
    CONTINUITY,
    RULE_SETTINGS,
    SIGNALS,
    FeedMeterClipping,
    InsufficientData,
    NotApplicable,
    archive_window,
    case_channels,
    case_context_channels,
    case_display_channels,
    channel_inventory,
    clipping_inventory,
    feature_inventory,
    operational_window,
)
from .cfb_synthetic import (
    BOILER_BLOWDOWN_FRACTION,
    CADENCE_SECONDS,
    CASES,
    GENERATOR_VERSION,
    rebase_event_times,
    sample_values,
    synthetic_frame,
)

__all__ = [
    'CADENCE_SECONDS', 'CASES', 'case_channels', 'case_context_channels', 'case_display_channels',
    'channel_inventory', 'prepare_model', 'predict_case_window', 'reference_model', 'synthetic_frame',
]

SAMPLE_COUNT = 8
REFERENCE_PACKAGES = Path(__file__).with_name('cfb_data') / 'reference-models.json'
_SCHEMA = 1
_SCOPE = 'synthetic-shadow'
_MODEL_CASES = CASES[:5]
_REGIMES = ('R1', 'R2', 'R3')
_STATES = ('ok', 'insufficient_data', 'not_applicable')
_START = datetime(2026, 1, 21, tzinfo=UTC)
_CALIBRATION_TAIL = 0.95


def _hash(payload):
    canonical = json.dumps(payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _version(package):
    return f'cfb-v{_SCHEMA}-{_hash({key: value for key, value in package.items() if key != "version"})}'


def _controls(case_id, group, split, positive):
    if positive:
        if (case_id == 'TC-04' and group % 5 in (0, 1)) or (case_id == 'TC-03' and group % 13 == 0):
            return 'range_limit'
        return 'matched'
    if case_id in _MODEL_CASES:
        choices = ['matched', 'deluge', 'surface_change', 'low_load', 'matched', 'mechanical_event']
        if split == 'test':
            choices.extend(('stopped', 'ramp') if case_id in CASES[2:5] else ('stopped', 'louvers_restricted'))
        return choices[group % len(choices)]
    options = {
        'TC-06': ('matched', 'mechanical_event'),
        'TC-07': ('mechanical_event', 'matched', 'mechanical_event'),
        'TC-08': ('matched', 'matched', 'archive_unavailable'),
        'TC-09': ('matched', 'archive_event', 'stopped', 'archive_unavailable'),
        'TC-10': ('matched', 'recorded_stop', 'planned_stop'),
        'TC-11': ('matched', 'mechanical_event', 'stopped', 'stale_fan_data'),
        'TC-12': ('matched', 'deluge'),
    }[case_id]
    return options[group % len(options)]


def _replay(case_id):
    """Later episodes are isolated before feature fitting, calibration or evaluation."""
    sets = {'train': [], 'calibration': [], 'test': []}
    for group in range(90):
        split = 'train' if group < 30 else 'calibration' if group < 54 else 'test'
        if case_id not in _MODEL_CASES and split != 'test':
            continue
        seed = 20809 * int(case_id[-2:]) + 4831 * group
        positive = split == 'test' and (group // 3) % 2 == 0
        rng = Random(seed)
        strength = rng.uniform(0.10, 0.36) if group % 5 == 0 else rng.uniform(0.52, 1.25)
        control = _controls(case_id, group, split, positive)
        # A stop has a single transition within an episode. Evaluate one aligned window for it.
        origin = _START + timedelta(hours=group * 4)
        for last in ((13,) if case_id == 'TC-10' else (13, 29, 45)):
            frames = [sample_values(seed, step, (group + int(case_id[-2:])) % 3, case_id if positive else None,
                                    strength if positive else 0, control)
                      for step in range(last - SAMPLE_COUNT + 1, last + 1)]
            for frame in frames:
                rebase_event_times(frame, int(origin.timestamp()))
            at = origin + timedelta(seconds=last * CADENCE_SECONDS)
            sets[split].append((group, at.isoformat(), frames, positive))
    return sets


def _squared(left, right):
    return sum((x - y)**2 for x, y in zip(left, right, strict=True))


def _normalize(row, normalizer):
    return tuple((x - center) / scale for x, center, scale
                 in zip(row, normalizer['center'], normalizer['scale'], strict=True))


def _nearest(point, centers):
    return min(range(len(centers)), key=lambda index: _squared(point, centers[index]))


def _kmeans(train):
    columns = list(zip(*(context for context, _ in train), strict=True))
    normalizer = {'center': [round(fmean(col), 9) for col in columns],
                  'scale': [round(max(1e-9, pstdev(col)), 9) for col in columns]}
    # Similar loads define the operating bands, with ambient/process context retained.
    normalizer['scale'][1] *= 1.6
    normalizer['scale'][2] *= 1.6
    points = sorted(_normalize(ctx, normalizer) for ctx, _ in train)
    centers = [points[len(points) * rank // 6] for rank in (1, 3, 5)]
    for _ in range(60):
        groups = [[] for _ in centers]
        for point in points:
            groups[_nearest(point, centers)].append(point)
        updated = [tuple(round(fmean(col), 9) for col in zip(*group, strict=True)) if group else center
                   for group, center in zip(groups, centers, strict=True)]
        if updated == centers:
            break
        centers = updated
    return normalizer, sorted(centers)


def _distance(values, cluster):
    contributions = [min(1e8, abs(value - center) / scale)
                     for value, center, scale in zip(values, cluster['feature_center'],
                                                     cluster['feature_scale'], strict=True)]
    score = 0.60 * max(contributions) + 0.40 * math.sqrt(fmean(value * value for value in contributions))
    return round(score, 8), contributions


def _quantile(values, fraction):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * fraction) - 1)]


def _fit_clusters(case_id, train, calibration):
    normalizer, centers = _kmeans(train)
    buckets = [[[], []] for _ in centers]
    for index, dataset in enumerate((train, calibration)):
        for context, values in dataset:
            point = _normalize(context, normalizer)
            buckets[_nearest(point, centers)][index].append((point, values))
    pooled = list(zip(*(values for _, values in train), strict=True))
    clusters = []
    for name, center, (fit, cal) in zip(_REGIMES, centers, buckets, strict=True):
        if not fit or not cal:
            raise ValueError('CFB regime has no fit or threshold calibration support')
        local = list(zip(*(values for _, values in fit), strict=True))
        scales = [max(1.4826 * median(abs(x - median(col)) for x in col), pstdev(all_values) * 0.15, 1e-8)
                  for col, all_values in zip(local, pooled, strict=True)]
        cluster = {
            'id': name, 'count': len(fit), 'calibration_count': len(cal),
            'normalized_center': list(center),
            'center': dict(zip(CONTEXT_TAGS[case_id],
                               (round(value * scale + base, 6) for value, scale, base in
                                zip(center, normalizer['scale'], normalizer['center'], strict=True)), strict=True)),
            'feature_center': [round(median(col), 9) for col in local],
            'feature_scale': [round(scale, 12) for scale in scales],
            'context_radius': round(max(math.sqrt(_squared(point, center)) for point, _ in cal), 8),
        }
        cluster['threshold'] = max(1.0, _quantile([_distance(values, cluster)[0] for _, values in cal], _CALIBRATION_TAIL))
        clusters.append(cluster)
    return normalizer, clusters


def _unscored(status, reason):
    return {'status': status, 'anomaly': False, 'score': None, 'regime': None, 'threshold': None, 'reasons': [reason]}


def _evaluate(case_id, frames, package):
    if any(frame.get(CONTINUITY) == 0 for frame in frames):
        return _unscored('not_applicable', 'synthetic_episode_boundary')
    try:
        if case_id not in _MODEL_CASES:
            return archive_window(case_id, frames, package['rule_settings'])
        context, values = operational_window(case_id, frames)
    except FeedMeterClipping as evidence:
        return {'status': 'ok', 'anomaly': True, 'score': 1.0, 'regime': None, 'threshold': None,
                'assessment': 'flowmeter_clipping', 'efficiency_status': 'insufficient_data',
                'reasons': [str(evidence)], 'features': evidence.features}
    except InsufficientData as error:
        return _unscored('insufficient_data', str(error))
    except NotApplicable as error:
        return _unscored('not_applicable', str(error))
    point = _normalize(context, package['context_normalization'])
    clusters = package['clusters']
    cluster = clusters[_nearest(point, [c['normalized_center'] for c in clusters])]
    score, contributions = _distance(values, cluster)
    keys = [field['key'] for field in package['features']]
    context_distance = round(math.sqrt(_squared(point, cluster['normalized_center'])), 8)
    return {
        'status': 'ok', 'anomaly': score > cluster['threshold'], 'score': score, 'regime': cluster['id'],
        'threshold': cluster['threshold'], 'reasons': [], 'context_distance': context_distance,
        'context_outlier': context_distance > cluster['context_radius'],
        **({'efficiency_status': 'ok'} if case_id == 'TC-04' else {}),
        'features': dict(zip(keys, values, strict=True)),
        'contributions': sorted([{'feature': key, 'distance': round(value, 6)}
                                 for key, value in zip(keys, contributions, strict=True)],
                                key=lambda item: item['distance'], reverse=True),
    }


def _silhouette(contexts, package):
    points = [_normalize(ctx, package['context_normalization']) for ctx in contexts]
    centers = [item['normalized_center'] for item in package['clusters']]
    labels = [_nearest(point, centers) for point in points]
    groups = [[point for point, label in zip(points, labels, strict=True) if label == index]
              for index in range(len(centers))]
    if sum(bool(group) for group in groups) < 2:
        return None
    values = []
    for point, label in zip(points, labels, strict=True):
        if len(groups[label]) == 1:
            values.append(0.0)
            continue
        within = sum(math.sqrt(_squared(point, other)) for other in groups[label]) / (len(groups[label]) - 1)
        other_distance = min(fmean(math.sqrt(_squared(point, other)) for other in group)
                             for index, group in enumerate(groups) if index != label and group)
        values.append((other_distance - within) / max(within, other_distance) if max(within, other_distance) else 0.0)
    return round(fmean(values), 6) if values else None


def _operational_rows(case_id, rows, *, normal_only=False):
    valid = []
    for _, _, frames, positive in rows:
        if normal_only and positive:
            continue
        try:
            valid.append(operational_window(case_id, frames))
        except (InsufficientData, NotApplicable):
            continue
    return valid


def _metrics(case_id, test, package):
    totals = Counter()
    statuses = Counter()
    clipping = 0
    for _, _, frames, positive in test:
        prediction = _evaluate(case_id, frames, package)
        statuses[prediction['status']] += 1
        clipping += prediction.get('assessment') == 'flowmeter_clipping'
        if prediction['status'] == 'ok':
            anomaly = prediction['anomaly']
            totals[('t' if anomaly == positive else 'f') + ('p' if anomaly else 'n')] += 1
    tp, tn, fp, fn = (totals[name] for name in ('tp', 'tn', 'fp', 'fn'))
    positives = sum(row[3] for row in test)

    def ratio(num, den):
        return round(num / den, 6) if den else None

    normal_contexts = [context for context, _ in _operational_rows(case_id, test, normal_only=True)] if case_id in _MODEL_CASES else []
    return {
        'confusion': {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn},
        'precision': ratio(tp, tp + fp), 'recall': ratio(tp, tp + fn), 'recall_all': ratio(tp, positives),
        'f1': ratio(2 * tp, 2 * tp + fp + fn), 'false_positive_rate': ratio(fp, fp + tn),
        'positive_support': positives, 'negative_support': len(test) - positives,
        'status_counts': {key: statuses[key] for key in _STATES}, 'coverage': ratio(statuses['ok'], len(test)),
        'silhouette': _silhouette(normal_contexts, package) if normal_contexts else None,
        **({'flowmeter_clipping_findings': clipping} if case_id == 'TC-04' else {}),
    }


def prepare_model(case_id):
    """Reproduce this case's benchmark without using its test labels for fitting or calibration."""
    channels = case_channels(case_id)
    partitions = _replay(case_id)
    fitted = case_id in _MODEL_CASES
    model = {
        'case_id': case_id, 'schema_version': _SCHEMA, 'scope': _SCOPE, 'channels': list(channels),
        'context_channels': list(case_context_channels(case_id)),
        'kind': 'anomaly_model' if fitted else 'archive_check',
        'algorithm': 'regime-kmeans-robust-distance' if fitted else 'deterministic-archive-check',
        'features': feature_inventory(case_id), 'clusters': [],
        'window': {'samples': SAMPLE_COUNT, 'cadence_seconds': CADENCE_SECONDS},
        'split': {
            **{name: len(rows) for name, rows in partitions.items()},
            'group_counts': {name: len({row[0] for row in rows}) for name, rows in partitions.items()},
            'positive_counts': {name: sum(row[3] for row in rows) for name, rows in partitions.items()},
            'time_ranges': {name: [rows[0][1], rows[-1][1]] if rows else None for name, rows in partitions.items()},
            'grouping': 'Disjoint chronological episodes. Fit and threshold calibration use normal episodes only.',
        },
        'dataset': {
            'kind': 'synthetic-cfb-physics', 'version': GENERATOR_VERSION, 'channel_version': CATALOG_VERSION,
            'name': 'Anonymous coupled CFB operation and archived-event replay',
            'source': 'Deterministic water and energy balances, operating regimes and independent archive scenarios',
            'limitations': 'Synthetic shadow benchmark. Requires local reference curves, instrumentation and '
                           'event validation for field interpretation.',
            'evidence_sha256': _hash(partitions),
            'split_sha256': _hash({name: [(group, at, positive) for group, at, _, positive in rows]
                                   for name, rows in partitions.items()}),
        },
    }
    if fitted:
        train = _operational_rows(case_id, partitions['train'])
        calibration = _operational_rows(case_id, partitions['calibration'])
        normalizer, clusters = _fit_clusters(case_id, train, calibration)
        model.update(clusters=clusters, context_normalization=normalizer, calibration_quantile=_CALIBRATION_TAIL,
                     available_fit_windows=len(train), available_calibration_windows=len(calibration))
        if case_id == 'TC-04':
            model['diagnostic_features'] = clipping_inventory()
            model['clipping_check'] = {'range_fraction': CLIP_FRACTION, 'minimum_samples': CLIP_MIN_SAMPLES,
                                       'scope': 'flowmeter-data-quality'}
    else:
        model['rule_settings'] = RULE_SETTINGS[case_id].copy()
    if case_id == 'TC-11':
        model['context_diagnostics'] = {
            'cfb_boiler_steam_balance_residual': {
                'nominal_blowdown_fraction': BOILER_BLOWDOWN_FRACTION,
                'formula': 'boiler feedwater + spray water − boiler steam − nominal blowdown',
                'tr': 'Nominal blöf varsayımıyla hesaplanan sentetik kütle dengesi. Fan skorunu etkilemez.',
                'en': 'Synthetic mass balance with nominal blowdown. Independent of fan scoring.',
            },
        }
    model['metrics'] = m = _metrics(case_id, partitions['test'], model)
    model['acceptance'] = {'scope': _SCOPE, 'minimum_precision': 0.7, 'minimum_recall_all': 0.65,
                           'minimum_test_support_per_class': 12}
    model['eligible'] = ((m['precision'] or 0) >= 0.7 and (m['recall_all'] or 0) >= 0.65
                         and min(m['positive_support'], m['negative_support']) >= 12)
    model['version'] = _version(model)
    return model


@lru_cache(maxsize=1)
def _frozen_packages():
    result = json.loads(REFERENCE_PACKAGES.read_text(encoding='utf-8'))
    if set(result) != set(CASES):
        raise ValueError('All CFB reference packages are required')
    for case_id, package in result.items():
        if package['case_id'] != case_id or package['version'] != _version(package):
            raise ValueError('Frozen CFB model package failed integrity verification')
    return result


def reference_model(case_id):
    """Return a detached, version-checked JSON benchmark package."""
    case_channels(case_id)
    return deepcopy(_frozen_packages()[case_id])


def _timestamp(value):
    if type(value) is int:
        return datetime.fromtimestamp(value, UTC)
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError('Timestamp with timezone required')
    return value.astimezone(UTC)


def _read_window(readings, channels):
    frames = defaultdict(dict)
    conflicts = set()
    scopes = set()
    for row in readings:
        if not isinstance(row, Mapping):
            continue
        tag = row.get('tag') or row.get('signal')
        if not isinstance(tag, str) or tag not in channels:
            continue
        scope = (row.get('site_id'), row.get('equipment_id'))
        if all(isinstance(item, str) for item in scope):
            scopes.add(scope)
        try:
            stamp = _timestamp(row.get('timestamp', row.get('source_time')))
        except (TypeError, ValueError, OverflowError, OSError):
            continue
        frame = frames[stamp]
        if row.get('quality', 'good') != 'good':
            continue
        unit = SIGNALS[tag][0]
        value = row.get('normalized_value', row.get('value'))
        if row.get('normalized_unit', row.get('unit', unit)) != unit or type(value) not in (float, int):
            continue
        if not -1e10 <= value <= 1e10 or not math.isfinite(value):
            continue
        if tag in frame and frame[tag] != value:
            conflicts.add((stamp, tag))
        frame[tag] = float(value)
    if len(scopes) > 1:
        raise ValueError('A CFB scoring window must contain one unit scope')
    for stamp, tag in conflicts:
        frames[stamp].pop(tag, None)
    stamps = sorted(frames)[-SAMPLE_COUNT:]
    return stamps, [frames[stamp] for stamp in stamps]


def predict_case_window(case_id, readings, model=None):
    """Score eight recorded slots using the pinned case parameters and no archive writes."""
    channels = case_channels(case_id)
    package = _frozen_packages()[case_id] if model is None else model
    if (not isinstance(package, Mapping) or package.get('case_id') != case_id
            or package.get('schema_version') != _SCHEMA):
        raise ValueError('CFB model does not match this case and schema')
    stamps, frames = _read_window(readings, set(channels))
    envelope = {'case_id': case_id, 'version': package['version'],
                'observed_at': stamps[-1].isoformat() if stamps else None}
    if len(stamps) < SAMPLE_COUNT:
        return {**envelope, **_unscored('insufficient_data', 'window_samples_missing')}
    if any((b - a).total_seconds() != CADENCE_SECONDS for a, b in zip(stamps[:-1], stamps[1:], strict=True)):
        return {**envelope, **_unscored('insufficient_data', 'window_cadence_gap')}
    return {**envelope, **_evaluate(case_id, frames, package)}

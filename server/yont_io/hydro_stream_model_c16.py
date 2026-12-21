"""Pinned critical-source delivery and interval rules for the continuous C16 stream."""

import math
from decimal import Decimal
from random import Random

from .hydro_stream_model_catalog import CRITICAL_SOE_MASK_SIGNAL

C16_STREAM_SCHEMA = 2
PACKET_VERSION = 'hydro-synthetic-soe-packet-v1'
PACKET_OFFSET_LIMIT_MS = 10_000
RECORD_DROP_PROBABILITY = 0.01
CRITICAL_GROUPS = (
    (1, 'protection_soe', ('pretrip_protection_state', 'candidate_edges', 'recorder_heartbeat')),
    (2, 'unit_permissives', ('pretrip_unit_state', 'permissive_snapshot', 'transition_marker')),
    (4, 'trip_feedback', ('pretrip_breaker_state', 'feedback_heartbeat', 'trip_anchor')),
)
REQUIRED_MASK = sum(bit for bit, _, _ in CRITICAL_GROUPS)
FEATURES = (
    ('candidate_a_offset_ms', 'ms'), ('candidate_b_offset_ms', 'ms'), ('clock_uncertainty_ms', 'ms'),
    ('critical_mask', 'bitmask'), ('archive_coverage_ratio', 'ratio'),
)


def critical_soe_deliveries(seed, packet_number):
    """Return the raw record receipts from each independent pre-trip source group."""
    records = {}
    for bit, name, expected in CRITICAL_GROUPS:
        stream = Random(f'{PACKET_VERSION}/{seed}/{packet_number}/{bit}')
        records[name] = tuple(record for record in expected if stream.random() >= RECORD_DROP_PROBABILITY)
    return records


def critical_soe_mask(seed, packet_number):
    records = critical_soe_deliveries(seed, packet_number)
    return sum(bit for bit, name, expected in CRITICAL_GROUPS if records[name] == expected)


def c16_rule_package():
    return {
        'schema_version': 1,
        'algorithm': 'critical-soe-intervals',
        'rule_settings': {'required_critical_mask': REQUIRED_MASK, 'packet_offset_limit_ms': PACKET_OFFSET_LIMIT_MS},
    }


def packet_provenance():
    return {
        'version': PACKET_VERSION, 'record_drop_probability': RECORD_DROP_PROBABILITY,
        'packet_offset_limit_ms': PACKET_OFFSET_LIMIT_MS,
        'critical_groups': [{'bit': bit, 'group': group, 'records': list(records)} for bit, group, records in CRITICAL_GROUPS],
    }


def _finite(value, minimum=-math.inf, maximum=math.inf):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        return None
    try:
        return float(value) if math.isfinite(value) else None
    except OverflowError:
        return None


def _candidate_intervals(offsets, uncertainty):
    spread = Decimal(str(uncertainty))
    return [{
        'event': 'candidate', 'source': source, 'relative_to_trip_ms': offset,
        'lower_ms': float(Decimal(str(offset)) - spread), 'upper_ms': float(Decimal(str(offset)) + spread),
    } for source, offset in sorted(offsets.items(), key=lambda item: (item[1], item[0]))]


def evaluate_c16(frame, rule_model):
    """Evaluate one opening packet without promoting uncertain or partial evidence."""
    if rule_model.get('schema_version') != 1 or rule_model.get('algorithm') != 'critical-soe-intervals':
        raise ValueError('Unsupported C16 stream rule model')
    settings = rule_model['rule_settings']
    if settings != c16_rule_package()['rule_settings']:
        raise ValueError('C16 stream rule settings do not match this packet version')
    threshold = PACKET_OFFSET_LIMIT_MS
    raw_trip = _finite(frame.get('hm_soe_trip_present'), 0, 1)
    coverage = _finite(frame.get('hm_soe_coverage'), 0, 1)
    result = {
        'status': 'insufficient_data', 'assessment': 'unresolved', 'trip_observed': None,
        'score': None, 'anomaly': False, 'regime': None, 'threshold': None,
        'candidate_source': None, 'candidate_offsets_ms': {'A': None, 'B': None},
        'critical_mask': None, 'critical_groups_missing': None, 'candidate_margin_ms': None,
        'clock_uncertainty_ms': None, 'pretrip_lower_bound_ms': None, 'event_sequence': [],
        'archive_coverage_ratio': coverage, 'reasons': [],
    }
    if raw_trip not in (0, 1):
        reason = 'soe_trip_state_invalid' if 'hm_soe_trip_present' in frame else 'soe_trip_state_missing'
        return {**result, 'reasons': [reason]}
    result['trip_observed'] = raw_trip == 1
    if not result['trip_observed']:
        result.pop('assessment')
        return {**result, 'status': 'not_applicable', 'reasons': ['trip_evidence_unavailable']}
    if frame.get('_soe_source_conflict'):
        return {**result, 'reasons': ['soe_source_scope_mismatch']}

    offsets = {'A': _finite(frame.get('hm_soe_first_offset'), -threshold, threshold),
               'B': _finite(frame.get('hm_soe_second_offset'), -threshold, threshold)}
    uncertainty = _finite(frame.get('hm_soe_clock_uncertainty'), 0)
    raw_mask = _finite(frame.get(CRITICAL_SOE_MASK_SIGNAL), 0, REQUIRED_MASK)
    result.update(candidate_offsets_ms=offsets, clock_uncertainty_ms=uncertainty)
    reasons = result['reasons']
    if raw_mask is None or not raw_mask.is_integer():
        reason = 'critical_soe_mask_invalid' if CRITICAL_SOE_MASK_SIGNAL in frame else 'critical_soe_mask_missing'
        reasons.append(reason)
    else:
        mask = int(raw_mask)
        missing = [group for bit, group, _ in CRITICAL_GROUPS if not mask & bit]
        result.update(critical_mask=mask, critical_groups_missing=missing)
        if missing:
            reasons.append('critical_soe_groups_missing')
    if None in offsets.values():
        reasons.append('soe_candidate_timestamp_invalid')
    if uncertainty is None:
        reasons.append('soe_clock_uncertainty_invalid')
    if None in offsets.values() or uncertainty is None:
        return result

    earliest, other = _candidate_intervals(offsets, uncertainty)
    trip = {'event': 'trip', 'source': 'trip_feedback', 'relative_to_trip_ms': 0, 'lower_ms': 0, 'upper_ms': 0}
    result['event_sequence'] = sorted([earliest, other, trip], key=lambda item: item['relative_to_trip_ms'])
    result['candidate_margin_ms'] = other['relative_to_trip_ms'] - earliest['relative_to_trip_ms']
    result['pretrip_lower_bound_ms'] = -earliest['upper_ms']
    if reasons:
        return result

    result.update(status='ok', score=0.0)
    if earliest['upper_ms'] >= 0:
        reasons.append('order_before_trip_unresolved')
    if earliest['upper_ms'] >= other['lower_ms']:
        reasons.append('competing_pre_trip_candidate')
    if reasons:
        return result
    earliest['event'] = 'first_out_candidate'
    other['event'] = 'competing_candidate'
    return {**result, 'score': 1.0, 'anomaly': True, 'assessment': 'first_out_candidate',
            'candidate_source': earliest['source'],
            'reasons': ['candidate_precedes_trip', 'candidate_distinguishable_within_clock_resolution']}

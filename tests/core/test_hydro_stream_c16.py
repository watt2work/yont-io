import pytest
from yont_io.hydro_models import reference_run
from yont_io.hydro_stream_model_c16 import CRITICAL_GROUPS, critical_soe_deliveries
from yont_io.hydro_stream_model_synthetic import sample_values
from yont_io.hydro_stream_models import channel_inventory, predict_case_window, prepare_model, reference_model

_AT = '2026-04-22T02:00:00+00:00'
_KEYS = (
    'hm_soe_trip_present', 'hm_soe_first_offset', 'hm_soe_second_offset', 'hm_soe_clock_uncertainty', 'hm_soe_coverage',
    'hm_soe_critical_mask',
)


def _frame(*, trip=1, a=-110, b=-60, u=10, coverage=0.4, mask=7):
    return [{'tag': tag, 'value': value, 'timestamp': _AT}
            for tag, value in zip(_KEYS, (trip, a, b, u, coverage, mask), strict=True) if value is not None]


def _score(**overrides):
    return predict_case_window('C16', _frame(**overrides), reference_model('C16', cadence_seconds=15))


def test_v2_can_select_b_with_complete_critical_sources_and_low_overall_archive_coverage():
    result = _score(a=-20, b=-120, coverage=0.1)
    assert result['status'] == 'ok' and result['assessment'] == 'first_out_candidate'
    assert result['score'] == 1 and result['anomaly'] and result['trip_observed'] is True
    assert result['candidate_source'] == 'B'
    assert result['candidate_offsets_ms'] == {'A': -20, 'B': -120}
    assert result['critical_mask'] == 7 and result['critical_groups_missing'] == []
    assert result['archive_coverage_ratio'] == 0.1
    assert result['candidate_margin_ms'] == 100 and result['pretrip_lower_bound_ms'] == 110
    assert result['event_sequence'] == [
        {'event': 'first_out_candidate', 'source': 'B', 'relative_to_trip_ms': -120, 'lower_ms': -130, 'upper_ms': -110},
        {'event': 'competing_candidate', 'source': 'A', 'relative_to_trip_ms': -20, 'lower_ms': -30, 'upper_ms': -10},
        {'event': 'trip', 'source': 'trip_feedback', 'relative_to_trip_ms': 0, 'lower_ms': 0, 'upper_ms': 0},
    ]


@pytest.mark.parametrize(('overrides', 'reason', 'trip_observed'), [
    ({'mask': None}, 'critical_soe_mask_missing', True),
    ({'mask': 7.2}, 'critical_soe_mask_invalid', True),
    ({'mask': 8}, 'critical_soe_mask_invalid', True),
    ({'mask': 3}, 'critical_soe_groups_missing', True),
    ({'trip': None}, 'soe_trip_state_missing', None),
    ({'trip': 0.25}, 'soe_trip_state_invalid', None),
    ({'a': None}, 'soe_candidate_timestamp_invalid', True),
    ({'a': -99_999}, 'soe_candidate_timestamp_invalid', True),
    ({'u': -0.01}, 'soe_clock_uncertainty_invalid', True),
])
def test_missing_partial_and_invalid_evidence_never_assert_first_out(overrides, reason, trip_observed):
    result = _score(**overrides)
    assert result['status'] == 'insufficient_data' and result['assessment'] == 'unresolved'
    assert result['score'] is None and not result['anomaly'] and result['trip_observed'] is trip_observed
    assert result['candidate_source'] is None and reason in result['reasons']
    assert all(event['event'] != 'first_out_candidate' for event in result['event_sequence'])
    if overrides == {'mask': 3}:
        assert result['critical_groups_missing'] == ['trip_feedback']
    elif reason.startswith('critical_soe_mask_'):
        assert result['critical_groups_missing'] is None


@pytest.mark.parametrize(('a', 'b', 'u', 'reason'), [
    (-110, -110, 0, 'competing_pre_trip_candidate'),
    (-30, -10, 10, 'competing_pre_trip_candidate'),
    (-0.3, -0.1, 0.1, 'competing_pre_trip_candidate'),
    (0, 50, 0, 'order_before_trip_unresolved'),
    (-120, -60, 5_000, 'order_before_trip_unresolved'),
])
def test_ties_overlapping_uncertainty_and_unresolved_pretrip_intervals_abstain(a, b, u, reason):
    result = _score(a=a, b=b, u=u)
    assert result['status'] == 'ok' and result['assessment'] == 'unresolved'
    assert result['score'] == 0 and not result['anomaly']
    assert result['trip_observed'] is True and result['candidate_source'] is None
    assert reason in result['reasons']


def test_known_no_trip_is_not_applicable_even_without_candidate_metadata():
    result = _score(trip=0, a=None, b=None, u=None, mask=None)
    assert result['status'] == 'not_applicable' and result['trip_observed'] is False
    assert result['candidate_source'] is None and result['event_sequence'] == []


def test_mask_from_another_source_or_timestamp_cannot_complete_the_trip_packet():
    model = reference_model('C16', cadence_seconds=15)
    frame = [{**reading, 'source': 'one-packet'} for reading in _frame()]
    for foreign_mask in ({'source': 'unrelated-packet'}, {'timestamp': '2026-04-22T01:59:45+00:00'}):
        result = predict_case_window('C16', [*frame[:-1], {**frame[-1], **foreign_mask}], model)
        assert result['status'] == 'insufficient_data' and result['trip_observed'] is True
        assert result['candidate_source'] is None
        assert result['reasons'] == [
            'soe_source_scope_mismatch' if 'source' in foreign_mask else 'critical_soe_mask_missing',
        ]


def test_empty_or_invalid_reading_sets_keep_explicit_unknown_trip_state():
    model = reference_model('C16', cadence_seconds=15)
    for readings, reason in (([], 'soe_trip_state_missing'), (_frame(trip=True), 'soe_trip_state_invalid'),
                             (_frame(trip=float('inf')), 'soe_trip_state_invalid')):
        result = predict_case_window('C16', readings, model)
        assert result['status'] == 'insufficient_data' and result['trip_observed'] is None
        assert result['event_sequence'] == [] and result['reasons'] == [reason]


def test_mask_draw_is_packet_stable_and_independent_of_fault_severity_and_old_values():
    seen = set()
    for seed in range(200):
        nominal = sample_values(seed, 15, 1)
        complete_frame = sample_values(seed, 15, 1, include_critical_soe=True)
        intervention = sample_values(seed, 16, 1, 'C16', 0.14, include_critical_soe=True)
        assert {key: value for key, value in complete_frame.items() if key != _KEYS[-1]} == nominal
        assert complete_frame[_KEYS[-1]] == intervention[_KEYS[-1]]
        receipts = critical_soe_deliveries(seed, packet_number=0)
        assert complete_frame[_KEYS[-1]] == sum(bit for bit, name, seq in CRITICAL_GROUPS if receipts[name] == seq)
        seen.add(complete_frame[_KEYS[-1]])
    assert 7 in seen and len(seen) >= 4


def test_versioned_catalog_and_packages_preserve_legacy_stream_and_manual_behavior():
    channel = next(channel for channel in channel_inventory() if channel['tag'] == _KEYS[-1])
    assert channel['sensor_id'] == 'HM-SOE-165' and channel['unit'] == 'bitmask' and channel['cases'] == ['C16']
    for cadence_seconds in (5, 15):
        latest = reference_model('C16', cadence_seconds=cadence_seconds)
        assert latest['schema_version'] == 2 and latest == prepare_model('C16', cadence_seconds=cadence_seconds)
        assert latest['channels'] == list(_KEYS)
        legacy = {**latest, 'schema_version': 1, 'channels': list(_KEYS[:-1]), 'rule_model': reference_run('C16')['model']}
        result = predict_case_window('C16', _frame(mask=None, coverage=0.1), legacy)
        assert result['status'] == 'ok' and result['assessment'] == 'unresolved'
        assert result['reasons'] == ['incomplete_event_evidence']
        assert 'critical_mask' not in result and 'trip_observed' not in result

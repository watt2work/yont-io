# Continuous hydro stream model packages

## Channels and replay

The channel catalog lists the nine established fleet hydro instruments and 51 additional, anonymous synthetic channels. Each entry has a logical signal key, unit, source, instrument identifier, applicable cases and bilingual label. The installed signals retain their identifiers and native five-second records. The synthetic extension uses a 15-second grid in the continuous monitor. Matching installed measurements remain the inputs wherever those signals are available.

C11 derives efficiency and power residuals from the four hydraulic and electrical measurements and checks head against the demonstration loss model. C12 uses installed flow, head, levels and spill to score entry and dwell in the demonstration rough region and sustained tailwater shortfall. The demonstration map supplies an exposure score and requires a site-approved operating map for field use. C13 uses X and Y displacement in micrometres RMS. C15 uses water supply flow and filter-drain duty. C08 and C09 score completed valve or sequence observations. C16 evaluates timed trip evidence. C17 uses the separately generated quality channel and its expected schema and activity context.

`synthetic_readings(at, site_key=..., cadence_seconds=15)` produces a standalone stream with reproducible numeric measurements and timestamp-derived scenarios. Pass the installed signal values as `existing` to generate only the matching context for extension measurements while retaining the supplied values in the returned frame. The continuous worker selects the registered extension source for the added rows. Its scorer joins records by timestamp inside a single equipment and site scope. Reordering source records leaves the result unchanged. A conflict between readings of the same signal and timestamp marks the channel unavailable.

## Fitting and evidence

C01–C15 each learn three operating regimes with k-means applied to standardized active power, net head and guide-vane opening. Active power orders the resulting regime IDs. Each regime uses median location and robust feature scale fitted from normal training windows. Feature deviations combine the largest scaled deviation and the root mean square of scaled deviations. The decision threshold is the 95th percentile of scores in that regime's independent normal calibration split, with a minimum standardized distance of one. A separate indicator reports operating context farther from a regime centre than its calibration radius.

Per fitted case, 36 normal training episodes supply 108 windows and 24 later normal calibration episodes supply 72 windows. The final 36 episodes supply 108 unseen test windows, with 54 controls and 54 windows with interventions of mixed severity. Groups have different seeds and disjoint time ranges. The holdout labels supply evaluation truth only. Performance records precision, recall, F1, false-positive rate, class support, confusion counts and silhouette on the normal test windows. The run digest covers source, splits, metrics, feature definitions, operating context parameters and thresholds.

C16 and C17 are versioned evidence rules with zero training and calibration windows. C17 checks for quality issues including partial data gaps near the engineering thresholds.

C16 stream schema 2 uses the trip marker, offsets of anonymous candidates A and B, clock uncertainty and the critical delivery mask `HM-SOE-165` (signal `hm_soe_critical_mask`, unit `bitmask`). Bits 1, 2 and 4 track complete protection, unit permissive and trip feedback groups. The synthetic source checks three expected records per group. Individual delivery drops are generated independently of the intervention and timing. With mask 7 the earlier candidate's upper time bound must strictly precede both trip time zero and the other candidate's lower bound. Incomplete evidence or an uncertain ordering withholds the attribution. The overall archive coverage is reported for context. Stored schema 1 evaluations continue to use their original packages.

On the fixed 108-window holdout, v2 yielded 33 true positives, 21 false negatives, one false positive and 53 true negatives. Recall of 61.1% remains below the 65% technical acceptance threshold. The [independent replay script](../../../scripts/evaluate_hydro_first_out.py) covers 512 additional synthetic events, including reversed candidate order and unavailable evidence.

## Rebuild and score

Production stream packages use eight samples spaced 15 seconds apart for a 105-second window. The one-frame C16 rule uses recorded SOE timing. Five-second packages remain available for independent replay. Both cadence families are stored in `stream-reference-models.json` with their own digest and timing evidence.

```sh
PYTHONPATH=server uv run python - <<'PY'
from yont_io.hydro_stream_models import prepare_model, reference_model

for cadence in (5, 15):
    for number in range(1, 18):
        case_id = f"C{number:02}"
        rebuilt = prepare_model(case_id, cadence_seconds=cadence)
        assert rebuilt == reference_model(case_id, cadence_seconds=cadence)
        print(cadence, case_id, rebuilt["version"], rebuilt["metrics"]["f1"])
PY
```

Pass `reference_model(case_id, cadence_seconds=15)` and aligned raw readings to `predict_case_window`. For a stored run, pass the active package itself so the scoring decision and threshold follow the version attached to the evidence.

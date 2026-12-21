#!/usr/bin/env python3
"""Prepare the pinned public hydraulic bench data or reproduce the baseline model snapshots."""

import argparse
import csv
import hashlib
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from statistics import fmean, pstdev
from zipfile import ZipFile

_ROOT = Path(__file__).resolve().parents[1]
_DATA = _ROOT / 'server/yont_io/hydro_data'
_URL = 'https://archive.ics.uci.edu/static/public/447/condition+monitoring+of+hydraulic+systems.zip'
_ARCHIVE_SHA256 = '24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2'
_LABELS = ('cooler_condition', 'valve_condition', 'pump_leakage', 'accumulator_pressure', 'stable_flag')
_CHANNELS = ('FS1', 'EPS1', 'PS1', 'TS3', 'TS4', 'FS2', 'PS2', 'PS3')
_FEATURES = (
    'primary_flow_at_load', 'pump_motor_power_at_load', 'supply_pressure_range',
    'temperature_channel_3_mean', 'temperature_channel_4_mean', 'cooling_circuit_flow_mean',
    'pressure_channel_1_transition_std', 'pressure_channel_2_transition_mean',
    'pressure_channel_3_transition_mean',
)


def _hash(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def _float_window(items, start=0, end=None):
    return [float(item) for item in items[start:end]]


def _cycle_features(columns):
    flow, power, ps1, ts3, ts4, cooler_flow, ps2, ps3 = (column.split() for column in columns)
    lengths = [len(items) for items in (flow, power, ps1, ts3, ts4, cooler_flow, ps2, ps3)]
    if lengths != [600, 6000, 6000, 60, 60, 600, 6000, 6000]:
        raise ValueError(f'Unexpected sample counts in hydraulic cycle: {lengths}')
    ps1_cycle = _float_window(ps1)
    return (
        fmean(_float_window(flow, 200, 250)),
        fmean(_float_window(power, 2000, 2500)),
        max(ps1_cycle) - min(ps1_cycle),
        fmean(_float_window(ts3)),
        fmean(_float_window(ts4)),
        fmean(_float_window(cooler_flow)),
        pstdev(ps1_cycle[1000:1500]),
        fmean(_float_window(ps2, 1000, 1500)),
        fmean(_float_window(ps3, 1000, 1500)),
    )


def _write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n',
                    encoding='utf-8')


def _prepare_bench(archive):
    if _hash(archive) != _ARCHIVE_SHA256:
        raise SystemExit('Input ZIP does not match the pinned official UCI 447 archive SHA-256.')
    destination = _DATA / 'uci447-cycle-features.csv'
    temporary = destination.with_suffix('.tmp')
    try:
        with ZipFile(archive) as source, ExitStack() as handles, temporary.open('w', newline='') as output:
            writer = csv.writer(output, lineterminator='\n')
            writer.writerow(('cycle', *_LABELS, *_FEATURES))
            labels = handles.enter_context(source.open('profile.txt'))
            channels = [handles.enter_context(source.open(f'{name}.txt')) for name in _CHANNELS]
            for cycle, (profile, *measurements) in enumerate(zip(labels, *channels, strict=True), start=1):
                conditions = [int(item) for item in profile.split()]
                if len(conditions) != len(_LABELS):
                    raise ValueError(f'Unexpected label count in cycle {cycle}')
                features = _cycle_features(measurements)
                writer.writerow((cycle, *conditions, *(f'{value:.9f}' for value in features)))
            if cycle != 2205:
                raise ValueError(f'Unexpected cycle count: {cycle}')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    _write_json(_DATA / 'bench-provenance.json', {
        'kind': 'public-bench',
        'name': 'UCI 447 — Condition monitoring of hydraulic systems',
        'source': 'https://doi.org/10.24432/C5CW21',
        'archive_url': _URL,
        'attribution': 'Nikolai Helwig, Eliseo Pignanelli, Andreas Schütze (2015), UCI Machine Learning Repository.',
        'license': 'CC BY 4.0',
        'license_url': 'https://creativecommons.org/licenses/by/4.0/',
        'raw_sha256': _ARCHIVE_SHA256,
        'derived_sha256': _hash(destination),
        'adaptation': 'Reduced each 60-second public bench cycle to selected measured-channel statistics. '
        'Preserved the public experimental labels separately from features. Omitted virtual sensor channels.',
        'rows': 2205,
    })
    print(f'Prepared {destination.name} with 2205 cycles ({_hash(destination)}).')


def _train(case_id, freeze):
    sys.path.insert(0, str(_ROOT / 'server'))
    from yont_io.hydro_models import train_case

    if freeze:
        snapshots = {f'C{number:02d}': train_case(f'C{number:02d}') for number in range(1, 18)}
        _write_json(_DATA / 'reference-runs.json', snapshots)
        for name, snapshot in snapshots.items():
            metrics = snapshot['metrics']
            print(f'{name} {snapshot["dataset"]["kind"]:22} '
                  f'precision={metrics["precision"]} recall={metrics["recall"]} '
                  f'F1={metrics["f1"]} {snapshot["acceptance"]["status"]}')
    else:
        print(json.dumps(train_case(case_id), indent=2, ensure_ascii=False, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    task = parser.add_mutually_exclusive_group(required=True)
    task.add_argument('--prepare-bench', metavar='ZIP', type=Path, help='derive data from the official archive')
    task.add_argument('--freeze-reference', action='store_true', help='write the reference runs for all 17 cases')
    task.add_argument('--case', choices=[f'C{number:02d}' for number in range(1, 18)], help='evaluate one case')
    args = parser.parse_args()
    if args.prepare_bench:
        _prepare_bench(args.prepare_bench)
    else:
        _train(args.case, args.freeze_reference)


if __name__ == '__main__':
    main()

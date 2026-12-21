#!/usr/bin/env python3
"""Reproduce or freeze the anonymous CFB shadow packages."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
from yont_io.cfb_models import CASES, REFERENCE_PACKAGES, prepare_model  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--case', choices=CASES, help='print one independently evaluated package')
    action.add_argument('--freeze-reference', action='store_true', help='write all reference packages')
    args = parser.parse_args()
    if args.case:
        print(json.dumps(prepare_model(args.case), ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2))
        return
    results = {case_id: prepare_model(case_id) for case_id in CASES}
    entries = [f'  {json.dumps(case_id)}: {json.dumps(package, sort_keys=True, ensure_ascii=False, allow_nan=False)}'
               for case_id, package in results.items()]
    temporary = REFERENCE_PACKAGES.with_suffix('.tmp')
    temporary.write_text('{\n' + ',\n'.join(entries) + '\n}\n', encoding='utf-8')
    temporary.replace(REFERENCE_PACKAGES)
    for case_id, package in results.items():
        metrics = package['metrics']
        print(case_id, package['kind'], metrics['confusion'], 'F1', metrics['f1'],
              'recall including abstentions', metrics['recall_all'], 'coverage', metrics['coverage'])


if __name__ == '__main__':
    main()

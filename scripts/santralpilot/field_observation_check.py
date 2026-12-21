"""Check first-attempt reading of one public field study withheld from C01 adapter training."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from benchmark import http
from providers import ask, parse_json

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/hongping-field-check.json"
PUBLIC_SHA256 = "52f127e749a4ce28ed36427a3f51248071659a7f6ac3a1470ac07ffc04094028"
FORMAT = (
    "Return one JSON object with aggregation ('monthly_mean' or 'instantaneous'), pad_count (integer), "
    "min_c, max_c (numbers), defines_alarm_limit, confirms_clearance_fault (booleans), source (identifier)."
)


def run(arm, out, url=None):
    blob = FIXTURE.read_bytes()
    if hashlib.sha256(blob).hexdigest() != PUBLIC_SHA256:
        raise ValueError("The published field-check packet has changed")
    study = json.loads(blob)
    out.mkdir(parents=True, exist_ok=True)
    for lang, evidence in study["evidence"].items():
        dest = out / f"{lang}.json"
        if dest.exists():
            raise ValueError("Output already exists. Preserve the first attempt.")
        prompt = "\n\n".join([study["id"], evidence, study["questions"][lang], FORMAT])
        started = time.monotonic()
        if arm in {"codex", "claude"}:
            raw, meta = ask(arm, prompt, timeout=120)
        else:
            resp = http(
                url + "/v1/chat/completions",
                {
                    "model": arm,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0,
                    "max_tokens": 256,
                    "chat_template_kwargs": {"enable_thinking": False},
                },
                timeout=120,
            )
            raw = resp["choices"][0]["message"].get("content") or ""
            meta = {"model": arm, "usage": resp.get("usage")}
        try:
            parsed = parse_json(raw)
        except (ValueError, TypeError):
            parsed = None
        # Comparing canonical JSON also distinguishes boolean false from the numeric value zero.
        passed = json.dumps(parsed, sort_keys=True) == json.dumps(study["expected"], sort_keys=True)
        record = {
            "study": study["id"],
            "language": lang,
            "fixture_sha256": PUBLIC_SHA256,
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "raw": raw,
            "passed": passed,
            "seconds": time.monotonic() - started,
            "provider": meta,
        }
        with dest.open("x") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        print(lang, passed, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm")
    parser.add_argument("out", type=Path)
    parser.add_argument("--url", help="Local llama.cpp API origin for the selected model")
    args = parser.parse_args()
    if args.arm not in {"codex", "claude"} and not args.url:
        parser.error("A local model requires --url")
    run(args.arm, args.out, args.url)

"""Ask for a bounded detector design using only a fixed description of synthetic development data."""

import argparse
import json
from pathlib import Path

from benchmark import http
from providers import ask, parse_json

PROMPT = (
    "Design a C01 hydro monitoring recipe for the numerical replay worker. Training has healthy and anomalous "
    "bearing pad, peer, oil, load and quality values. Three nominal load regimes are represented. "
    "Exclude unreliable measurements. The detector uses a causal rolling median and a robust MAD scale "
    "fit on healthy samples. Choose clusters (integer 2 to 6), mad_multiplier (number 2 to 10), "
    "window (integer 1 to 5), feature ('pad_minus_peer', 'pad_minus_oil' or 'absolute_pad'). "
    "Return exactly those four fields as JSON. No executable code. No test records are available."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "clusters": {"type": "integer", "minimum": 2, "maximum": 6},
        "mad_multiplier": {"type": "number", "minimum": 2, "maximum": 10},
        "window": {"type": "integer", "minimum": 1, "maximum": 5},
        "feature": {"type": "string", "enum": ["pad_minus_peer", "pad_minus_oil", "absolute_pad"]},
    },
    "required": ["clusters", "mad_multiplier", "window", "feature"],
    "additionalProperties": False,
}


def design(arm, out, url=None):
    if arm in ("codex", "claude"):
        raw, metadata = ask(arm, PROMPT, timeout=120)
    else:
        data = http(
            url + "/v1/chat/completions",
            {
                "model": arm,
                "temperature": 0,
                "max_tokens": 256,
                "messages": [{"role": "user", "content": PROMPT}],
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        raw = data["choices"][0]["message"].get("content") or ""
        metadata = {"model": arm, "usage": data.get("usage")}
    (out / "design-reply.json").write_text(json.dumps({"raw": raw, "metadata": metadata}, ensure_ascii=False))
    try:
        spec = parse_json(raw)
    except (ValueError, TypeError):
        return False
    if not isinstance(spec, dict) or set(spec) != set(SCHEMA["required"]):
        return False
    if (
        type(spec["clusters"]) is not int
        or not 2 <= spec["clusters"] <= 6
        or type(spec["window"]) is not int
        or not 1 <= spec["window"] <= 5
        or type(spec["mad_multiplier"]) not in (int, float)
        or not 2 <= spec["mad_multiplier"] <= 10
        or spec["feature"] not in SCHEMA["properties"]["feature"]["enum"]
    ):
        return False
    (out / "recipe.json").write_text(json.dumps(spec, indent=2) + "\n")
    return True


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("arm")
    p.add_argument("out", type=Path)
    p.add_argument("--url")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    print("accepted", design(args.arm, args.out, args.url))

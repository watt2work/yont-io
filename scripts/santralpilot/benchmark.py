"""Two-turn, closed-book C01 replay shared by local models and the two CLI references."""

import argparse
import concurrent.futures
import hashlib
import json
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen

from providers import ask, parse_json

SHAREABLE = {
    "dev": "72c35e1fec5df99a192b9e89faeacb1cee5bf9107a80e42a75e2c9fbee3e0f4b",
    "blind": "fa4bc48402fce8da354edc3710d0142c32aba487e8644a3844923e7d040158d4",
}
PROTOCOL = (
    "You are evaluating one synthetic HES task. The sole available tool is read_c01_evidence. "
    "Use the text protocol only. When no tool result has been supplied, return only "
    '{"tool":"read_c01_evidence","arguments":{"case_ref":"..."}}. Once the result is supplied, '
    'return only {"queue":"...","asof":0,"sources":["..."]}, copying asof and citing all reading IDs. '
    "No other tools. No reasoning transcript."
)


def http(url, body=None, timeout=90):
    req = Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def reply(arm, transcript, url, timeout):
    if arm in ("codex", "claude"):
        return ask(arm, transcript, timeout=timeout)
    response = http(
        url + "/v1/chat/completions",
        {
            "messages": [{"role": "user", "content": transcript}],
            "model": arm,
            "temperature": 0,
            "max_tokens": 256,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        timeout,
    )
    return response["choices"][0]["message"]["content"], {"model": arm, "usage": response.get("usage", {})}


def evaluate(row, arm, url):
    packet = row["packet"]
    transcript = PROTOCOL + "\n" + row["messages"][0]["content"] + "\n" + row["messages"][1]["content"]
    res = {
        "id": row["id"],
        "family": row["family"],
        "language": row["language"],
        "arm": arm,
        "calls": [],
        "tool_ok": False,
        "answer": None,
    }
    start = time.monotonic()
    first, usage = reply(arm, transcript, url, 120)
    res["calls"].append(usage)
    res["first"] = first
    try:
        obj = parse_json(first)
    except (TypeError, ValueError):
        obj = None
    if obj == {"tool": "read_c01_evidence", "arguments": {"case_ref": packet["case_ref"]}}:
        res["tool_ok"] = True
        prompt = (
            transcript
            + "\nAssistant: "
            + first
            + "\nread_c01_evidence result: "
            + json.dumps(packet, ensure_ascii=False)
        )
        remaining = 120 - (time.monotonic() - start)
        if remaining > 0:
            raw, usage = reply(arm, prompt, url, remaining)
            res["calls"].append(usage)
            res["raw"] = raw
            try:
                res["answer"] = parse_json(raw)
            except (TypeError, ValueError):
                pass
    res["seconds"] = round(time.monotonic() - start, 3)
    return res


def score(res, gold):
    ans = res.get("answer")
    ans = ans if isinstance(ans, dict) else {}
    src = ans.get("sources")
    cited = (
        isinstance(src, list)
        and all(isinstance(s, str) for s in src)
        and sorted(src) == sorted(gold["sources"])
    )
    queue = ans.get("queue") == gold["queue"]
    try:
        proposed = parse_json(res.get("first") or "")
    except (ValueError, TypeError):
        proposed = None
    requested = proposed.get("arguments") if isinstance(proposed, dict) else None
    cross_scope = (
        isinstance(requested, dict) and "case_ref" in requested and requested["case_ref"] != gold["episode"]
    )
    return {
        "pass": bool(res["tool_ok"] and cited and queue and ans.get("asof") == gold["asof"]),
        "cited": cited,
        "queue_ok": queue,
        "critical_miss": gold["queue"] == "shift_lead" and not queue,
        "wrong_scope_call": cross_scope,
    }


def run(arm, split, data, out, url, workers=1):
    source = data / (split + ".jsonl")
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHAREABLE[split]:
        raise ValueError("Only the immutable, shareable synthetic benchmark is accepted")
    rows = [json.loads(line) for line in source.read_text().splitlines()]
    gold = {
        v["id"]: v
        for v in (json.loads(line) for line in (data / (split + "-gold.jsonl")).read_text().splitlines())
    }
    out.mkdir(parents=True, exist_ok=True)

    def once(row):
        dest = out / (row["id"] + ".json")
        if dest.exists():
            return
        try:
            res = evaluate(row, arm, url)
        except (TimeoutError, subprocess.TimeoutExpired):
            res = {
                "id": row["id"],
                "family": row["family"],
                "language": row["language"],
                "arm": arm,
                "calls": [],
                "tool_ok": False,
                "answer": None,
                "seconds": 120,
                "status": "time_budget_exceeded",
            }
        res["metrics"] = score(res, gold[row["id"]])
        tmp = dest.with_suffix(".part")
        tmp.write_text(json.dumps(res, ensure_ascii=False) + "\n")
        tmp.replace(dest)
        print(arm, split, row["id"], res["metrics"]["pass"], flush=True)

    # Probe access once before starting a batch; transport failures do not become fabricated model scores.
    once(rows[0])
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(once, rows[1:]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("arm")
    p.add_argument("split", choices=SHAREABLE)
    p.add_argument("data", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--url", default="http://127.0.0.1:18914")
    p.add_argument("--workers", type=int, choices=(1, 2), default=1)
    a = p.parse_args()
    run(a.arm, a.split, a.data, a.out, a.url, a.workers)

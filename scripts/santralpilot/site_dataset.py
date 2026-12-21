"""Freeze and recheck reviewed, permissioned site cases through an authenticated yont.io installation."""

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def call(origin, alarm, action, body):
    u = urlsplit(origin)
    if (
        u.path not in ("", "/")
        or u.query
        or u.fragment
        or u.username
        or u.password
        or not (
            u.scheme == "https"
            and u.hostname
            or u.scheme == "http"
            and u.hostname in {"127.0.0.1", "localhost", "::1"}
        )
    ):
        raise ValueError("Use an HTTPS site origin or a local loopback origin")
    alarm_id = UUID(alarm)
    cookie = os.environ["YONT_IO_C01_COOKIE"]
    req = Request(
        f"{origin.rstrip('/')}/api/v1/hydro-cases/C01/alarms/{alarm_id}/{action}",
        data=compact(body).encode(),
        method="PUT" if action == "lineage" else "POST",
        headers={"Content-Type": "application/json", "Origin": origin.rstrip("/"), "Cookie": cookie},
    )
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=30) as response:
        return json.load(response)


def get_exports(spec, send=call):
    rows = []
    for case in spec["cases"]:
        export = send(spec["origin"], case["alarm"], "export", {"revision": case["revision"]})
        data = export["data"]
        if (
            export["sha256"] != sha(compact(data).encode())
            or data["revision"] != case["revision"]
            or data["destination"] != "training-gpu"
            or data["external_comparison"] is not False
        ):
            raise ValueError("Grant, digest or destination mismatch")
        rows.append((case, export))
    if not rows or len({x[1]["data"]["episode"] for x in rows}) != len(rows):
        raise ValueError("Expected unique reviewed cases")
    return rows


def grouped_split(family):
    n = int(sha(("yont.io:C01:site-partitions:v1:" + family).encode())[:8], 16) % 100
    return "train" if n < 70 else "dev" if n < 85 else "blind"


def freeze(exports, out):
    if out.exists():
        raise FileExistsError("Use a new immutable dataset path")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        package = Path(temp) / "dataset"
        package.mkdir(mode=0o700)
        groups = {}
        cases = []
        for _, entry in exports:
            d = entry["data"]
            group = d["group"]
            split = grouped_split(group)
            groups[group] = split
            cases.append(
                {
                    "episode": d["episode"],
                    "revision": d["revision"],
                    "export_sha256": entry["sha256"],
                    "split": split,
                }
            )
            for lang, row in zip(("en", "tr"), d["messages"], strict=True):
                record = {"id": d["episode"] + "-" + lang, "family": group, "language": lang, **row}
                with (package / (split + ".jsonl")).open("a") as f:
                    f.write(compact(record) + "\n")
            with (package / (split + "-series.jsonl")).open("a") as f:
                f.write(
                    compact(
                        {
                            "episode": d["episode"],
                            "group": group,
                            "source_kind": d["source_kind"],
                            "readings": d["series"],
                            "reviewed_queue": d["label"],
                        }
                    )
                    + "\n"
                )
        manifest = {
            "source": "yont.io reviewed site export",
            "external_comparison": False,
            "human_reviews": len(exports),
            "cases": cases,
            "groups": groups,
            "files": {p.name: sha(p.read_bytes()) for p in package.iterdir()},
        }
        (package / "dataset.json").write_text(json.dumps(manifest, indent=2) + "\n")
        package.rename(out)


def verify(exports, folder):
    manifest = json.loads((folder / "dataset.json").read_text())
    current = {(e["data"]["episode"], e["data"]["revision"], e["sha256"]) for _, e in exports}
    known = {(e["episode"], e["revision"], e["export_sha256"]) for e in manifest["cases"]}
    if current != known or any(sha((folder / f).read_bytes()) != v for f, v in manifest["files"].items()):
        raise ValueError("Dataset or grants changed. Retire linked adapters and rebuild from current grants.")
    return manifest


def train_partition(site, manifest):
    path = site / "train.jsonl"
    expected = manifest["files"].get(path.name)
    has_cases = any(case["split"] == "train" for case in manifest["cases"])
    if not has_cases and expected is None and not path.exists():
        return b""
    if not path.is_file():
        raise ValueError("Missing site training partition")
    rows = path.read_bytes()
    if sha(rows) != expected or bool(rows) != has_cases:
        raise ValueError("Site training partition differs from its cases or manifest")
    return rows


def join_training(parent, site, out, replay_of=None):
    """Append the authorized training partition; keep the original site export for grant rechecks."""
    pm = json.loads((parent / "dataset.json").read_text())
    sm = json.loads((site / "dataset.json").read_text())
    corpus = (parent / "train.jsonl").read_bytes()
    site_rows = train_partition(site, sm)
    if sha(corpus) != pm["files"]["train.jsonl"] or sm["external_comparison"] is not False:
        raise ValueError("Training parent mismatch")
    training_cases = [c for c in sm["cases"] if c["split"] == "train"]
    reviewed = len(training_cases)
    if replay_of:
        if reviewed != 1:
            raise ValueError("A synthetic replay requires exactly one matching training case")
        original = next(
            json.loads(line) for line in corpus.splitlines() if json.loads(line)["id"] == replay_of + "-en"
        )
        replay = json.loads(site_rows.splitlines()[0])

        def measures(row):
            packet = json.loads(row["messages"][3]["content"])
            return sorted((v["signal"], v["value"], v["unit"], v["quality"]) for v in packet["readings"])

        if (
            measures(original) != measures(replay)
            or json.loads(original["messages"][-1]["content"])["queue"]
            != json.loads(replay["messages"][-1]["content"])["queue"]
        ):
            raise ValueError("Synthetic replay must match the original reviewed case")
        reviewed -= 1
    merged = corpus + site_rows
    receipt = {
        "source": "C01 merged local training partitions",
        "external_comparison": False,
        "human_reviews": pm["human_reviews"] + reviewed,
        "parent_train_sha256": sha(corpus),
        "site_train_sha256": sha(site_rows),
        "site_exports": training_cases,
        "review_replay_of": replay_of,
        "files": {"train.jsonl": sha(merged)},
    }
    if out.exists():
        raise FileExistsError("Use a new immutable dataset path")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        package = Path(temp) / "dataset"
        package.mkdir(mode=0o700)
        (package / "train.jsonl").write_bytes(merged)
        (package / "dataset.json").write_text(json.dumps(receipt, indent=2) + "\n")
        package.rename(out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["freeze", "verify", "register"])
    p.add_argument("private_spec", type=Path, help="Site-local {origin,cases:[{alarm,revision}]} file")
    p.add_argument("dataset", type=Path)
    p.add_argument("--run", type=Path, help="train.py run.json for register")
    p.add_argument("--joined", type=Path, help="Joined dataset actually consumed by the trainer")
    a = p.parse_args()
    spec = json.loads(a.private_spec.read_text())
    exports = get_exports(spec)
    if a.action == "freeze":
        freeze(exports, a.dataset)
        return
    manifest = verify(exports, a.dataset)
    if a.action == "register":
        site_rows = train_partition(a.dataset, manifest)
        if not site_rows:
            print("No site cases entered training. No adapter lineage to register for this export.")
            return
        receipt = json.loads(a.run.read_text())
        train_hash = manifest["files"].get("train.jsonl")
        if a.joined:
            joined = json.loads((a.joined / "dataset.json").read_text())
            rows = (a.joined / "train.jsonl").read_bytes()
            if (
                joined["site_train_sha256"] != train_hash
                or not rows.endswith(site_rows)
                or sha(rows) != joined["files"]["train.jsonl"]
            ):
                raise ValueError("Site partition missing from joined training dataset")
            train_hash = sha(rows)
        if receipt["data_sha256"] != train_hash or not re.fullmatch(
            "[0-9a-f]{64}", receipt["adapter_sha256"]
        ):
            raise ValueError("Adapter was trained with a different dataset")
        for case, entry in exports:
            if grouped_split(entry["data"]["group"]) == "train":
                call(
                    spec["origin"],
                    case["alarm"],
                    "lineage",
                    {
                        "revision": case["revision"],
                        "export_sha256": entry["sha256"],
                        "dataset_sha256": receipt["data_sha256"],
                        "adapter_sha256": receipt["adapter_sha256"],
                    },
                )


if __name__ == "__main__":
    main()

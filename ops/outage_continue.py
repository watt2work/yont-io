"""Continue an interrupted wall-clock drill, preserving both original and continuous-window evidence."""

import hashlib
import json
import os
import statistics
import sys
import time
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from yont_io.domain.load_run import SOURCES, fixtures, framed
from yont_io.domain.store import digest, encoded

base = Path("ops/.local/outage")


class Cut:
    def __init__(self, path, stack):
        self.path = path
        self.path.mkdir(exist_ok=False)
        self.files = {s: stack.enter_context((path / (s + ".ndjson")).open("x")) for s in SOURCES}
        self.heads = {s: hashlib.sha256(b"[") for s in SOURCES}
        self.stamps = []

    def append(self, batches):
        at = batches[SOURCES[0]][0]["source_time"]
        for s in SOURCES:
            rows = batches[s]
            assert len(rows) == 500 and all(r["source_time"] == at for r in rows)
            for i, row in enumerate(rows):
                framed(
                    self.heads[s],
                    [row["record_id"], row["revision"], digest(row)],
                    not self.stamps and i == 0,
                )
            self.files[s].write(encoded(rows) + "\n")
            self.files[s].flush()
            os.fsync(self.files[s].fileno())
        self.stamps.append(datetime.fromisoformat(at))

    def finish(self):
        for f in self.files.values():
            f.flush()
            os.fsync(f.fileno())
        for h in self.heads.values():
            h.update(b"]")
        gaps = [(b - a).total_seconds() for a, b in zip(self.stamps, self.stamps[1:], strict=False)]
        manifest = {
            "seconds": len(self.stamps),
            "count": len(self.stamps) * 1000,
            "start": self.stamps[0].isoformat(),
            "last": self.stamps[-1].isoformat(),
            "first_to_last_seconds": sum(gaps),
            "minimum_interval_seconds": min(gaps),
            "maximum_interval_seconds": max(gaps),
            "median_interval_seconds": statistics.median(gaps),
            "digests": {s: h.hexdigest() for s, h in self.heads.items()},
        }
        (self.path / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        return manifest


def run(skip):
    with ExitStack() as stack:
        previous = Cut(base / "prefix", stack)
        full = Cut(base / "continuous", stack)
        files = {s: stack.enter_context((base / "run" / (s + ".ndjson")).open()) for s in SOURCES}
        for seq in range(1800):
            batches = {}
            for s, f in files.items():
                line = f.readline()
                while not line.endswith("\n"):
                    time.sleep(0.05)
                    line += f.readline()
                batches[s] = json.loads(line)
            cut = previous if seq < skip else full
            cut.append(batches)
        previous.finish()
        anchor = full.stamps[-1].timestamp()
        for i in range(1, skip + 1):
            time.sleep(max(0, anchor + i - time.time()))
            at = datetime.now(UTC).isoformat()
            batches = {s: fixtures(s, 1799 + i, at, site="hes-a") for s in SOURCES}
            for rows in batches.values():
                for row in rows:
                    row["epoch"] = "outage-v1"
            full.append(batches)
        time.sleep(max(0, anchor + skip + 1 - time.time()))
        result = full.finish()
        # Any new large gap invalidates a claimed continuous 1 Hz capture.
        assert result["count"] == 1800000 and result["maximum_interval_seconds"] < 1.5
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    run(int(sys.argv[1]))

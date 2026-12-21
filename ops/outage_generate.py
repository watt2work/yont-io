"""Capture a real 1 Hz synthetic cut while a dedicated broker is physically stopped."""

import hashlib
import json
import os
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from yont_io.domain.load_run import SOURCES, fixtures, framed
from yont_io.domain.store import digest, encoded


def capture(base, seconds=1800):
    base.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    heads = {s: hashlib.sha256(b"[") for s in SOURCES}
    last = None
    intervals = []
    files = {s: (base / f"{s}.ndjson").open("x") for s in SOURCES}
    try:
        for second in range(seconds):
            time.sleep(max(0, start + second - time.monotonic()))
            at = datetime.now(UTC).isoformat()
            if second == 0:
                first_time = at
            if last:
                intervals.append((datetime.fromisoformat(at) - datetime.fromisoformat(last)).total_seconds())
            last = at
            for source, f in files.items():
                rows = fixtures(source, second, at, site="hes-a")
                for row in rows:
                    row["epoch"] = "outage-v1"
                    framed(heads[source], [row["record_id"], 1, digest(row)], second == 0 and row is rows[0])
                f.write(encoded(rows) + "\n")
                f.flush()
                os.fsync(f.fileno())
            if second % 15 == 0:
                volume = os.fstatvfs(files[SOURCES[0]].fileno())
                if volume.f_bavail * volume.f_frsize < 3 * 1024**3:
                    raise RuntimeError("physical disk reserve reached")
                print(
                    json.dumps({"cycle": second + 1, "records": (second + 1) * 1000, "observed_utc": at}),
                    flush=True,
                )
        time.sleep(max(0, start + seconds - time.monotonic()))
        for h in heads.values():
            h.update(b"]")
        result = {
            "seconds": seconds,
            "count": seconds * 1000,
            "start": first_time,
            "last": last,
            "duration_seconds": time.monotonic() - start,
            "minimum_interval_seconds": min(intervals),
            "median_interval_seconds": statistics.median(intervals),
            "maximum_interval_seconds": max(intervals),
            "continuous_1hz": max(intervals) < 1.5,
            "digests": {s: h.hexdigest() for s, h in heads.items()},
        }
        manifest = base / "manifest.staging"
        manifest.write_text(json.dumps(result, indent=2) + "\n")
        manifest.replace(base / "manifest.json")
        print(json.dumps(result), flush=True)
    finally:
        for f in files.values():
            f.close()


if __name__ == "__main__":
    capture(Path(sys.argv[1]))

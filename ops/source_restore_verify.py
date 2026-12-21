"""Verify restored source identities against a source-side manifest without modifying the restored data."""

import csv
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path


def main(manifest, container):
    cuts = json.loads(Path(manifest).read_text())
    results = []
    for cut in cuts:
        # Use psql's literal-quoting syntax for all source values. The query is conducted read-only.
        command = [
            "podman",
            "--connection",
            "yont-io-qa",
            "exec",
            "-i",
            container,
            "psql",
            "-Xq",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "yont_io",
            "-d",
            "source_restore",
        ]
        for key in ("source", "epoch", "start", "end"):
            command.extend(("-v", key + "=" + cut[key]))
        sql = """BEGIN READ ONLY;
        COPY (
          SELECT m.record_id,m.revision,r.digest FROM all_measurements m
          JOIN source_records r USING(site_id,source,epoch,record_id,revision)
          WHERE m.site_id='hes-a' AND m.source=:'source' AND m.epoch=:'epoch'
            AND m.source_time >= :'start'::timestamptz AND m.source_time < :'end'::timestamptz
          ORDER BY m.record_id COLLATE "C", m.revision
        ) TO STDOUT WITH (FORMAT csv);
        COMMIT;"""
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        proc.stdin.write(sql.encode())
        proc.stdin.close()
        state = hashlib.sha256(b"[")
        count = 0
        for record, rev, signature in csv.reader(io.TextIOWrapper(proc.stdout)):
            if count:
                state.update(b",")
            state.update(json.dumps([record, int(rev), signature], separators=(",", ":")).encode())
            count += 1
        assert proc.wait() == 0
        state.update(b"]")
        actual = state.hexdigest()
        assert (count, actual) == (cut["expected_count"], cut["expected_digest"])
        results.append({"window": cut["window"], "source": cut["source"], "count": count, "sha256": actual})
    print(
        json.dumps({"restored_source_windows": results, "all_count_and_digest_checks_equal": True}, indent=2)
    )


if __name__ == "__main__":
    main(*sys.argv[1:])

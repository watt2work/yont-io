"""Read fresh hostmetrics and a real journal entry through the authenticated Grafana proxies."""

import json
import os
import shutil
import subprocess
import time
from uuid import uuid4

import httpx


def main():
    marker = "yont-io-journald-" + uuid4().hex
    docker = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"
    subprocess.run(
        [
            docker,
            "exec",
            "-i",
            "yont-io-pilot-observer-journal-fixture-1",
            "systemd-cat",
            "-t",
            "yont-io-node-probe",
        ],
        input=marker,
        text=True,
        check=True,
    )
    for action in ("--flush", "--sync"):
        subprocess.run(
            [docker, "exec", "yont-io-pilot-observer-journal-fixture-1", "journalctl", action], check=True
        )
    metrics = [
        "system_cpu_time_seconds_total",
        "system_disk_io_bytes_total",
        "system_filesystem_usage_bytes",
        "system_memory_usage_bytes",
        "system_network_io_bytes_total",
    ]
    counts = {}
    with httpx.Client(
        base_url="http://127.0.0.1:59300/api/datasources/proxy/uid/",
        trust_env=False,
        auth=("ops", os.environ["GRAFANA_OPS_PASSWORD"]),
        timeout=10,
    ) as client:
        for _ in range(60):
            for metric in metrics:
                resp = client.get(
                    "yont-io-prom/api/v1/query", params={"query": f'count({metric}{{job="yont-io-linux-node"}})'}
                )
                resp.raise_for_status()
                rows = resp.json()["data"]["result"]
                if rows:
                    counts[metric] = int(rows[0]["value"][1])
            resp = client.get(
                "yont-io-loki/loki/api/v1/query_range",
                params={
                    "query": '{service="yont-io-node-journal"} |= "' + marker + '"',
                    "start": time.time_ns() - 180 * 10**9,
                    "end": time.time_ns(),
                },
            )
            resp.raise_for_status()
            if marker in resp.text and all(counts.get(metric, 0) > 0 for metric in metrics):
                print(
                    json.dumps(
                        {
                            "authenticated_grafana": True,
                            "otel_hostmetrics_series": counts,
                            "linux_scope": "isolated Docker Desktop Linux runtime; filesystem and network namespaces are container scoped",
                            "journal_path": "systemd-cat -> systemd-journald -> journalctl/Vector -> Loki",
                            "journal_marker_retrieved": True,
                        },
                        indent=2,
                    )
                )
                return
            time.sleep(1)
    raise TimeoutError("could not retrieve both fresh Linux metrics and the journal marker")


if __name__ == "__main__":
    main()

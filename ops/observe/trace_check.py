"""Resolve one API trace and matching log through Grafana's authenticated data-source proxy."""

import json
import os
import time

import httpx


def main():
    with httpx.Client(trust_env=False, timeout=20) as c:
        api = c.get("http://127.0.0.1:58130/health/ready")
        api.raise_for_status()
        tid = api.headers["x-yont-io-trace-id"]
        grafana = "http://127.0.0.1:59300"
        assert c.get(grafana + "/api/datasources").status_code == 401
        c.auth = ("ops", os.environ["GRAFANA_OPS_PASSWORD"])
        paths = {r["uid"] for r in c.get(grafana + "/api/datasources").json()}
        assert {"yont-io-tempo", "yont-io-loki", "yont-io-prom"} <= paths
        for _ in range(80):
            tempo = c.get(
                grafana + "/api/datasources/proxy/uid/yont-io-tempo/api/traces/" + tid,
                headers={"Accept": "application/json"},
            )
            loki = c.get(
                grafana + "/api/datasources/proxy/uid/yont-io-loki/loki/api/v1/query_range",
                params={
                    "query": '{service="yont-io-api"} |= "' + tid + '"',
                    "start": (time.time_ns() - 180 * 10**9),
                    "end": time.time_ns(),
                },
            )
            if tempo.is_success and tid in loki.text and "yont-io-api" in tempo.text:
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"correlation unavailable: tempo {tempo.status_code}, loki {loki.status_code}")
        print(
            json.dumps(
                {
                    "api_status": api.status_code,
                    "operation": "GET /health/ready",
                    "trace_id": tid,
                    "tempo_http": tempo.status_code,
                    "loki_http": loki.status_code,
                    "same_trace_and_log": True,
                    "grafana_anonymous_datasources": 401,
                    "operator_datasources": sorted(paths),
                }
            )
        )


if __name__ == "__main__":
    main()

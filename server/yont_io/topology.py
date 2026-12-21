"""Site-scoped operational readings for Admin/System."""

import json
import math
import time
from datetime import datetime, timezone

import httpx

from .config import settings


def target_key(labels):
    name, job = labels.get("__name__"), labels.get("job")
    if (name, job) == ("probe_success", "broker-tcp") and labels.get("deployment") == "pilot":
        return "broker"
    if (name, job) == ("up", "yont-io-linux-node"):
        return "collector"
    if (name, job) == ("yont_io_edge_records", "yont-io-spool") and labels.get("state") == "pending":
        return "queue/" + labels.get("source", "")
    return None


def site_readings(site, sources):
    targets = {
        "broker": "MQTT bağlantısı",
        "collector": "Linux ölçüm toplayıcısı",
        **{f"queue/{source}": f"Bekleyen ölçümler · {source}" for source in sources},
    }
    rows = {
        key: {"target": label, "status": "İzlenemiyor", "reading": None, "observed_at": None}
        for key, label in targets.items()
    }
    endpoint = settings.monitor_url
    if not endpoint:
        return list(rows.values())
    # A range vector retains the actual scrape times instead of the query's evaluation time.
    query = (
        "{site_id="
        + json.dumps(site, ensure_ascii=False)
        + ',job=~"broker-tcp|yont-io-linux-node|yont-io-spool",__name__=~"up|probe_success|yont_io_edge_records"}[30s]'
    )
    try:
        with httpx.Client(timeout=1.5, trust_env=False) as client:
            response = client.get(f"{endpoint}/api/v1/query", params={"query": query})
            response.raise_for_status()
            result = response.json()
        if result["status"] != "success" or result["data"]["resultType"] != "matrix":
            return list(rows.values())
        now = time.time()
        newest = {}
        for series in result["data"]["result"]:
            labels = series["metric"]
            key = target_key(labels)
            if labels.get("site_id") != site or key not in rows or not series.get("values"):
                continue
            at, value = map(float, series["values"][-1])
            if not math.isfinite(value) or not 0 <= now - at <= 30 or at <= newest.get(key, 0):
                continue
            newest[key] = at
            rows[key].update(
                status="Güncel" if key.startswith("queue/") or value == 1 else "Erişilemiyor",
                reading=int(value),
                observed_at=datetime.fromtimestamp(at, timezone.utc).isoformat(),
            )
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        pass
    return list(rows.values())

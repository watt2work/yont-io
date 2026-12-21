import time

import httpx
import pytest
from yont_io import topology
from yont_io.config import settings


@pytest.mark.parametrize("unreadable", [None, "NaN"])
def test_site_scope_freshness_and_missing_readings(monkeypatch, unreadable):
    now = time.time()

    def series(site, name, job, age, value, **labels):
        return {
            "metric": {"site_id": site, "__name__": name, "job": job, **labels},
            "values": [[now - age, str(value)]],
        }

    def respond(request):
        assert 'site_id="hes-a"' in request.url.params["query"]
        data = [
            series("hes-a", "probe_success", "broker-tcp", 4, 0, deployment="pilot"),
            series("hes-a", "up", "yont-io-linux-node", 31, 1),
            series("hes-b", "up", "yont-io-linux-node", 2, 1),
            series(
                "hes-a", "yont_io_edge_records", "yont-io-spool", 1, 7, source="opcua-report", state="pending"
            ),
        ]
        if unreadable is not None:
            data.append(
                series(
                    "hes-a",
                    "yont_io_edge_records",
                    "yont-io-spool",
                    1,
                    unreadable,
                    source="pg-report",
                    state="pending",
                )
            )
        return httpx.Response(
            200, json={"status": "success", "data": {"resultType": "matrix", "result": data}}
        )

    real_client = httpx.Client
    monkeypatch.setattr(settings, "monitor_url", "http://observer")
    monkeypatch.setattr(
        topology.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw)
    )
    rows = topology.site_readings("hes-a", ["opcua-report", "pg-report"])
    assert [row["status"] for row in rows] == ["Erişilemiyor", "İzlenemiyor", "Güncel", "İzlenemiyor"]
    assert [row["reading"] for row in rows] == [0, None, 7, None]

"""The synthetic CFB simulator has its own source and its own monitoring boundary."""

from pathlib import Path

import httpx
import pytest


def test_simulator_is_separate_from_generation_and_dispatch(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    from serve import FLEET, package, readings

    thermal = next(site for site in FLEET if site["id"] == "demo-termik")
    assets = {asset["id"]: asset for asset in package(thermal)["assets"]}
    assert assets["cfb-sim-1"]["kind"] == "simulator"
    assert assets["cfb-sim-1"]["attributes"] == {"synthetic": True, "plants_model": "solid-fuel-cfb-v1"}
    assert assets["demo-termik"]["capacity_mw"] == assets["generator-1"]["capacity_mw"] == 100
    assert len(assets["generator-1"]["signals"]) == 21
    sources = {row["id"]: row["equipment_ids"] for row in package(thermal)["sources"]}
    assert sources == {"fleet-demo": ["generator-1"], "synthetic-cfb": ["cfb-sim-1"]}
    assert {r["equipment_id"] for r in readings(thermal, 900)} == {"generator-1"}
    assert all("cfb-sim-1" not in {a["id"] for a in package(s)["assets"]} for s in FLEET if s != thermal)


def test_scope_each_dashboard_and_private_scrape_separately(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    from hosted import gateway_config

    peers = {"demo-hes": "localhost:18141", "demo-termik": "localhost:18144"}
    plain = gateway_config(8000, "localhost:18140", peers)
    assert "/cfb-observe" not in plain and "/cfb-metrics" not in plain
    both = gateway_config(8000, "localhost:18140", peers, hydro_monitor=peers["demo-hes"],
                          cfb_monitor=peers["demo-termik"])
    section = both[both.index("path /cfb-observe"):both.index("reverse_proxy cfb-grafana:3000")]
    assert "forward_auth localhost:18144" in section
    assert "uri /api/v1/cfb-monitor/access?site_id=demo-termik&equipment_id=cfb-sim-1" in section
    assert "respond" in both and "/api/v1/worker/cfb-monitor/metrics" in both
    scrape = both.split("handle /cfb-metrics {")[1].split("respond 404")[0]
    assert "reverse_proxy localhost:18144" in scrape and "{env.YONT_IO_CFB_METRICS_TOKEN}" in scrape
    assert "HYDRO_METRICS_TOKEN" not in scrape and both.count("header_up -Cookie") == 2


def test_readiness_checks_all_active_releases_in_events_and_catalogued_units():
    from yont_io import cfb_observe_health as health
    from yont_io.cfb_models import CASES, channel_inventory, reference_model

    versions = {c: reference_model(c)["version"] for c in CASES}
    tags = channel_inventory()

    def probe(*, stale=False, wrong_version=False, missing_channel=False, no_recent_score=False, missing_receipt=False):
        def reply(req):
            if req.url.path.endswith("dashboards/uid/yont-io-cfb-ml"):
                import json
                board = Path(__file__).resolve().parents[2] / "deploy/dokploy/cfb-monitor/panels/cfb.json"
                return httpx.Response(200, json={"dashboard": json.loads(board.read_text())})
            assert req.url.path.endswith("/datasources/proxy/uid/cfb-prom/api/v1/query")
            expr = req.url.params["query"]
            assert 'site_id="demo-termik",equipment_id="cfb-sim-1"' in expr
            if "channel_info" in expr:
                rows = [({"tag": ch["tag"], "unit": ch["unit"]}, 1) for ch in tags
                        if not (missing_receipt and ch["tag"] == "cfb_circ_pump_shutdown_at")]
            elif "measurement" in expr:
                rows = [({"tag": ch["tag"], "unit": ch["unit"]}, 1) for ch in tags[int(missing_channel):]
                        if not ch.get("intermittent")]
            elif "max_over_time" in expr:
                rows = [] if no_recent_score else [({"case_id": case}, 1) for case in CASES[:5]]
            else:
                assert "model_info" in expr and "sample_timestamp_seconds" in expr
                rows = [({"case_id": case, "version": "old" if wrong_version and i == 0 else ver},
                         100 if stale and i == 0 else 1000) for i, (case, ver) in enumerate(versions.items())]
            result = [{"metric": labels, "value": [1000, str(v)]} for labels, v in rows]
            return httpx.Response(200, json={"status": "success", "data": {"resultType": "vector", "result": result}})
        with httpx.Client(transport=httpx.MockTransport(reply)) as client:
            return health.probe(client, 1000)

    healthy = probe()
    assert healthy["cases"] == 12 and healthy["channels"] == len(tags) and healthy["recently_scored_cases"] == 5
    assert healthy["source_signal_groups"] == 62 and healthy["intermittent_channels"] > 0
    for invalid in ({"missing_receipt": True}, {"stale": True}, {"wrong_version": True}, {"missing_channel": True}, {"no_recent_score": True}):
        with pytest.raises(ValueError):
            probe(**invalid)

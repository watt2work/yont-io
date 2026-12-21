"""Checks for the authorized synthetic hydro historian monitor."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from yont_io import hydro_monitor as monitor
from yont_io.config import settings
from yont_io.db import connect
from yont_io.domain.batch import ingest_batch
from yont_io.domain.store import digest

ROOT = "/api/v1/hydro-monitor"
SCOPE = {"site_id": "demo-hes", "equipment_id": "generator-1"}
METRICS = "/api/v1/worker/hydro-monitor/metrics"


def demo(client, login, monkeypatch):
    monkeypatch.setattr(settings, "site_id", "demo-hes")
    monkeypatch.setattr(settings, "fleet_demo", True)
    monkeypatch.setattr(settings, "proxy_token", "local-test-facility-token")
    with connect() as db:
        db.execute(
            """INSERT INTO sw_asset(site_id,id,name,kind,technology)
               VALUES ('demo-hes','demo-hes','Demo Hydro','site','hydro'),
                      ('demo-hes','generator-1','Unit 1','generator','hydro')"""
        )
    login(client, "engineer")


def test_hydro_monitor_site_authority_and_private_metrics(installation, login, monkeypatch):
    client = installation
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 401
    demo(client, login, monkeypatch)
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 204
    assert client.get(ROOT + "/access", params={**SCOPE, "site_id": "hes-a"}).status_code == 403
    assert client.get(METRICS).status_code == 401
    assert client.get(METRICS, headers={"X-YONT-IO-Proxy-Token": settings.proxy_token}).is_success
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['another-unit'] WHERE subject='engineer'")
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 403
    assert client.get(ROOT, params={"site_id": "demo-hes"}).json()["enabled"] is False


def record(at, tag, value, unit, source=monitor.ORIGINAL_SOURCE):
    epoch = monitor.ORIGINAL_EPOCH if source == monitor.ORIGINAL_SOURCE else monitor.EXTENSION_EPOCH
    return {
        **SCOPE, "source": source, "epoch": epoch, "record_id": f"{tag}-{int(at.timestamp())}",
        "revision": 1, "signal": tag, "source_time": at.isoformat(), "value": value,
        "unit": unit, "quality": "good",
    }


def test_hydro_monitor_scores_only_committed_historian_windows_and_resumes(installation, login, monkeypatch):
    from yont_io.hydro_stream_models import predict_case_window, synthetic_readings

    client = installation
    demo(client, login, monkeypatch)
    monkeypatch.setenv("YONT_IO_HYDRO_DASHBOARD_AVAILABLE", "1")
    assert client.get(ROOT, params={"site_id": "demo-hes"}).json()["grafana_enabled"]
    cadence = monitor.CADENCE_SECONDS
    at = datetime.fromtimestamp(int(datetime.now(UTC).timestamp()) // cadence * cadence, UTC)
    ticks = [at - timedelta(seconds=cadence * i) for i in reversed(range(12))]
    base_ticks = [at - timedelta(seconds=5 * i) for i in reversed(range(34))]
    original = [
        record(tick, row["tag"], 47.125 if row["tag"] == "active_power" else row["value"], row["unit"])
        for tick in base_ticks for row in synthetic_readings(tick)
        if row["source"] == "existing-hydro"
    ]
    quality = [
        record(tick, "hm_quality_mapping_match", 0.0, "0/1", monitor.EXTENSION_SOURCE) for tick in ticks
    ]
    with connect() as db:
        ingest_batch(db, original, historical=True)
        monitor.install_tags(db)
        ingest_batch(db, quality, historical=True)

    worker = monitor.Monitor()
    for _ in range(4):
        assert worker.step(at) == 3
    assert monitor.Monitor().step(at) == 0  # New instance resumes from the persisted cursor.
    case = client.get(ROOT + "/cases/C17", params=SCOPE).json()
    assert case["source"] == "synthetic/fleet-demo"
    assert case["cadence_seconds"] == case["model"]["window"]["cadence_seconds"] == 15
    assert case["window_seconds"] == 105
    assert len(case["items"]) == 12
    assert case["latest"]["result"]["anomaly"]
    channels = {row["tag"]: row for row in case["signals"]}
    assert channels["hm_quality_mapping_match"]["value"] == 0
    assert channels["hm_quality_mapping_match"]["source"] == monitor.EXTENSION_SOURCE
    with connect() as db:
        start = at - timedelta(seconds=monitor.WINDOW_SECONDS)
        readings = monitor.window_readings(db, start, at)
        assert case["latest"]["input_sha256"] == digest(readings)
        score = predict_case_window("C17", readings, model=monitor.model_packages()["C17"])
        assert case["latest"]["result"] == score
        assert any(row["tag"] == "active_power" and row["value"] == 47.125 for row in readings)
        assert db.execute("SELECT count(*) AS n FROM sw_hydro_monitor_score").fetchone()["n"] == 12 * 17
        assert db.execute(
            "SELECT count(*) AS n FROM sensor_versions WHERE source=%s", (monitor.EXTENSION_SOURCE,)
        ).fetchone()["n"] == len([row for row in monitor.channels().values() if monitor.extension_channel(row)])
        assert db.execute(
            "SELECT count(*) AS n FROM measurements WHERE source=%s", (monitor.ORIGINAL_SOURCE,)
        ).fetchone()["n"] == len(original)

        extension_ticks = db.execute(
            "SELECT DISTINCT source_time FROM measurements WHERE source=%s ORDER BY source_time",
            (monitor.EXTENSION_SOURCE,),
        ).fetchall()
        assert [row["source_time"] for row in extension_ticks] == ticks
        assert db.execute("SELECT count(*) AS n FROM sw_hydro_shadow_observation").fetchone()["n"] == 0

    events = client.get("/api/v1/events/hydro-monitor", params={**SCOPE, "case_id": "C17"}).json()["items"]
    assert events[0] == case["latest"]
    assert all(row["case_id"] == "C17" and row["result"]["anomaly"] for row in events)
    metrics = client.get(METRICS, headers={"X-YONT-IO-Proxy-Token": settings.proxy_token})
    assert metrics.is_success
    assert metrics.text.count("yont_io_hydro_monitor_sample_timestamp_seconds{") == 17
    assert metrics.text.count("yont_io_hydro_monitor_model_info{") == 17
    assert metrics.text.count('kind="cluster"') == 15
    assert metrics.text.count('kind="rule"') == 2
    assert 'equipment_id="generator-1",tag="active_power",unit="MW"} 47.125' in metrics.text
    assert 'tag="turbine_flow",unit="m³/s"}' in metrics.text
    assert client.get(ROOT + "/cases/C17", params={**SCOPE, "equipment_id": "turbine-1"}).status_code == 404
    with connect() as db:
        db.execute("INSERT INTO sw_module_connection(site_id,module,enabled) VALUES ('demo-hes','events',false)")
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 503
    assert client.get("/api/v1/events/hydro-monitor", params=SCOPE).status_code == 503
    assert worker.step(at + monitor.SCORE_RETENTION + timedelta(seconds=1)) == 0
    with connect() as db:
        assert db.execute("SELECT count(*) AS n FROM sw_hydro_monitor_score").fetchone()["n"] == 0
        assert db.execute("SELECT count(*) AS n FROM sw_hydro_monitor_model WHERE active").fetchone()["n"] == 17
        assert db.execute(
            "SELECT count(*) AS n FROM measurements WHERE source=%s", (monitor.ORIGINAL_SOURCE,)
        ).fetchone()["n"] == len(original)


def test_hydro_monitor_verification_refits_and_keeps_installed_evidence(installation, login, monkeypatch):
    from yont_io import hydro_monitor_api
    from yont_io import hydro_stream_models as models

    client = installation
    c01 = ROOT + "/cases/C01/verify"
    c16 = ROOT + "/cases/C16/verify"
    c17 = ROOT + "/cases/C17/verify"
    assert client.post(c01, params=SCOPE).status_code == 401
    demo(client, login, monkeypatch)
    assert client.get(ROOT, params={"site_id": "demo-hes"}).json()["can_verify"]
    assert client.post(c01, params=SCOPE).status_code == 409
    cadence = monitor.CADENCE_SECONDS
    prepared = {
        case_id: models.reference_model(case_id, cadence_seconds=cadence) for case_id in ("C01", "C16", "C17")
    }
    with connect() as db:
        monitor.install_models(db, prepared)

    # Prime the ordinary model-building cache. An explicit verification must still execute a fresh build.
    models.prepare_model("C01", cadence_seconds=cadence)
    calls = []
    rebuild = models._build_package
    connection_open = False

    @contextmanager
    def tracked_connection():
        nonlocal connection_open
        with connect() as db:
            connection_open = True
            try:
                yield db
            finally:
                connection_open = False

    def counted(case_id, cadence_seconds):
        assert not connection_open
        calls.append((case_id, cadence_seconds))
        return rebuild(case_id, cadence_seconds)

    monkeypatch.setattr(models, "_build_package", counted)
    monkeypatch.setattr(hydro_monitor_api, "connect", tracked_connection)
    assert client.post(c01, params={**SCOPE, "site_id": "hes-a"}).status_code == 403
    assert client.post(c01, params={**SCOPE, "equipment_id": "turbine-1"}).status_code == 404
    login(client, "operator")
    assert not client.get(ROOT, params={"site_id": "demo-hes"}).json()["can_verify"]
    assert client.post(c01, params=SCOPE).status_code == 403
    assert calls == []

    login(client, "engineer")
    with hydro_monitor_api.VERIFY_LOCK:
        assert client.post(c01, params=SCOPE).status_code == 429
    for url, ident in ((c01, "C01"), (c01, "C01"), (c16, "C16"), (c17, "C17")):
        proof = client.post(url, params=SCOPE).raise_for_status().json()
        assert proof["matched"]
        assert proof["version"] == prepared[ident]["version"]
        assert proof["verified_at"]
        assert proof["metrics"] == prepared[ident]["metrics"]
        assert proof["splits"] == prepared[ident]["splits"]
    assert calls == [("C01", cadence), ("C01", cadence), ("C16", cadence), ("C17", cadence)]
    with connect() as db:
        rows = db.execute("SELECT case_id,package FROM sw_hydro_monitor_model WHERE active").fetchall()
        assert {row["case_id"]: row["package"] for row in rows} == prepared
        assert db.execute("SELECT count(*) AS n FROM sw_hydro_monitor_score").fetchone()["n"] == 0
        db.execute(
            """UPDATE sw_hydro_monitor_model SET package=jsonb_set(package,'{metrics,f1}','0')
               WHERE case_id='C01' AND active"""
        )
    mismatch = client.post(c01, params=SCOPE).raise_for_status().json()
    assert mismatch["version"] == prepared["C01"]["version"]
    assert not mismatch["matched"]
    assert mismatch["metrics"] == prepared["C01"]["metrics"]

    with connect() as db:
        db.execute("INSERT INTO sw_module_connection(site_id,module,enabled) VALUES ('demo-hes','artifacts',false)")
    assert not client.get(ROOT, params={"site_id": "demo-hes"}).json()["can_verify"]
    assert client.post(c01, params=SCOPE).status_code == 503
    assert calls == [("C01", cadence), ("C01", cadence), ("C16", cadence), ("C17", cadence), ("C01", cadence)]


def test_first_out_detail_retains_last_trip_window_across_an_idle_window_and_rule_upgrade(installation, login, monkeypatch):
    from psycopg.types.json import Jsonb

    client = installation
    demo(client, login, monkeypatch)
    path = ROOT + "/cases/C16"
    now = datetime.now(UTC).replace(microsecond=0)

    def save(db, age, version, result):
        end = now - timedelta(seconds=age)
        db.execute(
            """INSERT INTO sw_hydro_monitor_score(site_id,equipment_id,case_id,version,window_start,
                   window_end,result,input_sha256) VALUES('demo-hes','generator-1','C16',%s,%s,%s,%s,'test')""",
            (version, end - timedelta(seconds=15), end, Jsonb(result)),
        )

    assert client.get(path, params=SCOPE).json()["latest_trip"] is None
    with connect() as db:
        monitor.install_models(db, {"C16": {"version": "legacy", "algorithm": "first-out-rules"}})
        save(db, 90, "legacy", {"status": "ok", "assessment": "unresolved", "score": 0, "anomaly": False})
        monitor.install_models(db, {"C16": {"version": "current", "algorithm": "first-out-rules"}})
        save(db, 0, "current", {"status": "not_applicable", "trip_observed": False, "score": None, "anomaly": False})
    data = client.get(path, params={**SCOPE, "limit": 1}).json()
    assert data["latest"]["result"]["trip_observed"] is False
    assert data["latest_trip"]["version"] == "legacy"
    assert data["latest_trip"]["result"]["assessment"] == "unresolved"
    with connect() as db:
        save(db, 45, "current", {"status": "insufficient_data", "trip_observed": True, "assessment": "unresolved", "critical_mask": 5,
                                  "score": None, "anomaly": False, "reasons": ["critical_soe_groups_missing"]})
        save(db, 15, "current", {"status": "insufficient_data", "trip_observed": None, "assessment": "unresolved",
                                  "score": None, "anomaly": False})
    recent = client.get(path, params=SCOPE).json()["latest_trip"]
    assert recent["version"] == "current"
    assert recent["result"]["reasons"] == ["critical_soe_groups_missing"]
    metrics = client.get(METRICS, headers={"X-YONT-IO-Proxy-Token": settings.proxy_token}).text
    assert 'case_id="C16",group="unit_permissives"} 0' in metrics
    assert 'case_id="C16",group="trip_feedback"} 1' in metrics
    assert 'yont_io_hydro_monitor_first_out_decision{site_id="demo-hes",equipment_id="generator-1",case_id="C16"} 3' in metrics
    assert "latest_trip" not in client.get(ROOT + "/cases/C01", params=SCOPE).json()
    assert client.get(path, params={**SCOPE, "equipment_id": "another-unit"}).status_code in (403, 404)

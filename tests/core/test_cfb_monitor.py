"""Database acceptance checks for the synthetic CFB historian and Events stream."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from yont_io.config import settings
from yont_io.db import connect
from yont_io.domain.batch import ingest_batch
from yont_io.domain.store import digest

ROOT = "/api/v1/cfb-monitor"
EVENTS = "/api/v1/events/cfb-monitor"
METRICS = "/api/v1/worker/cfb-monitor/metrics"
SCOPE = {"site_id": "demo-termik", "equipment_id": "cfb-sim-1"}
# A normal public replay episode with complete samples throughout the warmup.
NORMAL_EPISODE_TIME = datetime(2026, 12, 4, 12, 9, tzinfo=UTC)


class NormalEpisodeClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NORMAL_EPISODE_TIME.astimezone(tz) if tz else NORMAL_EPISODE_TIME.replace(tzinfo=None)


def demo(client, login, monkeypatch):
    monkeypatch.setattr(settings, "site_id", SCOPE["site_id"])
    monkeypatch.setattr(settings, "fleet_demo", True)
    monkeypatch.setattr(settings, "proxy_token", "test-only-cfb-token")
    monkeypatch.setenv("YONT_IO_CFB_MONITOR_ENABLED", "1")
    with connect() as db:
        db.execute(
            """INSERT INTO sw_asset(site_id,id,name,kind,technology,attributes)
               VALUES ('demo-termik','demo-termik','Thermal demo','site','thermal','{}'),
                      ('demo-termik','cfb-sim-1','CFB demo','simulator','cfb',
                       '{"synthetic":true,"plants_model":"solid-fuel-cfb-v1"}'),
                      ('demo-termik','other-unit','Other','simulator','cfb','{}')"""
        )
        db.execute(
            """INSERT INTO sw_source(cn,site_id,source_id,equipment_ids)
               VALUES ('demo-termik.synthetic-cfb','demo-termik','synthetic-cfb',ARRAY['cfb-sim-1'])"""
        )
    login(client, "engineer")


def test_cfb_monitor_scope_and_module_connections(installation, login, monkeypatch):
    client = installation
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 401
    demo(client, login, monkeypatch)
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 204
    assert client.get(ROOT, params={"site_id": SCOPE["site_id"]}).json()["enabled"] is True
    assert client.get(ROOT + "/access", params={**SCOPE, "equipment_id": "other-unit"}).status_code == 404
    assert client.get(EVENTS, params={**SCOPE, "site_id": "hes-a"}).status_code == 403
    assert client.get(METRICS).status_code == 401
    assert client.get(METRICS, headers={"X-YONT-IO-Proxy-Token": settings.proxy_token}).is_success
    login(client, "operator")
    assert client.post(ROOT + "/cases/TC-01/verify", params=SCOPE).status_code == 403
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['other-unit'] WHERE subject='operator'")
    assert client.get(EVENTS, params=SCOPE).status_code == 403
    assert client.get(ROOT, params={"site_id": SCOPE["site_id"]}).json()["equipment"] == []
    login(client, "engineer")
    with connect() as db:
        db.execute("INSERT INTO sw_module_connection(site_id,module,enabled) VALUES ('demo-termik','events',false)")
    assert client.get(EVENTS, params=SCOPE).status_code == 503
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 503
    assert client.get(ROOT + "/cases/TC-01", params=SCOPE).is_success


def test_cfb_events_discovery_allows_events_when_artifacts_disconnected(installation, login, monkeypatch):
    client = installation
    demo(client, login, monkeypatch)
    monkeypatch.setenv("YONT_IO_CFB_DASHBOARD_AVAILABLE", "1")
    events_header = {"X-YONT-IO-Module": "events"}
    site_params = {"site_id": SCOPE["site_id"]}
    with connect() as db:
        db.execute("INSERT INTO sw_module_connection(site_id,module,enabled) VALUES ('demo-termik','artifacts',false)")

    discovery = client.get(ROOT, params=site_params, headers=events_header)
    assert discovery.is_success, discovery.text
    assert discovery.json() == {
        **site_params, "enabled": True, "equipment": [{"id": "cfb-sim-1", "name": "CFB demo", "kind": "simulator"}],
        "can_verify": False, "source": "synthetic/cfb", "cadence_seconds": 15, "grafana_enabled": True,
    }
    assert client.get(ROOT, params=site_params).status_code == 503
    assert client.get(ROOT, params={"site_id": "hes-a"}, headers=events_header).status_code == 403
    assert client.get(ROOT + "/access", params=SCOPE).status_code == 204
    assert client.get(ROOT + "/cases/TC-01", params=SCOPE, headers=events_header).status_code == 503
    assert client.post(ROOT + "/cases/TC-01/verify", params=SCOPE, headers=events_header).status_code == 503

    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['other-unit'] WHERE subject='engineer'")
    denied = client.get(ROOT, params=site_params, headers=events_header).json()
    assert denied["equipment"] == []
    assert not (denied["enabled"] or denied["can_verify"] or denied["grafana_enabled"])
    with connect() as db:
        db.execute("INSERT INTO sw_module_connection(site_id,module,enabled) VALUES ('demo-termik','events',false)")
    assert client.get(ROOT, params=site_params, headers=events_header).status_code == 503


def test_cfb_monitor_scores_committed_historian_windows_and_resumes(installation, login, monkeypatch):
    from yont_io import cfb_monitor as monitor
    from yont_io import cfb_monitor_api
    from yont_io.cfb_models import case_channels, predict_case_window

    client = installation
    demo(client, login, monkeypatch)
    monkeypatch.setattr(cfb_monitor_api, "datetime", NormalEpisodeClock)
    at = NORMAL_EPISODE_TIME
    cadence = monitor.CADENCE_SECONDS

    worker = monitor.Monitor()
    assert worker.step(at) == monitor.TICKS_PER_STEP
    initial = client.get(ROOT + "/cases/TC-01", params=SCOPE).json()
    first_score = initial["latest"]
    assert first_score["state"] == "insufficient"
    assert first_score["result"]["status"] == "insufficient_data"
    assert initial["signals"] and all(row["quality"] == "good" for row in initial["signals"])
    with connect() as db:
        first_rows = monitor.window_readings(
            db, datetime.fromisoformat(first_score["window_start"]), datetime.fromisoformat(first_score["window_end"]),
            case_channels("TC-01"),
        )
    assert first_rows and first_score["input_sha256"] == digest(first_rows)
    for _ in range(10):
        if not worker.step(at):
            break
    assert monitor.Monitor().step(at) == 0

    case_response = client.get(ROOT + "/cases/TC-01", params=SCOPE)
    assert case_response.is_success, case_response.text
    case = case_response.json()
    assert case["source"] == "synthetic/cfb"
    assert case["latest"]["version"] == case["model"]["version"]
    assert datetime.fromisoformat(case["latest"]["window_end"]) == at
    assert case["latest"]["result"]["status"] == "ok"
    assert case["signals"]
    assert all(row["source"] == "synthetic-cfb" for row in case["signals"])
    assert all(row["quality"] == "good" for row in case["signals"])
    assert {datetime.fromisoformat(row["observed_at"]) for row in case["signals"]} == {at}
    with connect() as db:
        rows = monitor.window_readings(db, at - timedelta(seconds=case["window_seconds"]), at, case_channels("TC-01"))
        assert case["latest"]["input_sha256"] == digest(rows)
        assert case["latest"]["result"] == predict_case_window("TC-01", rows, model=monitor.model_packages()["TC-01"])
        count = db.execute("SELECT count(*) AS n FROM sw_cfb_monitor_score").fetchone()["n"]
        assert count >= 12 * 8
        assert db.execute(
            "SELECT count(*) AS n FROM sensor_versions WHERE source='synthetic-cfb'"
        ).fetchone()["n"] == len(monitor.channels())
        assert db.execute(
            "SELECT count(*) AS n FROM measurements WHERE source='synthetic-cfb' AND equipment_id<>'cfb-sim-1'"
        ).fetchone()["n"] == 0
    assert monitor.Monitor().step(at) == 0
    with connect() as db:
        assert db.execute("SELECT count(*) AS n FROM sw_cfb_monitor_score").fetchone()["n"] == count
    events = client.get(EVENTS, params={**SCOPE, "case_id": "TC-01"}).json()
    assert events["latest"] == [case["latest"]]
    assert events["items"][0] == case["latest"]
    assert sum(events["counts"].values()) == len(events["items"])
    assert any(row["state"] == "insufficient" for row in events["items"])
    assert any(row["state"] in ("normal", "alarm") for row in events["items"])
    metrics = client.get(METRICS, headers={"X-YONT-IO-Proxy-Token": settings.proxy_token})
    assert metrics.text.count("yont_io_cfb_monitor_model_info{") == 12
    assert metrics.text.count("yont_io_cfb_monitor_sample_timestamp_seconds{") == 12
    assert metrics.text.count("yont_io_cfb_monitor_channel_info{") == len(monitor.channels())
    for case_id in monitor.CASES:
        current = client.get(ROOT + f"/cases/{case_id}", params=SCOPE).json()
        roles = {row["tag"]: row["role"] for row in current["signals"]}
        assert {tag for tag, role in roles.items() if role == "scoring"} == set(case_channels(case_id))
        assert any(role == "context" for role in roles.values())
        assert all(group["tags"] and set(group["tags"]) <= roles.keys() for group in current["signal_groups"])
        if case_id == "TC-07":
            clock_tag = "cfb_circ_pump_shutdown_at"
            event_clock = next(row for row in current["signals"] if row["tag"] == clock_tag)
            assert event_clock["role"] == "context" and event_clock["absence"] == "no_event"
            assert event_clock["value"] is None and event_clock["quality"] == "bad"
            assert datetime.fromisoformat(event_clock["observed_at"]) == at
            labels = f'site_id="demo-termik",equipment_id="cfb-sim-1",tag="{clock_tag}",unit="{event_clock["unit"]}"'
            assert f'yont_io_cfb_monitor_channel_info{{{labels},quality="bad"}} 1' in metrics.text
            assert f'yont_io_cfb_monitor_measurement{{{labels}}}' not in metrics.text

    old_package = monitor.model_packages()["TC-01"]
    new_version = old_package["version"] + "-acceptance"
    with connect() as db:
        monitor.install_models(db, {"TC-01": {**old_package, "version": new_version}})
    assert worker.step(at + timedelta(seconds=cadence)) == 0
    switched = client.get(EVENTS, params={**SCOPE, "case_id": "TC-01"}).json()
    assert switched["models"] == [{"case_id": "TC-01", "version": new_version, "kind": "anomaly_model"}]
    assert switched["latest"] == []
    assert switched["items"][0] == case["latest"]
    history = client.get(ROOT + "/cases/TC-01", params=SCOPE).json()["versions"]
    assert [(row["version"], row["active"]) for row in history] == [(new_version, True), (old_package["version"], False)]
    with connect() as db:
        monitor.install_models(db, {"TC-01": old_package})
    rolled_back = client.get(EVENTS, params={**SCOPE, "case_id": "TC-01"}).json()
    assert rolled_back == events


def test_cfb_monitor_recovers_between_historian_and_score_and_keeps_advisory(
    installation, login, monkeypatch,
):
    from yont_io import cfb_monitor as monitor

    client = installation
    demo(client, login, monkeypatch)
    cadence = monitor.CADENCE_SECONDS
    at = NORMAL_EPISODE_TIME
    worker = monitor.Monitor()
    while worker.step(at):
        pass
    case_id, tag = "TC-08", "cfb_archive_observed_binding"
    previous = client.get(EVENTS, params={**SCOPE, "case_id": case_id}).json()["latest"][0]
    assert previous["state"] == "normal"
    with connect() as db:
        db.execute(
            """INSERT INTO explorer_rules(site_id,equipment_id,name,operator,threshold,tag_ids,created_at)
               SELECT site_id,equipment_id,'Test safety isolation','gt',0,ARRAY[id],%s
               FROM explorer_tags WHERE (site_id,equipment_id,source,name)=(%s,%s,%s,%s)""",
            (at, *monitor.SCOPE, monitor.SOURCE, tag),
        )
    tick = at + timedelta(seconds=cadence)

    def interrupted(*args):
        raise RuntimeError("interrupted after historian commit")

    with monkeypatch.context() as patch:
        patch.setattr(monitor, "save_scores", interrupted)
        with pytest.raises(RuntimeError, match="after historian commit"):
            worker.step(tick)

    with connect() as db:
        recorded = monitor.window_readings(db, tick, tick, [tag])
        assert len(recorded) == 1
        row = recorded[0]
        revised_value = 1 + int(row["value"]) % 4
        receipts = ingest_batch(db, [{
            **SCOPE, "source": monitor.SOURCE, "epoch": monitor.EPOCH, "record_id": row["record_id"],
            "revision": 2, "signal": tag, "value": revised_value, "quality": "good",
            "unit": row["unit"], "source_time": tick.isoformat(),
        }], historical=True, evaluate_rules=False)
        assert receipts[0]["result"] == "accepted"
        assert db.execute(
            "SELECT count(*) AS n FROM alarms WHERE (site_id,equipment_id)=(%s,%s)", monitor.SCOPE
        ).fetchone()["n"] == 0
    assert monitor.Monitor().step(tick) == 1
    assert monitor.Monitor().step(tick) == 0
    events = client.get(EVENTS, params={**SCOPE, "case_id": case_id, "state": "alarm"}).json()
    result = events["latest"][0]
    assert events["items"] == [result]
    assert result["state"] == "alarm"
    assert result["result"]["reasons"] == ["archive_binding_mismatch"]
    assert result["result"]["features"]["observed_binding"] == revised_value
    assert result["version"] == previous["version"]

    verified = client.post(ROOT + f"/cases/{case_id}/verify", params=SCOPE)
    assert verified.is_success, verified.text
    assert verified.json()["matched"] and verified.json()["version"] == result["version"]
    assert client.get(EVENTS, params={**SCOPE, "case_id": case_id, "state": "alarm"}).json() == events
    with connect() as db:
        count = db.execute("SELECT count(*) AS n FROM event_outbox WHERE (site_id,equipment_id)=(%s,%s)", monitor.SCOPE)
        assert count.fetchone()["n"] == 0
        db.execute("UPDATE sw_source SET active=false WHERE (site_id,source_id)=(%s,%s)", (monitor.SITE, monitor.SOURCE))
    assert monitor.Monitor().step(tick + timedelta(seconds=cadence)) == 0
    assert client.get(EVENTS, params=SCOPE).status_code == 404


def test_cfb_monitor_rejects_ineligible_release_without_interrupting_active_models(
    installation, login, monkeypatch,
):
    from yont_io import cfb_monitor as monitor

    demo(installation, login, monkeypatch)
    cadence = monitor.CADENCE_SECONDS
    at = datetime.fromtimestamp(int(datetime.now(UTC).timestamp()) // cadence * cadence, UTC)
    approved = monitor.model_packages()
    old_worker = monitor.Monitor()
    while old_worker.step(at):
        pass

    candidate = dict(approved)
    candidate["TC-01"] = {**approved["TC-01"], "version": "candidate-eligible"}
    candidate["TC-02"] = {
        **approved["TC-02"], "version": "candidate-ineligible", "eligible": False,
        "metrics": {**approved["TC-02"]["metrics"], "recall_all": 0.5},
    }
    with monkeypatch.context() as patch:
        patch.setattr(monitor, "model_packages", lambda: candidate)
        with pytest.raises(RuntimeError, match=r"Ineligible CFB package.*TC-02"):
            monitor.Monitor().step(at)

    tick = at + timedelta(seconds=cadence)
    assert old_worker.step(tick) == 1
    with connect() as db:
        versions = db.execute(
            """SELECT case_id,version,active FROM sw_cfb_monitor_model
               WHERE (site_id,equipment_id)=(%s,%s) ORDER BY case_id""",
            monitor.SCOPE,
        ).fetchall()
        scores = db.execute(
            """SELECT case_id,version FROM sw_cfb_monitor_score
               WHERE (site_id,equipment_id,window_end)=(%s,%s,%s)""",
            (*monitor.SCOPE, tick),
        ).fetchall()
    expected = {case_id: package["version"] for case_id, package in approved.items()}
    assert all(row["active"] for row in versions)
    assert {row["case_id"]: row["version"] for row in versions} == expected
    assert {row["case_id"]: row["version"] for row in scores} == expected


def test_cfb_monitor_upgrades_previous_release_and_pins_evidence_to_its_replay_epoch(
    installation, login, monkeypatch,
):
    from yont_io import cfb_monitor as monitor
    from yont_io import cfb_monitor_api
    from yont_io.cfb_models import predict_case_window
    from yont_io.cfb_synthetic import synthetic_frame

    # Exact released TC-08 package from the original simulator release.
    legacy = json.loads("""{
        "acceptance": {"minimum_precision": 0.7, "minimum_recall_all": 0.65,
                       "minimum_test_support_per_class": 12, "scope": "synthetic-shadow"},
        "algorithm": "deterministic-archive-check", "case_id": "TC-08",
        "channels": ["cfb_archive_review_available", "cfb_archive_expected_binding",
                     "cfb_archive_observed_binding", "cfb_episode_continuous"],
        "clusters": [],
        "dataset": {
            "channel_version": "cfb-channels-v1",
            "evidence_sha256": "3fbabd55424837f129cf44eb895bd1fec957cccd26dbb886b1637d346e73ab68",
            "kind": "synthetic-cfb-physics",
            "limitations": "Synthetic shadow benchmark. Requires local reference curves, instrumentation and event validation for field interpretation.",
            "name": "Anonymous coupled CFB operation and archived-event replay",
            "source": "Deterministic water and energy balances, operating regimes and independent archive scenarios",
            "split_sha256": "00bad42b9b885b2350a57dcc0db631598e8e6f50a8b1e9fce954f96dabd46f48",
            "version": "cfb-physics-replay-v1"
        },
        "eligible": true,
        "features": [{"en": "Expected binding", "key": "expected_binding", "tr": "Beklenen eşleme", "unit": "code"},
                     {"en": "Observed binding", "key": "observed_binding", "tr": "Gözlenen eşleme", "unit": "code"}],
        "kind": "archive_check", "rule_settings": {}, "schema_version": 1, "scope": "synthetic-shadow",
        "metrics": {"confusion": {"fn": 0, "fp": 0, "tn": 36, "tp": 54}, "coverage": 0.833333,
                    "f1": 1.0, "false_positive_rate": 0.0, "negative_support": 54, "positive_support": 54,
                    "precision": 1.0, "recall": 1.0, "recall_all": 1.0, "silhouette": null,
                    "status_counts": {"insufficient_data": 18, "not_applicable": 0, "ok": 90}},
        "split": {"calibration": 0, "group_counts": {"calibration": 0, "test": 36, "train": 0},
                  "grouping": "Disjoint chronological episodes. Fit and threshold calibration use normal episodes only.",
                  "positive_counts": {"calibration": 0, "test": 54, "train": 0}, "test": 108,
                  "time_ranges": {"calibration": null, "test": ["2026-01-30T00:03:15+00:00", "2026-02-04T20:11:15+00:00"],
                                  "train": null}, "train": 0},
        "version": "cfb-v1-1cf23366513bcd3897dd58d3017b71927d0abf584cc07413353defd13ca6774c",
        "window": {"cadence_seconds": 15, "samples": 8}
    }""")
    case_id = legacy["case_id"]
    legacy_epoch = legacy["dataset"]["version"]
    current_epoch = "cfb-physics-replay-v2"
    at = NORMAL_EPISODE_TIME
    start = at - timedelta(seconds=monitor.WINDOW_SECONDS)
    legacy_tags = {
        tag: channel for tag, channel in monitor.channels().items() if int(channel["sensor_id"].removeprefix("CFB-S")) <= 51
    }

    demo(installation, login, monkeypatch)
    monkeypatch.setattr(cfb_monitor_api, "datetime", NormalEpisodeClock)
    binding = "cfb_archive_observed_binding"
    context = "cfb_archive_config_revision"
    scoring_signal = monitor.channels()[binding]
    identity = monitor.record_id(binding, int(at.timestamp()))
    original_value = synthetic_frame(int(at.timestamp()))[binding]
    corrected_legacy_value = 1 + int(original_value) % 4

    with monkeypatch.context() as patch, connect() as db:
        patch.setattr(monitor, "EPOCH", legacy_epoch)
        patch.setattr(monitor, "channels", lambda: legacy_tags)
        monitor.install_tags(db)
        monitor.install_models(db, {case_id: legacy})
        for tick in range(8):
            monitor.append_frame(db, start + timedelta(seconds=tick * monitor.CADENCE_SECONDS))
        ingest_batch(db, [{
            **SCOPE, "source": monitor.SOURCE, "epoch": legacy_epoch, "record_id": identity, "revision": 2,
            "signal": binding, "source_time": at.isoformat(), "value": corrected_legacy_value,
            "unit": scoring_signal["unit"], "quality": "good",
        }], historical=True, evaluate_rules=False)
        legacy_rows = monitor.window_readings(db, start, at, legacy["channels"])
        original_tags = db.execute(
            """SELECT d.signal,d.sensor_id,d.revision,d.document,t.id FROM sensor_versions d
               JOIN explorer_tags t ON (t.site_id,t.equipment_id,t.source,t.name)=(d.site_id,d.equipment_id,d.source,d.signal)
               WHERE (d.site_id,d.equipment_id,d.source)=(%s,%s,%s) ORDER BY d.signal""",
            (*monitor.SCOPE, monitor.SOURCE),
        ).fetchall()
        assert len(original_tags) == 51

    # The two epochs have the same source, record ID and time. A v1 correction must stay in v1.
    with monkeypatch.context() as patch, connect() as db:
        patch.setattr(monitor, "EPOCH", current_epoch)
        monitor.append_frame(db, at)
        monitor.save_scores(db, at, {case_id: legacy})
    old = installation.get(EVENTS, params={**SCOPE, "case_id": case_id}).json()["latest"][0]
    assert old["version"] == legacy["version"]
    assert old["state"] == "alarm"
    assert old["result"]["features"]["observed_binding"] == corrected_legacy_value
    assert old["input_sha256"] == digest(legacy_rows)

    assert monitor.EPOCH == current_epoch
    worker = monitor.Monitor()
    while worker.step(at):
        pass
    assert monitor.Monitor().step(at) == 0
    new = installation.get(ROOT + f"/cases/{case_id}", params=SCOPE).json()
    new_package = monitor.model_packages()[case_id]
    latest = new["latest"]
    assert latest["version"] == new_package["version"] != old["version"]
    assert latest["state"] == "normal"
    assert latest["result"]["features"]["observed_binding"] == original_value
    assert [(row["version"], row["active"]) for row in new["versions"]] == [
        (latest["version"], True), (old["version"], False),
    ]
    values = {tag["tag"]: tag for tag in new["signals"]}
    assert values[binding]["role"] == "scoring"
    assert values[context]["role"] == "context"
    assert values[context]["quality"] == "good" and datetime.fromisoformat(values[context]["observed_at"]) == at
    assert str(int(values[context]["value"])) in values[context]["codes"]

    with connect() as db:
        new_rows = monitor.window_readings(db, start, at, new_package["channels"])
        assert latest["input_sha256"] == digest(new_rows) != old["input_sha256"]
        assert latest["result"] == predict_case_window(case_id, new_rows, model=new_package)
        assert context not in {row["tag"] for row in new_rows}
        assert monitor.window_readings(db, at, at, [context])[0]["value"] == values[context]["value"]
        assert db.execute(
            """SELECT d.signal,d.sensor_id,d.revision,d.document,t.id FROM sensor_versions d
               JOIN explorer_tags t ON (t.site_id,t.equipment_id,t.source,t.name)=(d.site_id,d.equipment_id,d.source,d.signal)
               WHERE (d.site_id,d.equipment_id,d.source)=(%s,%s,%s) AND d.signal=ANY(%s)
               ORDER BY d.signal""",
            (*monitor.SCOPE, monitor.SOURCE, list(legacy_tags)),
        ).fetchall() == original_tags
        assert db.execute(
            """SELECT package FROM sw_cfb_monitor_model WHERE (site_id,equipment_id,case_id,version)=(%s,%s,%s,%s)""",
            (*monitor.SCOPE, case_id, legacy["version"]),
        ).fetchone()["package"] == legacy
        monitor.install_models(db, {case_id: legacy})

    restored = installation.get(ROOT + f"/cases/{case_id}", params=SCOPE).json()
    assert restored["latest"] == old
    restored_signals = {row["tag"]: row for row in restored["signals"]}
    assert restored_signals[binding]["value"] == corrected_legacy_value
    assert restored_signals[context]["value"] is None
    assert restored_signals[context]["observed_at"] is None and "absence" not in restored_signals[context]
    evidence = installation.get(EVENTS, params={**SCOPE, "case_id": case_id}).json()
    assert old in evidence["items"] and latest in evidence["items"]

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from yont_io.config import settings
from yont_io.domain import conditioning as c
from yont_io.domain.store import connect


def test_ramp_shadow_approval_rollback(databases, tmp_path, monkeypatch):
    primary, _ = databases
    site, equipment = "hes-a", "generator-1"
    private = Ed25519PrivateKey.generate()
    priv, pub = tmp_path / "private", tmp_path / "public"
    priv.write_bytes(
        private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    pub.write_bytes(
        private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    monkeypatch.setattr(settings, "mode", "pilot")
    monkeypatch.setattr(settings, "signing_key_path", str(priv))
    monkeypatch.setattr(settings, "signing_public_key_path", str(pub))
    with connect(primary) as db:
        assert c.replay(db, site, equipment) == {
            "scenario": "condition-v1",
            "status": "loaded",
            "rule_windows": 4,
            "training_windows": 80,
        }
        assert c.replay(db, site, equipment)["status"] == "already_loaded"
        alarm = db.execute("SELECT * FROM alarms WHERE signal=%s", (c.RULE,)).fetchone()
        assert (
            alarm["state"] == "normal" and alarm["opened_at"].minute == 10 and alarm["closed_at"].minute == 20
        )
        assert alarm["evidence"]["slopes_c_per_min"] == pytest.approx([0.6, 0.6])
        features = db.execute(
            "SELECT * FROM condition_features WHERE epoch='condition-rule-v1' ORDER BY window_start"
        ).fetchall()
        assert len(features) == 4 and all(f["outputs"]["coverage"] == 1 for f in features)
        f = features[0]
        wave = db.execute("SELECT * FROM condition_waves WHERE wave_id=%s", (f["wave_id"],)).fetchone()
        offline = c.cpu("features", [{"samples": f["inputs"]["samples"], "wave": c.wave_input(wave)}])[0]
        assert offline["vector"] == pytest.approx(f["outputs"]["vector"])
        incomplete = c.cpu(
            "features", [{"samples": f["inputs"]["samples"][:-1], "wave": c.wave_input(wave)}]
        )[0]
        assert incomplete["vector"] is None and incomplete["coverage"] < 1
        assert db.execute("SELECT count(*) AS n FROM event_outbox").fetchone()["n"] == 0
        pca = c.train(db, site, equipment, "pca", 300, "condition-training-v1", "trainer")
        logistic = c.train(db, site, equipment, "logistic", 300, "condition-training-v1", "trainer")
        assert pca["state"] == logistic["state"] == "shadow"
        assert pca["metrics"]["train_last"] + 600 <= pca["metrics"]["validation_first"]
        assert logistic["metrics"]["test"]["labeled"] >= 10
        assert c.score_jobs(db, site, equipment) == 32
        assert db.execute("SELECT count(*) AS n FROM alarms").fetchone()["n"] == 1
        assert db.execute("SELECT count(*) AS n FROM event_outbox").fetchone()["n"] == 0
        feature = db.execute(
            "SELECT * FROM condition_features WHERE epoch='condition-training-v1' ORDER BY window_start DESC LIMIT 1"
        ).fetchone()
        before = c.cpu("score", {"model": pca["artifact"], "vectors": [feature["outputs"]["vector"]]})[0][
            "value"
        ]
        for version in (pca,):
            c.approve(db, version, "maintenance", "maintainer", "Inspected held-out windows")
            with pytest.raises(ValueError):
                c.approve(db, version, "fde", "maintainer", "same person")
            with pytest.raises(ValueError):
                c.activate(db, version, "engineer", "too early")
            c.approve(db, version, "fde", "engineer", "Verified feature version and replay")
            c.activate(db, version, "engineer", "Approved for synthetic scope")
            definition = db.execute(
                "SELECT id,descriptor FROM explorer_rules WHERE site_id=%s AND equipment_id=%s AND name='model-pca' AND managed",
                (site, equipment),
            ).fetchone()
            assert definition["descriptor"] == f"Model {version['model_id']}"
            assert not db.execute("SELECT 1 FROM explorer_events WHERE rule_id=%s", (definition["id"],)).fetchone()
        second = c.train(db, site, equipment, "pca", 300, "condition-training-v1", "trainer")
        c.score_jobs(db, site, equipment)
        c.approve(db, second, "maintenance", "maintainer", "Validated")
        c.approve(db, second, "fde", "engineer", "Reviewed")
        assert c.activate(db, second, "engineer", "Revision 2")["previous_id"] == pca["model_id"]
        restored = db.execute(
            "SELECT * FROM condition_models WHERE model_id=%s", (pca["model_id"],)
        ).fetchone()
        assert (
            c.activate(db, restored, "engineer", "Revert to first approved artifact")["previous_id"]
            == second["model_id"]
        )
        assert (
            c.cpu("score", {"model": restored["artifact"], "vectors": [feature["outputs"]["vector"]]})[0][
                "value"
            ]
            == before
        )


def test_wave_and_condition_api_with_separate_cookie_sessions(databases, monkeypatch, tmp_path):
    import base64
    import hashlib
    import struct

    from fastapi.testclient import TestClient
    from yont_io.main import app

    primary, journal = databases
    keys = Ed25519PrivateKey.generate()
    priv, pub = tmp_path / "model.key", tmp_path / "model.pub"
    priv.write_bytes(
        keys.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    pub.write_bytes(
        keys.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    import secrets

    for name, value in {
        "database_url": primary,
        "journal_url": journal,
        "instance_id": "test-condition",
        "enterprise": "Condition Test",
        "mode": "pilot",
        "seed": True,
        "site_id": "hes-a",
        "session_secret": secrets.token_hex(32),
        "proxy_token": secrets.token_hex(32),
        "engineer_password": secrets.token_hex(16),
        "pilot_password": secrets.token_hex(16),
        "artifact_origin": "",
        "package_file": "",
        "public_origin": "http://127.0.0.1",
        "signing_key_path": str(priv),
        "signing_public_key_path": str(pub),
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(settings, "wave_roots", [str(tmp_path / "primary"), str(tmp_path / "second")])
    style = {"site_id": "hes-a", "equipment_id": "generator-1"}
    prefix = "/api/v1/condition"
    with TestClient(app) as engineer, TestClient(app) as operator:
        assert (
            engineer.post(
                "/api/v1/session/login", json={"username": "engineer", "password": settings.engineer_password}
            ).status_code
            == 200
        )
        assert (
            operator.post(
                "/api/v1/session/login", json={"username": "operator", "password": settings.pilot_password}
            ).status_code
            == 200
        )
        data = struct.pack("<32d", *range(32))
        wave = {
            **style,
            "source": "pg-report",
            "epoch": "wave-test",
            "samples": 32,
            "sample_rate": 256,
            "axis": "radial-x",
            "unit": "mm/s",
            "sha256": hashlib.sha256(data).hexdigest(),
            "data_base64": base64.b64encode(data).decode(),
            "window_start": "2026-11-25T10:00:00Z",
        }
        headers = {"X-YONT-IO-Client-CN": "hes-a.pg-report", "X-YONT-IO-Proxy-Token": settings.proxy_token}
        assert engineer.post("/api/v1/ingest/waves", json=wave).status_code == 401
        assert (
            engineer.post(
                "/api/v1/ingest/waves", json={**wave, "source": "opcua-report"}, headers=headers
            ).status_code
            == 403
        )
        assert (
            engineer.post(
                "/api/v1/ingest/waves", json={**wave, "sha256": "0" * 64}, headers=headers
            ).status_code
            == 422
        )
        upload = engineer.post("/api/v1/ingest/waves", json=wave, headers=headers).json()
        assert upload["result"] == "accepted" and upload["verified_file_copies"] == 2
        assert (
            engineer.post("/api/v1/ingest/waves", json=wave, headers=headers).json()["result"] == "duplicate"
        )
        plot = prefix + f"/waves/{upload['wave_id']}/plot.svg"
        for options, language, title, background in [
            ({}, "en", "Vibration waveform", "#101e34"),
            ({"language": "tr", "theme": "light"}, "tr", "Titreşim dalgası", "#ffffff"),
        ]:
            response = engineer.get(plot, params={**style, **options})
            assert response.headers["content-type"].startswith("image/svg+xml")
            assert f'lang="{language}"' in response.text and f"<title>{title}" in response.text
            assert f'fill="{background}"' in response.text
        assert operator.get(prefix + "/overview", params={**style, "site_id": "other"}).status_code == 403
        assert engineer.post(prefix + "/replay", json=style).json()["rule_windows"] == 4
        trained = engineer.post(prefix + "/train", json={**style, "method": "pca"}).json()
        assert trained["state"] == "shadow"
        assert engineer.post(prefix + "/score", json=style).json()["scored"] == 16
        path = prefix + f"/models/{trained['model_id']}"
        draft = {**style, "reason": "Verified replay, holdout and rollback"}
        assert engineer.post(path + "/activate", json=draft).status_code == 409
        assert operator.post(path + "/approve", json={**draft, "role": "maintenance"}).status_code == 200
        assert engineer.post(path + "/approve", json={**draft, "role": "fde"}).status_code == 200
        assert engineer.post(path + "/activate", json=draft).json()["state"] == "active"
        result = engineer.get(prefix + "/overview", params=style).json()
        assert len(result["features"]) == 84 and len(result["models"][0]["approvals"]) == 2
        assert len(result["scores"]) == 16 and all(s["mode"] == "shadow" for s in result["scores"])


def test_blocked_model_worker_does_not_hold_rule_stream(databases, monkeypatch):
    import concurrent.futures
    import threading
    from datetime import UTC, datetime, timedelta

    from yont_io.domain.batch import ingest_batch

    primary, _ = databases
    site, equipment = "hes-a", "generator-1"
    epoch = "condition-live-clock"
    with connect(primary) as db:
        c.training_replay(db, site, equipment)
        c.train(db, site, equipment, "pca", 300, "condition-training-v1", "trainer")
    original = c.cpu
    entered, release = threading.Event(), threading.Event()

    def slow(command, data):
        if command == "score":
            entered.set()
            if not release.wait(20):
                raise TimeoutError("test worker")
        return original(command, data)

    monkeypatch.setattr(c, "cpu", slow)

    def model():
        with connect(primary) as db:
            return c.score_jobs(db, site, equipment)

    start = datetime(2026, 11, 27, 10, tzinfo=UTC)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        scoring = pool.submit(model)
        try:
            assert entered.wait(5)
            with connect(primary) as db:
                db.execute("SET LOCAL lock_timeout='1s'")
                for i in range(2):
                    rows = []
                    for sec in range(300):
                        t = i * 300 + sec
                        for signal, value, unit in [
                            ("active_power", 48, "MW"),
                            ("bearing_temperature", 60 + t / 100, "°C"),
                        ]:
                            rows.append(
                                {
                                    "site_id": site,
                                    "equipment_id": equipment,
                                    "source": "pg-report",
                                    "epoch": epoch,
                                    "record_id": f"{signal}-{t}",
                                    "revision": 1,
                                    "source_time": (start + timedelta(seconds=t)).isoformat(),
                                    "signal": signal,
                                    "value": value,
                                    "quality": "good",
                                    "unit": unit,
                                }
                            )
                    ingest_batch(db, rows)
                assert c.process_windows(db, site, equipment, "pg-report", epoch, start + 2 * c.STEP) == 2
                alarm = db.execute("SELECT * FROM alarms WHERE signal=%s", (c.RULE,)).fetchone()
                assert alarm["state"] == "open"
                assert db.execute("SELECT count(*) AS n FROM event_outbox").fetchone()["n"] == 1
        finally:
            release.set()
        assert scoring.result(timeout=10) == 16


def test_an_installation_without_a_condition_worker_queues_nothing(databases, monkeypatch):
    """Ingest leaves the queue alone; the replay and an uploaded wave, both asked for by a person, still work."""
    from datetime import UTC, datetime
    from pathlib import Path

    from yont_io.config import Settings
    from yont_io.domain.batch import ingest_batch
    from yont_io.domain.store import ingest

    monkeypatch.delenv("YONT_IO_CONDITION_QUEUE", raising=False)
    assert Settings().condition_queue, "installations that say nothing keep their queue"
    monkeypatch.setenv("YONT_IO_CONDITION_QUEUE", "0")
    assert not Settings().condition_queue
    compose = (Path(__file__).resolve().parents[2] / "compose.yaml").read_text(encoding="utf-8")
    assert 'YONT_IO_CONDITION_QUEUE: "${YONT_IO_CONDITION_QUEUE:-0}"' in compose

    def row(record, revision=1):
        return {
            "site_id": "hes-a", "equipment_id": "generator-1", "source": "pg-report", "epoch": "1",
            "record_id": record, "revision": revision, "signal": "active_power", "value": 48.0, "unit": "MW",
            "quality": "good", "source_time": datetime(2026, 11, 26, 10, tzinfo=UTC).isoformat(),
        }

    waiting = "SELECT count(*) AS n FROM condition_dirty"
    monkeypatch.setattr(settings, "condition_queue", False, raising=False)
    with connect(databases[0]) as db:
        assert ingest(db, row("a"))["result"] == "accepted"
        assert {r["result"] for r in ingest_batch(db, [row("b"), row("a", 2)])} == {"accepted"}
        assert db.execute(waiting).fetchone()["n"] == 0
        assert c.replay(db, "hes-a", "generator-1")["rule_windows"] == 4
        assert db.execute(waiting).fetchone()["n"] == 0
        monkeypatch.setattr(settings, "condition_queue", True)
        ingest(db, row("c"))
        assert db.execute(waiting).fetchone()["n"] == 1

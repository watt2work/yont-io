import time
from contextlib import contextmanager

import psycopg
from fastapi.testclient import TestClient
from yont_io.config import settings


class FakeDb:
    def execute(self, sql):
        assert sql == "SELECT 1"


def ready_response(monkeypatch, down=()):
    """GET /health/ready with `connect` replaced: the DSNs in `down` refuse the connection."""
    from yont_io import main

    seen = []

    @contextmanager
    def fake_connect(dsn=None):
        seen.append(dsn)
        if dsn in down:
            raise psycopg.OperationalError("connection refused")
        yield FakeDb()

    monkeypatch.setattr(main, "connect", fake_connect)
    monkeypatch.setattr(settings, "journal_url", "postgresql://journal.invalid/j")
    return TestClient(main.app).get("/health/ready"), seen


def test_ready_reports_the_build_revision(monkeypatch):
    monkeypatch.setattr(settings, "revision", "0123456789abcdef")
    response, _ = ready_response(monkeypatch)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["revision"] == "0123456789abcdef"


def test_ready_revision_defaults_to_unknown(monkeypatch):
    monkeypatch.delenv("YONT_IO_REVISION", raising=False)
    from yont_io.config import Settings

    assert Settings().revision == "unknown"


def test_ready_checks_the_journal_too(monkeypatch):
    response, seen = ready_response(monkeypatch)
    assert response.status_code == 200
    assert seen == [None, "postgresql://journal.invalid/j"]


def test_ready_fails_with_503_when_the_journal_is_down(monkeypatch):
    response, _ = ready_response(monkeypatch, down={"postgresql://journal.invalid/j"})
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "failed": ["journal"]}


def test_ready_fails_with_503_when_the_database_is_down(monkeypatch):
    response, _ = ready_response(monkeypatch, down={None})
    assert response.status_code == 503
    assert response.json()["failed"] == ["database"]

def test_hosted_fleet_requires_fresh_receipts_from_every_site(monkeypatch, tmp_path):
    from yont_io.main import app

    client = TestClient(app)
    path = tmp_path / "complete-tick"
    monkeypatch.setattr(settings, "fleet_progress_file", str(path))
    assert client.get("/health/fleet").status_code == 404
    monkeypatch.setattr(settings, "fleet_demo", True)
    monkeypatch.setattr(settings, "platform_sites", {"demo-hes": "HES"})
    assert client.get("/health/fleet").status_code == 503
    now = int(time.time())
    path.write_text(str(now - 120))
    assert client.get("/health/fleet").status_code == 503
    path.write_text(str(now))
    result = client.get("/health/fleet")
    assert result.json() == {"status": "ready", "source_time": now}
    assert result.headers["Cache-Control"] == "no-store"

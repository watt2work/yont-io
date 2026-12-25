"""Naive datetimes are rejected and worker internals never reach clients."""

import subprocess
from contextlib import contextmanager
from uuid import uuid4

import pytest
from fastapi import HTTPException
from yont_io.config import settings
from yont_io.domain import condition_api, conditioning

API = "/api/v1"
SECRET = "/home/build/secret-path panic at line 7"


@pytest.mark.parametrize("stamp", ["2026-01-01T00:00:00", "2026-01-01 00:00:00"])
def test_feedback_cursor_requires_a_timezone(installation, login, stamp):
    login(installation, "engineer")
    params = {"site_id": "hes-a", "before": stamp, "before_id": str(uuid4())}
    assert installation.get(API + "/feedback", params=params).status_code == 422
    params["before"] = "2026-01-01T00:00:00Z"
    assert installation.get(API + "/feedback", params=params).status_code == 200


def test_worker_stderr_is_not_exposed(monkeypatch, tmp_path):
    binary = tmp_path / "worker"
    binary.write_bytes(b"")
    monkeypatch.setattr(settings, "condition_binary", str(binary))
    monkeypatch.setattr(
        conditioning.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="", stderr=SECRET),
    )

    @contextmanager
    def database(*args, **options):
        yield object()

    monkeypatch.setattr(condition_api, "require_asset", lambda *a: None)
    monkeypatch.setattr(condition_api, "require_role", lambda *a: None)
    monkeypatch.setattr(condition_api, "connect", database)
    q = type("Q", (), {"site_id": "s", "equipment_id": "e"})()
    with pytest.raises(HTTPException) as caught:
        condition_api.write(None, q, ("fde",), lambda db: conditioning.cpu("features", []), serialize=False)
    assert "secret" not in str(caught.value.detail) and "panic" not in str(caught.value.detail)


def test_missing_worker_binary_path_is_not_exposed(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "condition_binary", str(tmp_path / "missing"))
    with pytest.raises(Exception) as caught:
        conditioning.cpu("features", [])
    assert "cargo" not in str(caught.value) and str(tmp_path) not in str(caught.value)

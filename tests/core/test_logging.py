import json
import logging

import psycopg
import pytest
from psycopg_pool import PoolTimeout
from yont_io.observability import JsonFormatter, new_request_id, request_id_var


def access(caplog):
    return [r for r in caplog.records if r.name == "yont_io.access"]


def test_every_response_carries_a_request_id_and_one_access_line(installation, caplog):
    caplog.set_level(logging.INFO)
    response = installation.get("/api/v1/session/providers")
    rid = response.headers["X-Request-ID"]
    assert len(rid) >= 8
    (line,) = access(caplog)
    assert line.method == "GET" and line.path == "/api/v1/session/providers" and line.status == 200
    assert line.duration_ms >= 0
    formatted = json.loads(JsonFormatter().format(line))
    assert formatted["logger"] == "yont_io.access" and formatted["status"] == 200


def test_a_sane_incoming_request_id_is_kept_and_a_hostile_one_replaced(installation, caplog):
    caplog.set_level(logging.INFO)
    kept = installation.get("/health/live", headers={"X-Request-ID": "edge-7f3a9c21"})
    assert kept.headers["X-Request-ID"] == "edge-7f3a9c21"
    for hostile in ("short", "x" * 200, "bad id with spaces", "a\tb\tc\td\te\tf\tg\th"):
        replaced = installation.get("/health/live", headers={"X-Request-ID": hostile})
        assert replaced.headers["X-Request-ID"] != hostile
        assert new_request_id(replaced.headers["X-Request-ID"]) == replaced.headers["X-Request-ID"]


def test_log_records_inside_a_request_carry_its_request_id(installation, caplog, monkeypatch):
    from yont_io import auth
    from yont_io.config import settings

    seen = []
    monkeypatch.setattr(auth, "fingerprint", lambda value: seen.append(request_id_var.get()) or "x" * 64)
    caplog.set_level(logging.INFO)
    response = installation.get("/api/v1/session", cookies={settings.cookie_name: "c" * 40})
    assert response.status_code == 401
    assert seen == [response.headers["X-Request-ID"]]


def test_the_query_string_never_reaches_the_log(installation, caplog):
    caplog.set_level(logging.DEBUG)
    installation.get("/api/v1/session/google/callback?code=TOPSECRETCODE&state=TOPSECRETSTATE")
    ours = [r for r in caplog.records if r.name.startswith("yont_io")]  # not the test client's own httpx lines
    text = "".join(r.getMessage() + JsonFormatter().format(r) for r in ours)
    assert ours and "TOPSECRETCODE" not in text and "TOPSECRETSTATE" not in text
    assert access(caplog)[0].path == "/api/v1/session/google/callback"


def test_artifact_view_tickets_are_masked_in_the_path(installation, caplog):
    caplog.set_level(logging.INFO)
    installation.get("/artifact-view/SECRETTICKET123/index.html")
    assert "SECRETTICKET123" not in "".join(JsonFormatter().format(r) for r in access(caplog))


def test_sign_in_codes_are_never_logged(methods, sign_in, mailbox, caplog):
    caplog.set_level(logging.DEBUG)
    address = "ada@example.test"
    sign_in(methods, address)
    code = mailbox.code(address)
    rendered = caplog.text + "".join(JsonFormatter().format(r) for r in caplog.records)
    assert code not in rendered
    assert any(r.name == "yont_io.access" and r.path.endswith("/email/verify") for r in caplog.records)


def test_a_failed_mail_delivery_logs_no_code_and_no_body(methods, mailbox, monkeypatch, caplog):
    from yont_io import mailer

    def broken(message):
        raise mailer.MailError("token refresh failed http_401")

    monkeypatch.setattr(mailer, "_smtp_send", broken)
    caplog.set_level(logging.DEBUG)
    methods.post("/api/v1/session/email/start", json={"email": "ada@example.test"})
    rendered = caplog.text
    assert "login mail not delivered" in rendered
    assert "sign-in code" not in rendered.lower()


def test_the_formatter_masks_credentials_and_keeps_json_valid():
    record = logging.LogRecord(
        "x", logging.WARNING, __file__, 1, 'refresh_token=abc123 Authorization: Bearer tok999 "code": "123456"', (), None
    )
    out = json.loads(JsonFormatter().format(record))
    assert "abc123" not in out["msg"] and "tok999" not in out["msg"] and "123456" not in out["msg"]
    assert out["level"] == "WARNING" and out["ts"].endswith("+00:00")


@pytest.mark.parametrize(
    ("exception", "status", "detail"),
    [
        (RuntimeError, 500, "Beklenmeyen sunucu hatası."),
        (PoolTimeout, 503, "Veritabanı bağlantısı zamanında alınamadı."),
        (psycopg.errors.UndefinedColumn, 500, "Veritabanı işlemi tamamlanamadı."),
    ],
)
def test_an_unhandled_error_is_logged_with_its_request_id(caplog, monkeypatch, exception, status, detail):
    from fastapi.testclient import TestClient
    from yont_io import main

    def boom(*args, **kwargs):
        raise exception("private diagnostic")

    # /health/ready has its own database error handling. Exercise the shared exception handler.
    monkeypatch.setattr(main.auth, "principal_for_token", boom)
    caplog.set_level(logging.INFO)
    response = TestClient(main.app, raise_server_exceptions=False).get(
        "/api/v1/session/dataport", headers={"X-Request-ID": "support-test-123"}
    )
    assert response.status_code == status
    assert response.json() == {"detail": detail}
    line = access(caplog)[-1]
    assert line.status == status and line.levelno == logging.ERROR
    assert response.headers["X-Request-ID"] == "support-test-123"
    assert any(r.name == "yont_io.error" and r.exc_info and r.exc_info[0] is exception for r in caplog.records)

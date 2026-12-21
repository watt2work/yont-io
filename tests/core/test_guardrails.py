from uuid import uuid4

import pytest
from yont_io.config import settings


def test_new_users_get_only_operator_and_no_admin_surface(methods, sign_in):
    c = methods
    body = sign_in(c, "ada@example.test")
    assert body["roles"] == ["operator"]
    assert c.get("/api/v1/admin/users").status_code == 403
    assert c.get("/api/v1/admin/access/directory").status_code == 403


def test_write_limit_answers_429_with_retry_after(installation, login, monkeypatch):
    monkeypatch.setattr(settings, "write_hourly_limit", 2)
    login(installation, "operator")
    sent = [
        installation.post(
            "/api/v1/feedback",
            json={"site_id": "hes-a", "title": f"t{n}", "description": "d", "kind": "bug", "module": "map"},
        )
        for n in range(3)
    ]
    assert [r.status_code for r in sent][2] == 429
    assert sent[0].status_code != 429 and sent[1].status_code != 429
    assert int(sent[2].headers["retry-after"]) > 0


def test_write_limit_is_per_user(installation, login, monkeypatch):
    monkeypatch.setattr(settings, "write_hourly_limit", 1)
    payload = {"site_id": "hes-a", "title": "t", "description": "d", "kind": "bug", "module": "map"}
    login(installation, "operator")
    assert installation.post("/api/v1/feedback", json=payload).status_code != 429
    assert installation.post("/api/v1/feedback", json=payload).status_code == 429
    login(installation, "engineer")
    assert installation.post("/api/v1/feedback", json=payload).status_code != 429


@pytest.mark.parametrize("path", ["/api/v1/ai/ask", "/api/v1/ai/search"])
def test_daily_ai_quota_answers_429(installation, login, monkeypatch, path):
    monkeypatch.setattr(settings, "ai_daily_quota", 2)
    login(installation, "operator")
    body = {"site_id": "hes-a", "equipment_id": "generator-1", "query": "bearing temperature"}
    answers = [installation.post(path, json=body).status_code for _ in range(3)]
    assert answers[2] == 429 and 429 not in answers[:2]


def test_ai_quota_is_shared_between_ask_and_search_without_double_counting(installation, login, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_quota", 3)
    login(installation, "operator")
    body = {"site_id": "hes-a", "equipment_id": "generator-1", "query": "x"}
    # `ask` runs a search internally; it must cost one unit, not two.
    codes = [installation.post("/api/v1/ai/ask", json=body).status_code for _ in range(3)]
    assert 429 not in codes
    assert installation.post("/api/v1/ai/ask", json=body).status_code == 429


def test_quota_of_the_feedback_fde_start_is_counted(installation, login, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_quota", 1)
    login(installation, "engineer")
    url = f"/api/v1/feedback/{uuid4()}/fde"
    first = installation.post(url)
    assert first.status_code != 429  # unknown item: 404, but the quota unit is spent
    assert installation.post(url).status_code == 429


def test_password_pilot_keeps_working_while_no_methods_are_configured(installation):
    assert settings.auth_methods == []
    ok = installation.post("/api/v1/session/login", json={"username": "operator", "password": settings.pilot_password})
    assert ok.status_code == 200


def test_password_login_disappears_once_methods_are_configured(installation, monkeypatch):
    monkeypatch.setattr(settings, "auth_methods", ["email"])
    r = installation.post("/api/v1/session/login", json={"username": "operator", "password": settings.pilot_password})
    assert r.status_code == 404


def test_validation_for_the_new_profile(monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://a/b")
    monkeypatch.setattr(settings, "journal_url", "postgresql://a/c")
    monkeypatch.setattr(settings, "instance_id", "x")
    monkeypatch.setattr(settings, "session_secret", "s" * 40)
    monkeypatch.setattr(settings, "public_origin", "https://yont_io.example.test")
    monkeypatch.setattr(settings, "mode", "oidc")
    with pytest.raises(ValueError):
        settings.validate()  # Keycloak is still required while no sign-in method is configured
    monkeypatch.setattr(settings, "auth_methods", ["email", "google"])
    settings.validate()  # no OIDC client and no pilot passwords needed
    monkeypatch.setattr(settings, "auth_methods", ["sms"])
    with pytest.raises(ValueError):
        settings.validate()


def test_seed_no_longer_requires_the_pilot_profile(monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://a/b")
    monkeypatch.setattr(settings, "journal_url", "postgresql://a/c")
    monkeypatch.setattr(settings, "instance_id", "x")
    monkeypatch.setattr(settings, "session_secret", "s" * 40)
    monkeypatch.setattr(settings, "public_origin", "https://yont_io.example.test")
    monkeypatch.setattr(settings, "mode", "oidc")
    monkeypatch.setattr(settings, "auth_methods", ["email"])
    monkeypatch.setattr(settings, "seed", True)
    settings.validate()

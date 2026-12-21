from yont_io.config import settings

DEV = "/api/v1/session/dev"


def test_dev_endpoint_does_not_exist_unless_enabled(installation):
    assert installation.post(DEV, json={"email": "dev@example.com"}).status_code == 404


def test_dev_endpoint_opens_a_session_on_loopback_only(installation, monkeypatch):
    c = installation
    monkeypatch.setattr(settings, "dev_login", True)
    assert c.post(DEV, json={"email": "not-an-email"}).status_code == 422
    foreign = c.post(DEV, json={"email": "dev@example.com"}, headers={"Host": "yont.io"})
    assert foreign.status_code == 404
    assert c.get("/api/v1/session").status_code == 401
    opened = c.post(DEV, json={"email": "Dev@Example.com"})
    assert opened.status_code == 200
    me = c.get("/api/v1/session").json()
    assert me["subject"] == "dev:dev@example.com" and me["sites"] == ["hes-a"]
    assert "operator" in me["roles"]


def test_pilot_password_login_keeps_working(installation):
    # Transition rule: the password pilot stays available until the new methods are enabled.
    c = installation
    bad = c.post("/api/v1/session/login", json={"username": "operator", "password": "wrong"})
    assert bad.status_code == 401
    ok = c.post("/api/v1/session/login", json={"username": "operator", "password": settings.pilot_password})
    assert ok.status_code == 200
    assert c.get("/api/v1/session").json()["subject"] == "operator"

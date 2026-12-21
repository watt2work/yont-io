import pytest
from yont_io.config import Settings

SECRET = "s" * 32
PASSWORD = "p" * 20
PUBLIC = "https://yont.io"


def pilot(monkeypatch, origin, opt_in="", **extra):
    values = {
        "DATABASE_URL": "postgresql://a@db/a",
        "JOURNAL_URL": "postgresql://b@db/b",
        "INSTANCE_ID": "hes",
        "SESSION_SECRET": SECRET,
        "MODE": "pilot",
        "SEED": "1",
        "PILOT_PASSWORD": PASSWORD,
        "ENGINEER_PASSWORD": PASSWORD,
        "PUBLIC_ORIGIN": origin,
        "PILOT_PUBLIC_ORIGIN": opt_in,
        "ARTIFACT_ORIGIN": "",
        **extra,
    }
    for name, value in values.items():
        monkeypatch.setenv("YONT_IO_" + name, value)
    return Settings()


def test_pilot_accepts_loopback_without_opt_in(monkeypatch):
    pilot(monkeypatch, "http://127.0.0.1:8000").validate()


def test_pilot_rejects_public_origin_without_opt_in(monkeypatch):
    with pytest.raises(ValueError, match="loopback"):
        pilot(monkeypatch, PUBLIC).validate()


def test_pilot_accepts_the_one_opted_in_https_origin(monkeypatch):
    pilot(monkeypatch, PUBLIC, PUBLIC).validate()


def test_pilot_opt_in_must_match_exactly(monkeypatch):
    with pytest.raises(ValueError, match="loopback"):
        pilot(monkeypatch, "https://other.example.com", PUBLIC).validate()


def test_pilot_opt_in_requires_https(monkeypatch):
    with pytest.raises(ValueError, match="loopback"):
        pilot(monkeypatch, "http://yont.io", "http://yont.io").validate()


def test_opted_in_pilot_keeps_the_other_checks(monkeypatch):
    with pytest.raises(ValueError, match="credentials"):
        pilot(monkeypatch, PUBLIC, PUBLIC, PILOT_PASSWORD="short").validate()
    with pytest.raises(ValueError, match="separate origin"):
        pilot(monkeypatch, PUBLIC, PUBLIC, ARTIFACT_ORIGIN=PUBLIC).validate()


def test_opted_in_pilot_allows_empty_artifact_origin(monkeypatch):
    assert pilot(monkeypatch, PUBLIC, PUBLIC).artifact_origin == ""
    pilot(monkeypatch, PUBLIC, PUBLIC).validate()


def test_pilot_cookies_are_secure_on_https_origin(monkeypatch):
    assert pilot(monkeypatch, PUBLIC, PUBLIC).secure_cookies
    assert not pilot(monkeypatch, "http://127.0.0.1:8000").secure_cookies


def login_client(monkeypatch, settings, host):
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient
    from yont_io import auth

    monkeypatch.setattr(auth, "settings", settings)
    monkeypatch.setattr(auth, "issue", lambda *args, **kwargs: JSONResponse({"authenticated": True}))
    app = FastAPI()
    app.include_router(auth.router)
    return TestClient(app, base_url=host)


def test_pilot_login_works_on_the_opted_in_host_only(monkeypatch):
    body = {"username": "operator", "password": PASSWORD}
    hosted = pilot(monkeypatch, PUBLIC, PUBLIC)
    assert login_client(monkeypatch, hosted, PUBLIC).post("/session/login", json=body).status_code == 200
    other = login_client(monkeypatch, hosted, "https://other.example.com")
    assert other.post("/session/login", json=body).status_code == 403
    local = pilot(monkeypatch, "http://127.0.0.1:8000")
    assert login_client(monkeypatch, local, PUBLIC).post("/session/login", json=body).status_code == 403


ALT = "https://portal.yont.io"


def test_extra_origins_default_to_none_and_ignore_blanks(monkeypatch):
    assert pilot(monkeypatch, PUBLIC, PUBLIC).allowed_origins == [PUBLIC]
    blank = pilot(monkeypatch, PUBLIC, PUBLIC, EXTRA_PUBLIC_ORIGINS=" , ")
    assert blank.allowed_origins == [PUBLIC]
    dup = pilot(monkeypatch, PUBLIC, PUBLIC, EXTRA_PUBLIC_ORIGINS=PUBLIC + "/," + ALT + "/," + ALT)
    assert dup.allowed_origins == [PUBLIC, ALT]
    dup.validate()


def test_extra_origins_must_be_plain_https_origins(monkeypatch):
    for bad in ("http://portal.yont.io", "https://portal.yont.io/path", "portal.yont.io"):
        with pytest.raises(ValueError, match="EXTRA_PUBLIC_ORIGINS"):
            pilot(monkeypatch, PUBLIC, PUBLIC, EXTRA_PUBLIC_ORIGINS=bad).validate()


def test_extra_origin_cannot_be_the_artifact_origin(monkeypatch):
    with pytest.raises(ValueError, match="separate origin"):
        pilot(monkeypatch, PUBLIC, PUBLIC, EXTRA_PUBLIC_ORIGINS=ALT, ARTIFACT_ORIGIN=ALT).validate()


def test_pilot_login_works_on_every_allowed_host_only(monkeypatch):
    body = {"username": "operator", "password": PASSWORD}
    both = pilot(monkeypatch, PUBLIC, PUBLIC, EXTRA_PUBLIC_ORIGINS=ALT)
    for host in (PUBLIC, ALT):
        assert login_client(monkeypatch, both, host).post("/session/login", json=body).status_code == 200
    other = login_client(monkeypatch, both, "https://other.example.com")
    assert other.post("/session/login", json=body).status_code == 403
    # Extras never open a pilot that the primary origin did not opt into.
    no_opt_in = pilot(monkeypatch, "http://127.0.0.1:8000", EXTRA_PUBLIC_ORIGINS=ALT)
    assert login_client(monkeypatch, no_opt_in, ALT).post("/session/login", json=body).status_code == 403


def test_origin_check_accepts_both_hosts_and_rejects_others(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from yont_io import main

    both = pilot(monkeypatch, PUBLIC, PUBLIC, EXTRA_PUBLIC_ORIGINS=ALT)
    monkeypatch.setattr(main, "settings", both)
    app = FastAPI()
    app.middleware("http")(main.origins)
    app.add_api_route("/x", lambda: {"ok": True}, methods=["POST"])
    client = TestClient(app, base_url=PUBLIC)
    for origin in (PUBLIC, ALT):
        assert client.post("/x", headers={"Origin": origin}).status_code == 200
    assert client.post("/x", headers={"Origin": "https://other.example.com"}).status_code == 403


def test_dev_login_is_refused_on_https_and_public_origins(monkeypatch):
    pilot(monkeypatch, "http://127.0.0.1:8000", DEV_LOGIN="1").validate()
    for origin, opt_in in ((PUBLIC, PUBLIC), ("http://yont.io", "")):
        with pytest.raises(ValueError, match="DEV_LOGIN|loopback"):
            pilot(monkeypatch, origin, opt_in, DEV_LOGIN="1").validate()
    with pytest.raises(ValueError, match="DEV_LOGIN"):
        pilot(monkeypatch, "http://127.0.0.1:8000", DEV_LOGIN="1", EXTRA_PUBLIC_ORIGINS=PUBLIC).validate()


def test_dev_login_is_off_by_default(monkeypatch):
    assert pilot(monkeypatch, PUBLIC, PUBLIC).dev_login is False

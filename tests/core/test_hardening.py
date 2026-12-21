import psycopg
import pytest
from yont_io.auth import fingerprint
from yont_io.config import Settings, env_int, env_map, settings

SESSION = "/api/v1/session"


def session_token(client):
    return client.cookies.get(settings.cookie_name)


def age_session(token, hours, column="last_seen_at"):
    with psycopg.connect(settings.database_url) as db:
        db.execute(
            f"UPDATE sw_session SET {column}=now()-make_interval(secs => %s) WHERE token_hash=%s",
            (hours * 3600, fingerprint(token)),
        )


# Settings parsing -------------------------------------------------------------------------------------

def test_platform_maps_are_parsed_with_clear_errors(monkeypatch):
    monkeypatch.setenv("YONT_IO_PLATFORM_SITES", "")
    assert env_map("PLATFORM_SITES") == {}
    monkeypatch.setenv("YONT_IO_PLATFORM_SITES", '{"hes-a": "HES A"}')
    assert env_map("PLATFORM_SITES") == {"hes-a": "HES A"}
    for bad in ("{not json", '["hes-a"]', '{"hes-a": 3}'):
        monkeypatch.setenv("YONT_IO_PLATFORM_SITES", bad)
        with pytest.raises(ValueError, match="YONT_IO_PLATFORM_SITES"):
            env_map("PLATFORM_SITES")


def test_integer_settings_name_the_variable(monkeypatch):
    monkeypatch.setenv("YONT_IO_SESSION_IDLE_SECONDS", "soon")
    with pytest.raises(ValueError, match="YONT_IO_SESSION_IDLE_SECONDS"):
        env_int("SESSION_IDLE_SECONDS", 7200)
    monkeypatch.setenv("YONT_IO_DB_POOL_MAX", "1")
    with pytest.raises(ValueError, match="at least 2"):
        env_int("DB_POOL_MAX", 32, 2)


def test_scattered_environment_reads_live_in_the_settings(monkeypatch):
    monkeypatch.setenv("YONT_IO_FORGE_REPOSITORY", " org/one , org/two ,")
    monkeypatch.setenv("YONT_IO_MAIL_DOMAINS", "A.example,b.example")
    monkeypatch.setenv("YONT_IO_LLAMA_CODE_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("YONT_IO_WAVE_ROOT", "/w1")
    monkeypatch.setenv("YONT_IO_MONITOR_URL", "http://observer/")
    fresh = Settings()
    assert fresh.forge_repositories == ["org/one", "org/two"]
    assert fresh.mail_domains == ["a.example", "b.example"]
    assert fresh.llama_urls == {"code": "http://127.0.0.1:9"}
    assert fresh.wave_roots == ["/w1"]
    assert fresh.monitor_url == "http://observer"
    assert fresh.session_idle_seconds == 7200


def test_the_file_mail_transport_is_loopback_only():
    loopback = Settings(
        database_url="postgresql://a@db/a", journal_url="postgresql://b@db/b", instance_id="hes",
        session_secret="s" * 32, mode="pilot", mail_transport="file", public_origin="http://127.0.0.1:8000",
        pilot_public_origin="", extra_public_origins=[], artifact_origin="", platform_sites={}, platform_peers={},
        identity_url="", auth_methods=["email"], seed=True, dev_login=False,
    )
    loopback.validate()
    for change in ({"public_origin": "https://yont_io.example.com", "pilot_public_origin": "https://yont_io.example.com"},
                   {"extra_public_origins": ["https://other.example.com"]}):
        with pytest.raises(ValueError, match="file mail transport"):
            Settings(**{**loopback.__dict__, **change}).validate()
    with pytest.raises(ValueError, match="YONT_IO_MAIL_TRANSPORT"):
        Settings(**{**loopback.__dict__, "mail_transport": "carrier-pigeon"}).validate()


# Sessions (idle timeout, purge) -------------------------------------------------------------------------

def test_an_idle_session_ends_but_activity_keeps_it(installation, login):
    c = installation
    login(c, "operator")
    assert c.get(SESSION).status_code == 200
    token = session_token(c)
    age_session(token, 3)  # idle for 3 h, the default limit is 2 h
    assert c.get(SESSION).status_code == 401
    age_session(token, 1)
    assert c.get(SESSION).status_code == 200
    assert c.post(SESSION + "/presence").status_code == 204  # a heartbeat renews it
    age_session(token, 1.5)
    assert c.get(SESSION).status_code == 200


def test_the_idle_limit_is_configurable_and_zero_disables_it(installation, login, monkeypatch):
    c = installation
    login(c, "operator")
    age_session(session_token(c), 3)
    monkeypatch.setattr(settings, "session_idle_seconds", 4 * 3600)
    assert c.get(SESSION).status_code == 200
    monkeypatch.setattr(settings, "session_idle_seconds", 0)
    age_session(session_token(c), 7)
    assert c.get(SESSION).status_code == 200


def test_the_absolute_lifetime_still_applies(installation, login):
    c = installation
    login(c, "operator")
    with psycopg.connect(settings.database_url) as db:
        db.execute("UPDATE sw_session SET expires_at=now()-interval '1 minute' WHERE token_hash=%s",
                   (fingerprint(session_token(c)),))
    assert c.get(SESSION).status_code == 401


def test_signing_in_purges_expired_sessions(installation, login):
    c = installation
    login(c, "operator")
    stale = session_token(c)
    with psycopg.connect(settings.database_url) as db:
        db.execute("UPDATE sw_session SET expires_at=now()-interval '1 hour' WHERE token_hash=%s", (fingerprint(stale),))
    ok = c.post(SESSION + "/login", json={"username": "operator", "password": settings.pilot_password})
    assert ok.status_code == 200
    with psycopg.connect(settings.database_url) as db:
        left = db.execute("SELECT count(*) FROM sw_session WHERE token_hash=%s", (fingerprint(stale),)).fetchone()[0]
    assert left == 0


# Dev login and the file mail transport ---------------------------------------------------------------

def test_dev_login_follows_the_admin_domain_rule(installation, monkeypatch):
    c = installation
    monkeypatch.setattr(settings, "dev_login", True)
    monkeypatch.setattr(settings, "admin_email_domains", ["operator.example"])
    assert c.post(SESSION + "/dev", json={"email": "Ada@Operator.example"}).status_code == 200
    assert c.get(SESSION).json()["platform_admin"] is True
    for outsider in ("x@eviloperator.example", "x@operator.example.evil", "plain@example.com"):
        c.cookies.clear()
        assert c.post(SESSION + "/dev", json={"email": outsider}).status_code == 200
        assert c.get(SESSION).json()["platform_admin"] is False, outsider


def test_file_transport_records_the_code_and_signs_in(installation, monkeypatch, tmp_path):
    c = installation
    sink = tmp_path / "codes.txt"
    for name, value in dict(mail_transport="file", mail_code_file=str(sink), gmail_sender="yont_io@example.test",
                            auth_methods=["email"]).items():
        monkeypatch.setattr(settings, name, value)
    assert c.get(SESSION + "/providers").json()["methods"] == ["email"]
    assert c.post(SESSION + "/email/start", json={"email": "Ada@Example.test"}).status_code == 202
    address, code = sink.read_text().split()
    assert address == "ada@example.test" and len(code) == 6
    done = c.post(SESSION + "/email/verify", json={"email": "ada@example.test", "code": code})
    assert done.status_code == 200 and done.json()["email"] == "ada@example.test"

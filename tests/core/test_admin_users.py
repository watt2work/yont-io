import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from yont_io.auth import open_session
from yont_io.config import settings
from yont_io.db import connect
from yont_io.login import is_admin_email
from yont_io.main import app

USERS = "/api/v1/admin/users"
EVENTS = "/api/v1/admin/login-events"
GRANTS = USERS + "/platform-grants"


def rows(query, params=()):
    with psycopg.connect(settings.database_url, row_factory=dict_row) as db:
        return db.execute(query, params).fetchall()


@pytest.fixture()
def actors(installation, make_user):
    """Cookie jars for anonymous, operator, site admin (tenant `admin` role) and platform admin."""

    def client_for(subject):
        c = TestClient(app, base_url=settings.public_origin)
        if subject:
            with connect() as db:
                c.cookies.set(settings.cookie_name, open_session(db, subject))
        return c

    operator = make_user("op@example.test")
    site_admin = make_user("site@example.test", roles=("operator", "admin"))
    boss = make_user("boss@example.test", platform_admin=True)
    return {
        "anonymous": client_for(None),
        "operator": client_for(operator),
        "site_admin": client_for(site_admin),
        "platform_admin": client_for(boss),
        "subjects": {"operator": operator, "site_admin": site_admin, "platform_admin": boss},
    }


def test_domain_rule_matches_the_exact_domain_only(monkeypatch):
    monkeypatch.setattr(settings, "admin_email_domains", ["operator.example"])
    assert is_admin_email("x@operator.example") and is_admin_email(" X@Operator.example ")
    assert not is_admin_email("x@eviloperator.example")
    assert not is_admin_email("x@operator.example.evil")
    assert not is_admin_email("x@sub.operator.example")
    assert not is_admin_email("operator.example")
    monkeypatch.setattr(settings, "admin_email_domains", [])
    assert not is_admin_email("x@operator.example")


def test_email_login_computes_platform_admin_from_the_domain(methods, sign_in, monkeypatch):
    monkeypatch.setattr(settings, "admin_email_domains", ["operator.example"])
    c = methods
    assert sign_in(c, "boss@operator.example")["platform_admin"] is True
    for lookalike in ("x@eviloperator.example", "x@operator.example.evil"):
        c.cookies.clear()
        assert sign_in(c, lookalike)["platform_admin"] is False
    c.cookies.clear()
    monkeypatch.setattr(settings, "admin_email_domains", [])
    assert sign_in(c, "boss@operator.example")["platform_admin"] is False


def test_manual_flag_survives_the_domain_recomputation(methods, sign_in, make_user):
    make_user("manual@example.test", platform_admin=True)
    assert sign_in(methods, "manual@example.test")["platform_admin"] is True


ENDPOINTS = [
    ("GET", USERS, None),
    ("POST", GRANTS, {"emails": ["future@example.test"]}),
    ("GET", "/api/v1/admin/users/{operator}", None),
    ("PATCH", "/api/v1/admin/users/{operator}", {"roles": ["operator"]}),
    ("POST", "/api/v1/admin/users/{operator}/sessions/revoke", None),
    ("GET", EVENTS, None),
]


def test_grant_before_first_login_is_atomic_idempotent_and_claimable(actors, methods, sign_in, make_user):
    boss = actors["platform_admin"]
    make_user("blocked@example.test", active=False)
    assert boss.post(GRANTS, json={"emails": ["a@example.test", "blocked@example.test"]}).status_code == 409
    assert not rows("SELECT subject FROM sw_user WHERE email='a@example.test'")
    for invalid in ([], ["bad"], ["*@example.test"], ["a@example.test,b@example.test"]):
        assert boss.post(GRANTS, json={"emails": invalid}).status_code == 422

    batch = {"emails": [" Future@Example.test ", "op@example.test", "future@example.test"]}
    for _ in range(2):
        response = boss.post(GRANTS, json=batch)
        assert response.status_code == 200, response.text
        assert response.json() == {"count": 2}
    pending = boss.get(USERS, params={"q": "future@example.test"}).json()["items"][0]
    assert pending["platform_admin"] and pending["last_login_at"] is None and pending["methods"] == []
    assert pending["sites"] == ["hes-a"]
    assert not rows("SELECT subject FROM sw_session WHERE subject=%s", (pending["subject"],))
    granted = rows("SELECT subject,detail FROM sw_audit WHERE module='admin_users' AND action='platform_grant'")
    assert len(granted) == 2 and all(row["subject"] == actors["subjects"]["platform_admin"] for row in granted)
    assert {row["detail"]["target"] for row in granted} == {pending["subject"], actors["subjects"]["operator"]}
    me = sign_in(methods, "future@example.test")
    assert me["subject"] == pending["subject"] and me["platform_admin"] and "admin" in me["roles"]
    assert methods.get(USERS).status_code == 200


def test_pending_grant_can_be_revoked_and_cannot_replace_the_last_admin(actors, methods, sign_in):
    boss = actors["platform_admin"]
    assert boss.post(GRANTS, json={"emails": ["future@example.test"]}).status_code == 200
    assert boss.patch(f"{USERS}/{actors['subjects']['platform_admin']}", json={"platform_admin": False}).status_code == 409
    subject = boss.get(USERS, params={"q": "future@example.test"}).json()["items"][0]["subject"]
    assert boss.patch(f"{USERS}/{subject}", json={"platform_admin": False}).status_code == 200
    assert sign_in(methods, "future@example.test")["platform_admin"] is False


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_authorization_matrix(actors, method, path, body):
    path = path.format(**actors["subjects"])
    expected = {"anonymous": 401, "operator": 403, "site_admin": 403, "platform_admin": 200}
    for who, status in expected.items():
        r = actors[who].request(method, path, json=body)
        assert r.status_code == status, (who, r.text)


def test_session_reports_email_and_platform_admin(actors):
    me = actors["platform_admin"].get("/api/v1/session").json()
    assert me["email"] == "boss@example.test" and me["platform_admin"] is True
    assert actors["operator"].get("/api/v1/session").json()["platform_admin"] is False


def test_list_paginates_searches_and_filters(actors, make_user):
    boss = actors["platform_admin"]
    for n in range(7):
        make_user(f"bulk{n}@example.test")
    make_user("gone@example.test", active=False)
    page = boss.get(USERS, params={"size": 5, "page": 1}).json()
    assert page["total"] == 11 and len(page["items"]) == 5
    second = boss.get(USERS, params={"size": 5, "page": 3}).json()
    assert len(second["items"]) == 1
    seen = {u["subject"] for p in (1, 2, 3) for u in boss.get(USERS, params={"size": 5, "page": p}).json()["items"]}
    assert len(seen) == 11
    assert [u["email"] for u in boss.get(USERS, params={"q": "bulk3"}).json()["items"]] == ["bulk3@example.test"]
    off = boss.get(USERS, params={"status": "disabled"}).json()
    assert off["total"] == 1 and off["items"][0]["status"] == "disabled"
    assert boss.get(USERS, params={"method": "google"}).json()["total"] == 0
    assert boss.get(USERS, params={"size": 0}).status_code == 422
    user = boss.get(USERS, params={"q": "bulk1"}).json()["items"][0]
    assert set(user) == {"subject", "email", "display_name", "roles", "sites", "status", "platform_admin",
                         "methods", "created_at", "last_login_at", "online"}


def test_detail_shows_identities_sessions_and_events(methods, sign_in, make_user):
    boss_subject = make_user("boss@example.test", platform_admin=True)
    sign_in(methods, "ada@example.test")
    ada = rows("SELECT subject FROM sw_user WHERE email='ada@example.test'")[0]["subject"]
    methods.cookies.clear()
    sign_in(methods, "boss@example.test")
    detail = methods.get(f"{USERS}/{ada}").json()
    assert detail["user"]["email"] == "ada@example.test" and detail["user"]["methods"] == ["email"]
    assert [i["provider"] for i in detail["identities"]] == ["email"]
    assert detail["sessions"][0]["method"] == "email" and len(detail["sessions"][0]["id"]) == 12
    assert {"login_code_sent", "login_success"} <= {e["action"] for e in detail["events"]}
    assert methods.get(f"{USERS}/u:nobody").status_code == 404
    assert boss_subject


def test_patch_changes_roles_sites_and_status_and_is_audited(actors, installation):
    boss, target = actors["platform_admin"], actors["subjects"]["operator"]
    r = boss.patch(f"{USERS}/{target}", json={"roles": ["operator", "author"], "sites": ["hes-a"]})
    assert r.status_code == 200 and r.json()["roles"] == ["author", "operator"]
    assert boss.patch(f"{USERS}/{target}", json={"roles": ["root"]}).status_code == 422
    assert boss.patch(f"{USERS}/{target}", json={"sites": ["nowhere"]}).status_code == 422
    assert boss.patch(f"{USERS}/{target}", json={"status": "disabled"}).json()["status"] == "disabled"
    assert actors["operator"].get("/api/v1/session").status_code == 401  # sessions end with the account
    assert boss.patch(f"{USERS}/{target}", json={"status": "active"}).json()["status"] == "active"
    made = boss.patch(f"{USERS}/{target}", json={"platform_admin": True}).json()
    assert made["platform_admin"] is True
    recorded = {r["action"] for r in rows("SELECT action FROM sw_audit WHERE module IN ('auth','admin_users')")}
    assert {"user_disabled", "user_enabled", "update"} <= recorded


def test_the_last_platform_admin_cannot_go_and_nobody_disables_themselves(actors):
    boss, me = actors["platform_admin"], actors["subjects"]["platform_admin"]
    assert boss.patch(f"{USERS}/{me}", json={"status": "disabled"}).status_code == 409
    assert boss.patch(f"{USERS}/{me}", json={"platform_admin": False}).status_code == 409
    assert boss.get(f"{USERS}/{me}").json()["user"]["platform_admin"] is True
    other = actors["subjects"]["operator"]
    assert boss.patch(f"{USERS}/{other}", json={"platform_admin": True}).status_code == 200
    assert boss.patch(f"{USERS}/{me}", json={"platform_admin": False}).status_code == 200


def test_revoke_ends_every_session(actors):
    boss, target = actors["platform_admin"], actors["subjects"]["operator"]
    assert actors["operator"].get("/api/v1/session").status_code == 200
    assert boss.post(f"{USERS}/{target}/sessions/revoke").json() == {"revoked": 1}
    assert actors["operator"].get("/api/v1/session").status_code == 401
    assert boss.post(f"{USERS}/{target}/sessions/revoke").json() == {"revoked": 0}
    assert boss.post(f"{USERS}/u:nobody/sessions/revoke").status_code == 404
    assert "sessions_revoked" in {r["action"] for r in rows("SELECT action FROM sw_audit")}


def test_login_events_list_the_auth_trail(methods, sign_in, make_user):
    make_user("boss@example.test", platform_admin=True)
    sign_in(methods, "ada@example.test")
    methods.cookies.clear()
    sign_in(methods, "boss@example.test")
    body = methods.get(EVENTS, params={"size": 3}).json()
    assert body["total"] >= 5 and len(body["items"]) == 3
    newest = body["items"][0]
    assert set(newest) == {"at", "subject", "email", "action", "method", "ip"}
    assert (newest["action"], newest["email"], newest["method"]) == ("login_success", "boss@example.test", "email")
    everything = methods.get(EVENTS, params={"size": 100}).json()["items"]
    assert {"login_code_sent", "login_success", "user_created"} <= {e["action"] for e in everything}
    assert methods.get(EVENTS, params={"page": 0}).status_code == 422


def test_platform_admin_gets_facility_admin_without_the_stored_role(actors):
    directory, session = "/api/v1/admin/access/directory", "/api/v1/session"
    boss, operator = actors["platform_admin"], actors["operator"]
    subject = actors["subjects"]["platform_admin"]
    assert operator.get(directory).status_code == 403
    assert "admin" not in operator.get(session).json()["roles"]
    assert boss.get(directory).status_code == 200
    assert "admin" in boss.get(session).json()["roles"]
    assert rows("SELECT roles FROM sw_user WHERE subject=%s", (subject,))[0]["roles"] == ["operator"]
    with connect() as db:
        db.execute("UPDATE sw_user SET platform_admin=false WHERE subject=%s", (subject,))
    assert boss.get(directory).status_code == 403
    assert "admin" not in boss.get(session).json()["roles"]


def test_platform_admin_can_adjust_one_accounts_ai_quota_without_resetting_usage(actors, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_quota", 2)
    boss = actors["platform_admin"]
    operator = actors["operator"]
    subject = actors["subjects"]["operator"]
    target = f"{USERS}/{subject}"
    path = "/api/v1/ai/search"
    payload = {"site_id": "hes-a", "equipment_id": "generator-1", "query": "bearing"}
    assert boss.get(target).json()["user"]["ai_daily_quota"] is None
    assert boss.get(target).json()["user"]["default_ai_daily_quota"] == 2
    for who, code in (("anonymous", 401), ("operator", 403), ("site_admin", 403)):
        assert actors[who].patch(target, json={"ai_daily_quota": 4}).status_code == code
    for value in (0, 1001, True, "4", 2.5):
        assert boss.patch(target, json={"ai_daily_quota": value}).status_code == 422
    # The isolated fixture has no embedding service; count accepted requests at the quota gate.
    for _ in range(2):
        assert operator.post(path, json=payload).status_code != 429
    limited = operator.post(path, json=payload)
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    assert boss.patch(target, json={"ai_daily_quota": 3}).json()["ai_daily_quota"] == 3
    assert operator.post(path, json=payload).status_code != 429
    assert operator.post(path, json=payload).status_code == 429
    other = f"{USERS}/{actors['subjects']['site_admin']}"
    assert boss.get(other).json()["user"]["ai_daily_quota"] is None
    with connect() as db:
        db.execute("DELETE FROM sw_rate_hit WHERE bucket='ai' AND key=%s", (subject,))
        db.execute(
            "INSERT INTO sw_rate_hit(bucket,key,at) SELECT 'ai',%s,now()-make_interval(hours=>n) "
            "FROM generate_series(21,23) AS n", (subject,),
        )
    assert boss.patch(target, json={"ai_daily_quota": None}).json()["ai_daily_quota"] is None
    limited = operator.post(path, json=payload)
    # Two requests must age out: one after an hour and the next after two hours.
    assert limited.status_code == 429 and 7100 < int(limited.headers["Retry-After"]) <= 7200
    assert len(rows("SELECT at FROM sw_rate_hit WHERE bucket='ai' AND key=%s", (subject,))) == 3
    changes = rows(
        "SELECT detail FROM sw_audit WHERE module='admin_users' AND action='update' ORDER BY id"
    )
    assert [row["detail"]["changes"]["ai_daily_quota"] for row in changes] == [3, None]

import logging
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from yont_io import login
from yont_io.config import settings
from yont_io.main import app
from yont_io.ratelimit import network

START = "/api/v1/session/email/start"
VERIFY = "/api/v1/session/email/verify"
GENERIC = "Kod geçersiz veya süresi doldu."


def rows(query, params=()):
    with psycopg.connect(settings.database_url, row_factory=dict_row) as db:
        return db.execute(query, params).fetchall()


def execute(query, params=()):
    with psycopg.connect(settings.database_url) as db:
        db.execute(query, params)


def actions():
    return [r["action"] for r in rows("SELECT action FROM sw_audit WHERE module='auth' ORDER BY id")]


def test_providers_list_only_usable_methods(installation, monkeypatch):
    c = installation
    assert c.get("/api/v1/session/providers").json()["methods"] == []
    monkeypatch.setattr(settings, "auth_methods", ["email", "google"])
    # Email needs a sender and credentials, Google needs a client: neither is configured yet.
    assert c.get("/api/v1/session/providers").json()["methods"] == []
    monkeypatch.setattr(settings, "gmail_sender", "yont_io@example.test")
    monkeypatch.setattr(settings, "mail_transport", "smtp")
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    assert c.get("/api/v1/session/providers").json()["methods"] == ["email"]
    monkeypatch.setattr(settings, "google_client_id", "id.apps.example")
    monkeypatch.setattr(settings, "google_client_secret", "s")
    body = c.get("/api/v1/session/providers").json()
    assert body["methods"] == ["email", "google"]
    assert body["synthetic"] is True  # the seed is on in the test installation


def test_endpoints_are_absent_while_email_is_not_enabled(installation):
    c = installation
    assert c.post(START, json={"email": "a@example.test"}).status_code == 404
    assert c.post(VERIFY, json={"email": "a@example.test", "code": "123456"}).status_code == 404


def test_start_answers_alike_for_unknown_known_and_disabled_accounts(methods, mailbox, make_user):
    c = methods
    make_user("known@example.test")
    make_user("off@example.test", active=False)
    answers = [c.post(START, json={"email": a}) for a in ("new@example.test", "KNOWN@example.test", "off@example.test")]
    assert {r.status_code for r in answers} == {202}
    assert {r.text for r in answers} == {answers[0].text}
    assert answers[0].json() == {"status": "sent", "resend_after": 60}
    assert all(login.flow_cookie() in r.headers["set-cookie"] for r in answers)
    assert len(mailbox.to("new@example.test")) == 1 and len(mailbox.to("known@example.test")) == 1
    assert mailbox.to("off@example.test") == []
    assert c.post(START, json={"email": "not-an-email"}).status_code == 422


def test_mail_is_short_bilingual_and_shows_the_code(methods, mailbox):
    methods.post(START, json={"email": "a@example.test"})
    message = mailbox.to("a@example.test")[0]
    code = mailbox.code("a@example.test")
    text = message.get_content()
    assert code in message["Subject"] and "10 dakika" in text and "10 minutes" in text
    assert message["From"] == "yont_io@example.test" and "http" not in text


def test_correct_code_creates_the_user_and_opens_a_session(methods, sign_in):
    c = methods
    body = sign_in(c, "Ada@Example.test")
    assert c.cookies.get(settings.cookie_name)
    assert body == c.get("/api/v1/session").json()
    assert body["subject"].startswith("u:") and body["email"] == "ada@example.test"
    assert body["roles"] == ["operator"] and body["sites"] == ["hes-a"] and body["platform_admin"] is False
    user = rows("SELECT * FROM sw_user WHERE email='ada@example.test'")[0]
    assert user["status"] == "active" and user["last_login_at"] and user["created_at"]
    session = rows("SELECT * FROM sw_session WHERE subject=%s", (user["subject"],))[0]
    assert session["method"] == "email" and session["ip"] and session["created_at"]
    identity = rows("SELECT * FROM auth_identity WHERE user_subject=%s", (user["subject"],))[0]
    assert (identity["provider"], identity["provider_subject"]) == ("email", "ada@example.test")
    # A second sign-in with another letter case reaches the very same account.
    c.cookies.clear()
    assert sign_in(c, "ADA@example.test")["subject"] == user["subject"]
    assert rows("SELECT count(*) AS n FROM sw_user WHERE email='ada@example.test'")[0]["n"] == 1


def test_wrong_code_five_times_burns_the_code(methods, mailbox):
    c = methods
    c.post(START, json={"email": "a@example.test"})
    good = mailbox.code("a@example.test")
    wrong = other_than(good)
    for _ in range(5):
        r = c.post(VERIFY, json={"email": "a@example.test", "code": wrong})
        assert (r.status_code, r.json()["detail"]) == (400, GENERIC)
    burned = c.post(VERIFY, json={"email": "a@example.test", "code": good})
    assert (burned.status_code, burned.json()["detail"]) == (400, GENERIC)
    assert c.get("/api/v1/session").status_code == 401


def test_codes_expire_work_once_and_a_new_code_replaces_the_old(methods, mailbox):
    c = methods
    c.post(START, json={"email": "a@example.test"})
    first = mailbox.code("a@example.test")
    c.post(START, json={"email": "a@example.test"})
    second = mailbox.code("a@example.test")
    if first != second:
        assert c.post(VERIFY, json={"email": "a@example.test", "code": first}).status_code == 400
    execute("UPDATE sw_login_code SET expires_at=now()-interval '1 second'")
    assert c.post(VERIFY, json={"email": "a@example.test", "code": second}).status_code == 400
    c.post(START, json={"email": "a@example.test"})
    fresh = mailbox.code("a@example.test")
    assert c.post(VERIFY, json={"email": "a@example.test", "code": fresh}).status_code == 200
    c.cookies.clear()
    assert c.post(VERIFY, json={"email": "a@example.test", "code": fresh}).status_code == 400


def test_the_code_is_only_stored_as_an_hmac(methods, mailbox):
    methods.post(START, json={"email": "a@example.test"})
    code = mailbox.code("a@example.test")
    assert len(code) == 8
    stored = rows("SELECT * FROM sw_login_code")[0]
    assert code not in stored["code_hmac"] and len(stored["code_hmac"]) == 64
    assert "a@example.test" not in stored["email_hash"] and stored["ip"]


def test_rate_limits_answer_429(methods):
    c = methods
    for _ in range(5):
        assert c.post(START, json={"email": "a@example.test"}).status_code == 202
    limited = c.post(START, json={"email": "a@example.test"})
    assert limited.status_code == 429
    assert isinstance(limited.json()["retry_after"], int) and limited.json()["detail"]
    assert limited.headers["retry-after"] == str(limited.json()["retry_after"])
    # An unknown address is limited the same way, so the limit leaks nothing.
    for _ in range(5):
        c.post(START, json={"email": "ghost@example.test"})
    assert c.post(START, json={"email": "ghost@example.test"}).status_code == 429


def test_twenty_codes_a_day_per_address(methods):
    c = methods
    assert c.post(START, json={"email": "a@example.test"}).status_code == 202
    execute("INSERT INTO sw_rate_hit(bucket,key,at) SELECT 'email-day', key, now()-interval '2 hours' "
            "FROM sw_rate_hit, generate_series(1,19) WHERE bucket='email-day'")
    assert c.post(START, json={"email": "a@example.test"}).status_code == 429


@pytest.fixture()
def browser(methods, monkeypatch):
    """`browser("192.0.2.1")`: a separate browser on that network."""
    monkeypatch.setattr(settings, "trust_cf_ip", True)
    return lambda ip: TestClient(app, base_url=settings.public_origin, headers={"CF-Connecting-IP": ip})


def other_than(code):
    return "0" * 8 if code != "0" * 8 else "1" * 8


def test_sign_in_limits_are_scoped_per_client(browser, mailbox, make_user):
    make_user("a@example.test")
    first, second = browser("192.0.2.1"), browser("192.0.2.2")
    assert first.post(START, json={"email": "a@example.test"}).status_code == 202
    code = mailbox.code("a@example.test")
    answers = [second.post(START, json={"email": "a@example.test"}).status_code for _ in range(6)]
    assert answers == [202] * 5 + [429]
    for _ in range(6):
        assert second.post(VERIFY, json={"email": "a@example.test", "code": other_than(code)}).status_code == 400
    # The first client keeps its own code and its own allowance.
    assert first.post(VERIFY, json={"email": "a@example.test", "code": code}).status_code == 200
    assert first.post(START, json={"email": "a@example.test"}).status_code == 202


def test_a_code_belongs_to_the_browser_that_asked_for_it(browser, mailbox):
    first, second = browser("192.0.2.1"), browser("192.0.2.1")
    first.post(START, json={"email": "a@example.test"})
    code = mailbox.code("a@example.test")
    assert second.post(VERIFY, json={"email": "a@example.test", "code": code}).status_code == 400
    # The same browser may change networks between the two steps.
    first.headers["CF-Connecting-IP"] = "2001:db8::7"
    assert first.post(VERIFY, json={"email": "a@example.test", "code": code}).status_code == 200


def test_one_client_has_twenty_tries_a_day_per_address(browser):
    c = browser("192.0.2.1")
    for _ in range(20):
        assert c.post(VERIFY, json={"email": "a@example.test", "code": "000000"}).status_code == 400
    assert c.post(VERIFY, json={"email": "a@example.test", "code": "000000"}).status_code == 429
    assert c.post(VERIFY, json={"email": "b@example.test", "code": "000000"}).status_code == 400


def test_an_address_has_a_daily_total_of_codes_across_clients(browser, monkeypatch):
    monkeypatch.setattr("yont_io.login.CLIENT_DAILY", 2)
    monkeypatch.setattr("yont_io.login.ADDRESS_DAILY", 3)
    a = {"email": "a@example.test"}
    # Requests beyond a client's own allowance do not use up the total.
    assert [browser("192.0.2.1").post(START, json=a).status_code for _ in range(4)] == [202, 202, 429, 429]
    assert browser("192.0.2.2").post(START, json=a).status_code == 202
    assert browser("192.0.2.3").post(START, json=a).status_code == 429
    assert browser("192.0.2.3").post(START, json={"email": "b@example.test"}).status_code == 202


def test_tries_count_for_their_own_client_only(browser, mailbox, monkeypatch):
    monkeypatch.setattr("yont_io.login.CLIENT_DAILY", 2)
    monkeypatch.setattr("yont_io.login.ADDRESS_DAILY", 3)
    first = browser("192.0.2.1")
    first.post(START, json={"email": "a@example.test"})
    code = mailbox.code("a@example.test")
    for ip in ("192.0.2.2", "192.0.2.3"):
        tries = [browser(ip).post(VERIFY, json={"email": "a@example.test", "code": "0"}).status_code for _ in range(3)]
        assert tries == [400, 400, 429]
    assert first.post(VERIFY, json={"email": "a@example.test", "code": code}).status_code == 200


def test_addresses_are_plain_and_their_keys_are_unambiguous(methods):
    for address in ("v@example.test:a", "v:a@example.test", "v@example.test.", "v@example.test\x00", "v\n@example.test",
                    "a,v@example.test", "<v@example.test>", "v@-example.test", "v@example"):
        assert methods.post(START, json={"email": address}).status_code == 422, address
        assert methods.post(VERIFY, json={"email": address, "code": "1"}).status_code == 422, address
    assert methods.post(START, json={"email": "First.o'Last+tag@sub.example-1.test"}).status_code == 202
    for key in (login.flow_key, login.code_hmac):
        assert key("v@example.test", "x:g") != key("v@example.test:x", "g")


def test_new_addresses_of_an_administrator_domain_share_a_daily_ceiling(methods, mailbox, make_user, monkeypatch):
    monkeypatch.setattr(settings, "admin_email_domains", ["operator.example"])
    monkeypatch.setattr("yont_io.login.ADMIN_NEW_DAILY", 2, raising=False)
    make_user("member@operator.example")
    names = [n + "@operator.example" for n in ("one", "two", "three", "member")] + ["guest@example.test"]
    answers = [methods.post(START, json={"email": name}) for name in names]
    assert {(r.status_code, r.text) for r in answers} == {(202, answers[0].text)}
    assert [len(mailbox.to(name)) for name in names] == [1, 1, 0, 1, 1]


def test_the_code_cookie_is_checked_and_bound_to_the_host(methods, monkeypatch):
    name = login.flow_cookie()
    planted = methods.post(START, json={"email": "a@example.test"}, headers={"Cookie": name + "=planted"})
    assert "planted" not in planted.headers["set-cookie"]
    monkeypatch.setattr(settings, "public_origin", "https://yont-io.example.test")
    cookie = methods.post(START, json={"email": "a@example.test"}).headers["set-cookie"]
    assert cookie.startswith("__Host-" + name + "=") and "Path=/;" in cookie and "Secure" in cookie
    assert "HttpOnly" in cookie and "domain" not in cookie.lower()


def test_old_codes_are_removed(methods):
    methods.post(START, json={"email": "a@example.test"})
    execute("UPDATE sw_login_code SET created_at=now()-interval '3 days'")
    methods.post(START, json={"email": "b@example.test"})
    assert rows("SELECT count(*) AS n FROM sw_login_code")[0]["n"] == 1


def test_thirty_requests_an_hour_per_address_of_the_client(methods):
    c = methods
    for n in range(30):
        assert c.post(START, json={"email": f"u{n}@example.test"}).status_code == 202
    assert c.post(START, json={"email": "late@example.test"}).status_code == 429
    assert c.post(VERIFY, json={"email": "late@example.test", "code": "123456"}).status_code == 429


def test_new_addresses_share_a_ceiling_that_accounts_do_not(methods, mailbox, make_user, monkeypatch):
    monkeypatch.setattr("yont_io.login.NEW_ADDRESS_HOURLY", 2)
    make_user("member@example.test")
    for name in ("one", "two", "three", "member"):
        answer = methods.post("/api/v1/session/email/start", json={"email": name + "@example.test"})
        assert (answer.status_code, answer.json()["status"]) == (202, "sent")
    assert [len(mailbox.to(name + "@example.test")) for name in ("one", "two", "three", "member")] == [1, 1, 0, 1]


def test_one_ipv6_network_is_one_caller():
    assert network("2001:db8:1:2:3::4") == network("2001:db8:1:2:ffff::1") != network("2001:db8:1:3::1")
    assert network("192.0.2.7") == "192.0.2.7" and network("unknown") == "unknown"
    assert network("::ffff:192.0.2.7") == "192.0.2.7" != network("::ffff:192.0.2.8")


def test_the_client_ip_comes_from_cloudflare_only_when_trusted(methods, monkeypatch):
    c = methods
    spoof = lambda ip: {"CF-Connecting-IP": ip}  # noqa: E731
    for n in range(30):  # untrusted: the header is ignored, every request is the same client
        c.post(START, json={"email": f"u{n}@example.test"}, headers=spoof(f"203.0.113.{n}"))
    assert c.post(START, json={"email": "x@example.test"}, headers=spoof("198.51.100.9")).status_code == 429
    execute("DELETE FROM sw_rate_hit")
    monkeypatch.setattr(settings, "trust_cf_ip", True)
    for n in range(30):
        assert c.post(START, json={"email": f"u{n}@example.test"}, headers=spoof("203.0.113.7")).status_code == 202
    assert c.post(START, json={"email": "x@example.test"}, headers=spoof("203.0.113.7")).status_code == 429
    assert c.post(START, json={"email": "x@example.test"}, headers=spoof("203.0.113.8")).status_code == 202
    assert rows("SELECT ip FROM sw_login_code ORDER BY id DESC LIMIT 1")[0]["ip"] == "203.0.113.8"


def test_disabled_account_gets_no_session_even_with_a_valid_code(methods, mailbox, make_user):
    c = methods
    subject = make_user("a@example.test")
    c.post(START, json={"email": "a@example.test"})
    code = mailbox.code("a@example.test")
    execute("UPDATE sw_user SET active=false WHERE subject=%s", (subject,))
    r = c.post(VERIFY, json={"email": "a@example.test", "code": code})
    assert (r.status_code, r.json()["detail"]) == (400, GENERIC)
    assert c.get("/api/v1/session").status_code == 401


def test_audit_events_cover_the_flow(methods, mailbox):
    c = methods
    c.post(START, json={"email": "a@example.test"})
    c.post(VERIFY, json={"email": "a@example.test", "code": "x"})
    c.post(VERIFY, json={"email": "a@example.test", "code": mailbox.code("a@example.test")})
    assert actions() == ["login_code_sent", "login_failed", "user_created", "login_success"]
    event = rows("SELECT * FROM sw_audit WHERE action='login_success'")[0]
    assert event["detail"]["email"] == "a@example.test" and event["detail"]["method"] == "email"


def test_no_code_reaches_a_log_or_the_audit_trail(methods, mailbox, caplog):
    caplog.set_level(logging.DEBUG)
    c = methods
    c.post(START, json={"email": "a@example.test"})
    code = mailbox.code("a@example.test")
    c.post(VERIFY, json={"email": "a@example.test", "code": code})
    assert code not in caplog.text
    assert code not in str(rows("SELECT detail FROM sw_audit"))


def test_a_failed_delivery_is_logged_without_the_code(methods, monkeypatch, caplog):
    monkeypatch.setattr(settings, "smtp_port", 1)  # nothing listens there
    caplog.set_level(logging.DEBUG)
    r = methods.post(START, json={"email": "a@example.test"})
    assert r.status_code == 202  # the answer never reveals delivery problems
    assert "login mail not delivered" in caplog.text
    code = rows("SELECT code_hmac FROM sw_login_code")[0]["code_hmac"]
    assert code not in caplog.text


def test_two_simultaneous_verifications_open_one_session_only(methods, mailbox):
    c = methods
    c.post(START, json={"email": "a@example.test"})
    code = mailbox.code("a@example.test")

    def verify(_):
        return c.post(VERIFY, json={"email": "a@example.test", "code": code}).status_code

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(verify, range(2)))
    assert results == [200, 400]
    assert rows("SELECT count(*) AS n FROM sw_session")[0]["n"] == 1

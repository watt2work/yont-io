import pytest
from yont_io import mailer
from yont_io.config import settings

DEMO = "/api/v1/santralpilot/demo-requests"
TEAM = "hello@operator.example"


@pytest.fixture(autouse=True)
def configured_demo_inbox(monkeypatch):
    monkeypatch.setattr(settings, "demo_recipient", TEAM)


def test_self_hosted_demo_never_relays_to_an_implicit_recipient(methods, mailbox, monkeypatch):
    monkeypatch.setattr(settings, "demo_recipient", "")
    assert methods.post(DEMO, json={"email": "visitor@example.test", "language": "tr"}).status_code == 503
    assert not mailbox.to(TEAM)


def test_a_visitor_can_request_a_demo_without_trial_access(methods, mailbox):
    response = methods.post(DEMO, json={"email": "Visitor@Example.test", "language": "tr"})
    assert response.status_code == 200
    assert response.json() == {"status": "sent"}
    mail, = mailbox.to(TEAM)
    assert mail["Reply-To"] == "visitor@example.test"
    assert "SantralPilot AI" in mail["Subject"] and "Türkçe" in mail.get_content()
    assert mailbox.to("visitor@example.test") == []
    assert methods.get("/api/v1/santralpilot").status_code == 401


def test_c01_followup_preserves_case_without_granting_trial_access(methods, mailbox):
    response = methods.post(DEMO, json={"email": "plant@example.test", "language": "en", "case_code": "C01"})
    assert response.status_code == 200
    assert "C01 hydropower bearing pad" in mailbox.to(TEAM)[0].get_content()
    assert methods.post("/api/v1/santralpilot/runs", json={"kind": "trial"}).status_code == 401


def test_demo_delivery_failure_is_visible_and_can_be_retried(methods, monkeypatch, mailbox):
    def unavailable(_):
        raise mailer.MailError("unavailable")

    payload = {"email": "visitor@example.test", "language": "en"}
    with monkeypatch.context() as patch:
        patch.setattr(mailer, "send", unavailable)
        assert methods.post(DEMO, json=payload).status_code == 503
    assert not mailbox.to(TEAM)
    assert methods.post(DEMO, json=payload).status_code == 200
    assert "English" in mailbox.to(TEAM)[0].get_content()


@pytest.mark.parametrize("address", ["one@example.test,two@example.test", "a@example.test\r\nBcc: b@example.test"])
def test_demo_accepts_one_reply_address_and_a_fixed_recipient(methods, mailbox, address):
    assert methods.post(DEMO, json={"email": address, "language": "en"}).status_code == 422
    assert methods.post(DEMO, json={"email": "a@example.test", "to": "other@example.test"}).status_code == 422
    assert not mailbox.to(TEAM)


def test_demo_is_rate_limited_and_absent_on_facility_workers(methods, mailbox, monkeypatch):
    payload = {"email": "demo@example.test", "language": "tr"}
    for _ in range(3):
        assert methods.post(DEMO, json=payload).status_code == 200
    limited = methods.post(DEMO, json=payload)
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    assert len(mailbox.to(TEAM)) == 1
    monkeypatch.setattr(settings, "identity_url", "https://portal.example.test")
    assert methods.post(DEMO, json=payload).status_code == 404

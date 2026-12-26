import base64
import email
import email.policy
import json

import httpx
import pytest
from yont_io import mailer
from yont_io.config import settings

SECRET = "refresh-secret-value-123456"


@pytest.fixture()
def gmail(monkeypatch):
    """Gmail API transport with a recording fake of Google's token and send endpoints."""
    state = {"token_calls": 0, "sent": [], "send_status": [200], "expires_in": 3600}

    def handler(request):
        if request.url.host == "oauth2.example.test":
            state["token_calls"] += 1
            form = dict(p.split("=", 1) for p in request.content.decode().split("&"))
            assert form["grant_type"] == "refresh_token" and form["refresh_token"] == SECRET
            return httpx.Response(200, json={"access_token": f"at-{state['token_calls']}",
                                             "expires_in": state["expires_in"]})
        assert str(request.url) == mailer.SEND_URL
        status = state["send_status"].pop(0) if len(state["send_status"]) > 1 else state["send_status"][0]
        if status == 200:
            state["sent"].append((request.headers["authorization"], json.loads(request.content)["raw"]))
        return httpx.Response(status, json={"id": "m1"})

    credentials = {"refresh_token": SECRET, "client_id": "cid", "client_secret": "csecret",
                   "token_uri": "https://oauth2.example.test/token"}
    monkeypatch.setattr(mailer, "transport", httpx.MockTransport(handler))
    monkeypatch.setitem(mailer._token, "key", None)
    monkeypatch.setattr(settings, "mail_transport", "gmail_api")
    monkeypatch.setattr(settings, "gmail_sender", "hello@example.test")
    monkeypatch.setattr(settings, "google_mail_credentials_b64",
                        base64.b64encode(json.dumps(credentials).encode()).decode())
    return state


def test_gmail_api_posts_the_raw_message_with_a_bearer_token(gmail):
    mailer.send(mailer.login_code_message("ada@example.test", "12345678"))
    (authorization, raw), = gmail["sent"]
    assert authorization == "Bearer at-1"
    message = email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=email.policy.default)
    assert message["To"] == "ada@example.test" and message["From"] == "hello@example.test"
    assert "12345678" in message.get_content()


def test_the_access_token_is_cached_until_it_expires(gmail):
    for _ in range(2):
        mailer.send(mailer.login_code_message("a@example.test", "111111"))
    assert gmail["token_calls"] == 1
    mailer._token["expires"] = 0  # the cached token has run out
    mailer.send(mailer.login_code_message("a@example.test", "222222"))
    assert gmail["token_calls"] == 2 and gmail["sent"][-1][0] == "Bearer at-2"


def test_an_early_expired_token_is_refreshed_once(gmail):
    gmail["send_status"] = [401, 200]
    mailer.send(mailer.login_code_message("a@example.test", "111111"))
    assert gmail["token_calls"] == 2 and gmail["sent"][-1][0] == "Bearer at-2"


def test_failures_raise_without_leaking_secrets(gmail, monkeypatch):
    gmail["send_status"] = [500]
    with pytest.raises(mailer.MailError) as error:
        mailer.send(mailer.login_code_message("a@example.test", "12345678"))
    assert "500" in str(error.value) and SECRET not in str(error.value) and "12345678" not in str(error.value)
    monkeypatch.setattr(settings, "google_mail_credentials_b64", "not base64 !!")
    with pytest.raises(mailer.MailError):
        mailer.send(mailer.login_code_message("a@example.test", "12345678"))


def test_smtp_transport_delivers_to_the_mailbox(mailbox):
    mailer.send(mailer.login_code_message("ada@example.test", "87654321"))
    assert mailbox.code("ada@example.test") == "87654321"

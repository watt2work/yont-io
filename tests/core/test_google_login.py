import psycopg
import pytest
from psycopg.rows import dict_row
from yont_io import login
from yont_io.config import settings

CALLBACK = "/api/v1/session/google/callback"


class FakeGoogle:
    """Stands in for the authlib client: it skips the network but not our own claim checks."""

    def __init__(self):
        self.claims = {}
        self.redirects = []
        self.error = None

    async def authorize_redirect(self, request, redirect_uri):
        from starlette.responses import RedirectResponse

        self.redirects.append(redirect_uri)
        return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?state=x", status_code=302)

    async def authorize_access_token(self, request):
        if self.error:
            raise self.error
        return {"userinfo": self.claims}


@pytest.fixture()
def google(installation, monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(login, "google_client", lambda: fake)
    monkeypatch.setattr(settings, "auth_methods", ["google"])
    monkeypatch.setattr(settings, "google_client_id", "client.apps.example")
    monkeypatch.setattr(settings, "google_client_secret", "shh")
    installation.follow_redirects = False
    # The OAuth state cookie is Secure (the production profile), so the client must look like https.
    installation.base_url = "https://127.0.0.1:8000"
    return fake


def claims(**extra):
    return {"iss": "https://accounts.google.com", "sub": "g-1", "email": "Ada@Example.test",
            "email_verified": True, "name": "Ada", **extra}


def rows(query, params=()):
    with psycopg.connect(settings.database_url, row_factory=dict_row) as db:
        return db.execute(query, params).fetchall()


def test_google_is_absent_unless_enabled(installation):
    assert installation.get("/api/v1/session/google").status_code == 404
    assert installation.get(CALLBACK).status_code == 404


def test_the_callback_follows_the_host_of_the_request(google, installation, monkeypatch):
    monkeypatch.setattr(settings, "extra_public_origins", ["https://other.example.test"])
    installation.get("/api/v1/session/google", headers={"Host": "other.example.test"})
    installation.get("/api/v1/session/google", headers={"Host": "unknown.example.test"})
    assert google.redirects == [
        "https://other.example.test/api/v1/session/google/callback",
        "http://127.0.0.1:8000/api/v1/session/google/callback",
    ]


def test_new_google_user_becomes_an_operator_and_returns_to_next(google, installation):
    google.claims = claims()
    start = installation.get("/api/v1/session/google?next=/trend")
    assert start.status_code == 302 and start.headers["location"].startswith("https://accounts.google.com/")
    assert google.redirects == ["http://127.0.0.1:8000/api/v1/session/google/callback"]
    done = installation.get(CALLBACK)
    assert done.status_code == 302 and done.headers["location"] == "/trend"
    me = installation.get("/api/v1/session").json()
    assert me["email"] == "ada@example.test" and me["roles"] == ["operator"] and me["subject"].startswith("u:")
    assert rows("SELECT method FROM sw_session")[0]["method"] == "google"
    assert rows("SELECT provider,provider_subject FROM auth_identity")[0] == {
        "provider": "google", "provider_subject": "g-1"}
    assert [r["action"] for r in rows("SELECT action FROM sw_audit WHERE module='auth' ORDER BY id")] == [
        "user_created", "login_success"]


def test_first_verified_google_sign_in_claims_the_reserved_admin(google, installation, monkeypatch):
    monkeypatch.setattr(settings, "admin_email_domains", ["company.test"])
    google.claims = claims(email="owner@company.test", sub="owner")
    assert installation.get(CALLBACK).status_code == 302
    grant = installation.post("/api/v1/admin/users/platform-grants", json={"emails": ["ada@example.test"]})
    assert grant.status_code == 200
    pending = installation.get("/api/v1/admin/users", params={"q": "ada@example.test"}).json()["items"][0]
    installation.cookies.clear()
    google.claims = claims(email_verified=False)
    assert "email_unverified" in installation.get(CALLBACK).headers["location"]
    assert installation.get("/api/v1/session").status_code == 401
    google.claims = claims()
    assert installation.get(CALLBACK).status_code == 302
    me = installation.get("/api/v1/session").json()
    assert me["subject"] == pending["subject"] and me["platform_admin"]
    assert installation.get("/api/v1/admin/users").status_code == 200


@pytest.mark.parametrize("target", ["https://evil.test/", "//evil.test/x", "/\\evil.test", "javascript:alert(1)", ""])
def test_next_only_accepts_a_path_on_this_site(google, installation, target):
    google.claims = claims()
    installation.get("/api/v1/session/google", params={"next": target})
    assert installation.get(CALLBACK).headers["location"] == "/"


def test_unverified_email_is_refused(google, installation):
    google.claims = claims(email_verified=False)
    installation.get("/api/v1/session/google")
    r = installation.get(CALLBACK)
    assert r.status_code == 302 and r.headers["location"] == "/?login_error=email_unverified"
    assert installation.get("/api/v1/session").status_code == 401
    assert rows("SELECT count(*) AS n FROM sw_user WHERE email IS NOT NULL")[0]["n"] == 0
    failed = rows("SELECT detail FROM sw_audit WHERE action='login_failed'")[0]["detail"]
    assert failed["method"] == "google" and failed["reason"] == "email_unverified"


def test_wrong_issuer_and_provider_errors_redirect_with_a_code(google, installation):
    google.claims = claims(iss="https://evil.test")
    installation.get("/api/v1/session/google")
    assert installation.get(CALLBACK).headers["location"] == "/?login_error=google_failed"
    from authlib.integrations.base_client import OAuthError

    google.error = OAuthError(error="access_denied")
    installation.get("/api/v1/session/google")
    assert installation.get(CALLBACK).headers["location"] == "/?login_error=google_denied"


def test_one_email_is_one_account_across_methods(google, installation, make_user):
    subject = make_user("ada@example.test", roles=("operator", "author"))
    google.claims = claims()
    installation.get("/api/v1/session/google")
    installation.get(CALLBACK)
    me = installation.get("/api/v1/session").json()
    assert me["subject"] == subject and "author" in me["roles"]
    assert rows("SELECT user_subject FROM auth_identity")[0]["user_subject"] == subject
    assert rows("SELECT count(*) AS n FROM sw_user WHERE email='ada@example.test'")[0]["n"] == 1
    # The identity now wins even when the address on the Google account changes.
    installation.cookies.clear()
    google.claims = claims(email="renamed@example.test")
    installation.get("/api/v1/session/google")
    installation.get(CALLBACK)
    assert installation.get("/api/v1/session").json()["subject"] == subject


def test_disabled_account_is_refused(google, installation, make_user):
    make_user("ada@example.test", active=False)
    google.claims = claims()
    installation.get("/api/v1/session/google")
    assert installation.get(CALLBACK).headers["location"] == "/?login_error=disabled"
    assert installation.get("/api/v1/session").status_code == 401


def test_admin_domain_gives_platform_admin_on_every_login(google, installation, monkeypatch):
    monkeypatch.setattr(settings, "admin_email_domains", ["operator.example"])
    google.claims = claims(email="boss@operator.example", sub="g-9")
    installation.get("/api/v1/session/google")
    installation.get(CALLBACK)
    assert installation.get("/api/v1/session").json()["platform_admin"] is True
    monkeypatch.setattr(settings, "admin_email_domains", [])  # the rule is recomputed, not remembered
    installation.cookies.clear()
    installation.get("/api/v1/session/google")
    installation.get(CALLBACK)
    assert installation.get("/api/v1/session").json()["platform_admin"] is False


def test_the_google_client_and_its_discovery_metadata_are_built_once(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "client.apps.example")
    monkeypatch.setattr(settings, "google_client_secret", "shh")
    first = login.google_client()
    assert login.google_client() is first
    assert first.client_id == "client.apps.example" and first.client_kwargs["scope"] == "openid email profile"

import json
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import psycopg
from fastapi.testclient import TestClient
from yont_io.admin_users import known_sites, user_view
from yont_io.auth import open_session, principal_for_token
from yont_io.config import settings
from yont_io.db import connect
from yont_io.main import app

CATALOG = json.loads((Path(__file__).resolve().parents[2] / "ops/demo/fleet.json").read_text())
SITES = {site["id"]: site["name"] for site in CATALOG}


def test_old_plant_bookmark_keeps_its_equipment_and_query(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "web_dist", tmp_path)
    monkeypatch.setattr(settings, "site_id", "hes-a")
    monkeypatch.setattr(settings, "platform_sites", SITES)
    monkeypatch.setattr(settings, "legacy_site_target", "demo-hes")
    (tmp_path / "index.html").write_text("portal")
    (tmp_path / "logo.svg").write_text("<svg/>")
    with closing(TestClient(app, follow_redirects=False)) as client:
        response = client.get("/plants?site=hes-a&equipment=generator-1&tag=a&tag=b")
        assert response.status_code == 307
        target = urlsplit(response.headers["location"])
        assert not target.netloc and not target.path
        assert parse_qs(target.query) == {"site": ["demo-hes"], "equipment": ["generator-1"], "tag": ["a", "b"]}
        assert client.get("/plants?" + target.query).text == "portal"
        assert client.get("/plants?site=unknown").status_code == 200
        assert client.get("/logo.svg?site=hes-a").status_code == 200
        assert client.get("/api/unknown?site=hes-a").status_code == 404
        monkeypatch.setattr(settings, "platform_sites", {})
        assert client.get("/plants?site=hes-a").status_code == 200


def test_directory_only_offers_registered_facilities(monkeypatch):
    monkeypatch.setattr(settings, "site_id", "hes-a")
    monkeypatch.setattr(settings, "platform_sites", SITES)
    assert known_sites() == set(SITES)
    row = dict(sites=["hes-a", "demo-res"], created_at=None, last_login_at=None)
    assert user_view(row)["sites"] == ["demo-res"]


def test_fleet_wide_accounts_follow_new_facilities(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    from hosted import fleet_grants

    fleet = sorted(SITES)
    first = ["demo-ges", "demo-hes", "demo-res", "demo-termik"]
    assert "demo-bess" in fleet
    # Holding the whole first fleet, or the legacy HES grant, is fleet-wide access: new facilities follow.
    assert fleet_grants(first, False, "hes-a", fleet) == fleet
    assert fleet_grants(["demo-hes", "hes-a"], False, "hes-a", fleet) == sorted({"hes-a", *fleet})
    # A manually scoped account and an account given chosen facilities keep exactly their grants.
    assert fleet_grants(first, True, "hes-a", fleet) == first
    assert fleet_grants(["demo-res"], False, "hes-a", fleet) == ["demo-res"]
    assert fleet_grants([], False, "hes-a", fleet) == []


def test_existing_accounts_keep_sessions_and_scoped_grants(installation, make_user, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    from hosted import extend_legacy_memberships

    regular = make_user("regular@example.test")
    restricted = make_user("restricted@example.test")
    equipment = make_user("unit@example.test")
    disabled = make_user("disabled@example.test", active=False)
    boss = make_user("admin@example.test", platform_admin=True)
    with connect() as db:
        cookie = open_session(db, boss)
    with psycopg.connect(settings.database_url) as db:
        db.execute("UPDATE sw_user SET local_override=true WHERE subject=%s", (restricted,))
        db.execute("UPDATE sw_user SET equipment=ARRAY['generator-1'] WHERE subject=%s", (equipment,))
        extend_legacy_memberships(db, "hes-a", list(SITES))
        for who, granted in [(regular, set(SITES)), (restricted, {"demo-hes"}), (equipment, {"demo-hes"})]:
            sites, = db.execute("SELECT sites FROM sw_user WHERE subject=%s", (who,)).fetchone()
            assert set(sites) == granted | {"hes-a"}
        assert not db.execute("SELECT active FROM sw_user WHERE subject=%s", (disabled,)).fetchone()[0]
        db.execute("UPDATE sw_user SET sites=ARRAY['demo-res'], local_override=true WHERE subject=%s", (regular,))
        extend_legacy_memberships(db, "hes-a", list(SITES))
        assert db.execute("SELECT sites FROM sw_user WHERE subject=%s", (regular,)).fetchone()[0] == ["demo-res"]
    monkeypatch.setattr(settings, "platform_sites", SITES)
    principal = principal_for_token(cookie, SimpleNamespace(state=SimpleNamespace()))
    assert principal.sites == set(SITES)
    assert principal.platform_admin and "admin" in principal.roles

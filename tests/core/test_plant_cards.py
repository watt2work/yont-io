from yont_io.db import connect
from yont_io.install import initialize_install

CARD = "/api/v1/plant-card"
SITE = {"site_id": "hes-a"}


def test_card_edits_scope_and_soft_removal(installation, login):
    c = installation
    assert c.get(CARD, params=SITE).status_code == 401
    login(c, "operator")
    original = c.get(CARD, params=SITE).json()["card"]
    draft = {
        "revision": original["revision"], "icon": "hydro", "labels": ["Francis", "Pilot"],
        "description": "Upper reservoir", "card_color": "#143c47", "accent_color": "#aeefea",
        "contributors": ["engineer", "operator"],
    }
    assert c.put(CARD, params=SITE, json=draft).status_code == 403
    assert c.get(CARD + "/contributors", params=SITE).status_code == 403
    assert c.put(CARD + "/visibility", params=SITE, json={"active": False, "revision": 1}).status_code == 403
    login(c, "engineer")
    assert c.get(CARD, params={"site_id": "hes-b"}).status_code == 403
    assert c.put(CARD, params={"site_id": "hes-b"}, json=draft).status_code == 403
    with connect() as db:
        db.execute("""INSERT INTO sw_user(subject,display_name,roles,sites,active) VALUES
            ('away','Away','{}',ARRAY['hes-b'],true),('inactive','Inactive','{}',ARRAY['hes-a'],false)""")
    assert {p["subject"] for p in c.get(CARD + "/contributors", params=SITE).json()["people"]} == {"engineer", "operator"}
    for changes in ({"contributors": ["away"]}, {"contributors": ["inactive"]},
                    {"contributors": ["operator", "operator"]}, {"labels": ["x", "x"]},
                    {"icon": "invalid"}, {"card_color": "invalid"}):
        assert c.put(CARD, params=SITE, json={**draft, **changes}).status_code == 422
    saved = c.put(CARD, params=SITE, json=draft).json()["card"]
    assert [m["subject"] for m in saved["contributors"]] == draft["contributors"]
    for key in ("labels", "description", "icon", "card_color", "accent_color"):
        assert saved[key] == draft[key]
    assert saved["created_at"] == original["created_at"] and saved["updated_at"] > original["updated_at"]
    assert c.put(CARD, params=SITE, json={**draft, "revision": saved["revision"]}).json()["card"] == saved
    assert c.put(CARD, params=SITE, json=draft).status_code == 409
    assert c.put(CARD + "/visibility", params=SITE, json={"active": False, "revision": 1}).status_code == 409
    removed = c.put(CARD + "/visibility", params=SITE, json={"active": False, "revision": saved["revision"]}).json()["card"]
    initialize_install()
    assert c.get(CARD, params=SITE).json()["card"] == removed
    login(c, "operator")
    assert c.get(CARD, params=SITE).json()["card"] is None
    assert c.put(CARD + "/reactions/like", params=SITE, json={"selected": True}).status_code == 404
    assert any(asset["id"] == "hes-a" for asset in c.get("/api/v1/assets", params=SITE).json()["assets"])
    login(c, "engineer")
    restored = c.put(CARD + "/visibility", params=SITE, json={"active": True, "revision": removed["revision"]}).json()["card"]
    assert restored["active"] and restored["created_at"] == original["created_at"]
    assert restored["description"] == saved["description"]
    cleared = c.put(CARD, params=SITE, json={**draft, "revision": restored["revision"], "contributors": [],
                    "labels": [], "card_color": None, "accent_color": None}).json()["card"]
    assert cleared["contributors"] == [] and cleared["card_color"] is None


def test_personal_reactions_survive_reload_without_editing_the_card(installation, login):
    c = installation
    login(c, "operator")
    first = c.get(CARD, params=SITE).json()["card"]
    like = CARD + "/reactions/like"
    favorite = CARD + "/reactions/favorite"
    for _ in range(2):
        mine = c.put(like, params=SITE, json={"selected": True}).json()["card"]
        assert mine["liked"] and mine["like_count"] == 1
    assert c.put(favorite, params=SITE, json={"selected": True}).json()["card"]["favorite"]
    login(c, "engineer")
    other = c.get(CARD, params=SITE).json()["card"]
    assert not other["favorite"] and not other["liked"] and other["like_count"] == 1
    assert c.put(like, params=SITE, json={"selected": True}).json()["card"]["like_count"] == 2
    login(c, "operator")
    assert c.get(CARD, params=SITE).json()["card"]["favorite"]
    assert c.put(favorite, params=SITE, json={"selected": False}).json()["card"]["liked"]
    after = c.put(like, params=SITE, json={"selected": False}).json()["card"]
    assert not after["favorite"] and not after["liked"] and after["like_count"] == 1
    assert (after["revision"], after["updated_at"]) == (first["revision"], first["updated_at"])

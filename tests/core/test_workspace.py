from uuid import uuid4

from yont_io.config import settings


def test_platform_session_intersects_central_membership_and_site_grants(installation, monkeypatch):
    from yont_io.auth import fingerprint
    from yont_io.db import connect
    from yont_io.migrate import migrate

    c = installation
    token = "portfolio-" + uuid4().hex
    with connect(settings.journal_url) as identity:
        migrate(identity, "core")
        identity.execute("""INSERT INTO sw_user(subject,display_name,roles,sites)
                        VALUES ('limited','Saha',ARRAY['operator'],ARRAY['hes-a'])""")
        identity.execute("INSERT INTO sw_session VALUES (%s,'limited',now()+interval '2 minutes')", (fingerprint(token),))
    monkeypatch.setattr(settings, "identity_url", settings.journal_url)
    monkeypatch.setattr(settings, "platform_instance", "portfolio")
    c.cookies.set("yont_io_portfolio", token)
    assert c.get("/api/v1/session").json()["sites"] == ["hes-a"]
    assert c.get("/api/v1/assets?site_id=hes-b").status_code == 403
    with connect() as local:
        local.execute("UPDATE sw_user SET roles=ARRAY['operator','admin'], equipment=ARRAY['generator-1'] WHERE subject='limited'")
    me = c.get("/api/v1/session").json()
    assert me["roles"] == ["operator"] and me["equipment_ids"] == ["generator-1"]
    assert c.get("/api/v1/admin/access").status_code == 403
    assert {r["id"] for r in c.get("/api/v1/assets").json()["assets"]} == {"generator-1"}
    with connect(settings.journal_url) as identity:
        identity.execute("UPDATE sw_user SET roles=ARRAY['operator','editor'] WHERE subject='limited'")
    assert set(c.get("/api/v1/session").json()["roles"]) == {"operator", "editor"}
    with connect() as local:
        local.execute("UPDATE sw_user SET roles=ARRAY['operator'], local_override=true WHERE subject='limited'")
    assert c.get("/api/v1/session").json()["roles"] == ["operator"]
    with connect(settings.journal_url) as identity:
        identity.execute("UPDATE sw_user SET sites=ARRAY['hes-b'] WHERE subject='limited'")
    assert c.get("/api/v1/assets").status_code == 403
    with connect(settings.journal_url) as identity:
        identity.execute("DELETE FROM sw_session WHERE token_hash=%s", (fingerprint(token),))
    assert c.get("/api/v1/assets").status_code == 401


def test_install_adds_wind_channels_once_and_preserves_existing_signals(installation, monkeypatch, tmp_path):
    import json

    from yont_io.db import connect
    from yont_io.install import initialize_install

    asset = {"id": "wt-1", "kind": "wind_turbine", "technology": "wind", "name": "T1",
             "signals": ["active_power", "custom_meter"]}
    package = tmp_path / "wind.json"
    monkeypatch.setattr(settings, "package_file", str(package))
    package.write_text(json.dumps({"assets": [asset]}))
    initialize_install()
    asset["signals"] = ["active_power", "rotor_speed", "wind_speed", "rotor_speed"]
    package.write_text(json.dumps({"assets": [asset]}))
    initialize_install()
    initialize_install()
    with connect() as db:
        row = db.execute("SELECT signals FROM sw_asset WHERE site_id=%s AND id=%s",
                         (settings.site_id, asset["id"])).fetchone()
    assert row["signals"] == ["active_power", "custom_meter", "rotor_speed", "wind_speed"]


def test_sessions_scopes_and_optimistic_board(installation, login):
    client = installation
    assert client.get("/api/v1/session").status_code == 401
    assert client.get("/scenes/demo.glb").status_code == 401
    login(client, "operator")
    assert client.get("/api/v1/session").json()["sites"] == ["hes-a"]
    assert client.get("/api/v1/assets", params={"site_id": "hes-b"}).status_code == 403
    assert client.get("/api/v1/admin/access").status_code == 403
    assert client.get("/scenes/demo.glb").status_code == 200
    modules = client.get("/api/v1/modules").json()["modules"]
    assert {module["id"] for module in modules} == {
        "map", "atlas", "plants", "explorer", "dataport", "reports",
        "trend", "events", "vision", "artifacts", "feedback",
    }
    doc = client.get("/api/v1/vision").json()
    doc["cards"] = [
        {
            "id": "power",
            "title": "Güç",
            "signal": "active_power",
            "equipment_id": "generator-1",
            "source": "pg-report",
        }
    ]
    assert client.patch("/api/v1/vision", json=doc).json()["revision"] == 2
    assert client.patch("/api/v1/vision", json=doc).status_code == 409
    assert client.post("/api/v1/activity/map", headers={"Origin": "https://wrong.example"}).status_code == 403
    login(client, "engineer")
    for section in ("usage", "access", "portal", "development", "system"):
        assert client.get("/api/v1/admin/" + section).status_code == 200
    assert client.get("/api/v1/admin/usage").json()["weekly_active"] > 0
    prefs = client.get("/api/v1/admin/portal").json()
    prefs["disabled"] = ["vision"]
    assert client.patch("/api/v1/admin/portal", json=prefs).status_code == 200
    assert "vision" not in [r["id"] for r in client.get("/api/v1/modules").json()["modules"]]


def test_signed_artifact_and_immediate_revocation(installation, login):
    c = installation
    login(c, "operator")
    op = c.cookies.get(settings.cookie_name)
    row = c.post(
        "/api/v1/artifacts",
        json={
            "site_id": "hes-a",
            "equipment_ids": ["generator-1"],
            "title": "Güç",
            "description": "Ölçüm görünümü",
            "version": "1",
            "source_html": "<p>Güç</p>",
        },
    ).json()
    path = "/api/v1/artifacts/" + row["id"]
    sel = {"equipment_id": "generator-1", "limit": 2}
    assert c.post(path + "/data", json=sel).status_code == 409
    assert c.post(path + "/review", json={"decision": "publish", "digest": row["digest"]}).status_code == 403
    login(c, "engineer")
    engineer = c.cookies.get(settings.cookie_name)
    assert c.post(path + "/review", json={"decision": "publish", "digest": "a" * 64}).status_code == 409
    assert c.post(path + "/review", json={"decision": "publish", "digest": row["digest"]}).status_code == 200
    c.cookies.clear()
    c.cookies.set(settings.cookie_name, op, domain="127.0.0.1")
    assert len(c.post(path + "/data", json=sel).json()["samples"]) == 2
    assert c.post(path + "/data", json={"equipment_id": "control-1"}).status_code == 403
    redirect = c.get(path + "/preview", follow_redirects=False)
    url = redirect.headers["location"]
    assert url.startswith("http://localhost:8000/artifact-view/")
    public = c.get(url)
    assert public.status_code == 200 and "sandbox allow-scripts" in public.headers["content-security-policy"]
    assert "Güç" in public.text
    assert c.get(url).status_code == 410
    assert c.get("http://localhost:8000/api/v1/assets").status_code == 404
    c.cookies.clear()
    c.cookies.set(settings.cookie_name, engineer, domain="127.0.0.1")
    assert (
        c.patch(
            "/api/v1/admin/access/users/operator",
            json={"site_id": "hes-a", "roles": ["operator"], "equipment_ids": ["control-1"], "active": True},
        ).status_code
        == 200
    )
    c.cookies.clear()
    c.cookies.set(settings.cookie_name, op, domain="127.0.0.1")
    assert c.post(path + "/data", json=sel).status_code == 403
    assert c.get("/scenes/demo.glb").status_code == 403
    assert c.get("/api/v1/artifacts").json()["artifacts"] == []


def test_feedback_release_and_model_registry(installation, login):
    c = installation
    login(c, "operator")
    r = c.post(
        "/api/v1/feedback",
        json={
            "site_id": "hes-a",
            "equipment_id": "generator-1",
            "kind": "bug",
            "title": "Birim",
            "description": "Birim etiketi görünmüyor.",
        },
    ).json()
    path = "/api/v1/feedback/" + r["id"]
    login(c, "engineer")
    for status in ("accepted", "in_progress"):
        assert c.patch(path, json={"status": status}).status_code == 200
    assert c.patch(path, json={"status": "tested"}).status_code == 422
    assert (
        c.patch(
            path, json={"status": "tested", "test_ref": "run/123", "change_ref": "commit/abc"}
        ).status_code
        == 200
    )
    assert c.patch(path, json={"status": "released", "release_ref": "0.1.1"}).status_code == 200
    assert c.patch(path, json={"status": "rolled_back", "resolution": "Değişen kapsam"}).status_code == 200
    catalog = c.get("/api/v1/ai/models").json()["models"]
    assert {m["task"] for m in catalog} == {"code", "generate", "embed"}
    assert (
        c.post(
            "/api/v1/ai/ask", json={"site_id": "hes-b", "equipment_id": "generator-1", "query": "Güç?"}
        ).status_code
        == 403
    )


def test_landing_layout_is_shared_revisioned_and_admin_owned(installation, login):
    client = installation
    endpoint = "/api/v1/session/portal"
    assert client.get(endpoint).status_code == 401
    login(client, "operator")
    initial = client.get(endpoint).json()
    assert initial["database"].startswith("yont_io_core_test_")
    assert initial["layout"] == {}
    name = {"en": "Operations", "tr": "Operasyon"}
    layout = {
        **dict.fromkeys(("title", "overline", "plants_label", "browse_label", "atlas_label"), name),
        "show_plants": True, "animation": False, "quick_style": "rows", "quick_align": "center",
        "quick_links": ["trend", "custom-a"],
        "modules": {key: {"icon": "factory", "category": name} for key in ("trend", "custom-a")},
    }
    update = {"revision": initial["revision"], "layout": layout}
    assert client.put(endpoint, json=update).status_code == 403
    login(client, "engineer")
    saved = client.put(endpoint, json=update)
    assert saved.status_code == 200
    assert saved.json()["revision"] == initial["revision"] + 1
    assert client.put(endpoint, json=update).status_code == 409
    update["revision"] = saved.json()["revision"]
    assert client.put(endpoint, json={**update, "layout": {**layout, "quick_links": ["trend", "trend"]}}).status_code == 422
    other = client.get("/api/v1/admin/portal").json()
    assert client.patch("/api/v1/admin/portal", json=other).status_code == 200
    login(client, "operator")
    assert client.get(endpoint).json()["layout"] == layout
    client.cookies.clear()
    public = client.get("/api/v1/session/providers").json()
    assert public["module_appearance"] == {"trend": layout["modules"]["trend"]}


def test_map_colours_share_across_sessions_and_keep_an_independent_revision(installation, login):
    client = installation
    endpoint = "/api/v1/session/map-colors"
    settings_url = "/api/v1/session/portal"
    body = {"revision": 1, "colors": {"hydro": "#22ccee", "tidal": "#6622aa"}}
    assert client.put(endpoint, json=body).status_code == 401
    login(client, "operator")
    initial = client.get(settings_url).json()
    assert initial["map_revision"] == 1 and initial["map_colors"] == {}
    assert client.put(endpoint, json=body).status_code == 403
    units = client.get("/api/v1/assets").json()["assets"]
    assert next(a for a in units if a["id"] == "generator-1")["technology"] == "hydro"
    login(client, "engineer")
    assert client.put(endpoint, json={**body, "colors": {"hydro": "red"}}).status_code == 422
    assert client.put(endpoint, json={**body, "colors": {" ": "#112233"}}).status_code == 422
    result = client.put(endpoint, json=body)
    assert result.status_code == 200
    assert result.json() == {"map_revision": 2, "map_colors": body["colors"]}
    assert client.put(endpoint, json=body).status_code == 409
    login(client, "operator")
    current = client.get(settings_url).json()
    assert current["map_colors"] == body["colors"] and current["revision"] == initial["revision"]


def test_fleet_column_configuration_and_restricted_asset_connections(installation, login):
    from yont_io.db import connect

    client = installation
    endpoint = "/api/v1/session/fleet-columns"
    col = {"field": "attr.region", "label": {"en": "Region", "tr": "Bölge"},
           "visible": True, "format": "text", "unit": ""}
    body = {"columns": [col], "revision": 1}
    login(client, "operator")
    assert client.put(endpoint, json=body).status_code == 403
    login(client, "engineer")
    assert client.put(endpoint, json={**body, "columns": [col, col]}).status_code == 422
    assert client.put(endpoint, json={**body, "columns": [{**col, "visible": False}]}).status_code == 422
    assert client.put(endpoint, json=body).json() == {"fleet_revision": 2, "fleet_columns": [col]}
    assert client.put(endpoint, json=body).status_code == 409
    assert client.get("/api/v1/session/portal").json()["map_revision"] == 1
    with connect() as db:
        db.execute("UPDATE sw_asset SET connected_to='turbine-1' WHERE id='generator-1'")
        db.execute("UPDATE sw_user SET equipment=ARRAY['generator-1'],local_override=true WHERE subject='operator'")
    login(client, "operator")
    assert client.get("/api/v1/session/portal").json()["fleet_columns"] == [col]
    assert client.get("/api/v1/assets").json()["assets"][0]["connected_to"] is None
    assert client.get("/api/v1/assets/generator-1").json()["connected_to"] is None


def test_portal_presence_expires_deduplicates_and_limits_names(installation, login):
    from yont_io.auth import fingerprint
    from yont_io.db import connect

    client = installation
    endpoint = "/api/v1/session/presence"
    assert client.get(endpoint).status_code == 401
    login(client, "operator")
    old_cookie = client.cookies.get(settings.cookie_name)
    login(client, "operator")
    assert client.get(endpoint).json() == {"count": 1}
    assert client.get(endpoint + "?details=true").status_code == 403
    with connect() as db:
        db.execute("UPDATE sw_session SET last_seen_at=now()-interval '91 seconds'")
    assert client.get(endpoint).json() == {"count": 0}
    assert client.post(endpoint).status_code == 204
    assert client.get(endpoint).json() == {"count": 1}
    login(client, "engineer")
    roster = client.get(endpoint + "?details=true").json()
    assert roster["count"] == 2
    assert {row["subject"] for row in roster["users"]} == {"operator", "engineer"}
    with connect() as db:
        db.execute("UPDATE sw_user SET sites=ARRAY['elsewhere'] WHERE subject='operator'")
        db.execute("UPDATE sw_session SET last_seen_at=now() WHERE token_hash=%s", (fingerprint(old_cookie),))
    assert client.get(endpoint).json() == {"count": 1}
    client.post("/api/v1/session/logout")
    assert client.get(endpoint).status_code == 401


def test_atlas_exterior_uses_installed_site_model_and_equipment_grants(installation, login, monkeypatch, tmp_path):
    from yont_io.db import connect

    client = installation
    endpoint = "/api/v1/atlas/exterior?site_id=hes-a"
    login(client, "operator")
    assert client.get(endpoint).status_code == 404
    monkeypatch.setattr(settings, "package_file", str(tmp_path / "site.json"))
    (tmp_path / "scenes").mkdir()
    (tmp_path / "scenes" / "outside.glb").write_bytes(b"synthetic exterior")
    with connect() as db:
        db.execute("""UPDATE sw_asset SET attributes='{"atlas_model":"outside.glb"}' WHERE kind='site'""")
    response = client.get(endpoint)
    assert response.content == b"synthetic exterior" and "no-store" in response.headers["cache-control"]
    assert client.get("/api/v1/atlas/exterior?site_id=hes-b").status_code == 403
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['generator-1'] WHERE subject='operator'")
    assert client.get(endpoint).status_code == 403
    login(client, "engineer")
    with connect() as db:
        db.execute("""UPDATE sw_asset SET attributes='{"atlas_model":"../outside.glb"}' WHERE kind='site'""")
    assert client.get(endpoint).status_code == 404

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from yont_io.db import connect
from yont_io.domain.batch import ingest_batch
from yont_io.domain.explorer import backfill
from yont_io.domain.store import ingest


def test_inventory_import_lifecycle_scope_and_rule_events(installation, login):
    client = installation
    login(client, "operator")
    base = "/api/v1/explorer"
    data = client.get(base + "/catalog").json()
    assert data["counts"]["tags"] == len(data["tags"]) == 3
    assert data["counts"]["alarms"] == len(data["alarms"]) == 3
    assert all(t["source_time"] and t["received_at"] and t["current_value"] is not None for t in data["tags"])
    power = next(t for t in data["tags"] if t["name"] == "active_power" and t["source"] == "pg-report")
    rule = {
        "equipment_id": "generator-1",
        "name": "high-load",
        "tag_ids": [power["id"]],
        "operator": "gt",
        "threshold": 55,
    }
    assert client.post(base + "/alarms/import", json={"rows": [rule]}).status_code == 403
    login(client, "engineer")
    assert client.post(base + "/alarms/import", json={"rows": [rule]}).status_code == 200
    start = datetime.now(UTC) + timedelta(seconds=1)
    with connect() as db:
        for i, v in enumerate([56, 57, 50, 58]):
            row = dict(
                site_id="hes-a",
                equipment_id="generator-1",
                source="pg-report",
                signal="active_power",
                epoch="live",
                record_id=str(i),
                revision=1,
                unit="MW",
                quality="good",
                value=v,
                source_time=(start + timedelta(seconds=i)).isoformat(),
            )
            if i % 2:
                ingest(db, row)
            else:
                ingest_batch(db, [row])
    data = client.get(base + "/catalog").json()
    custom = next(r for r in data["alarms"] if r["name"] == "high-load")
    assert (custom["event_count"], custom["open_count"]) == (2, 1)
    events = client.get(base + "/events", params={"rule": custom["id"]}).json()["events"]
    assert len(events) == 2 and all(e["rule_name"] == rule["name"] for e in events)
    history = client.get(base + "/history", params={"record": custom["id"]}).json()["items"]
    assert {e["action"] for e in history} == {"added", "opened", "returned_to_normal"}
    tag = {"name": "auxiliary", "equipment_id": "generator-1", "source": "pg-report"}
    delta = data["counts"]["tag_delta"]
    assert (
        client.post(
            base + "/tags/import", json={"rows": [tag, {**tag, "equipment_id": "no-such-unit"}]}
        ).status_code
        == 404
    )
    assert client.get(base + "/counts").json()["tags"] == 3
    assert client.post(base + "/tags/import", json={"rows": [tag]}).status_code == 200
    assert client.get(base + "/counts").json()["tag_delta"] == delta + 1
    assert (
        client.post(
            base + "/tags/import", json={"rows": [{**tag, "active": False, "revision": 1}]}
        ).status_code
        == 200
    )
    assert client.post(base + "/tags/import", json={"rows": [{**tag, "revision": 1}]}).status_code == 409
    assert client.get(base + "/counts").json()["tag_delta"] == delta
    assert {
        h["action"]
        for h in client.get(base + "/history?entity=tag").json()["items"]
        if h["name"] == tag["name"]
    } == {"added", "removed"}
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['control-1'] WHERE subject='engineer'")
    restricted = client.get(base + "/catalog").json()
    assert restricted["tags"] == restricted["alarms"] == []
    assert restricted["counts"]["tag_delta"] == 0
    assert not client.get(base + "/events", params={"rule": custom["id"]}).json()["events"]


def test_admin_overview_columns_and_bilingual_captions(installation, login):
    c = installation
    endpoint = "/api/v1/session/explorer-columns"
    login(c, "operator")
    initial = c.get(endpoint).json()
    body = {
        "revision": initial["revision"],
        "columns": ["plant", "tags"],
        "captions": {"tags": {"tr": "Sinyaller", "en": "Signals"}},
    }
    assert c.put(endpoint, json=body).status_code == 403
    login(c, "engineer")
    changed = c.put(endpoint, json=body).json()
    assert changed["columns"] == body["columns"] and changed["captions"] == body["captions"]
    assert c.put(endpoint, json=body).status_code == 409
    legacy = c.put(endpoint, json={"revision": changed["revision"], "columns": ["tags", "plant"]}).json()
    assert legacy["captions"] == body["captions"]
    login(c, "operator")
    assert c.get(endpoint).json() == legacy


def test_approval_mail_assigns_editor_and_completes_once(installation, login):
    c = installation
    base = "/api/v1/explorer"
    login(c, "operator")
    login(c, "engineer")
    route = dict(
        approver="operator",
        approver_email="lead@yont-io.test",
        assignee="engineer",
        assignee_email="editor@yont-io.test",
        requester_roles=["operator"],
        revision=0,
    )
    assert c.put(base + "/routing", json=route).status_code == 200
    assert c.put(base + "/routing", json=route).status_code == 409
    tag = c.get(base + "/catalog").json()["tags"][0]
    item = dict(
        id=str(uuid4()),
        equipment_id="generator-1",
        name="load-request",
        tag_ids=[tag["id"]],
        reason="Review threshold",
    )
    assert c.post(base + "/requests", json=item).status_code == 201
    assert c.post(base + "/requests", json=item).status_code == 201
    assert c.get(base + "/requests").json()["items"][0]["state"] == "pending"
    with connect() as db:
        mails = db.execute("SELECT * FROM sw_mail_delivery").fetchall()
        assert len(mails) == 1 and mails[0]["recipient"] == route["approver_email"]
        token = parse_qs(urlsplit(mails[0]["body"].splitlines()[-1]).fragment)["approval"][0]
    url = base + "/requests/" + item["id"] + "/decision"
    decision = {"decision": "approve", "token": token}
    assert c.post(url, json=decision).status_code == 403
    login(c, "operator")
    assert c.post(url, json={**decision, "token": "invalid-token-value"}).status_code == 403
    assert c.post(url, json=decision).json()["state"] == "assigned"
    assert c.post(url, json=decision).status_code == 409
    login(c, "engineer")
    rule = dict(
        name=item["name"],
        equipment_id=item["equipment_id"],
        tag_ids=item["tag_ids"],
        operator="bad",
        request_id=item["id"],
    )
    assert c.post(base + "/alarms/import", json={"rows": [rule]}).is_success
    job = c.get(base + "/requests").json()["items"][0]
    assert job["state"] == "completed" and job["rule_id"] and job["assignment_delivery"] == "queued"
    assert c.post(base + "/alarms/import", json={"rows": [rule]}).status_code == 409
    with connect() as db:
        assert db.execute("SELECT count(*) n FROM sw_mail_delivery").fetchone()["n"] == 2
    login(c, "operator")
    layout = c.get("/api/v1/session/explorer-columns").json()
    assert "alarms" in layout["columns"]
    assert c.put("/api/v1/session/explorer-columns", json=layout).status_code == 403
    login(c, "engineer")
    assert c.put(
        "/api/v1/session/explorer-columns",
        json={"revision": layout["revision"], "columns": ["tags", "technology"]},
    ).is_success


def test_upgrade_keeps_dataport_tag_ids_and_seeds_history_once(installation):
    site, unit = "hes-a", "legacy-unit"
    with connect() as db:
        # Simulate the tag inventory that already existed before Explorer added its triggers.
        db.execute("ALTER TABLE explorer_tags DISABLE TRIGGER explorer_tag_history")
        db.execute("ALTER TABLE explorer_tags DISABLE TRIGGER explorer_bearing_catalog")
        rows = db.execute(
            """INSERT INTO explorer_tags(site_id,equipment_id,source,name,created_at)
               VALUES(%s,%s,'pg','bearing_temperature',now()-interval '2 days'),
                     (%s,%s,'pg','active_power',now()),
                     (%s,%s,'opc','bearing_temperature',now()-interval '1 day')
               RETURNING id,created_at""",
            (site, unit, site, unit, site, unit),
        ).fetchall()
        db.execute("ALTER TABLE explorer_tags ENABLE TRIGGER explorer_bearing_catalog")
        db.execute("ALTER TABLE explorer_tags ENABLE TRIGGER explorer_tag_history")
        db.execute("DELETE FROM domain_seeds WHERE site_id=%s AND version='explorer-v1'", (site,))
        backfill(db, site)
        backfill(db, site)
        changes = db.execute(
            """SELECT t.id,t.created_at,c.changed_at,c.delta,c.action FROM explorer_tags t
               JOIN explorer_changes c ON c.record_id=t.id AND c.entity='tag'
               WHERE t.site_id=%s AND t.equipment_id=%s""",
            (site, unit),
        ).fetchall()
        assert len(changes) == len(rows)
        assert {(c["id"], c["changed_at"]) for c in changes} == {(r["id"], r["created_at"]) for r in rows}
        assert all(
            c["changed_at"] == c["created_at"] and c["delta"] == 1 and c["action"] == "added" for c in changes
        )
        definitions = db.execute(
            "SELECT name,created_at FROM explorer_rules WHERE site_id=%s AND equipment_id=%s AND managed",
            (site, unit),
        ).fetchall()
        assert len(definitions) == 3
        assert {r["name"] for r in definitions} == {
            "bearing_temperature",
            "bearing_temperature.quality",
            "bearing-rise-v1",
        }
        assert all(r["created_at"] == rows[0]["created_at"] for r in definitions)

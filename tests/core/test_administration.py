from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from yont_io.admin_analytics import summarize
from yont_io.admin_price_sources import SourceError, standard_price
from yont_io.config import settings
from yont_io.db import connect

API = "/api/v1"
ADMIN = API + "/admin"


def test_provider_rates_distinguish_monthly_base_cached_and_batch():
    model = "| Input | $2 | 1M tokens |\n| Cached input | $0.1 | 1M tokens |\n| Output | $10 | 1M tokens |"
    assert standard_price("gpt-6.2-sol", model) == {"input_usd": 2, "output_usd": 10}
    table = (
        "| Model | Base input tokens | 5m cache writes | Output tokens |\n|---|---|---|---|\n"
        "| Claude Sonnet 5.5 | $2 / MTok | $2.50 / MTok | $10 / MTok |\n\n"
        "| Model | Batch input | Batch output |\n| Claude Sonnet 5.5 | $1 / MTok | $5 / MTok |"
    )
    assert standard_price("claude-sonnet-5-5", table) == {"input_usd": 2, "output_usd": 10}
    plans = "<h3>Pro</h3>For work $17 with annual discount. $20 if billed monthly. Try Claude"
    assert standard_price("Claude Pro", plans) == {"monthly_usd": 20}
    with pytest.raises(ValueError):
        standard_price("gpt-6.2-sol", model + "\n| Input | $9 | 1M tokens |")


def test_pricing_job_preserves_prior_rates_and_logs_unverifiable_sources(installation, login, monkeypatch):
    from yont_io import admin_billing

    c = installation
    login(c, "engineer")
    monkeypatch.delenv("YONT_IO_PRICING_FILE", raising=False)
    record = {
        "kind": "model",
        "name": "Observed model",
        "input_usd": 2,
        "output_usd": 10,
        "source": "provider",
    }
    assert c.put(
        ADMIN + "/pricing", json={**record, "effective": "2024-01-01", "verified": "2024-01-01"}
    ).is_success
    monkeypatch.setattr(admin_billing, "published_rates", lambda _: [{**record, "input_usd": 5}])
    assert c.post(ADMIN + "/cron/pricing-import/run").json()["state"] == "completed"
    assert c.post(ADMIN + "/cron/pricing-import/run").json()["state"] == "completed"

    def unavailable(_):
        yield {**record, "name": "Partial price"}
        raise SourceError("provider")

    monkeypatch.setattr(admin_billing, "published_rates", unavailable)
    failed = c.post(ADMIN + "/cron/pricing-import/run").json()
    assert (failed["state"], failed["detail"]) == ("failed", "provider")
    prices = c.get(ADMIN + "/pricing").json()["prices"]
    assert [Decimal(p["input_usd"]) for p in prices if p["name"] == record["name"]] == [5, 2]
    assert all(p["name"] != "Partial price" for p in prices)


def test_attention_unions_tabs_and_splits_calendar_boundaries():
    start = datetime(2024, 1, 31, 23, 59, tzinfo=UTC)
    users = [
        dict(
            subject=s,
            display_name=s,
            roles=["operator"],
            first_seen=start,
            last_active=start + timedelta(minutes=4),
        )
        for s in ("a", "b")
    ]

    def visit(i, who, sid, offset, length, module, focused):
        a = start + timedelta(seconds=offset)
        return dict(
            id=i,
            subject=who,
            session_id=sid,
            started_at=a,
            last_at=a + timedelta(seconds=length),
            module=module,
            attentive=focused,
        )

    visits = [
        visit(1, "a", 1, 0, 180, "map", False),
        visit(2, "a", 1, 60, 60, "events", True),
        visit(3, "b", 2, 90, 150, "events", True),
    ]
    report = summarize(users, visits, [], start.date(), date(2024, 2, 1), "month")
    assert report["summary"] == dict(
        users=2,
        active_users=2,
        new_users=2,
        sessions=2,
        attention=210,
        online=330,
        active_now=0,
        online_now=0,
        days=2,
        first_day=start.date(),
        last_day=date(2024, 2, 1),
        peak=2,
        busiest="events",
    )
    assert [(v["users"], v["peak"]) for v in report["timeline"]] == [(1, 1), (2, 2)]
    assert {u["subject"]: u["active_days"] for u in report["users"]} == {"a": 2, "b": 1}


def test_live_admin_report_preserves_history_on_logout(installation, login):
    c = installation
    login(c, "operator")
    beat = {"tab": str(uuid4()), "site_id": "hes-a", "module": "trend", "attentive": True}
    assert c.post(API + "/session/presence", json=beat).status_code == 204
    assert c.get(ADMIN + "/analytics").status_code == 403
    token = c.cookies.get(settings.cookie_name)
    login(c, "engineer")
    assert c.get(ADMIN + "/analytics?site_id=other").status_code == 403
    report = c.get(ADMIN + "/analytics").json()
    assert report["summary"]["online_now"] == 1
    row = next(u for u in report["users"] if u["subject"] == "operator")
    assert row["current_module"] == "trend" and row["sessions"] == row["active_days"] == 1
    c.post(API + "/session/logout", headers={"cookie": settings.cookie_name + "=" + token})
    login(c, "engineer")
    report = c.get(ADMIN + "/analytics").json()
    assert report["summary"]["online_now"] == 0
    assert next(u for u in report["users"] if u["subject"] == "operator")["first_seen"]


def test_directory_controls_effective_permissions_and_cascades(installation, login):
    c = installation
    login(c, "operator")
    login(c, "engineer")
    g, d = uuid4(), uuid4()
    path = f"{ADMIN}/access/groups/{g}"
    assert (
        c.put(path, json={"name": "Engineers", "roles": ["fde"], "members": ["outside"]}).status_code == 422
    )
    assert c.put(path, json={"name": "Engineers", "roles": ["fde"], "members": ["operator"]}).is_success
    assert c.put(
        f"{ADMIN}/access/responsibilities/{d}",
        json={"module": "events", "duty": "Alarm review", "group_id": str(g)},
    ).is_success
    login(c, "operator")
    assert "fde" in c.get(API + "/session").json()["roles"]
    assert c.delete(path).status_code == 403
    login(c, "engineer")
    assert c.delete(path).status_code == 204
    assert not c.get(ADMIN + "/access/directory").json()["duties"]
    assert c.delete(ADMIN + "/access/users/engineer").status_code == 409
    assert c.delete(ADMIN + "/access/users/operator").status_code == 204
    assert (
        c.post(
            API + "/session/login", json={"username": "operator", "password": settings.pilot_password}
        ).status_code
        == 403
    )


def test_feedback_batches_validate_assignee_module_limit_and_retries(installation, login):
    c = installation
    login(c, "engineer")
    ids = []
    for m in ("trend", "trend", "trend", "trend", "events"):
        item = c.post(
            API + "/feedback",
            json={
                "site_id": "hes-a",
                "kind": "suggestion",
                "module": m,
                "title": m,
                "description": "Review range selection",
            },
        )
        assert item.status_code == 201, item.text
        ids.append(item.json()["id"])
    assert c.put(
        ADMIN + "/development/module-fde", json={"module": "trend", "subject": "engineer"}
    ).is_success
    path = ADMIN + "/development/batches"
    batch = {"module": "trend", "subject": "engineer", "tool": "codex", "feedback_ids": ids[:4]}
    assert c.post(path, json={**batch, "feedback_ids": ids}).status_code == 422
    assert c.post(path, json={**batch, "feedback_ids": [ids[-1]]}).status_code == 422
    assert c.post(path, json={**batch, "subject": "other"}).status_code == 409
    first = c.post(path, json=batch)
    assert first.is_success, first.text
    sid = first.json()["id"]
    assert c.post(path, json=batch).json()["id"] == sid
    assert c.post(path, json={**batch, "feedback_ids": ids[:1]}).status_code == 409
    session = c.get(ADMIN + "/development/board").json()["sessions"][0]
    assert all(i in session["prompt"] for i in ids[:4])
    assert len(session["items"]) == 4
    assert c.put(
        ADMIN + f"/development/sessions/{sid}/measure",
        json={
            "module": "trend",
            "billing": "subscription",
            "status": "completed",
            "input_tokens": 100,
            "output_tokens": 22,
            "model": "test",
            "ai_seconds": 25,
            "added": 10,
            "removed": 2,
        },
    ).is_success
    assert c.get(ADMIN + "/development/board").json()["sessions"][0]["status"] == "completed"


def test_versioned_pricing_proration_and_replay_safe_merge(installation, login, monkeypatch):
    import json

    from yont_io.forge import track

    c = installation
    login(c, "engineer")
    site = "hes-a"
    sid = uuid4()
    seat = uuid4()
    price = {
        "kind": "model",
        "name": "Metered",
        "effective": "2024-01-01",
        "verified": "2024-01-01",
        "source": "test contract",
        "input_usd": 2,
        "output_usd": 10,
    }
    assert c.put(ADMIN + "/pricing", json=price).is_success
    assert c.put(ADMIN + "/pricing", json={**price, "input_usd": 9}).status_code == 409
    assert c.put(ADMIN + "/pricing", json={**price, "effective": "2024-02-01", "input_usd": 9}).is_success
    assert c.put(
        ADMIN + f"/subscriptions/{seat}",
        json={
            "label": "Test seat",
            "plan": "Plan",
            "provider": "test",
            "starts_on": "2024-01-01",
            "contract_usd": 31,
        },
    ).is_success
    transfer = c.post(
        ADMIN + f"/subscriptions/{seat}/assign", json={"subject": "engineer", "last_change": None}
    )
    assert transfer.is_success, transfer.text
    assert (
        c.post(
            ADMIN + f"/subscriptions/{seat}/assign", json={"subject": None, "last_change": None}
        ).status_code
        == 409
    )
    assert c.put(
        ADMIN + "/costs/comparison", json={"hours_per_pr": 8, "hourly_usd": 40, "review_hours_per_pr": 1}
    ).is_success
    with connect() as db:
        db.execute(
            """INSERT INTO sw_ai_session(id,site_id,owner,tool,task,status,started_at)
            VALUES(%s,%s,'engineer','codex','task','completed','2024-01-02T12:00Z')""",
            (sid, site),
        )
        db.execute(
            "INSERT INTO sw_ai_measure VALUES(%s,'trend','Metered',1000000,500000,3600,12,2,'subscription')",
            (sid,),
        )
    monkeypatch.setattr(settings, "forge_repositories", ["org/one", "org/two"])
    body = json.dumps(
        {
            "action": "closed",
            "repository": {"full_name": "org/two"},
            "pull_request": {
                "merged": True,
                "number": 5,
                "merged_at": "2024-01-02T12:00:00Z",
                "additions": 4,
                "deletions": 1,
            },
        }
    ).encode()
    track("delivery1", "pull_request", body)
    track("delivery2", "pull_request", body)
    res = c.get(ADMIN + "/costs?start=2024-01-01&end=2024-01-02&size=1")
    assert res.is_success, res.text
    out = res.json()
    s = out["summary"]
    assert out["pages"] == 2 and len(out["timeline"]) == 1
    assert Decimal(s["cost"]) == 7 and Decimal(s["tokens"]) == 1500000 and s["prs"] == 1
    assert Decimal(s["subscription"]) == 2 and Decimal(s["monthly"]) == 31 and Decimal(s["actual"]) == 42
    assert Decimal(s["savings"]) == 278 and Decimal(s["subscription_difference"]) == 5
    assert out["repositories"] == [{"repo": "org/two", "prs": 1, "per_day": 0.5}]
    assert Decimal(out["modules"][0]["share"]) == 1
    assert Decimal(out["models"][0]["ai_seconds"]) == 3600


def test_operations_control_real_queries_jobs_and_mail(installation, login, monkeypatch):
    from yont_io.admin_operations import run_due
    from yont_io.notifications import send_one

    c = installation
    login(c, "operator")
    for tab in ("connections", "storage", "mail", "cron", "pricing", "costs", "subscriptions"):
        assert c.get(ADMIN + "/" + tab).status_code == 403
    login(c, "engineer")
    assert c.put(ADMIN + "/connections", json={"module": "trend", "enabled": False}).is_success
    assert c.get(API + "/trend/items").status_code == 503
    assert c.get(API + "/feedback").status_code == 200
    assert c.put(ADMIN + "/connections", json={"enabled": False}).is_success
    assert c.get(API + "/feedback").status_code == 503 and c.get(ADMIN + "/connections").is_success
    assert c.put(ADMIN + "/connections", json={"enabled": True}).is_success
    assert c.get(API + "/feedback").is_success
    assert (
        c.put(ADMIN + "/cron/storage-inventory", json={"enabled": True, "expression": "wrong"}).status_code
        == 422
    )
    assert c.put(
        ADMIN + "/cron/storage-inventory", json={"enabled": True, "expression": "*/15 * * * *"}
    ).is_success
    with connect() as db:
        db.execute("UPDATE sw_cron SET next_at=now() WHERE job='storage-inventory'")
    run_due()
    assert c.get(ADMIN + "/cron").json()["logs"][0]["state"] == "completed"
    t, r = uuid4(), uuid4()
    tpl = {"name": "Notice", "subject": "yont.io {site}", "body": "{event} at {site}"}
    assert c.put(f"{ADMIN}/mail/templates/{t}", json=tpl).is_success
    assert c.put(
        f"{ADMIN}/mail/rules/{r}",
        json={
            "template_id": str(t),
            "enabled": True,
            "recipient": "ops@yont-io.test",
            "event": "feedback.created",
        },
    ).is_success
    item = c.post(
        API + "/feedback",
        json={
            "site_id": "hes-a",
            "kind": "question",
            "module": "trend",
            "title": "Note",
            "description": "Check",
        },
    )
    assert item.is_success, item.text
    history = c.get(ADMIN + "/mail").json()["history"]
    assert len(history) == 1 and history[0]["subject"] == "yont.io hes-a"
    msg = {
        "id": str(uuid4()),
        "recipients": ["a@yont-io.test", "b@yont-io.test", "a@yont-io.test"],
        "subject": "Update",
        "body": "Test",
    }
    for _ in range(2):
        assert c.post(ADMIN + "/mail/messages", json=msg).json() == {"queued": 2}
    assert len(c.get(ADMIN + "/mail").json()["history"]) == 3
    assert c.post(ADMIN + "/mail/messages", json={**msg, "body": "changed"}).status_code == 409
    assert c.put(ADMIN + "/mail/service", json={"enabled": False}).is_success
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    assert send_one() is None
    assert c.post(ADMIN + "/mail/messages", json={**msg, "id": str(uuid4())}).status_code == 409
    assert c.delete(f"{ADMIN}/mail/templates/{t}").status_code == 204
    assert c.get(ADMIN + "/mail").json()["rules"] == []


def test_blob_inventory_finds_a_wave_and_opens_its_authorized_plot(installation, login):
    import hashlib
    import struct

    from yont_io.domain.conditioning import put_wave

    c = installation
    login(c, "engineer")
    payload = struct.pack("<16d", *range(16))
    digest = hashlib.sha256(payload).hexdigest()
    with connect() as db:
        wave = put_wave(db, "hes-a", "generator-1", "test", "epoch", datetime.now(UTC), list(range(16)), 512)
    result = c.get(ADMIN + "/storage", params={"kind": "waveform", "q": digest[:24].upper()}).json()
    assert result["count"] == 1 and result["bytes"] == len(payload)
    assert result["items"][0]["id"] == str(wave) and result["items"][0]["equipment_id"] == "generator-1"
    assert c.get(ADMIN + "/storage", params={"kind": "attachment", "q": digest}).json()["count"] == 0
    plot = c.get(API + f"/condition/waves/{wave}/plot.svg?site_id=hes-a&equipment_id=generator-1")
    assert plot.is_success and "svg" in plot.headers["content-type"]


def test_an_equipment_admin_manages_only_accounts_within_that_equipment(installation, login):
    login(installation, "operator")
    login(installation, "engineer")
    grants = "/api/v1/admin/access/users/"
    body = {"site_id": settings.site_id, "roles": ["operator"], "equipment_ids": ["generator-1"], "active": True}
    assert installation.patch(grants + "operator", json=body).status_code == 200
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['generator-1'] WHERE subject='engineer'")
        db.execute(
            """INSERT INTO sw_user(subject,display_name,roles,sites) VALUES
               ('wide','wide',ARRAY['operator'],ARRAY[%s]), ('peer','peer',ARRAY['admin'],ARRAY[%s])""",
            (settings.site_id, settings.site_id),
        )
        db.execute("UPDATE sw_user SET equipment=ARRAY['generator-1'] WHERE subject='peer'")
    assert installation.patch(grants + "operator", json=body).status_code == 200
    assert installation.patch(grants + "wide", json=body).status_code == 403
    assert installation.patch(grants + "peer", json=body).status_code == 403
    source = {"site_id": settings.site_id, "active": False}
    assert installation.patch("/api/v1/admin/access/sources/pg-report", json=source).status_code == 403
    prefs = installation.get("/api/v1/admin/portal").json()
    assert installation.patch("/api/v1/admin/portal", json=prefs).status_code == 403

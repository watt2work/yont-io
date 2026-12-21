"""Regressions for alarm outbox, current test SHA and authenticated webhook deliveries."""

import hashlib
import hmac
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from yont_io.config import settings
from yont_io.db import connect
from yont_io.domain.store import ingest
from yont_io.notifications import send_one


def test_alarm_mail_is_scoped_and_idempotent(installation, login, monkeypatch):
    c = installation
    login(c, "operator")
    assert c.get("/api/v1/admin/portal/mail").status_code == 403
    login(c, "engineer")
    url = "/api/v1/admin/portal/mail"
    cfg = {
        "recipient": "watch@yont-io.test",
        "subject_template": "{equipment} · {transition}",
        "enabled": True,
        "revision": 0,
    }
    assert c.put(url, json={**cfg, "recipient": "external@example.com"}).status_code == 422
    assert c.put(url, json=cfg).status_code == 200
    assert c.put(url, json=cfg).status_code == 409
    stamp = datetime(2030, 1, 1, tzinfo=UTC)
    event = {
        "site_id": "hes-a",
        "equipment_id": "mail-probe-unit",
        "source": "pg-report",
        "epoch": uuid4().hex,
        "record_id": "1",
        "revision": 1,
        "source_time": stamp.isoformat(),
        "signal": "bearing_temperature",
        "value": 90,
        "unit": "°C",
        "quality": "good",
    }
    with connect() as db:
        assert ingest(db, event)["result"] == "accepted"
        assert ingest(db, event)["result"] == "duplicate"
        assert (
            ingest(
                db,
                {
                    **event,
                    "record_id": "2",
                    "source_time": (stamp + timedelta(minutes=1)).isoformat(),
                    "value": 70,
                },
            )["result"]
            == "accepted"
        )
        rows = db.execute("SELECT id,transition_id FROM sw_mail_delivery ORDER BY next_at").fetchall()
    assert len(rows) == 2 and len({r["transition_id"] for r in rows}) == 2
    login(c, "operator")
    assert {str(r["transition_id"]) for r in rows} <= {
        r["transition_id"] for r in c.get("/api/v1/notifications").json()["items"]
    }
    if port := os.getenv("YONT_IO_TEST_POSTFIX_PORT"):
        monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
        monkeypatch.setattr(settings, "smtp_port", int(port))
        monkeypatch.setattr(settings, "smtp_starttls", False)
        results = [send_one(), send_one()]
        assert all(item["state"] == "delivered" for item in results) and send_one() is None
        ids = {f"<{r['id']}@yont-io.local>" for r in rows}
        sink = Path(os.environ["YONT_IO_TEST_MAIL_CAPTURE"])
        deadline = monotonic() + 15
        while monotonic() < deadline:
            messages = [json.loads(s) for s in sink.read_text().splitlines()]
            captured = [m for m in messages if m["message_id"] in ids]
            if len(captured) >= len(ids):
                break
            sleep(0.2)
        assert {m["message_id"] for m in captured} == ids and len(captured) == 2
        if dest := os.getenv("YONT_IO_MAIL_REPORT"):
            Path(dest).write_text(
                json.dumps(
                    {
                        "site": "hes-a",
                        "source": "committed historian alarms",
                        "transitions": ["opened", "returned_to_normal"],
                        "duplicate_initial_sample": True,
                        "queued": 2,
                        "delivered_to_local_postfix": 2,
                        "distinct_captured_message_ids": sorted(ids),
                        "recipient": "watch@yont-io.test",
                    },
                    indent=2,
                )
                + "\n"
            )


def test_webhook_requires_signature_and_test_of_current_commit(installation, login, monkeypatch):
    c = installation
    login(c, "engineer")
    fid = c.post(
        "/api/v1/feedback",
        json={"site_id": settings.site_id, "title": "Flow", "kind": "bug", "description": ""},
    ).json()["id"]
    c.patch("/api/v1/feedback/" + fid, json={"status": "accepted"}).raise_for_status()
    secret = uuid4().hex
    monkeypatch.setattr(settings, "forge_webhook_secret", secret)
    monkeypatch.setattr(settings, "forge_repositories", ["org/sample"])

    def hook(event, payload, delivery=None, valid=True):
        body = json.dumps({"repository": {"full_name": "org/sample"}, **payload}).encode()
        sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return c.post(
            "/api/v1/integrations/forgejo",
            content=body,
            headers={
                "x-forgejo-event": event,
                "x-forgejo-delivery": delivery or str(uuid4()),
                "x-forgejo-signature": sig if valid else "0" * 64,
            },
        )

    def push(sha):
        return {"ref": "refs/heads/feedback/" + fid, "after": sha}

    first, second = "a" * 40, "b" * 40
    delivery = str(uuid4())
    assert hook("push", push(first), valid=False).status_code == 401
    assert hook("push", push(first), delivery).json()["applied"] == "change"
    assert hook("push", push(first), delivery).json()["status"] == "duplicate"
    assert hook("push", push(second), delivery).status_code == 409

    def run(sha):
        return {
            "workflow_run": {
                "id": 45,
                "head_sha": sha,
                "head_branch": "feedback/" + fid,
                "conclusion": "success",
            }
        }

    assert hook("workflow_run", run(first)).json()["applied"] == "test"
    assert hook("push", push(second)).json()["applied"] == "change"
    assert hook("workflow_run", run(first)).json()["applied"] is None
    row = next(x for x in c.get("/api/v1/feedback").json()["items"] if x["id"] == fid)
    assert row["status"] == "in_progress" and row["test_ref"] is None
    assert hook("workflow_run", run(second)).json()["applied"] == "test"


def test_source_equipment_grants_apply_before_historian_commit(installation, login):
    c = installation
    login(c, "engineer")
    admin = "/api/v1/admin/access/sources/pg-report"
    entry = {"site_id": "hes-a", "active": True}
    with connect() as db:
        assert db.execute("SELECT equipment_ids FROM sw_source WHERE source_id='pg-report'").fetchone()[
            "equipment_ids"
        ] == ["generator-1"]
    headers = {"X-YONT-IO-Proxy-Token": settings.proxy_token, "X-YONT-IO-Client-CN": "hes-a.pg-report"}
    event = {
        "site_id": "hes-a",
        "equipment_id": "generator-1",
        "source": "pg-report",
        "epoch": "scope-regression",
        "record_id": "1",
        "revision": 1,
        "source_time": "2026-11-25T12:00:00Z",
        "value": 48,
        "signal": "active_power",
        "unit": "MW",
        "quality": "good",
    }
    with __import__("pytest").MonkeyPatch.context() as m:
        m.setattr(settings, "proxy_token", "local-transport-" + uuid4().hex)
        headers["X-YONT-IO-Proxy-Token"] = settings.proxy_token
        route = "/api/v1/ingest/measurements"
        assert (
            c.post(
                route,
                json={"records": [event, {**event, "equipment_id": "control-1", "record_id": "2"}]},
                headers=headers,
            ).status_code
            == 403
        )
        with connect() as db:
            assert (
                db.execute(
                    "SELECT count(*) AS n FROM source_records WHERE epoch='scope-regression'"
                ).fetchone()["n"]
                == 0
            )
        assert c.post(route, json=event, headers=headers).status_code == 200
        assert c.patch(admin, json={**entry, "equipment_ids": []}).status_code == 200
        from yont_io.install import initialize_install

        initialize_install()
        assert c.post(route, json=event, headers=headers).status_code == 403
        assert c.patch(admin, json={**entry, "equipment_ids": ["unknown"]}).status_code == 422
        assert c.patch(admin, json={**entry, "equipment_ids": ["generator-1"]}).status_code == 200
        assert c.post(route, json=event, headers=headers).json()["receipts"][0]["result"] == "duplicate"

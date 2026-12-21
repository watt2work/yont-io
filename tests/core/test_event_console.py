import csv
import io
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from yont_io.config import settings
from yont_io.db import connect
from yont_io.domain.store import ingest
from yont_io.event_reports import enqueue_due, prepare_delivery

ROOT = "/api/v1/events/console"


def thermal(db, at, temp, key):
    ingest(
        db,
        dict(
            site_id="hes-a",
            equipment_id="generator-1",
            source="pg-report",
            signal="bearing_temperature",
            epoch="events-console",
            record_id=key,
            revision=1,
            value=temp,
            unit="°C",
            quality="good",
            source_time=at.isoformat(),
        ),
    )


def test_console_occurrences_actions_filters_and_audit(installation, login):
    c = installation
    login(c, "operator")
    now = datetime.now(UTC)
    start = now - timedelta(hours=4)
    q = {
        "start": start.isoformat(),
        "end": (now + timedelta(minutes=1)).isoformat(),
        "equipment": "generator-1",
    }
    cursor = c.post(ROOT + "/pulse", json={}).json()["checkpoints"]
    with connect() as db:
        for i, value in enumerate((70, 84, 72, 85, 73, 86)):
            thermal(db, start + timedelta(minutes=i * 15), value, str(i))
    result = c.post(ROOT + "/list", json={**q, "search": "bearing-thermal-v1", "limit": 2})
    assert result.status_code == 200, result.text
    data = result.json()
    last, prior = data["items"]
    assert data["counts"]["all"] == 3 and data["attention"] >= 1 and data["more"]
    assert last["times_fired"] >= 3 and last["severity"] == "critical" and last["state"] == "open"
    second = c.post(
        ROOT + "/list",
        json={
            **q,
            "search": "bearing-thermal-v1",
            "before": {k: prior[k] for k in ("opened_at", "alarm_id", "site_id")},
        },
    )
    assert len(second.json()["items"]) == 1 and not second.json()["more"]
    middle = {
        **q,
        "start": (start + timedelta(minutes=20)).isoformat(),
        "end": (start + timedelta(minutes=29)).isoformat(),
        "search": "bearing-thermal-v1",
    }
    assert not c.post(ROOT + "/list", json=middle).json()["items"]
    assert len(c.post(ROOT + "/list", json={**middle, "covers": "overlap"}).json()["items"]) == 1
    aid = last["alarm_id"]
    path = ROOT + "/" + aid
    for kind in ("watch", "favorite"):
        assert c.put(path + "/mark", json={"kind": kind, "enabled": True}).is_success
    pulse = c.post(ROOT + "/pulse", json={"checkpoints": cursor}).json()
    assert any(a["alarm_id"] == aid and a["watched"] and a["absence"] == 900 for a in pulse["arrivals"])
    assert not c.post(ROOT + "/pulse", json={"checkpoints": pulse["checkpoints"]}).json()["arrivals"]
    assert len(c.post(ROOT + "/list", json={**q, "category": "favorites"}).json()["items"]) == 1
    for kind, note in [("acknowledge", ""), ("comment", "Checked bearing")]:
        assert (
            c.post(
                "/api/v1/events/" + aid + "/actions",
                json={
                    "site_id": "hes-a",
                    "action_id": str(uuid4()),
                    "action": kind,
                    "details": {"note": note},
                },
            ).json()["status"]
            == "confirmed"
        )
    detail = c.get(path + "/analysis").json()
    assert detail["tags"] and detail["previous"]["count"] >= 2
    assert detail["event"]["acknowledged_by"] == detail["event"]["commented_by"] == "operator"
    h = c.get(path + "/history").json()
    intervals = c.get(path + "/intervals", params={"as_of": h["as_of"], "period": "24h"}).json()["items"]
    assert h["periods"]["24h"]["count"] == len(intervals)
    assert abs(h["periods"]["24h"]["duration"] - sum(i["duration"] for i in intervals)) <= len(intervals)
    groups = c.post(ROOT + "/summary", json={**q, "row": "unit", "column": "severity"}).json()["groups"]
    assert any(g["count"] >= 3 and g["col"] == "critical" for g in groups)
    exported = c.post(ROOT + "/export", json={**q, "category": "favorites"})
    records = list(csv.DictReader(io.StringIO(exported.text)))
    assert len(records) == 1 and records[0]["Annotation-Reason"] == "Checked bearing"
    logged = c.get(ROOT + "/log", params={k: q[k] for k in ("start", "end")}).json()["items"]
    assert {
        "acknowledge",
        "comment",
        "analysis",
        "history",
        "favorite_on",
        "watch_on",
        "export",
        "opened",
    } <= {r["action"] for r in logged}
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['control-1'] WHERE subject='operator'")
    assert c.get(path + "/analysis").status_code == 403
    assert not c.post(ROOT + "/list", json={**q, "equipment": ""}).json()["items"]
    assert c.post(ROOT + "/export", json=q).status_code == 403


def test_live_demo_and_recovery_have_distinct_notifications(installation, login, monkeypatch):
    client = installation
    login(client, "operator")
    proxy = uuid4().hex
    monkeypatch.setattr(settings, "proxy_token", proxy)
    headers = {"X-YONT-IO-Proxy-Token": proxy, "X-YONT-IO-Client-CN": "hes-a.pg-report"}
    checkpoint = client.post(ROOT + "/pulse", json={}).json()["checkpoints"]
    since = datetime.now(UTC) - timedelta(minutes=9)
    for i, (fleet, marked, value, audible) in enumerate(
        [
            (False, True, 71, False),
            (False, True, 85, False),
            (True, False, 71, False),
            (True, False, 85, False),
            (True, True, 71, False),
            (True, True, 85, True),
        ]
    ):
        monkeypatch.setattr(settings, "fleet_demo", fleet)
        sample = dict(
            site_id="hes-a",
            equipment_id="generator-1",
            source="pg-report",
            signal="bearing_temperature",
            epoch="http-ticks",
            record_id=str(i),
            revision=1,
            quality="good",
            unit="°C",
            value=value,
            source_time=(since + timedelta(minutes=i)).isoformat(),
        )
        response = client.post(
            "/api/v1/ingest/measurements",
            json={"records": [sample], "live_demo_tick": marked},
            headers=headers,
        )
        assert response.is_success, response.text
        pulse = client.post(ROOT + "/pulse", json={"checkpoints": checkpoint}).json()
        assert bool(pulse["arrivals"]) == audible
        checkpoint = pulse["checkpoints"]


def test_filtered_schedule_rechecks_grants_and_enqueues_once(installation, login):
    client = installation
    login(client, "operator")
    payload = {
        "id": str(uuid4()),
        "name": "Bearing shift",
        "recipient": "shift@yont-io.test",
        "frequency": "daily",
        "lookback_hours": 24,
        "filters": {"equipment": "generator-1", "search": "no match"},
    }
    assert client.post(ROOT + "/reports", json=payload).status_code == 201
    assert client.post(ROOT + "/reports", json=payload).status_code == 201
    assert (
        client.post(ROOT + "/reports", json={**payload, "recipient": "outside@example.com"}).status_code
        == 422
    )
    with connect() as db:
        db.execute("UPDATE sw_event_report SET next_at=now()-interval '1 minute'")
        enqueue_due(db)
        enqueue_due(db)
        runs = db.execute("SELECT delivery_id AS id FROM sw_event_report_run").fetchall()
        assert len(runs) == 1
        body = prepare_delivery(db, runs[0])
        assert "Turbine/Unit" in body["csv"] and len(body["csv"].splitlines()) == 1
        db.execute("UPDATE sw_user SET equipment=ARRAY['control-1'] WHERE subject='operator'")
    from unittest.mock import patch

    from yont_io.notifications import send_one

    with patch.object(settings, "smtp_host", "localhost"):
        assert send_one()["state"] == "review"
    assert client.get(ROOT + "/reports").json()["items"][0]["delivery"] == "review"


def test_report_delivers_filtered_csv_to_loopback_mailbox(installation, login, tmp_path, monkeypatch):
    import subprocess
    import sys
    from email import policy
    from email.parser import BytesParser

    from yont_io.notifications import send_one

    client = installation
    login(client, "operator")
    now = datetime.now(UTC)
    with connect() as db:
        for i, value in enumerate((70, 84, 72)):
            thermal(db, now - timedelta(minutes=4 - i), value, f"mail-{i}")
    payload = {
        "id": str(uuid4()),
        "name": "Thermal shift",
        "recipient": "watch@yont-io.test",
        "frequency": "hourly",
        "lookback_hours": 1,
        "filters": {"equipment": "generator-1", "search": "bearing-thermal-v1", "category": "closed"},
    }
    assert client.post(ROOT + "/reports", json=payload).is_success
    with connect() as db:
        db.execute("UPDATE sw_event_report SET next_at=now()")
    # Reuse the repository's isolated SMTP sink and retain its received MIME envelope for assertions.
    sink = """
import asyncio, sys
from pathlib import Path
from email import message_from_bytes
from ops.observe import heartbeat
heartbeat.base = Path(sys.argv[1])
def capture(raw):
    (heartbeat.base / 'received.eml').write_bytes(raw)
    return message_from_bytes(raw)
heartbeat.message_from_bytes = capture
async def run():
    async with await asyncio.start_server(heartbeat.smtp, '127.0.0.1', 0) as server:
        print(server.sockets[0].getsockname()[1], flush=True)
        await server.serve_forever()
asyncio.run(run())
"""
    proc = subprocess.Popen([sys.executable, "-c", sink, str(tmp_path)], stdout=subprocess.PIPE, text=True)
    try:
        monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
        monkeypatch.setattr(settings, "smtp_port", int(proc.stdout.readline().strip()))
        monkeypatch.setattr(settings, "smtp_starttls", False)
        delivered = send_one()
        assert delivered["state"] == "delivered" and send_one() is None
        msg = BytesParser(policy=policy.default).parsebytes((tmp_path / "received.eml").read_bytes())
        assert msg["Message-ID"] == f"<{delivered['id']}@yont-io.local>"
        assert msg["Subject"] == "yont.io Events · Thermal shift"
        (attachment,) = msg.iter_attachments()
        assert attachment.get_filename().endswith(".csv")
        rows = list(csv.DictReader(io.StringIO(attachment.get_payload(decode=True).decode("utf-8"))))
        assert len(rows) == 1 and rows[0]["Event"] == "bearing_temperature"
        assert rows[0]["Severity"] == "critical" and rows[0]["Status"] == "normal"
        assert client.get(ROOT + "/reports").json()["items"][0]["delivery"] == "delivered"
    finally:
        proc.terminate()
        proc.wait(timeout=5)

import io
import json
import zipfile
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from yont_io import ai
from yont_io.config import settings
from yont_io.db import connect

BASE = "/api/v1/feedback"
POLICY = "/api/v1/admin/development/feedback-policy"
PLAN = json.dumps(
    {"problem": "Unit missing", "implementation": "Implementation plan", "acceptance_test": "Shows MW"}
)
CODE = json.dumps(
    {
        "source_path": "power.py",
        "source_code": "def unit(): return 'MW'",
        "test_path": "test_power.py",
        "test_code": "assert unit() == 'MW'",
    }
)


def output(body):
    return PLAN if body["response_format"]["json_schema"]["name"] == "feedback_plan" else CODE


def new(**extra):
    return {
        "id": str(uuid4()),
        "site_id": settings.site_id,
        "module": "trend",
        "kind": "bug",
        "title": "Trend unit",
        "description": "Display MW in the chart legend.",
        **extra,
    }


def test_blob_roundtrip_atomic_edits_and_scope(installation, login):
    c = installation
    login(c, "operator")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("note.txt", "example")
    payload = stream.getvalue()
    blob = str(uuid4())
    path = BASE + "/blobs/" + blob
    params = {"site_id": settings.site_id, "filename": "kanıt.zip"}
    assert c.put(path, params=params, content=b"invalid").status_code == 422
    assert c.put(path, params=params, content=payload).json()["media_type"] == "application/zip"
    assert c.put(path, params=params, content=payload).json()["id"] == blob
    login(c, "engineer")
    theft = new(blob_ids=[blob])
    assert c.post(BASE, json=theft).status_code == 422
    assert c.get(BASE + "/" + theft["id"]).status_code == 404
    login(c, "operator")
    body = new(blob_ids=[blob], equipment_id="generator-1")
    item_path = BASE + "/" + body["id"]
    c.post(BASE, json=body).raise_for_status()
    assert c.post(BASE, json=body).json()["id"] == body["id"]
    assert c.post(BASE, json={**body, "title": "Conflicting retry"}).status_code == 409
    attachment = c.get(item_path + "/blobs/" + blob)
    assert attachment.content == payload and "attachment" in attachment.headers["content-disposition"]
    assert c.get(item_path).json()["blobs"][0]["filename"] == params["filename"]
    assert "payload" not in c.get(BASE).text
    edit = dict(
        title="Revised",
        description="Revised instructions",
        kind="feature",
        module="explorer",
        blob_ids=[blob],
        revision=1,
    )
    assert c.put(item_path, json=edit).status_code == 200
    assert c.put(item_path, json=edit).status_code == 409
    assert c.patch(item_path, json={"status": "accepted"}).status_code == 403
    assert c.post(item_path + "/fde").status_code == 403
    assert c.get(POLICY).status_code == 403
    login(c, "engineer")
    other = c.post(BASE, json=new()).json()["id"]
    with connect() as db:
        db.execute("UPDATE sw_user SET roles=ARRAY['fde'] WHERE subject='engineer'")
    assert c.put(item_path, json={**edit, "revision": 2}).status_code == 403
    assert c.delete(item_path).status_code == 403
    with connect() as db:
        db.execute(
            "UPDATE sw_user SET roles=ARRAY['admin'],equipment=ARRAY['control-1'] WHERE subject='engineer'"
        )
    assert c.get(item_path + "/blobs/" + blob).status_code == 403
    assert body["id"] not in [r["id"] for r in c.get(BASE).json()["items"]]
    login(c, "operator")
    assert c.delete(BASE + "/" + other).status_code == 404
    assert c.delete(item_path).status_code == 204
    assert c.get(item_path + "/blobs/" + blob).status_code == 404
    with connect() as db:
        assert not db.execute("SELECT id FROM sw_feedback_blob WHERE id=%s", (blob,)).fetchone()


def test_message_routing_and_lifecycle(installation, login):
    c = installation
    login(c, "operator")
    ident = c.post(BASE, json=new(equipment_id="generator-1")).json()["id"]
    path = BASE + "/" + ident
    assert c.post(path + "/messages", json={"kind": "question", "body": "Which unit?"}).status_code == 403
    login(c, "engineer")
    # Administration alone grants full feedback management.
    with connect() as db:
        db.execute("UPDATE sw_user SET roles=ARRAY['admin'] WHERE subject='engineer'")
        aid = uuid4()
        db.execute(
            """INSERT INTO alarms(alarm_id,site_id,equipment_id,signal,state,opened_at,evidence)
            VALUES (%s,%s,'generator-1','bearing_temperature','open',now(),'{}')""",
            (aid, settings.site_id),
        )
    assert c.put(path + "/alarm", json={"alarm_id": str(uuid4())}).status_code == 404
    assert c.put(path + "/alarm", json={"alarm_id": str(aid)}).json()["equipment_id"] == "generator-1"
    c.put(path + "/alarm", json={"alarm_id": str(aid)}).raise_for_status()
    c.post(path + "/messages", json={"kind": "question", "body": "Which unit?"}).raise_for_status()
    for state in ["accepted", "in_progress", "tested", "released", "closed", "in_progress"]:
        c.patch(
            path, json={"status": state, "change_ref": "code", "test_ref": "passed", "release_ref": "v1"}
        ).raise_for_status()
    row = c.get(BASE).json()["items"][0]
    assert [e["status"] for e in row["events"] if e["kind"] == "status"] == [
        "open",
        "accepted",
        "in_progress",
        "tested",
        "released",
        "closed",
        "in_progress",
    ]
    assert sum(e["kind"] == "route" for e in row["events"]) == 1
    login(c, "operator")
    assert c.get("/api/v1/notifications").json()["feedback"][0]["id"] == ident
    c.post(path + "/messages", json={"kind": "reply", "body": "MW."}).raise_for_status()
    assert c.get("/api/v1/notifications").json()["feedback"] == []
    assert [m["body"] for m in c.get(path).json()["messages"]] == ["Which unit?", "MW."]


def test_fde_resumes_a_partial_run_and_keeps_real_cost(installation, login, monkeypatch):
    c = installation
    login(c, "engineer")
    policy = c.get(POLICY).json()
    p = {
        **policy,
        "template": "Investigate this request and produce code.",
        "input_price": "2",
        "output_price": "8",
        "currency": "TRY",
        "target_hours": 48,
    }
    assert c.put(POLICY, json=p).json()["revision"] == 1
    assert c.put(POLICY, json=p).status_code == 409
    item = c.post(BASE, json=new()).json()
    assert item["target_hours"] == 48
    path = BASE + "/" + item["id"]
    calls = []

    def invoke(task, url, body, entry):
        calls.append(body)
        assert task == "code" and body["temperature"] == 0 and body["seed"] == 42
        if len(calls) == 2:
            raise HTTPException(503, "Yerel model hizmeti yanıt vermedi.")
        count = 32 if len(calls) == 1 else 70
        return {
            "choices": [
                {
                    "message": {"content": output(body)},
                    "finish_reason": "length" if len(calls) == 3 else "stop",
                }
            ],
            "usage": {"prompt_tokens": count, "completion_tokens": 8},
        }

    monkeypatch.setattr(ai, "invoke", invoke)
    sid = c.post(path + "/fde").json()["session_id"]
    first = c.get(path + "/runs").json()["items"][0]
    assert "Implementation plan" in first["plan"] and first["status"] == "failed"
    assert Decimal(first["cost"]) == Decimal("0.000128")
    assert c.post(path + "/fde").json()["session_id"] == sid
    truncated = c.get(path + "/runs").json()["items"][0]
    assert truncated["status"] == "failed" and truncated["code"] is None
    assert Decimal(truncated["cost"]) == Decimal("0.000332")
    assert c.post(path + "/fde").json()["session_id"] == sid
    assert c.post(path + "/fde").json()["session_id"] == sid and len(calls) == 4
    last = c.get(path + "/runs").json()["items"][0]
    assert last["status"] == "completed" and "return 'MW'" in last["code"] and "assert unit()" in last["code"]
    assert item["title"] in last["prompt"] and p["template"] in last["prompt"]
    assert last["plan"] in calls[2]["messages"][1]["content"] and "trend" in last["prompt"]
    expected = Decimal("0.000536")
    assert Decimal(last["cost"]) == expected
    c.put(POLICY, json={**p, "revision": 1, "output_price": "100"}).raise_for_status()
    assert Decimal(c.get(BASE).json()["items"][0]["costs"][0]["total"]) == expected
    # Different content creates a new run and preserves both usage ledgers.
    c.put(
        path,
        json={
            "title": "Updated",
            "module": "trend",
            "kind": "bug",
            "description": "Different brief",
            "revision": 1,
        },
    ).raise_for_status()
    assert c.post(path + "/fde").json()["session_id"] != sid
    assert len(c.get(path + "/runs").json()["items"]) == 2
    c.delete(path).raise_for_status()


def test_unpriced_usage_and_incomplete_metering(installation, login, monkeypatch):
    c = installation
    login(c, "engineer")
    path = BASE + "/" + c.post(BASE, json=new()).json()["id"]

    def completed(task, url, body, entry):
        return {
            "choices": [
                {
                    "message": {"content": output(body)},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 2},
        }

    monkeypatch.setattr(ai, "invoke", completed)
    c.post(path + "/fde").raise_for_status()
    assert c.get(path + "/runs").json()["items"][0]["cost"] is None
    p = c.get(POLICY).json()
    c.put(POLICY, json={**p, "currency": "EUR", "input_price": 1, "output_price": 5}).raise_for_status()
    run = c.get(path + "/runs").json()["items"][0]
    assert run["currency"] == "EUR" and Decimal(run["cost"]) == Decimal("0.000040")
    monkeypatch.setattr(
        ai,
        "invoke",
        lambda task, url, body, entry: {"choices": [{"message": {"content": output(body)}}]},
    )
    item = c.post(BASE, json=new()).json()
    c.post(BASE + "/" + item["id"] + "/fde").raise_for_status()
    unmetered = c.get(BASE + "/" + item["id"] + "/runs").json()["items"][0]
    assert unmetered["status"] == "completed" and unmetered["cost"] is None


def test_pagination_and_legacy_history(installation, login):
    from pathlib import Path

    c = installation
    login(c, "engineer")
    with connect() as db:
        for _ in range(4):
            db.execute(
                "INSERT INTO sw_feedback(id,site_id,owner,title,description,kind) VALUES(%s,%s,'engineer','Old','','bug')",
                (uuid4(), settings.site_id),
            )
        legacy = db.execute("SELECT id FROM sw_feedback LIMIT 1").fetchone()["id"]
        db.execute("UPDATE sw_feedback SET status='released' WHERE id=%s", (legacy,))
        db.execute("DELETE FROM sw_feedback_event WHERE feedback_id=%s", (legacy,))
        feedback_sql = Path("server/yont_io/migrations/site/0001_feedback.sql").read_text()
        db.execute(feedback_sql)
        db.execute(feedback_sql)
    old = next(r for r in c.get(BASE).json()["items"] if r["id"] == str(legacy))
    assert [(e["status"], e["kind"]) for e in old["events"]] == [("open", "status"), ("released", "snapshot")]
    first = c.get(BASE, params={"limit": 2}).json()
    second = c.get(BASE, params={"limit": 2, **first["next"]}).json()
    assert len({r["id"] for r in first["items"] + second["items"]}) == 4 and second["next"] is None

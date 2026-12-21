"""The hosted trial is a synthetic-case grant, independent of plant and administrator roles."""

import hashlib

from fastapi.testclient import TestClient
from yont_io.config import settings
from yont_io.main import app

ROOT = "/api/v1/santralpilot"


def test_trial_lifecycle_and_native_worker(installation, login, monkeypatch):
    key = "demo-worker-" + "x" * 48
    monkeypatch.setattr(settings, "sp_mac_verifier", hashlib.sha256(key.encode()).hexdigest())
    member, admin = TestClient(app), TestClient(app)
    assert member.get(ROOT).status_code == 401
    login(member, "operator")
    login(admin, "engineer")
    assert member.get(ROOT).json()["access"] == "none"
    run = {"kind": "trial", "language": "tr"}
    assert member.post(ROOT + "/runs", json=run).status_code == 403
    for _ in range(2):
        assert member.post(ROOT + "/requests").json()["access"] == "pending"
    assert member.get(ROOT + "/requests").status_code == 403
    pending = admin.get(ROOT + "/requests").json()
    assert [r["subject"] for r in pending] == ["operator"]
    decision = ROOT + "/requests/operator"
    assert member.put(decision, json={"state": "approved", "days": 1}).status_code == 403
    assert admin.put(decision, json={"state": "approved", "days": 1}).status_code == 200
    assert member.post(ROOT + "/runs", json={"kind": "train", "language": "tr"}).status_code == 403
    assert member.post(ROOT + "/runs", json={**run, "alarm_id": "foreign"}).status_code == 422
    assert member.post(ROOT + "/machine/lease").status_code == 401
    from yont_io.santralpilot import ADAPTER

    auth = {"Authorization": "Bearer " + key, "X-SantralPilot-Adapter": ADAPTER}
    sample = {"ram_used": 4000, "ram_total": 6000, "gpu_used": 1200, "gpu_pct": 0}
    assert TestClient(app).get(ROOT + "/resources").status_code == 401
    member.post(ROOT + "/machine/telemetry", headers=auth, json=sample).raise_for_status()
    assert member.post(ROOT + "/machine/telemetry", headers=auth, json={**sample, "gpu_total": 6000}).status_code == 422
    assert member.post(ROOT + "/machine/telemetry", headers=auth, json={**sample, "ram_used": 7000}).status_code == 422
    telemetry = member.get(ROOT + "/resources?minutes=15").json()
    assert telemetry["samples"][-1]["worker"] == "inference-mac" and telemetry["samples"][-1]["gpu_pct"] == 0
    assert "gpu_total" not in telemetry["samples"][-1]
    assert admin.post(ROOT + "/machine/lease").status_code == 401
    assert member.post(ROOT + "/machine/lease", headers=auth).json() is None
    job = member.post(ROOT + "/runs", json=run).json()
    leased = member.post(ROOT + "/machine/lease", headers=auth).json()
    assert leased["id"] == job["id"] and len(leased["packet"]["readings"]) == 6
    assert "review" not in leased["packet"]
    path = ROOT + "/machine/" + job["id"] + "/finish"
    payload = {
        "lease": leased["lease"],
        "result": {"queue": "engineering", "sources": ["r1", "r2", "r3", "r4", "r5", "r6"], "asof": 0},
    }
    assert member.post(path, json=payload).status_code == 401
    assert admin.post(path, json=payload, headers=auth).status_code == 200
    latest = member.get(ROOT).json()["latest_trial"]
    assert latest["created_at"] <= latest["started_at"] <= latest["updated_at"]
    assert latest["id"] == job["id"] and len(latest["readings"]) == 6 and latest["timing"] is None
    assert latest["reviewed_queue"] == "engineering"
    assert "reviewed_queue" not in leased["packet"]
    from yont_io.db import connect

    with connect() as db:
        db.execute("UPDATE sw_sp_run SET packet=jsonb_set(packet,'{severity}','\"critical\"') WHERE id=%s", (job["id"],))
    assert member.get(ROOT).json()["latest_trial"]["reviewed_queue"] is None
    assert member.get(ROOT + "/runs/" + job["id"]).json()["result"]["queue"] == "engineering"
    assert admin.put(decision, json={"state": "revoked"}).status_code == 200
    assert member.get(ROOT + "/runs/" + job["id"]).status_code == 403
    assert member.get(ROOT + "/resources").status_code == 403
    assert member.get(ROOT).json()["latest_trial"] is None
    assert member.post(ROOT + "/runs", json=run).status_code == 403


def test_revocation_excludes_running_jobs_and_other_lanes(installation, login, monkeypatch):
    from yont_io.db import connect
    from yont_io.santralpilot import ADAPTER

    mac = "mac-" + "m" * 48
    gpu = "gpu-" + "g" * 48
    for name, value in (("sp_mac_verifier", mac), ("sp_gpu_verifier", gpu)):
        monkeypatch.setattr(settings, name, hashlib.sha256(value.encode()).hexdigest())
    member, admin = TestClient(app), TestClient(app)
    login(member, "operator")
    login(admin, "engineer")
    ma = {"Authorization": "Bearer " + mac, "X-SantralPilot-Adapter": ADAPTER}
    ga = {"Authorization": "Bearer " + gpu}
    assert member.post(ROOT + "/machine/lease", headers={"Authorization": "Bearer " + mac}).status_code == 409
    assert member.post(ROOT + "/machine/lease", headers=ga).status_code == 200
    assert member.post(ROOT + "/machine/lease", headers=ma).status_code == 200
    member.post(ROOT + "/requests").raise_for_status()
    decision = ROOT + "/requests/operator"
    admin.put(decision, json={"state": "approved"}).raise_for_status()
    started = member.post(ROOT + "/runs", json={"kind": "trial"}).json()
    assert member.post(ROOT + "/runs", json={"kind": "trial"}).status_code == 409
    assert member.post(ROOT + "/machine/lease", headers=ga).json() is None
    job = member.post(ROOT + "/machine/lease", headers=ma).json()
    assert job["id"] == started["id"]
    renew = ROOT + "/machine/" + job["id"] + "/renew"
    assert member.post(renew, json={"lease": job["lease"]}, headers=ga).status_code == 409
    assert member.post(renew, json={"lease": job["lease"]}, headers=ma).status_code == 200
    admin.put(decision, json={"state": "revoked"}).raise_for_status()
    assert member.post(renew, json={"lease": job["lease"]}, headers=ma).status_code == 409
    assert admin.get(ROOT + "/runs/" + job["id"]).json()["state"] == "cancelled"
    assert member.get(ROOT).json()["readings"] == []
    member.post(ROOT + "/requests").raise_for_status()
    admin.put(decision, json={"state": "approved"}).raise_for_status()
    pending = member.post(ROOT + "/runs", json={"kind": "trial"}).json()
    with connect() as db:
        db.execute("UPDATE sw_sp_access SET expires_at=now() WHERE subject='operator'")
    assert member.get(ROOT).json()["access"] == "expired"
    assert member.post(ROOT + "/machine/lease", headers=ma).json() is None
    assert admin.get(ROOT + "/runs/" + pending["id"]).json()["state"] == "cancelled"
    training = admin.post(ROOT + "/runs", json={"kind": "train"}).json()
    assert member.get(ROOT + "/runs/" + training["id"]).status_code == 404
    leased = member.post(ROOT + "/machine/lease", headers=ga).json()
    assert leased["kind"] == "train" and leased["id"] == training["id"] and leased["timing_version"] == 1
    duration = {"host_ms": 1600, "train_ms": 1100}
    member.post(ROOT + "/machine/" + leased["id"] + "/finish", headers=ga, json={
        "lease": leased["lease"], "timing": duration, "result": {
            "steps": 20, "changed_tensors": 256, "data_sha256": "1" * 64, "adapter_sha256": "2" * 64,
        },
    }).raise_for_status()
    assert admin.get(ROOT + "/runs/" + leased["id"]).json()["timing"] == duration

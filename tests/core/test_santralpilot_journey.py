"""Per-run synthetic C01 geometry and execution provenance."""
import hashlib
import json
from pathlib import Path

from fastapi.responses import Response
from fastapi.testclient import TestClient
from yont_io import report_voice
from yont_io.config import settings
from yont_io.main import app
from yont_io.santralpilot import ADAPTER

ROOT = "/api/v1/santralpilot"


def test_scoped_trace_replay_and_revocation(installation, login, monkeypatch):
    key = "test-worker-" + "w" * 36
    monkeypatch.setattr(settings, "sp_mac_verifier", hashlib.sha256(key.encode()).hexdigest())
    auth = {"Authorization": "Bearer " + key, "X-SantralPilot-Adapter": ADAPTER}
    admin, visitor = TestClient(app), TestClient(app)
    login(admin, "engineer")
    login(visitor, "operator")
    assert visitor.get(ROOT).json()["preview_scope"] is None
    visitor.post(ROOT + "/requests").raise_for_status()
    admin.put(ROOT + "/requests/operator", json={"state": "approved"}).raise_for_status()
    preview = visitor.get(ROOT).json()["preview_scope"]
    fleet = json.loads((Path(__file__).resolve().parents[2] / "ops/demo/fleet.json").read_text())
    site = next(s for s in fleet if s["id"] == preview["site_id"])
    assert preview["revision"] and preview["synthetic"] and preview["coordinates"] == site["coordinates"]
    assert preview["unit_id"] in {u["id"] for u in site["units"]}
    assert preview["part"] == "bearing" and preview["pad_id"] is None
    visitor.post(ROOT + "/machine/lease", headers=auth).raise_for_status()
    ident = visitor.post(ROOT + "/runs", json={"kind": "trial"}).json()["id"]
    path = ROOT + "/runs/" + ident
    speech = path + "/speech"
    spoken = []

    async def synthesize(body):
        spoken.append(body.text)
        return Response(b"fixture", media_type="audio/wav")

    monkeypatch.setattr(report_voice, "synthesize", synthesize)
    assert TestClient(app).post(speech).status_code == 401
    assert visitor.post(speech).status_code == 409
    assert not spoken

    def record():
        return visitor.get(path).json()["journey"]

    assert record()["scope"] == preview
    assert [e["phase"] for e in record()["events"]] == ["queued", "bound"]
    assert admin.post(path + "/views", json={"step": "map"}).status_code == 404
    for _ in range(2):
        visitor.post(path + "/views", json={"step": "map"}).raise_for_status()
    job = visitor.post(ROOT + "/machine/lease", headers=auth).json()
    assert job["journey_version"] == 1 and "journey" not in job["packet"]
    event = ROOT + "/machine/" + ident + "/progress"
    with_lease = {"lease": job["lease"]}
    assert visitor.post(event, json={**with_lease, "phase": "first_output"}).status_code == 401
    for phase in ("evidence_read", "evidence_read", "first_output"):
        visitor.post(event, json={**with_lease, "phase": phase}, headers=auth).raise_for_status()
    visitor.post(ROOT + "/machine/" + ident + "/finish", headers=auth, json={
        **with_lease, "result": {"asof": 0, "sources": [r["id"] for r in job["packet"]["readings"]], "queue": "engineering"}
    }).raise_for_status()
    snapshot = visitor.get(path).json()
    assert snapshot["reviewed_queue"] == "engineering" and len(snapshot["readings"]) == 6
    assert visitor.post(speech, json={"text": "unrelated"}).status_code == 200
    assert spoken == [snapshot["voice_report"]["tr"]]
    assert "11,24" in spoken[0] and "mühendislik" in spoken[0]
    assert visitor.get(ROOT).json()["latest_trial"]["voice_report"] == snapshot["voice_report"]
    events = record()["events"]
    assert [e["phase"] for e in events] == ["queued", "bound", "map", "started", "evidence_read", "first_output", "routed"]
    assert [e["actor"] for e in events] == ["yont-io", "yont-io", "browser", "yont-io", "inference-mac", "inference-mac", "yont-io"]
    assert all(e["seq"] == i and e["at"] for i, e in enumerate(events, 1))
    assert visitor.get(ROOT).json()["latest_trial"]["journey"] == record()
    assert visitor.post(event, json={**with_lease, "phase": "first_output"}, headers=auth).status_code == 409
    second = visitor.post(ROOT + "/runs", json={"kind": "trial"}).json()["id"]
    assert second != ident and len(visitor.get(ROOT).json()["latest_trial"]["journey"]["events"]) == 2
    assert visitor.get(path).json()["journey"]["events"] == events
    admin.put(ROOT + "/requests/operator", json={"state": "revoked"}).raise_for_status()
    assert visitor.get(path).status_code == 403
    assert visitor.post(speech).status_code == 403
    assert len(spoken) == 1
    assert visitor.post(path + "/views", json={"step": "plants"}).status_code == 403
    assert visitor.get(ROOT).json()["preview_scope"] is None

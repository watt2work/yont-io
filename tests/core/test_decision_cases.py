"""Only portal administrators can dispatch the fixed cases to enrolled workers."""
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from yont_io.config import settings
from yont_io.main import app
from yont_io.santralpilot import ADAPTER

ROOT = "/api/v1/santralpilot"
CASES = ROOT + "/cases/"
LEASE = ROOT + "/machine/lease"
REPLY = ROOT + "/machine/case-result"


def test_hosted_cases_keep_training_private_and_use_enrolled_workers(installation, login, monkeypatch):
    import secrets

    guest, member, admin = TestClient(app), TestClient(app), TestClient(app)
    login(member, "operator")
    login(admin, "engineer")
    headers = {"X-YONT-IO-Case": "1"}
    train = CASES + "train/well-now"
    assert guest.post(train, headers=headers).status_code == 401
    assert member.post(train, headers=headers).status_code == 403
    assert admin.post(train).status_code == 403
    assert admin.post(train, headers=headers, json={"command": "anything"}).status_code == 422
    assert admin.post(CASES + "train/unknown", headers=headers).status_code == 404
    assert admin.post(CASES + "infer/well-now", headers=headers).status_code == 409
    assert admin.post(CASES + "speech/well-now", headers=headers).status_code == 409
    assert admin.post(train, headers=headers).status_code == 503

    def enroll(setting):
        secret = secrets.token_hex(24)
        monkeypatch.setattr(settings, setting, hashlib.sha256(secret.encode()).hexdigest())
        return {"Authorization": "Bearer " + secret, "X-SantralPilot-Cases": "1"}

    mac = {**enroll("sp_mac_verifier"), "X-SantralPilot-Adapter": ADAPTER}
    gpu = enroll("sp_gpu_verifier")
    for worker in (mac, gpu):
        assert guest.post(LEASE, headers=worker).json() is None
    point = {"ram_used": 4000, "ram_total": 6000, "cpu_pct": 31.5}
    guest.post(ROOT + "/machine/telemetry", headers=gpu, json=point).raise_for_status()
    assert admin.get(ROOT + "/resources").json()["samples"][-1]["cpu_pct"] == 31.5
    assert guest.post(ROOT + "/machine/telemetry", headers=gpu, json={**point, "cpu_pct": 101}).status_code == 422

    def dispatch(path, worker, result, extra=None):
        with ThreadPoolExecutor(max_workers=1) as pool:
            response = pool.submit(admin.post, path, headers={**headers, **(extra or {})})
            for _ in range(100):
                if response.done():
                    raise AssertionError(response.result().status_code)
                other = mac if worker == gpu else gpu
                assert guest.post(LEASE, headers=other).json() is None
                legacy = {k: v for k, v in worker.items() if k != "X-SantralPilot-Cases"}
                assert guest.post(LEASE, headers=legacy).json() is None
                job = guest.post(LEASE, headers=worker).json()
                if job:
                    break
                time.sleep(.01)
            assert job["kind"] == "decision"
            assert guest.post(LEASE, headers=worker).json() is None
            payload = {"lease": job["lease"], "result": result}
            assert guest.post(REPLY, headers=other, json=payload).status_code == 409
            assert guest.post(REPLY, headers=worker, json=payload).status_code == 200
            assert guest.post(REPLY, headers=worker, json=payload).status_code == 409
            return job["packet"], response.result(timeout=4)

    model = json.dumps({"kind": "well", "rows": 12, "weights": [[0] * 4] * 3})
    digest = hashlib.sha256(model.encode()).hexdigest()
    trained = {"model": model, "sha256": digest, "steps": 160, "loss": [1.1, .04], "device": "CUDA"}
    packet, received = dispatch(train, gpu, trained)
    assert len(packet["rows"]) == 12 and packet["operation"] == "train"
    assert received.json()["sha256"] == digest and "model" not in received.json()
    assert received.headers["cache-control"] == "no-store"
    parent = {"X-Model": digest}
    assert admin.post(CASES + "infer/route-bend", headers={**headers, **parent}).status_code == 409
    result = {"sha256": digest, "choice": 0, "alternative": 1}
    packet, received = dispatch(CASES + "infer/well-now", mac, result, parent)
    assert packet["model"] == model and packet["observations"] == [[5, 0, 12], [0, 10, 12]]
    assert received.json()["choice"] == 0
    _, bad = dispatch(CASES + "infer/well-earlier", mac, {**result, "sha256": "0" * 64}, parent)
    assert bad.status_code == 502
    packet, bad = dispatch(train, gpu, trained, {**parent, "X-Label": "0"})
    assert len(packet["rows"]) == 13 and bad.status_code == 502
    packet, note = dispatch(CASES + "review/well-now", mac, {"choice": "VERIFY_OBSERVATION_TIME"})
    assert packet == {"operation": "review", "key": "well-now"}
    assert "114" in note.json()["tr"] and "119" in note.json()["tr"]
    assert admin.post(CASES + "speech/well-earlier", headers=headers).status_code == 409
    _, bad = dispatch(CASES + "review/well-now", mac, {"choice": "REVIEW_SUBSEQUENT_TREND"})
    assert bad.status_code == 502
    assert admin.post(CASES + "speech/well-now", headers=headers).status_code == 409
    assert admin.get(ROOT).json()["runs"] == []


def test_hosted_review_is_scoped_by_owner_and_expires(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from yont_io.decision_relay import DecisionRelay

    relay = DecisionRelay()
    monkeypatch.setattr(relay, "send", lambda owner, packet: {"choice": "VERIFY_OBSERVATION_TIME"})
    report = relay.run("a", "review", "well-now", "", "")
    assert relay.run("a", "speech", "well-now", "", "") == report["tr"]
    with pytest.raises(HTTPException) as denied:
        relay.run("b", "speech", "well-now", "", "")
    assert denied.value.status_code == 409
    relay.reviews["a", "well-now"] = time.monotonic() - 1
    with pytest.raises(HTTPException) as expired:
        relay.run("a", "speech", "well-now", "", "")
    assert expired.value.status_code == 409


def test_case_lease_rechecks_revocation_at_claim_and_finish():
    import pytest
    from fastapi import HTTPException
    from yont_io.decision_relay import DecisionRelay, Task

    relay = DecisionRelay()
    job = Task("owner", "inference-mac", {"operation": "review", "key": "well-now"}, time.monotonic()+5)
    relay.pending["a"] = job
    assert relay.claim("inference-mac", lambda _: False) is None
    assert job.done.is_set() and job.result is None
    second = Task("owner", "inference-mac", job.packet, time.monotonic()+5)
    relay.pending["b"] = second
    assert relay.claim("inference-mac", lambda actor: actor == "owner")["packet"] == job.packet
    with pytest.raises(HTTPException) as denied:
        relay.finish("inference-mac", "b", {"choice": "VERIFY_OBSERVATION_TIME"}, lambda _: False)
    assert denied.value.status_code == 403
    assert second.done.is_set() and second.result is None

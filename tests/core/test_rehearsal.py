"""Bounded synthetic review bridge. Tests never contact a real workstation."""
import importlib.util
from pathlib import Path

import pytest

source = Path(__file__).resolve().parents[2] / "scripts/santralpilot/rehearsal.py"
spec = importlib.util.spec_from_file_location("rehearsal", source)
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def test_only_known_packets_and_model_labels_are_accepted(monkeypatch):
    with pytest.raises(KeyError):
        demo.review("arbitrary input")
    monkeypatch.setattr(demo, "ask", lambda *args: "invented")
    with pytest.raises(ValueError):
        demo.review("well-now")
    assert "well-now" not in demo.approved


def test_selected_decision_is_bound_to_the_input(monkeypatch):
    monkeypatch.setattr(demo, "ask", lambda *args: "VERIFY_OBSERVATION_TIME")
    result = demo.review("well-now")
    assert "114" in result["tr"] and "119" in result["tr"]
    assert demo.approved["well-now"] == result["tr"]
    assert "well-earlier" not in demo.approved
    with pytest.raises(ValueError):
        demo.review("well-earlier")


def test_only_conditional_plan_can_include_extra_power():
    for key, packet in demo.packets.items():
        assert len(packet.tr) <= 400
        if key.startswith("basin-"):
            assert ("44" in packet.tr) == (key == "basin-1-1")


def fake_training(request):
    """A known weight matrix for transport and Mac inference tests. No GPU required."""
    import hashlib
    import json

    kind = request["kind"]
    assert "observations" not in request
    columns = {"well": 4, "basin": 6, "route": 6}[kind]
    classes = 4 if kind == "basin" else 3
    weights = [[0] * columns for _ in range(classes)]
    weights[0][1] = 1
    weights[1][2] = 1
    body = json.dumps({"kind": kind, "weights": weights, "rows": len(request["rows"])})
    return {"model": body, "sha256": hashlib.sha256(body.encode()).hexdigest(),
            "steps": 160, "loss": [1.1, .04], "device": "CUDA"}


def test_rehearsal_transfers_exact_model_and_uses_new_evidence(monkeypatch):
    import json
    import subprocess
    import sys

    hosts = []

    def run(host, command, data, timeout=30):
        hosts.append(host)
        request = json.loads(data)
        if host == "training-gpu":
            assert "unsloth" in command
            assert len(request["rows"]) == 12 + int(len(hosts) > 1)
            return json.dumps(fake_training(request)).encode()
        assert host == "inference-mac"
        assert "rows" not in request
        # Run the same standard-library inference worker on a local test interpreter.
        return subprocess.check_output([sys.executable, str(source.with_name("rehearsal_classifier.py"))], input=data)

    monkeypatch.setattr(demo, "remote", run)
    trained = demo.train_model("well-now")
    assert "model" not in trained and trained["rows"] == 12
    digest = trained["sha256"]
    first = demo.infer_model("well-now", digest)
    second = demo.infer_model("well-earlier", digest)
    assert first["sha256"] == second["sha256"] == digest
    assert (first["choice"], second["choice"]) == (0, 1)
    revised = demo.train_model("well-earlier", digest, "1")
    assert revised["rows"] == 13 and revised["sha256"] != digest
    assert hosts == ["training-gpu", "inference-mac", "inference-mac", "training-gpu"]


def test_no_cross_case_or_unverified_handoff(monkeypatch):
    import json

    def run(host, command, data, timeout=30):
        if host == "training-gpu":
            return json.dumps(fake_training(json.loads(data))).encode()
        return json.dumps({"sha256": "0" * 64, "choice": 1, "alternative": 0}).encode()

    monkeypatch.setattr(demo, "remote", run)
    digest = demo.train_model("well-now")["sha256"]
    with pytest.raises(ValueError):
        demo.infer_model("well-now", digest)
    with pytest.raises(ValueError):
        demo.infer_model("route-bend", digest)
    with pytest.raises(ValueError):
        demo.train_model("well-now", digest, "unbounded text")
    with pytest.raises(ValueError):
        demo.train_model("well-now", digest, "3")
    with pytest.raises(ValueError):
        demo.train_model("basin-1-1", digest, "0")
    with pytest.raises(ValueError):
        demo.infer_model("well-now", "unknown")


def test_failed_training_cannot_publish_a_model(monkeypatch):
    import json

    def corrupt(host, command, data, timeout=30):
        receipt = fake_training(json.loads(data))
        receipt["model"] += " "
        return json.dumps(receipt).encode()

    monkeypatch.setattr(demo, "remote", corrupt)
    with pytest.raises(ValueError):
        demo.train_model("route-bend")
    monkeypatch.setattr(demo, "remote", lambda *args, **kwargs: (_ for _ in ()).throw(TimeoutError()))
    with pytest.raises(TimeoutError):
        demo.train_model("well-now")


def test_all_evidence_choices_use_the_displayed_case_data():
    assert set(demo.packets) == {k for dataset in demo.samples.values() for k in dataset["inputs"]}
    for kind, data in demo.samples.items():
        assert len(data["rows"]) == 12
        assert set(data["inputs"]) == set(data["compare"])
        assert all(k in data["inputs"] for k in data["compare"].values())
        assert all(len(row) == 4 and 0 <= row[-1] < len(data["labels"]) for row in data["rows"])
        assert all(k.startswith(kind + "-") and len(row) == 3 for k, row in data["inputs"].items())


def test_mac_worker_rejects_changed_model_bytes():
    worker = importlib.util.spec_from_file_location("worker", source.with_name("rehearsal_classifier.py"))
    module = importlib.util.module_from_spec(worker)
    worker.loader.exec_module(module)
    trained = fake_training({"kind": "well", "rows": []})
    with pytest.raises(ValueError, match="digest"):
        module.infer("well", trained["model"] + " ", trained["sha256"], [[5, 0, 12], [0, 10, 12]])
    with pytest.raises(ValueError, match="Different case"):
        module.infer("route", trained["model"], trained["sha256"], [[1, 1, 0], [0, 0, 0]])

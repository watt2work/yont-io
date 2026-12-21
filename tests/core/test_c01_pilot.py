import pytest
from yont_io.c01_pilot import evidence_packet, priority_queue, training_rows


def test_advisory_routes_critical_to_shift_lead_even_with_missing_quality():
    assert priority_queue("critical", "routine") == "shift_lead"
    assert priority_queue("attention", "unknown") == "shift_lead"


def test_as_of_evidence_and_independent_export_grants():
    packet = evidence_packet(
        "fixture",
        100,
        [
            {
                "id": "1",
                "time": 80,
                "available": 95,
                "signal": "oil",
                "value": 49.0,
                "unit": "°C",
                "quality": "good",
                "revision": 2,
            },
            {
                "id": "2",
                "time": 90,
                "available": 110,
                "signal": "oil",
                "value": 75.0,
                "unit": "°C",
                "quality": "good",
                "revision": 3,
            },
        ],
        "attention",
    )
    assert [r["id"] for r in packet["readings"]] == ["1"]
    with pytest.raises(ValueError, match="permission"):
        training_rows(packet, "routine", "en", approved=True, common=True, transfer=False)
    with pytest.raises(ValueError, match="review"):
        training_rows(packet, "routine", "tr", approved=False, common=True, transfer=True)


def test_review_grants_and_lineage_through_site_api(installation, login):
    from datetime import UTC, datetime, timedelta

    from yont_io.db import connect
    from yont_io.domain.store import ingest

    client = installation
    login(client, "operator")
    start = datetime.now(UTC) - timedelta(minutes=1)
    with connect() as db:
        for i, val in enumerate((70, 86)):
            ingest(
                db,
                dict(
                    site_id="hes-a",
                    equipment_id="generator-1",
                    source="c01-test",
                    epoch="fixture",
                    record_id=f"fixture-{i}",
                    signal="bearing_temperature",
                    revision=1,
                    value=val,
                    unit="°C",
                    quality="good",
                    source_time=(start + timedelta(seconds=i)).isoformat(),
                ),
            )
        alarm = db.execute(
            "SELECT alarm_id FROM sw_event_records WHERE site_id='hes-a' AND signal='bearing_temperature' "
            "ORDER BY opened_at DESC LIMIT 1"
        ).fetchone()["alarm_id"]
    path = f"/api/v1/hydro-cases/C01/alarms/{alarm}"
    opened = client.post(path)
    assert opened.status_code == 200, opened.text
    snapshot = opened.json()
    assert client.post(path).json() == snapshot
    assert snapshot["common_use"] is False and snapshot["cachyos_transfer"] is False
    assert (
        client.put(
            path + "/rights", json={"revision": 1, "common_use": True, "cachyos_transfer": True}
        ).status_code
        == 403
    )
    reviewed = client.put(
        path + "/review",
        json={"revision": 1, "queue": "shift_lead", "reason": "Synthetic review", "outcome": "Fixture only"},
    ).json()
    assert reviewed["review"]["queue"] == "shift_lead"
    login(client, "engineer")
    assert client.post(path + "/export", json={"revision": 2}).status_code == 403
    assert (
        client.put(
            path + "/rights", json={"revision": 1, "common_use": True, "cachyos_transfer": True}
        ).status_code
        == 409
    )
    assert client.put(
        path + "/rights", json={"revision": 2, "common_use": True, "cachyos_transfer": True}
    ).is_success
    package = client.post(path + "/export", json={"revision": 3})
    assert package.is_success, package.text
    item = package.json()
    assert len(item["sha256"]) == 64 and item["data"]["external_comparison"] is False
    assert all(s not in package.text for s in ("generator-1", "Synthetic review", "Fixture only", "c01-test"))
    assert item["data"]["group"] != item["data"]["episode"]
    refs = client.get(path + "/references?language=tr&fact_id=regime").json()["facts"]
    assert refs[0]["source"]["id"] == "WWD-2017" and "85,2" in refs[0]["fact"]
    for digest in ("e" * 64, "f" * 64):
        assert client.put(
            path + "/lineage",
            json={
                "revision": 3,
                "export_sha256": item["sha256"],
                "dataset_sha256": "d" * 64,
                "adapter_sha256": digest,
            },
        ).is_success
    revoked = client.put(
        path + "/rights", json={"revision": 3, "common_use": True, "cachyos_transfer": False}
    ).json()
    assert revoked["exports"][0]["current"] is False and revoked["exports"][0]["adapter_sha256"] == "e" * 64
    assert {link["adapter_sha256"] for link in revoked["exports"]} == {"e" * 64, "f" * 64}
    assert client.post(path + "/export", json={"revision": 4}).status_code == 403
    safety = client.post(path + "/advisory").json()
    assert safety["proposal"]["queue"] == "shift_lead" and safety["proposal"]["mode"] == "shadow"


def test_confirmed_outcome_requires_evidence():
    from pydantic import ValidationError
    from yont_io.c01_review import Review

    with pytest.raises(ValidationError, match="maintenance record"):
        Review(
            revision=1,
            queue="engineering",
            reason="fixture",
            outcome="verified",
            outcome_status="confirmed",
            outcome_reference="",
        )


def test_synthetic_partitions_and_field_table_provenance(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts/santralpilot"))
    from benchmark import SHAREABLE
    from fixtures import ROOT, build
    from scorecard import freeze

    build(tmp_path)
    freeze(tmp_path, tmp_path / "protocol.json")
    groups = [
        {json.loads(v)["family"] for v in (tmp_path / (split + ".jsonl")).read_text().splitlines()}
        for split in ("train", "dev", "blind")
    ]
    assert all(a.isdisjoint(b) for i, a in enumerate(groups) for b in groups[i + 1 :])
    files = json.loads((tmp_path / "dataset.json").read_text())["files"]
    assert all(files[k + ".jsonl"] == v for k, v in SHAREABLE.items())
    catalog = json.loads((ROOT / "server/yont_io/hydro_data/c01_field_sources.json").read_text())
    obs = catalog["measurements"]
    assert obs["sensors"]["T4"] == [101.7, 85.2, 71.5, 64.9] and obs["alarm_label"] is None
    assert {f["source"] for f in catalog["facts"]} == {s["id"] for s in catalog["sources"]}


def test_blind_review_requires_two_complete_independent_forms(tmp_path, monkeypatch):
    import hashlib
    import json
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts/santralpilot"))
    from scorecard import human_results

    packet = tmp_path / "responses.jsonl"
    packet.write_text('{"review_id":"hidden"}\n')
    (tmp_path / "mapping.private.json").write_text('{"hidden":["pilot","case-en"]}')
    forms = []
    for reviewer, vote in (("one", True), ("two", False)):
        form = {
            "packet_sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
            "reviewer": reviewer,
            "independent": True,
            "ratings": [{"review_id": "hidden", "rating": vote, "reason": "checked source and cutoff"}],
        }
        path = tmp_path / f"{reviewer}.json"
        path.write_text(json.dumps(form))
        forms.append(path)
    assert human_results(tmp_path, forms)["by_arm"]["pilot"] == {
        "both_pass": 0,
        "both_fail": 0,
        "disagree": 1,
    }
    with pytest.raises(ValueError, match="distinct"):
        human_results(tmp_path, [forms[0], forms[0]])
    form["ratings"] = []
    forms[1].write_text(json.dumps(form))
    with pytest.raises(ValueError, match="complete"):
        human_results(tmp_path, forms)


def test_site_export_containing_only_held_out_cases_never_enters_training(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts/santralpilot"))
    from site_dataset import join_training, sha

    parent, site, joined = (tmp_path / name for name in ("parent", "site", "joined"))
    parent.mkdir()
    site.mkdir()
    data = b'{"id":"permitted"}\n'
    (parent / "train.jsonl").write_bytes(data)
    (parent / "dataset.json").write_text(
        json.dumps({"human_reviews": 1, "files": {"train.jsonl": sha(data)}})
    )
    case = {"episode": "held-out", "revision": 3, "split": "blind"}
    protected = b'{"id":"held-out"}\n'
    (site / "blind.jsonl").write_bytes(protected)
    (site / "dataset.json").write_text(
        json.dumps({"cases": [case], "external_comparison": False, "files": {"blind.jsonl": sha(protected)}})
    )
    join_training(parent, site, joined)
    assert (joined / "train.jsonl").read_bytes() == data
    receipt = json.loads((joined / "dataset.json").read_text())
    assert receipt["human_reviews"] == 1 and receipt["site_exports"] == []
    (site / "train.jsonl").write_bytes(protected)
    with pytest.raises(ValueError, match="partition"):
        join_training(parent, site, tmp_path / "invalid")


def test_recorded_narration_matches_the_published_measurements_and_audio():
    import hashlib
    import json
    from pathlib import Path

    from yont_io.c01_pilot import trial_voice_report

    web = Path(__file__).resolve().parents[2] / "web/src/santralpilot"
    run = json.loads((web / "c01-public-replay.json").read_text())
    report = trial_voice_report(run)
    assert report == run["voice_report"]
    for value in ("48,72", "50,67", "11,24", "mühendislik"):
        assert value in report["tr"]
    for value in ("48.72", "50.67", "11.24", "engineering"):
        assert value in report["en"]
    digest = hashlib.sha256(report["tr"].encode()).hexdigest()
    assert digest.encode() in (web / "c01-report-tr.mp3").read_bytes()
    run["readings"] = [r for r in run["readings"] if r["signal"] != "peer_c"]
    assert "11,24" not in trial_voice_report(run)["tr"]
    run["state"] = "running"
    assert trial_voice_report(run) is None

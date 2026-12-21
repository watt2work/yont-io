from copy import deepcopy

import pytest
from yont_io.c01_pilot import measurement_checks, routed_recommendation
from yont_io.c01_review import summary


def snapshot():
    readings = [
        {"id": ident, "signal": signal, "time": time, "quality": "good", "calibration_revision": None}
        for ident, signal, time in (
            ("r1", "pad_c", -240),
            ("r2", "pad_c", 0),
            ("r3", "peer_c", 0),
            ("r4", "load_mw", 0),
        )
    ]
    return {"severity": "attention", "calibration_status": "unverified", "readings": readings}


def test_engineering_and_unverified_calibration_remain_independent():
    packet = snapshot()
    before = deepcopy(packet)
    checks = measurement_checks(packet)
    assert checks == [{"kind": "calibration", "sources": ["r1", "r2", "r3", "r4"]}]
    assert routed_recommendation("engineering", checks) == ("engineering", "verify_measurements")
    assert routed_recommendation("routine", checks) == ("instrumentation", "verify_measurements")
    assert routed_recommendation("shift_lead", checks)[0] == "shift_lead"
    assert packet == before


def test_bad_reading_incomplete_trend_or_invalid_model_output_needs_review():
    packet = snapshot()
    packet["readings"][0]["time"] = 0
    packet["readings"][1]["quality"] = "unverified"
    packet["readings"][2]["calibration_revision"] = 7
    checks = measurement_checks(packet)
    assert {"kind": "quality", "sources": ["r2"]} in checks
    assert {"kind": "calibration", "sources": ["r1", "r2", "r4"]} in checks
    assert {"kind": "context", "missing": ["pad_trend"], "sources": []} in checks
    assert routed_recommendation("engineering", checks) == ("instrumentation", "verify_measurements")
    assert measurement_checks({"readings": []}) == [{"kind": "no_readings", "sources": []}]
    with pytest.raises(ValueError):
        routed_recommendation("invalid", [])


def test_historical_review_and_critical_authority_stay_visible():
    packet = snapshot()
    row = dict(
        ref="case",
        revision=3,
        decision_time=0,
        packet=packet,
        common_use=True,
        cachyos_transfer=True,
        proposal={"queue": "instrumentation", "status": "verify_measurements"},
        review={"queue": "engineering", "outcome_status": "unknown"},
    )
    before = deepcopy(row)
    assert summary(row)["handoff"] == {
        "queue": "engineering",
        "basis": "expert",
        "measurement_checks": measurement_checks(packet),
    }
    assert row == before and "model_queue" not in summary(row)["proposal"]
    row["review"] = None
    assert summary(row)["handoff"]["basis"] == "shadow"
    row["proposal"] = None
    assert summary(row)["handoff"]["queue"] is None
    assert summary(row)["handoff"]["basis"] == "awaiting_review"
    packet["severity"] = "critical"
    assert summary(row)["handoff"]["queue"] == "shift_lead"
    assert summary(row)["handoff"]["basis"] == "critical"


def test_complete_legacy_calibration_summary_can_support_a_proposal():
    packet = snapshot()
    packet["calibration_status"] = "verified"
    for reading in packet["readings"]:
        reading.pop("calibration_revision")
    assert measurement_checks(packet) == []
    assert routed_recommendation("engineering", []) == ("engineering", "model")


def test_out_of_scope_model_call_does_not_receive_the_packet():
    import json

    from yont_io.c01_pilot import model_recommendation

    def wrong_call(messages, tools):
        return {
            "tool_calls": [
                {
                    "id": "c",
                    "function": {"name": "read_c01_evidence", "arguments": json.dumps({"case_ref": "other"})},
                }
            ]
        }

    with pytest.raises(ValueError, match="scoped"):
        model_recommendation("this", "en", wrong_call, lambda: pytest.fail("Snapshot disclosed"))


@pytest.mark.parametrize("severity", ["warning", "critical"])
def test_native_handoff_and_immutable_training_export(installation, login, monkeypatch, tmp_path, severity):
    import json
    from datetime import UTC, datetime, timedelta

    from yont_io import c01_review
    from yont_io.config import settings
    from yont_io.db import connect
    from yont_io.domain.store import ingest

    client = installation
    login(client, "engineer")
    at = datetime.now(UTC) - timedelta(seconds=10)
    with connect() as db:
        tag = db.execute("""INSERT INTO explorer_tags(site_id,equipment_id,source,name,eng_units)
            VALUES('hes-a','generator-1','handoff-test','hm_pad_a_temperature','°C') RETURNING id""").fetchone()[
            "id"
        ]
        db.execute(
            """INSERT INTO explorer_rules(site_id,equipment_id,name,descriptor,operator,threshold,
            tag_ids,input_signals,created_at,severity) VALUES('hes-a','generator-1','handoff fixture',
            'synthetic trigger','gt',50,%s,ARRAY['hm_pad_a_temperature'],%s,%s)""",
            ([tag], at - timedelta(hours=1), severity),
        )
        for i, (signal, unit, value, seconds) in enumerate(
            [
                ("hm_pad_a_temperature", "°C", 48, -240),
                ("hm_pad_b_temperature", "°C", 39, 0),
                ("active_power", "MW", 31, 0),
                ("bearing_oil_temperature", "°C", 36, 0),
                ("hm_bearing_coolant_flow", "L/s", 19, 0),
                ("hm_pad_a_temperature", "°C", 51, 0),
            ]
        ):
            ingest(
                db,
                dict(
                    site_id="hes-a",
                    equipment_id="generator-1",
                    source="handoff-test",
                    epoch="v1",
                    record_id=str(i),
                    revision=1,
                    signal=signal,
                    unit=unit,
                    value=value,
                    quality="good",
                    source_time=(at + timedelta(seconds=seconds)).isoformat(),
                ),
            )
        alarm = db.execute("""SELECT alarm_id FROM sw_event_records WHERE site_id='hes-a'
            AND signal='hm_pad_a_temperature' ORDER BY opened_at DESC LIMIT 1""").fetchone()["alarm_id"]
    path = f"/api/v1/hydro-cases/C01/alarms/{alarm}"
    opened = client.post(path).json()
    assert opened["packet"]["severity"] == severity and len(opened["packet"]["readings"]) == 6
    monkeypatch.setattr(settings, "c01_model_url", "http://127.0.0.1:18917")
    bundle = tmp_path / "weights.json"
    monkeypatch.setattr(settings, "c01_bundle", str(bundle))
    calls = []

    def model_reply(p, site, module, task, endpoint, body, **kwargs):
        calls.append(body["messages"])
        if "tools" in body:
            turn = {
                "id": "handoff-call",
                "type": "function",
                "function": {
                    "name": "read_c01_evidence",
                    "arguments": json.dumps({"case_ref": opened["packet"]["case_ref"]}),
                },
            }
            return {"choices": [{"message": {"role": "assistant", "tool_calls": [turn]}}]}
        evidence = json.loads(body["messages"][-1]["content"])
        assert evidence == opened["packet"]
        ids = [r["id"] for r in evidence["readings"]]
        return {
            "choices": [
                {"message": {"content": json.dumps({"queue": "engineering", "asof": 0, "sources": ids})}}
            ]
        }

    monkeypatch.setattr(c01_review.ai, "measured_invoke", model_reply)
    if severity == "critical":
        monkeypatch.setattr(
            c01_review, "ai_quota", lambda *args: pytest.fail("Critical alarm consumed model quota")
        )
        answer = client.post(path + "/advisory").json()
        assert answer["handoff"]["basis"] == "critical" and answer["handoff"]["queue"] == "shift_lead"
        proposal = answer["proposal"]
        assert proposal["status"] == "critical_escalation" and proposal["model_queue"] is None
        assert proposal["model"] is None and proposal["tool"] is None and not calls
        return
    bundle.write_text(json.dumps({"alias": "local-test", "adapter": {"sha256": "c" * 64}}))
    advice = client.post(path + "/advisory").json()
    assert advice["proposal"]["model_queue"] == advice["handoff"]["queue"] == "engineering"
    assert advice["handoff"]["basis"] == "shadow" and advice["proposal"]["routing_version"] == 2
    assert advice["proposal"]["measurement_checks"] == advice["handoff"]["measurement_checks"]
    assert advice["proposal"]["status"] == "verify_measurements" and len(calls) == 2
    approved = client.put(
        path + "/review",
        json={
            "revision": 1,
            "queue": "instrumentation",
            "reason": "Test-only decision",
            "outcome": "Outcome unknown",
        },
    ).json()
    assert approved["handoff"]["queue"] == "instrumentation" and approved["handoff"]["basis"] == "expert"
    assert client.put(
        path + "/rights", json={"revision": 2, "common_use": True, "cachyos_transfer": True}
    ).is_success
    first = client.post(path + "/export", json={"revision": 3}).json()
    rerun = client.post(path + "/advisory?language=tr").json()
    assert rerun["proposal"]["model_queue"] == "engineering" and rerun["handoff"] == approved["handoff"]
    assert len(calls) == 4 and rerun["review"] == approved["review"] and rerun["revision"] == 3
    assert client.post(path + "/export", json={"revision": 3}).json() == first
    assert first["data"]["label"] == "instrumentation" and "model_queue" not in first["data"]


@pytest.mark.parametrize(
    ("asof", "sources", "accepted"),
    [(0.0, ["r1"], True), (False, ["r1"], False), (0, ["r1", "r1"], False), (1, ["r1"], False)],
)
def test_native_response_verifies_time_and_each_source_once(asof, sources, accepted):
    import json

    from yont_io.c01_pilot import model_recommendation

    packet = {"case_ref": "case", "asof": 0, "readings": [{"id": "r1"}]}

    def invoke(messages, tools=None):
        if tools:
            return {
                "tool_calls": [
                    {
                        "id": "call",
                        "function": {"name": "read_c01_evidence", "arguments": '{"case_ref":"case"}'},
                    }
                ]
            }
        return {"content": json.dumps({"asof": asof, "sources": sources, "queue": "engineering"})}

    if accepted:
        assert model_recommendation("case", "tr", invoke, lambda: packet) == ("engineering", ["r1"])
    else:
        with pytest.raises(ValueError, match="response"):
            model_recommendation("case", "tr", invoke, lambda: packet)

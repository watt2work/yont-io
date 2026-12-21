"""Authorization, immutable versions and advisory Events replay on a fresh site installation."""

import csv
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

from yont_io.db import connect

ARTIFACTS = "/api/v1/hydro-cases"
CASE = ARTIFACTS + "/C01"
EVENTS = "/api/v1/events/hydro-models/C01"
OBSERVATIONS = EVENTS + "/observations"
SITE = {"site_id": "hes-a"}
UNIT = {"equipment_id": "generator-1"}
SCOPE = {**SITE, **UNIT}


def document(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def transition(client, version, generation, operation="promote", status=200):
    return document(
        client.put(
            EVENTS,
            params=SITE,
            json={**UNIT, "version": version, "expected_generation": generation, "operation": operation},
        ),
        status,
    )


def observation(ident, features, observed_at=None):
    return {
        **UNIT,
        "observation_id": ident,
        "observed_at": observed_at or datetime.now(UTC).isoformat(),
        "source": "replay",
        "features": features,
    }


def test_hydro_case_replay_pins_versions_and_keeps_operational_events_separate(installation, login, monkeypatch):
    from yont_io import hydro_cases

    client = installation
    login(client, "engineer")
    listing = document(client.get(ARTIFACTS, params=SITE))
    assert listing["can_manage"]
    assert [case["id"] for case in listing["cases"]] == [f"C{i:02}" for i in range(1, 18)]
    assert UNIT["equipment_id"] in {item["id"] for item in listing["equipment"]}
    assert all("model" not in case for case in listing["cases"])
    detail = document(client.get(CASE, params=SCOPE))
    reference = detail["reference"]
    assert reference["kind"] == "reference" and "model" not in reference
    assert detail["versions"] == [] and detail["shadow"] is None
    normal, anomaly = (reference["examples"][name] for name in ("normal", "anomaly"))
    preview = document(client.post(CASE + "/predict", params=SITE, json={**UNIT, "features": anomaly}))
    assert preview["version"] == reference["version"] and preview["kind"] == "reference"
    assert preview["result"]["anomaly"]
    unavailable = client.put(EVENTS, params=SITE, json={**UNIT, "version": reference["version"]})
    assert unavailable.status_code in (404, 422)
    first = document(client.post(CASE + "/train", params=SITE, json=UNIT))
    assert first["eligible"] and first["kind"] == "trained" and "model" not in first
    event_one = observation("point-one", anomaly)
    assert client.post(OBSERVATIONS, params=SITE, json=event_one).status_code == 409
    promoted = transition(client, first["version"], 0)
    assert promoted["shadow"]["generation"] == 1
    assert transition(client, first["version"], 0) == promoted
    baseline = {"start": "2000-01-01T00:00:00Z", "end": "2100-01-01T00:00:00Z"}
    alarms_before = document(client.post("/api/v1/events/console/list", json=baseline))
    malformed = observation("malformed", {"unknown_feature": 1})
    assert client.post(OBSERVATIONS, params=SITE, json=malformed).status_code == 422

    invalid = observation("infinite", {**anomaly, next(iter(anomaly)): float("inf")})
    rejected = client.post(
        OBSERVATIONS, params=SITE, content=json.dumps(invalid), headers={"Content-Type": "application/json"}
    )
    assert rejected.status_code == 422
    evidence = document(client.post(OBSERVATIONS, params=SITE, json=event_one))
    scoring = document(
        client.post(CASE + "/predict", params=SITE, json={**UNIT, "version": first["version"], "features": anomaly})
    )
    assert evidence["version"] == first["version"] and evidence["result"] == scoring["result"]
    assert evidence["case_id"] == "C01" and evidence["site_id"] == "hes-a"
    assert evidence["generation"] == 1 and evidence["source"] == "replay"
    assert document(client.post(OBSERVATIONS, params=SITE, json=event_one)) == evidence
    assert client.post(OBSERVATIONS, params=SITE, json={**event_one, "features": normal}).status_code == 409

    train_case = hydro_cases.train_case

    def alternative(case_id):
        run = train_case(case_id)
        return {**run, "model": {**run["model"], "threshold": 1.0}, "version": "alternative-fixture"}

    with monkeypatch.context() as modified:
        modified.setattr(hydro_cases, "train_case", alternative)
        second = document(client.post(CASE + "/train", params=SITE, json=UNIT))
    assert first["version"] != second["version"]
    assert first["model_version"] != second["model_version"]
    transition(client, second["version"], 0, status=409)
    transition(client, second["version"], 1)
    assert document(client.post(OBSERVATIONS, params=SITE, json=event_one)) == evidence
    event_two = observation("point-two", anomaly)
    assert client.post(OBSERVATIONS, params=SITE, json={**event_two, "expected_generation": 1}).status_code == 409
    changed = document(client.post(OBSERVATIONS, params=SITE, json={**event_two, "expected_generation": 2}))
    assert changed["version"] == second["version"] and changed["generation"] == 2
    assert changed["result"]["threshold"] == 1.0
    assert changed["result"] != evidence["result"]

    rolled_back = transition(client, first["version"], 2, operation="rollback")
    assert rolled_back["shadow"]["generation"] == 3
    assert rolled_back["history"][0]["operation"] == "rollback"
    assert rolled_back["history"][0]["prior_version"] == second["version"]
    restored = document(client.post(OBSERVATIONS, params=SITE, json=observation("point-three", anomaly)))
    assert restored["version"] == first["version"] and restored["generation"] == 3
    assert restored["result"] == evidence["result"]
    stopped = transition(client, None, 3)
    assert stopped["shadow"]["version"] is None and stopped["shadow"]["generation"] == 4
    assert [row["operation"] for row in stopped["history"]] == ["deactivate", "rollback", "promote", "promote"]
    assert document(client.post(OBSERVATIONS, params=SITE, json=event_one)) == evidence
    assert client.post(OBSERVATIONS, params=SITE, json=observation("stopped", anomaly)).status_code == 409
    assert document(client.get(OBSERVATIONS, params=SCOPE))["items"] == [restored, changed, evidence]
    assert document(client.get(CASE, params=SCOPE))["reference"] == reference
    alarms_after = document(client.post("/api/v1/events/console/list", json=baseline))
    for snapshot in (alarms_before, alarms_after):
        for alarm in snapshot["items"]:
            if alarm["state"] == "open":
                # Open alarm duration is calculated against request time.
                alarm.pop("duration")
    assert alarms_after == alarms_before


def test_hydro_artifacts_do_not_leak_versions_or_evidence_across_site_case_or_equipment(installation, login):
    client = installation
    login(client, "engineer")
    reference = document(client.get(CASE, params=SCOPE))["reference"]
    features = reference["examples"]["normal"]
    trained = document(client.post(CASE + "/train", params=SITE, json=UNIT))
    transition(client, trained["version"], 0)
    payload = observation("granted-observation", features)
    document(client.post(OBSERVATIONS, params=SITE, json=payload))

    for params, status in [
        ({"site_id": "hes-b", **UNIT}, 403),
        ({**SITE, "equipment_id": "nonexistent"}, 404),
        ({**SITE, "equipment_id": "turbine-1"}, 200),
    ]:
        rows = document(client.get(OBSERVATIONS, params=params), status)
        if status == 200:
            assert rows["items"] == []
            assert document(client.get(CASE, params=params))["versions"] == []
            assert client.put(EVENTS, params=SITE, json={"equipment_id": "turbine-1", "version": trained["version"]}).status_code == 404
    assert client.get(ARTIFACTS + "/C18", params=SCOPE).status_code == 404
    assert document(client.get(OBSERVATIONS.replace("C01", "C02"), params=SCOPE))["items"] == []
    assert client.put(EVENTS.replace("C01", "C02"), params=SITE, json={**UNIT, "version": trained["version"]}).status_code == 404

    shifted = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert client.post(OBSERVATIONS, params=SITE, json={**payload, "observed_at": shifted}).status_code == 409

    with connect() as db:
        db.execute("UPDATE sw_user SET roles=ARRAY['operator'] WHERE subject='engineer'")
    assert client.get(OBSERVATIONS, params=SCOPE).is_success
    assert client.put(EVENTS, params=SITE, json={**UNIT, "version": None}).status_code == 403
    assert client.post(OBSERVATIONS, params=SITE, json=payload).status_code == 403

    login(client, "operator")
    assert not document(client.get(ARTIFACTS, params=SITE))["can_manage"]
    assert client.get(OBSERVATIONS, params=SCOPE).is_success
    assert client.post(CASE + "/predict", params=SITE, json={**UNIT, "features": features}).is_success
    assert client.post(CASE + "/train", params=SITE, json=UNIT).status_code == 403
    assert client.put(EVENTS, params=SITE, json={**UNIT, "version": None}).status_code == 403
    assert client.post(OBSERVATIONS, params=SITE, json=payload).status_code == 403

    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['turbine-1'] WHERE subject='operator'")
    assert {a["id"] for a in document(client.get(ARTIFACTS, params=SITE))["equipment"]} == {"turbine-1"}
    assert client.get(CASE, params=SCOPE).status_code == 403
    assert client.get(OBSERVATIONS, params=SCOPE).status_code == 403
    assert client.post(CASE + "/predict", params=SITE, json={**UNIT, "features": features}).status_code == 403

    with connect() as db:
        db.execute("UPDATE sw_asset SET technology='wind' WHERE id='hes-a'")
    non_hydro = document(client.get(ARTIFACTS, params=SITE))
    assert non_hydro["equipment"] == [] and non_hydro["cases"] == []
    assert client.get(CASE, params={**SITE, "equipment_id": "turbine-1"}).status_code == 404


def test_hydro_events_concurrent_retransmissions_keep_one_evidence_row(installation, login):
    client = installation
    login(client, "engineer")
    trained = document(client.post(CASE + "/train", params=SITE, json=UNIT))
    transition(client, trained["version"], 0)
    gate = Barrier(2)
    payload = {**observation("simultaneous", trained["examples"]["anomaly"]), "expected_generation": 1}

    def submit():
        gate.wait(timeout=5)
        return document(client.post(OBSERVATIONS, params=SITE, json=payload))

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(submit)
        second = pool.submit(submit)
        accepted = first.result(timeout=10)
        assert second.result(timeout=10) == accepted
    assert document(client.get(OBSERVATIONS, params=SCOPE))["items"] == [accepted]


def test_artifacts_clear_shadow_state_when_event_connection_is_disabled(installation, login):
    client = installation
    login(client, "engineer")
    run = document(client.post(CASE + "/train", params=SITE, json=UNIT))
    transition(client, run["version"], 0)
    payload = observation("module-disabled", run["examples"]["anomaly"])
    document(client.post(OBSERVATIONS, params=SITE, json=payload))

    with connect() as db:
        db.execute("INSERT INTO sw_module_connection(site_id,module,enabled) VALUES ('hes-a','events',false)")
    assert not document(client.get(ARTIFACTS, params=SITE))["events_enabled"]
    detail = document(client.get(CASE, params=SCOPE))
    assert not detail["events_enabled"]
    assert detail["shadow"] is None and detail["history"] == []
    assert detail["versions"] == [run]
    assert client.get(OBSERVATIONS, params=SCOPE).status_code == 503
    assert client.put(EVENTS, params=SITE, json={**UNIT, "version": None}).status_code == 503
    assert client.post(OBSERVATIONS, params=SITE, json=payload).status_code == 503


def uploaded_training(reference):
    keys = [entry["key"] for entry in reference["features"]]
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("episode", "start", "end", "label", *keys))
    for i in range(140):
        label = i % 2
        features = reference["examples"]["anomaly" if label else "normal"]
        values = [features[name] + (i % 7) / 200 for name in keys]
        writer.writerow((734001 + i, i * 60, (i + 1) * 60, label, *values))
    return {**UNIT, "dataset": {"csv": output.getvalue(), "source_kind": "site-history"}}


def test_hydro_uploaded_training_is_site_scoped_and_replays_the_promoted_snapshot(installation, login):
    client = installation
    login(client, "engineer")
    initial = document(client.get(CASE, params=SCOPE))
    reference = initial["reference"]
    body = uploaded_training(reference)

    imported = document(client.post(CASE + "/train", params=SITE, json=body))
    assert initial["site_features"] == reference["features"]
    bench = document(client.get(ARTIFACTS + "/C06", params=SCOPE))
    assert bench["site_features"] and bench["site_features"] != bench["reference"]["features"]
    assert imported["dataset"]["kind"] == "uploaded-replay"
    assert imported["dataset"]["declared_source"] == "site-history"
    assert imported["eligible"] and imported["split"]["test"] >= 24
    assert imported["model_version"] != reference["version"]
    assert imported["dataset"]["raw_sha256"] == hashlib.sha256(body["dataset"]["csv"].encode("utf-8")).hexdigest()
    assert "csv" not in imported
    assert "csv" not in imported["dataset"]
    with connect() as db:
        stored = db.execute("SELECT metadata,model FROM sw_hydro_model_version").fetchone()
        assert stored["metadata"]["dataset"] == imported["dataset"]
        assert "csv" not in stored["metadata"] and "csv" not in stored["model"]

    bundled = document(client.post(CASE + "/train", params=SITE, json=UNIT))
    assert imported["version"] != bundled["version"]
    assert document(client.get(CASE, params=SCOPE))["versions"] == [bundled, imported]
    assert document(client.get(CASE, params={**SITE, "equipment_id": "turbine-1"}))["versions"] == []
    assert client.get(CASE, params={**UNIT, "site_id": "hes-b"}).status_code == 403
    assert client.put(
        EVENTS, params=SITE, json={"equipment_id": "turbine-1", "version": imported["version"]}
    ).status_code == 404
    transition(client, imported["version"], 0)
    features = imported["examples"]["anomaly"]
    manual = {**UNIT, "features": features, "version": imported["version"]}
    uploaded_score = document(client.post(CASE + "/predict", params=SITE, json=manual))["result"]
    bundled_score = document(
        client.post(CASE + "/predict", params=SITE, json={**manual, "version": bundled["version"]})
    )["result"]
    replay = document(client.post(OBSERVATIONS, params=SITE, json=observation("upload-proof", features)))
    assert replay["version"] == imported["version"] and replay["result"] == uploaded_score
    assert uploaded_score != bundled_score


def test_hydro_upload_rejects_invalid_inputs_and_fixed_rules(installation, login):
    client = installation
    login(client, "engineer")
    reference = document(client.get(CASE, params=SCOPE))["reference"]
    data = uploaded_training(reference)
    assert client.post(CASE + "/train", params={"site_id": "hes-b"}, json=data).status_code == 403
    invalid = "private-bad-field,unexpected-data,invalid"
    for dataset in (
        {"csv": invalid, "source_kind": "synthetic"},
        {"csv": data["dataset"]["csv"], "source_kind": "invented"},
        {"csv": "x" * (1024 * 1024 + 1), "source_kind": "bench"},
        {"csv": "ö" * (1024 * 512 + 1), "source_kind": "bench"},
    ):
        rejected = client.post(CASE + "/train", params=SITE, json={**UNIT, "dataset": dataset})
        assert rejected.status_code == 422, rejected.text
        assert "private-bad-field" not in rejected.text
    fixed = ARTIFACTS + "/C16"
    detail = document(client.get(fixed, params=SCOPE))
    assert detail["site_features"] == []
    assert client.post(fixed + "/train", params=SITE, json=data).status_code == 422
    assert document(client.get(CASE, params=SCOPE))["versions"] == []
    assert document(client.get(fixed, params=SCOPE))["versions"] == []

    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['turbine-1'] WHERE subject='engineer'")
    assert client.post(CASE + "/train", params=SITE, json=data).status_code == 403
    login(client, "operator")
    assert client.post(CASE + "/train", params=SITE, json=data).status_code == 403

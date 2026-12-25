from datetime import UTC, datetime
from uuid import uuid4

import pytest
from psycopg.conninfo import make_conninfo
from yont_io.domain import initialize
from yont_io.domain.actions import DomainError, recover_actions, request_action
from yont_io.domain.store import connect, ingest


def sample(minute, value):
    return {
        "site_id": "hes-a",
        "source": "pg-report",
        "equipment_id": "generator-1",
        "epoch": "1",
        "record_id": str(minute),
        "revision": 1,
        "source_time": datetime(2026, 11, 26, 10, minute, tzinfo=UTC).isoformat(),
        "signal": "bearing_temperature",
        "value": value,
        "unit": "°C",
        "quality": "good",
    }


def test_replay_conflict_actions_and_primary_loss(databases):
    primary, journal = databases
    with connect(primary) as db:
        first = sample(3, 86)
        assert ingest(db, first)["result"] == "accepted"
        assert ingest(db, first)["result"] == "duplicate"
        assert ingest(db, {**first, "value": 87})["result"] == "conflict"
        aid = db.execute("SELECT alarm_id FROM alarms").fetchone()["alarm_id"]
    action = uuid4()
    result = request_action(primary, journal, "hes-a", aid, action, "acknowledge", {}, "operator")
    assert result["status"] == "confirmed"
    assert request_action(primary, journal, "hes-a", aid, action, "acknowledge", {}, "operator") == result
    with pytest.raises(DomainError):
        request_action(
            primary, journal, "hes-a", aid, action, "acknowledge", {"note": "different"}, "operator"
        )
    for kind, details, actor in [
        ("open_case", {}, "operator"),
        ("handover", {"to": "mechanic"}, "operator"),
        ("accept_handover", {}, "mechanic"),
        ("close_case", {"outcome": "Checked"}, "mechanic"),
    ]:
        assert (
            request_action(primary, journal, "hes-a", aid, uuid4(), kind, details, actor)["status"]
            == "confirmed"
        )
    with connect(primary) as db:
        ingest(db, sample(1, 82), historical=True)
        ingest(db, sample(5, 72))
        alarm = db.execute("SELECT * FROM alarms").fetchone()
        assert alarm["alarm_id"] == aid and alarm["acknowledged"] and alarm["state"] == "normal"
        assert alarm["opened_at"].minute == 1
        assert db.execute("SELECT state FROM maintenance_cases").fetchone()["state"] == "closed"
        assert [r["seq"] for r in db.execute("SELECT seq FROM event_changes ORDER BY seq")] == list(
            range(1, 9)
        )
        db.execute(
            "TRUNCATE event_changes,event_outbox,maintenance_cases,human_actions,explorer_rule_state,"
            "alarms,streams,historian_ledger,historian_samples,source_conflicts,receipt_outbox"
        )
        ingest(db, first, historical=True)
    assert recover_actions(primary, journal, "hes-a") == 5
    assert recover_actions(primary, journal, "hes-a") == 0
    with connect(primary) as db:
        recovered = db.execute("SELECT * FROM alarms").fetchone()
        assert recovered["acknowledged"] and recovered["case_id"] == alarm["case_id"]
        assert db.execute("SELECT count(*) AS n FROM event_outbox").fetchone()["n"] == 0


def test_pending_journal_retries_without_applying_early(databases):
    primary, journal = databases
    with connect(primary) as db:
        ingest(db, sample(3, 86))
        aid = db.execute("SELECT alarm_id FROM alarms").fetchone()["alarm_id"]
    identity = uuid4()
    unavailable = make_conninfo(journal, host="127.0.0.1", port=1)
    assert (
        request_action(primary, unavailable, "hes-a", aid, identity, "acknowledge", {}, "operator")["status"]
        == "pending"
    )
    with connect(primary) as db:
        assert not db.execute("SELECT acknowledged FROM alarms").fetchone()["acknowledged"]
    assert (
        request_action(primary, journal, "hes-a", aid, identity, "acknowledge", {}, "operator")["status"]
        == "confirmed"
    )


def test_seed_revisions_and_restart(databases):
    primary, journal = databases
    initialize(primary, journal, "hes-a", True)
    initialize(primary, journal, "hes-a", True)
    with connect(primary) as db:
        assert db.execute("SELECT count(*) AS n FROM measurements").fetchone()["n"] == 360
        pg, opc = sorted(
            [
                r["value"]
                for r in db.execute("SELECT DISTINCT value FROM measurements WHERE signal='active_power'")
            ]
        )
        assert pg == opc / 1000 == 48
        assert db.execute("SELECT count(*) AS n FROM alarms").fetchone()["n"] == 2
        for rev, minute in [(1, 8), (3, 4), (2, 6)]:
            ingest(db, {**sample(minute, 0), "record_id": "revision-test", "revision": rev})
        row = db.execute("SELECT * FROM effective_measurements WHERE record_id='revision-test'").fetchone()
        assert row["revision"] == 3 and row["source_time"].minute == 4 and row["value"] == 0


def test_archive_late_revision_manifest_and_reconciliation(databases, tmp_path):
    from yont_io.domain.archive import freeze, prune, verify_archive
    from yont_io.domain.sources import reconcile
    from yont_io.domain.store import digest

    primary, _ = databases
    start = datetime(2026, 11, 26, tzinfo=UTC)
    end = datetime(2026, 11, 27, tzinfo=UTC)
    first = sample(3, 86)
    with connect(primary) as db:
        base = ingest(db, first)
        if db.execute("SELECT 1 FROM pg_extension WHERE extname='timescaledb'").fetchone():
            chunk = db.execute(
                "SELECT range_start,range_end FROM timescaledb_information.chunks WHERE hypertable_name='historian_samples'"
            ).fetchone()
            start, end = chunk["range_start"], chunk["range_end"]
    generation = freeze(primary, start, end)
    assert freeze(primary, start, end) == generation
    manifest = verify_archive(primary, generation, tmp_path / "first", tmp_path / "second")
    assert manifest["count"] == 1
    later = {**first, "value": 82, "revision": 2, "source_time": sample(1, 82)["source_time"]}
    with connect(primary) as db:
        corrected = ingest(db, later)
        assert ingest(db, later)["result"] == "duplicate"
    prune(primary, generation)
    prune(primary, generation)
    with connect(primary) as db:
        assert db.execute("SELECT count(*) AS n FROM measurements").fetchone()["n"] == 0
        assert db.execute("SELECT count(*) AS n FROM measurement_corrections").fetchone()["n"] == 1
        row = db.execute("SELECT * FROM effective_measurements").fetchone()
        assert row["revision"] == 2 and row["source_time"].minute == 1 and row["value"] == 82
        manifest_digest = digest([["3", 1, base["digest"]], ["3", 2, corrected["digest"]]])
        assert reconcile(db, "hes-a", "pg-report", "1", start, end, 2, manifest_digest)["verified"]
        assert not reconcile(db, "hes-a", "pg-report", "1", start, end, 1, manifest_digest)["verified"]


def test_subscriber_silent_tail_and_scoped_routes(databases, monkeypatch):
    import threading
    import time

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from yont_io.auth import Principal, SourcePrincipal, get_principal, get_source_principal
    from yont_io.config import settings
    from yont_io.domain.api import router
    from yont_io.domain.subscriber import follow, reconcile_once

    primary, journal = databases
    monkeypatch.setattr(settings, "database_url", primary)
    monkeypatch.setattr(settings, "journal_url", journal)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_principal] = lambda: Principal(
        "reader", "Reader", frozenset({"operator"}), frozenset({"hes-a"}), frozenset({"generator-1"})
    )
    from yont_io.migrate import migrate

    with connect(primary) as db:
        migrate(db, "core")
        db.execute(
            "INSERT INTO sw_source(cn,site_id,source_id,equipment_ids) VALUES ('hes-a.pg-report','hes-a','pg-report',ARRAY['generator-1'])"
        )
    app.dependency_overrides[get_source_principal] = lambda: SourcePrincipal("hes-a", "pg-report")
    with TestClient(app) as client:
        url = "/api/v1/events/streams/generator-1/checkpoint"
        assert client.get(url, params={"site_id": "denied"}).status_code == 403
        assert (
            client.get(url.replace("generator-1", "restricted"), params={"site_id": "hes-a"}).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/ingest/measurements", json={**sample(3, 86), "source": "opcua-report"}
            ).status_code
            == 403
        )
        assert (
            client.post("/api/v1/ingest/measurements", json=sample(3, 86)).json()["receipts"][0]["result"]
            == "accepted"
        )
        aid = client.get("/api/v1/events", params={"site_id": "hes-a"}).json()["events"][0]["alarm_id"]

        def act(kind, details=None):
            return client.post(
                f"/api/v1/events/{aid}/actions",
                json={
                    "site_id": "hes-a",
                    "action_id": str(uuid4()),
                    "action": kind,
                    "details": details or {},
                },
            )

        assert act("acknowledge").json()["status"] == "confirmed"
        assert reconcile_once(client, journal, "hes-a", "generator-1", 1) == 2
        assert act("open_case").json()["status"] == "confirmed"
        assert act("handover", {"to": "reader"}).json()["status"] == "confirmed"
        assert act("accept_handover").json()["status"] == "confirmed"
        import os

        timer = float(os.getenv("YONT_IO_TEST_SUBSCRIBER_INTERVAL", "0.08"))
        stop, wake = threading.Event(), threading.Event()
        thread = threading.Thread(
            target=follow, args=(client, journal, "hes-a", "generator-1", wake, stop, timer)
        )
        thread.start()
        try:

            def until_seq(target):
                deadline = time.monotonic() + timer + 5
                while time.monotonic() < deadline:
                    with connect(journal) as db:
                        cursor = db.execute("SELECT * FROM subscriber_state").fetchone()
                        if cursor["seq"] == target:
                            return cursor
                    time.sleep(min(0.3, timer / 4))
                pytest.fail("Subscriber timer did not catch up")

            until_seq(5)
            with connect(primary) as db:
                ingest(db, sample(4, 70))
            missing_tail_at = time.monotonic()
            cursor = until_seq(6)
            elapsed = time.monotonic() - missing_tail_at
            if result_path := os.getenv("YONT_IO_TEST_SUBSCRIBER_EVIDENCE"):
                import json
                from pathlib import Path

                Path(result_path).write_text(
                    json.dumps(
                        {
                            "tested_at": datetime.now(UTC).isoformat(),
                            "interval_seconds": timer,
                            "missed_seq": 6,
                            "previous_seq": 5,
                            "applied_seq": cursor["seq"],
                            "timer_repair_seconds": round(elapsed, 3),
                            "scope": "FastAPI routes, PostgreSQL consumer, withheld wake hint",
                        },
                        indent=2,
                    )
                    + "\n"
                )
            assert cursor["state"]["events"][aid]["state"] == "normal"
            assert cursor["state"]["events"][aid]["acknowledged"]
        finally:
            stop.set()
            wake.set()
            thread.join(5)
        assert reconcile_once(client, journal, "hes-a", "generator-1") == 6
        with connect(journal) as db:
            assert db.execute("SELECT count(*) AS n FROM subscriber_applied").fetchone()["n"] == 6


def test_recovery_epoch_rotates_once(databases):
    from yont_io.domain.actions import rotate_publication_epoch

    primary, _ = databases
    with connect(primary) as db:
        ingest(db, sample(3, 86))
        old = db.execute("SELECT * FROM streams").fetchone()
    incident = uuid4()
    assert rotate_publication_epoch(primary, "hes-a", incident)
    assert not rotate_publication_epoch(primary, "hes-a", incident)
    with connect(primary) as db:
        checkpoint = db.execute("SELECT * FROM streams").fetchone()
        assert (
            checkpoint["generation"] != old["generation"]
            and checkpoint["seq"] == 0
            and checkpoint["baseline_snapshot"]
        )
        assert db.execute("SELECT status FROM event_outbox").fetchone()["status"] == "review"
        ingest(db, sample(5, 70))
        assert db.execute("SELECT seq FROM streams").fetchone()["seq"] == 1


def test_batch_classifies_transactional_replays_and_conflicts(databases):
    from yont_io.domain.batch import ingest_batch

    primary, _ = databases
    a = sample(3, 86)
    b = {**a, "value": 99}
    with connect(primary) as db:
        receipts = ingest_batch(db, [a, a, b, {**a, "revision": 2, "value": 88}])
        assert [r["result"] for r in receipts] == ["accepted", "duplicate", "conflict", "accepted"]
        assert db.execute("SELECT count(*) AS n FROM measurements").fetchone()["n"] == 2
        assert db.execute("SELECT count(*) AS n FROM source_conflicts").fetchone()["n"] == 1
        assert db.execute("SELECT count(*) AS n FROM alarms").fetchone()["n"] == 1
        assert ingest_batch(db, [a])[0]["result"] == "duplicate"
        with pytest.raises(ValueError):
            ingest_batch(db, [a, {**a, "site_id": "other"}])


def test_sensor_swap_and_as_known_series(databases, monkeypatch):
    from fastapi import HTTPException
    from yont_io.auth import Principal
    from yont_io.config import settings
    from yont_io.domain.api import SeriesQuery, series
    from yont_io.domain.dictionary import dictionary_at, save_sensor

    primary, journal = databases
    monkeypatch.setattr(settings, "database_url", primary)
    initialize(primary, journal, "hes-a", True)
    with connect(primary) as db:
        before = dictionary_at(db, "hes-a", "generator-1", "2026-11-26T09:59:59Z", None)
        after = dictionary_at(db, "hes-a", "generator-1", "2026-11-26T10:00:00Z", None)
        old = next(s for s in before["sensors"] if s["signal"] == "bearing_temperature")
        current = next(s for s in after["sensors"] if s["signal"] == "bearing_temperature")
        assert (old["sensor_id"], current["sensor_id"]) == ("RTD-01", "RTD-02")
        assert {k["kpi_id"] for k in after["kpis"]} == {"generated_energy", "capacity_ratio"}
        known = db.execute("SELECT clock_timestamp() AS at").fetchone()["at"]
    principal = Principal("reader", "Reader", frozenset({"analyst"}), frozenset({"hes-a"}))
    q = SeriesQuery(
        site_id="hes-a",
        equipment_id="generator-1",
        signal="bearing_temperature",
        start=datetime(2026, 11, 26, 10, tzinfo=UTC),
        limit=1,
    )
    assert series(q, principal)["samples"][0]["normalized_value"] == 69
    with connect(primary) as db:
        with pytest.raises(ValueError):
            save_sensor(
                db,
                "hes-a",
                "generator-1",
                current["signal"],
                current["source"],
                "overlap",
                1,
                current,
                "technician",
            )
        current.update(offset_value=1.5, document="calibration-correction-2")
        save_sensor(
            db,
            "hes-a",
            "generator-1",
            current["signal"],
            current["source"],
            current["assignment_id"],
            2,
            current,
            "technician",
        )
    updated = series(q, principal)["samples"][0]
    assert (
        updated["value"] == 69
        and updated["normalized_value"] == 70.5
        and updated["calibration_revision"] == 2
    )
    projected = series(q.model_copy(update={"projection": "chart"}), principal)
    assert projected["truncated"]
    assert projected["samples"] == [{
        "source": updated["source"],
        "source_time": updated["source_time"],
        "epoch": updated["epoch"],
        "record_id": updated["record_id"],
        "revision": updated["revision"],
        "quality": updated["quality"],
        "normalized_value": 70.5,
        "normalized_unit": updated["normalized_unit"],
        "withdrawn": updated["withdrawn"],
    }]
    q.known_at = known
    assert series(q, principal)["samples"][0]["normalized_value"] == 69
    chart_before_correction = q.model_copy(update={"projection": "chart"})
    assert series(chart_before_correction, principal)["samples"][0]["normalized_value"] == 69
    with pytest.raises(HTTPException) as unauthorized:
        series(chart_before_correction.model_copy(update={"site_id": "hes-b"}), principal)
    assert unauthorized.value.status_code == 403
    with connect(primary) as db:
        assert (
            db.execute("SELECT evidence FROM alarms WHERE signal='bearing_temperature'").fetchone()[
                "evidence"
            ]["calibration_revision"]
            == 1
        )


def test_kpi_energy_coverage_boundary_and_zero(databases, monkeypatch):
    from datetime import timedelta

    from yont_io.auth import Principal
    from yont_io.config import settings
    from yont_io.demo_seed import seed_dictionary
    from yont_io.domain.api import KpiQuery, calculate_kpis
    from yont_io.domain.batch import ingest_batch

    primary, _ = databases
    monkeypatch.setattr(settings, "database_url", primary)
    start = datetime(2026, 11, 26, 10, tzinfo=UTC)
    with connect(primary) as db:
        seed_dictionary(db, "hes-a")
        rows = [
            {
                **sample(1, 48),
                "record_id": str(i),
                "signal": "active_power",
                "unit": "MW",
                "source_time": (start + timedelta(seconds=i)).isoformat(),
            }
            for i in range(1800)
        ]
        for i in range(0, len(rows), 500):
            ingest_batch(db, rows[i : i + 500])
    q = KpiQuery(
        site_id="hes-a",
        equipment_id="generator-1",
        source="pg-report",
        start=start,
        end=start + timedelta(minutes=30),
    )
    principal = Principal("reader", "Reader", frozenset({"analyst"}), frozenset({"hes-a"}))
    result = calculate_kpis(q, principal)
    assert result["coverage"] == 1 and result["generated_energy"]["value"] == pytest.approx(24)
    assert result["capacity_ratio"]["value"] == 80
    with connect(primary) as db:
        ingest_batch(
            db, [{**rows[-1], "revision": 2, "value": 0}, {**rows[-2], "revision": 2, "quality": "bad"}]
        )
    result = calculate_kpis(q, principal)
    assert result["valid_seconds"] == 1799 and result["missing_seconds"] == 1
    assert result["generated_energy"]["value"] == pytest.approx(48 * 1798 / 3600)
    assert result["capacity_ratio"]["value"] == 0


def test_unbounded_series_selects_latest_n_then_orders_for_display(databases, monkeypatch):
    from yont_io.auth import Principal
    from yont_io.config import settings
    from yont_io.domain.api import SeriesQuery, series

    primary, _ = databases
    monkeypatch.setattr(settings, "database_url", primary)
    with connect(primary) as db:
        for minute in [1, 6, 3, 4, 2]:
            ingest(db, sample(minute, 70))
    p = Principal("reader", "Reader", frozenset(), frozenset({"hes-a"}))
    q = SeriesQuery(site_id="hes-a", equipment_id="generator-1", limit=2)
    response = series(q, p)
    assert response["truncated"] and [r["source_time"].minute for r in response["samples"]] == [4, 6]
    q.order = "desc"
    assert [r["source_time"].minute for r in series(q, p)["samples"]] == [6, 4]
    q.order = "asc"
    q.start = datetime(2026, 11, 26, 10, tzinfo=UTC)
    assert [r["source_time"].minute for r in series(q, p)["samples"]] == [1, 2]


def test_newest_page_does_not_pair_every_sample_with_every_name(databases, monkeypatch):
    """The names were joined by scanning all of them for each sample: 28 s for a page of a battery block."""
    from contextlib import contextmanager

    from yont_io.auth import Principal
    from yont_io.config import settings
    from yont_io.domain import api
    from yont_io.domain.batch import ingest_batch

    primary, _ = databases
    monkeypatch.setattr(settings, "database_url", primary)
    plans = []

    @contextmanager
    def explained(**options):
        with connect(primary) as db:

            class Recorder:
                def execute(self, query, params=None):
                    plans.append(db.execute("EXPLAIN (ANALYZE,FORMAT JSON) " + query, params).fetchone()["QUERY PLAN"])
                    return db.execute(query, params)

            yield Recorder()

    with connect(primary) as db:
        ingest_batch(
            db,
            [
                {**sample(minute, 70), "signal": f"signal-{signal}", "record_id": f"signal-{signal}-{minute}"}
                for signal in range(40)
                for minute in range(20)
            ],
        )
    monkeypatch.setattr(api, "connect", explained)
    q = api.SeriesQuery(site_id="hes-a", equipment_id="generator-1", order="desc", limit=30)
    page = api.series(q, Principal("reader", "Reader", frozenset(), frozenset({"hes-a"})))
    assert len(page["samples"]) == 30 and {r["source_time"].minute for r in page["samples"]} == {19}

    def nodes(node):
        yield node
        for child in node.get("Plans", []):
            yield from nodes(child)

    # Pairs of a sample and a name that were formed only to be thrown away: names times samples in the old query.
    discarded = sum(n.get("Rows Removed by Join Filter", 0) * n["Actual Loops"] for n in nodes(plans[0][0]["Plan"]))
    assert discarded == 0


def test_new_revision_reopens_snapshot_and_moves_archived_source_time(databases, tmp_path):
    from datetime import timedelta

    from yont_io.domain.archive import freeze, prune, verify_archive
    from yont_io.domain.batch import ingest_batch
    from yont_io.domain.sources import reconcile
    from yont_io.domain.store import digest

    primary, _ = databases
    root = sample(3, 86)
    with connect(primary) as db:
        receipt = ingest_batch(db, [root])[0]
        at = datetime.fromisoformat(root["source_time"])
        start, end = at - timedelta(minutes=5), at + timedelta(minutes=5)
        snap = reconcile(db, "hes-a", "pg-report", "1", start, end, 1, digest([["3", 1, receipt["digest"]]]))
        assert snap["verified"]
        if db.execute("SELECT 1 FROM pg_extension WHERE extname='timescaledb'").fetchone():
            chunk = db.execute(
                "SELECT range_start,range_end FROM timescaledb_information.chunks WHERE hypertable_name='historian_samples'"
            ).fetchone()
            start, end = chunk["range_start"], chunk["range_end"]
    generation = freeze(primary, start, end)
    verify_archive(primary, generation, tmp_path / "a", tmp_path / "b")
    prune(primary, generation)
    moved = {**root, "source_time": (end + timedelta(hours=1)).isoformat(), "revision": 2}
    with connect(primary) as db:
        assert ingest_batch(db, [moved])[0]["result"] == "accepted"
        assert db.execute("SELECT reopened_at FROM source_reconciliations").fetchone()["reopened_at"]
        assert db.execute("SELECT count(*) AS n FROM measurement_corrections").fetchone()["n"] == 1
        assert db.execute("SELECT source_time FROM effective_measurements").fetchone()[
            "source_time"
        ] == end + timedelta(hours=1)

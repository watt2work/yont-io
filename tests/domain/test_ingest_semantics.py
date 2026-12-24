"""What the historian promises to sources and readers, whatever its tables look like.

The relations read here (`source_records`, `measurements`, `all_measurements`, `measurement_receipts`, ...) are the
historian's published names. Both ingest paths are held to the same expectations; the few places where they differ
are written down as such.
"""

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier, Thread

import pytest
from yont_io.auth import Principal
from yont_io.config import settings
from yont_io.domain.archive import freeze, prune, verify_archive
from yont_io.domain.batch import ingest_batch
from yont_io.domain.sources import reconcile
from yont_io.domain.store import connect, digest, encoded, ingest

T0 = datetime(2026, 11, 26, 10, tzinfo=UTC)
SITE, SOURCE, EPOCH, UNIT = "hes-a", "pg-report", "1", "generator-1"
WIDE = "site_id,source,epoch,record_id,revision,equipment_id,signal,source_time,value,unit,quality,withdrawn"
# Identifiers a source may send. Several differ only in digits, signs, zeros or white space.
RECORD_IDS = [
    "generator-1-active_power-1797000000", "drum_level:1797000000", "active_power-1797000000", "0", "00", "007", "7",
    "07", "-7", "a-000", "a-0", "a-00", "a-10", "a-010", "a", "a-", "1.50", "1.5", "9" * 18, "9" * 19, "1" + "0" * 40,
    "0" * 25 + "1", "ölçüm-Ş-12", "ölçüm-ş-12", "测量🧪7", "٣٤", "x٣", "tail 5 ", "tail 5", " 5", "line\n5", "5\n",
    "b0a1c2d3-e4f5-4a6b-8c7d-9e0f1a2b3c4d", "2026-11-26T10:00:00Z", "a\x1f1", "a\t1", "%s{}'\"\\1", "z" * 299 + "3",
]


def row(record_id="3", minute=3, value=20.0, **changes):
    base = {
        "site_id": SITE, "source": SOURCE, "equipment_id": UNIT, "epoch": EPOCH, "record_id": record_id,
        "revision": 1, "source_time": (T0 + timedelta(minutes=minute)).isoformat(), "signal": "flow",
        "value": value, "unit": "m³/s", "quality": "good",
    }
    return {**base, **changes}


def single(db, rows, historical=True):
    return [ingest(db, r, historical) for r in rows]


def batch(db, rows, historical=True):
    return ingest_batch(db, rows, historical)


both = pytest.mark.parametrize("send", [single, batch])


def results(receipts):
    return [r["result"] for r in receipts]


def stored(db, relation="all_measurements"):
    return db.execute(f"SELECT * FROM {relation} ORDER BY source,epoch,record_id COLLATE \"C\",revision").fetchall()


def wide(r):
    """A sent record as the historian reports it."""
    return {**{"withdrawn": False}, **r, "source_time": datetime.fromisoformat(r["source_time"])}


def day(db):
    """The storage chunk around T0, or its UTC day without TimescaleDB."""
    if db.execute("SELECT 1 FROM pg_extension WHERE extname='timescaledb'").fetchone():
        chunk = db.execute(
            """SELECT range_start,range_end FROM timescaledb_information.chunks
               WHERE range_start<=%s AND range_end>%s AND hypertable_name NOT LIKE 'condition%%'""", (T0, T0),
        ).fetchone()
        return chunk["range_start"], chunk["range_end"]
    start = T0.replace(hour=0)
    return start, start + timedelta(days=1)


@both
def test_record_identifiers_are_exact_and_never_merge(databases, send):
    rows = [row(rid, minute=1, value=float(i)) for i, rid in enumerate(RECORD_IDS)]
    with connect(databases[0]) as db:
        receipts = send(db, rows)
        assert results(receipts) == ["accepted"] * len(rows)
        assert [r["digest"] for r in receipts] == [digest(r) for r in rows]
        expected = {r["record_id"]: r for r in map(wide, rows)}
        got = stored(db)
        assert list(got[0]) == WIDE.split(",")
        assert {r["record_id"]: r for r in got} == expected and len(got) == len(rows)
        ledger = db.execute("SELECT * FROM source_records").fetchall()
        assert list(ledger[0]) == ["site_id", "source", "epoch", "record_id", "revision", "digest", "received_at"]
        assert {r["record_id"]: r["digest"] for r in ledger} == {r["record_id"]: digest(r) for r in rows}
        assert results(send(db, rows)) == ["duplicate"] * len(rows)
        changed = [{**r, "value": -1.0} for r in rows]
        assert results(send(db, changed)) == ["conflict"] * len(rows)
        assert stored(db) == got


@both
def test_values_qualities_and_revision_bounds_round_trip(databases, send):
    rows = [
        row("null", value=None, quality="bad"), row("zero", value=0.0), row("tiny", value=5e-324),
        row("precise", value=0.1 + 0.2), row("huge", value=-1.7976931348623157e308), row("integer", value=5),
        row("quality", quality="Şüpheli " + "q" * 120), row("max", revision=2147483647),
        row("gone", withdrawn=True), row("kept", withdrawn=False),
        row("micro", source_time="2026-11-26T13:00:00.123456+03:00"),
        row("old", source_time="1969-12-31T23:59:59.5+00:00"),
    ]
    with connect(databases[0]) as db:
        assert set(results(send(db, rows))) == {"accepted"}
        assert {r["record_id"]: r for r in stored(db)} == {r["record_id"]: wide(r) for r in rows}
        assert results(send(db, rows)) == ["duplicate"] * len(rows)
        # A withdrawal flag that is spelled out is different content from one that is left out.
        assert results(send(db, [row("zero", value=0.0, withdrawn=False)])) == ["conflict"]


@both
def test_two_records_may_report_the_same_signal_and_instant(databases, send):
    with connect(databases[0]) as db:
        assert results(send(db, [row("a", value=1.0), row("b", value=2.0), row("c", value=1.0)])) == ["accepted"] * 3
        assert [r["value"] for r in stored(db, "effective_measurements")] == [1.0, 2.0, 1.0]


@both
def test_identity_is_scoped_to_site_source_and_epoch(databases, send):
    with connect(databases[0]) as db:
        for change in ({}, {"epoch": "2"}, {"source": "opcua-report"}, {"site_id": "hes-b"}):
            assert results(send(db, [row(**change)])) == ["accepted"]
            assert results(send(db, [row(**change)])) == ["duplicate"]
        # The equipment, the signal and the time are content, not identity.
        for change in ({"equipment_id": "generator-2"}, {"signal": "head"}, {"minute": 4}, {"unit": "l/s"}):
            assert results(send(db, [row(**change)])) == ["conflict"]
        assert len(stored(db)) == 4


@both
def test_revisions_may_arrive_in_any_order_and_change_everything(databases, send):
    with connect(databases[0]) as db:
        send(db, [row(revision=3, minute=30, value=3.0, unit="l/s", signal="head", equipment_id="generator-2")])
        send(db, [row(revision=1)])
        send(db, [row(revision=2, minute=9, value=2.0)])
        assert [r["revision"] for r in stored(db)] == [1, 2, 3]
        latest = stored(db, "effective_measurements")
        assert [(r["revision"], r["signal"], r["unit"], r["equipment_id"]) for r in latest] == [
            (3, "head", "l/s", "generator-2")
        ]
        send(db, [row(revision=4, withdrawn=True)])
        assert [r["withdrawn"] for r in stored(db, "effective_measurements")] == [True]


def test_a_batch_classifies_against_itself_and_the_ledger(databases):
    a = row("a")
    with connect(databases[0]) as db:
        got = ingest_batch(db, [a, {**a, "value": 1.0}, a, {**a, "revision": 2}, {**a, "value": 1.0}, row("b")], True)
        assert results(got) == ["accepted", "conflict", "duplicate", "accepted", "conflict", "accepted"]
        assert list(got[0]) == ["site_id", "source", "epoch", "record_id", "revision", "digest", "result"]
        assert len(stored(db)) == 3
        conflicts = db.execute("SELECT * FROM source_conflicts").fetchall()
        assert [(c["record_id"], c["digest"], c["incoming"]) for c in conflicts] == [
            ("a", digest({**a, "value": 1.0}), {**a, "value": 1.0})
        ]


@both
def test_every_answer_is_queued_for_the_source_until_it_is_delivered(databases, send):
    """The relay reports what became of a record: a repeated record is acknowledged again, as accepted."""
    a, other = row("a"), row("a", value=1.0)
    query = "SELECT record_id,digest,status,pending FROM measurement_receipts ORDER BY status"
    with connect(databases[0]) as db:
        expected = [
            {"record_id": "a", "digest": digest(a), "status": "accepted", "pending": True},
            {"record_id": "a", "digest": digest(other), "status": "conflict", "pending": True},
        ]
        send(db, [a])
        assert db.execute(query).fetchall() == expected[:1]
        send(db, [other])
        assert db.execute(query).fetchall() == expected
        send(db, [a])
        send(db, [other])
        assert db.execute(query).fetchall() == expected


@both
def test_rejected_input_leaves_nothing_behind(databases, send):
    with connect(databases[0]) as db:
        with pytest.raises(ValueError):
            send(db, [row(value=float("nan"))])
    with connect(databases[0]) as db:
        with pytest.raises(Exception, match="revision"):
            send(db, [row(revision=0)])
    with connect(databases[0]) as db:
        assert stored(db) == [] and db.execute("SELECT * FROM source_records").fetchall() == []


@both
def test_a_revision_marks_the_old_and_the_new_condition_window(databases, send):
    with connect(databases[0]) as db:
        send(db, [row(signal="active_power", minute=1)])
        db.execute("DELETE FROM condition_dirty")
        send(db, [row(signal="active_power", minute=21, revision=2)])
        windows = db.execute("SELECT window_start FROM condition_dirty ORDER BY 1").fetchall()
        assert [w["window_start"] for w in windows] == [T0, T0 + timedelta(minutes=20)]


@both
def test_a_closed_period_keeps_its_rows_and_collects_corrections(databases, send, tmp_path):
    url = databases[0]
    with connect(url) as db:
        original = [row("in"), row("ölçüm-07", value=None, quality="bad"), row("withdrawn", withdrawn=True)]
        send(db, original)
        start, end = day(db)
        outside = (end + timedelta(hours=1)).isoformat()
        send(db, [row("second", revision=2)])
    generation = freeze(url, start, end)
    late = [row("late"), row("in", revision=2, source_time=outside)]
    with connect(url) as db:
        send(db, late)
        send(db, [row("out", source_time=outside)])
        assert [r["record_id"] for r in stored(db, "measurement_corrections")] == ["in", "late"]
        assert [r["record_id"] for r in stored(db, "measurements")] == [
            "in", "out", "second", "withdrawn", "ölçüm-07"
        ]
    manifest = verify_archive(url, generation, tmp_path / "a", tmp_path / "b")
    frozen = sorted(map(wide, [*original, row("second", revision=2)]), key=lambda r: r["record_id"])
    lines = Path(manifest["paths"][0]).read_text(encoding="utf-8").splitlines()
    assert sorted(lines) == sorted(encoded(r) for r in frozen) and manifest["count"] == 4
    assert verify_archive(url, generation, tmp_path / "a", tmp_path / "b") == manifest
    with connect(url) as db:
        before = stored(db)
    prune(url, generation)
    with connect(url) as db:
        assert stored(db) == before
        assert [r["record_id"] for r in stored(db, "measurements")] == ["out"]
        assert [r["record_id"] for r in stored(db, "replayed_archive")] == ["in", "second", "withdrawn", "ölçüm-07"]
        # A pruned record is still known: repeats, conflicts and further revisions behave as before.
        assert results(send(db, [original[0]])) == ["duplicate"]
        assert results(send(db, [row("in", value=9.0)])) == ["conflict"]
        send(db, [row("ölçüm-07", revision=2, source_time=outside)])
        assert "ölçüm-07" in [r["record_id"] for r in stored(db, "measurement_corrections")]
        effective = {r["record_id"]: r["revision"] for r in stored(db, "effective_measurements")}
        assert effective == {"in": 2, "late": 1, "out": 1, "second": 2, "withdrawn": 1, "ölçüm-07": 2}


def test_where_the_two_paths_place_a_late_first_revision(databases):
    """Revision 1 arrives after revision 2 was frozen, with a time of its own outside the period."""
    url = databases[0]
    with connect(url) as db:
        single(db, [row("a", revision=2), row("b", revision=2)])
        start, end = day(db)
    freeze(url, start, end)
    outside = (end + timedelta(hours=1)).isoformat()
    with connect(url) as db:
        single(db, [row("a", source_time=outside)])
        batch(db, [row("b", source_time=outside)])
        # A revision that enters together with its frozen predecessor is judged by its own time.
        batch(db, [row("c"), row("c", revision=2, source_time=outside)])
        assert [(r["record_id"], r["revision"]) for r in stored(db, "measurement_corrections")] == [("a", 1), ("c", 1)]


@both
def test_reconciliation_digest_is_the_sources_own(databases, send):
    rows = [row(rid, minute=i % 50, value=float(i)) for i, rid in enumerate(RECORD_IDS)]
    rows += [row("a", minute=2, revision=2), row("moved", minute=1), row("moved", minute=70, revision=2)]
    end = T0 + timedelta(hours=1)
    with connect(databases[0]) as db:
        send(db, rows)
        send(db, [row("noise", epoch="2")])
        send(db, [row("noise", source="opcua-report")])

        def check():
            inside = [r for r in rows if datetime.fromisoformat(r["source_time"]) < end]
            manifest = sorted([[r["record_id"], r["revision"], digest(r)] for r in inside],
                              key=lambda r: (r[0].encode(), r[1]))
            return reconcile(db, SITE, SOURCE, EPOCH, T0, end, len(manifest), digest(manifest))

        done = check()
        assert done["verified"] and done["actual_digest"] == done["expected_digest"]
        reopened = "SELECT reopened_at IS NOT NULL AS open FROM source_reconciliations WHERE check_id=%s"
        send(db, [rows[0]])
        assert not db.execute(reopened, (done["check_id"],)).fetchone()["open"]
        send(db, [row("elsewhere", minute=90)])
        assert not db.execute(reopened, (done["check_id"],)).fetchone()["open"]
        send(db, [{**rows[0], "value": -5.0}])
        assert db.execute(reopened, (done["check_id"],)).fetchone()["open"]
        again = check()
        assert not again["verified"] and again["open_conflicts"] == 1
        # A correction that moves a record out of the range reopens it too.
        db.execute("DELETE FROM source_conflicts")
        done = check()
        rows.append(row("a-10", minute=80, revision=2))
        send(db, rows[-1:])
        assert done["verified"] and db.execute(reopened, (done["check_id"],)).fetchone()["open"]


def one_by_one(db, rows):
    """As the relay delivers single messages: a transaction each."""
    receipts = []
    for r in rows:
        receipts += single(db, [r])
        db.commit()
    return receipts


def together(url, calls):
    gate, answers = Barrier(len(calls)), [None] * len(calls)

    def work(i, call):
        try:
            with connect(url) as db:
                gate.wait(20)
                answers[i] = call(db)
        except Exception as error:  # reported to the main thread below
            answers[i] = error

    threads = [Thread(target=work, args=pair) for pair in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    failed = [a for a in answers if isinstance(a, Exception) or a is None]
    assert not failed, failed
    return answers


@both
def test_simultaneous_deliveries_accept_a_record_once(databases, send):
    url = databases[0]
    for turn in range(6):
        same = [row(f"same-{turn}-{i}") for i in range(20)]
        answers = together(url, [lambda db, rows=same: send(db, rows)] * 4)
        for column in zip(*map(results, answers), strict=True):
            assert sorted(column) == ["accepted", "duplicate", "duplicate", "duplicate"]
        rivals = [[row(f"rival-{turn}", value=float(v), equipment_id=f"g-{v}")] for v in range(4)]
        answers = together(url, [lambda db, rows=r: send(db, rows) for r in rivals])
        assert sorted(results(a)[0] for a in answers) == ["accepted", "conflict", "conflict", "conflict"]


@pytest.mark.parametrize("send", [one_by_one, batch])
def test_first_contact_of_many_units_at_once(databases, send):
    """New units, signals and identifier patterns appear in every transaction, in a different order."""
    url = databases[0]

    def rows(worker):
        names = [f"{name}-{i}" for i in range(6) for name in ("p", "q", "r")]
        random.Random(worker).shuffle(names)
        return [row(f"{n}#{worker}", signal=n, equipment_id=f"unit-{worker}", unit=n) for n in names]

    for answer in together(url, [lambda db, w=w: send(db, rows(w)) for w in range(6)]):
        assert set(results(answer)) == {"accepted"}
    with connect(url) as db:
        assert len(stored(db)) == 6 * 18


def test_reconciliation_waits_for_a_running_ingest(databases):
    url = databases[0]
    with connect(url) as writer, connect(url) as checker:
        ingest(writer, row())
        checker.execute("SET lock_timeout='300ms'")
        with pytest.raises(Exception, match="lock timeout"):
            reconcile(checker, SITE, SOURCE, EPOCH, T0, T0 + timedelta(hours=1), 1, "0" * 64)


def test_readers_agree_with_a_plain_model_of_the_accepted_records(databases, monkeypatch):
    """Random deliveries, checked against sixty lines of Python that know nothing about tables."""
    from yont_io.domain.api import SeriesQuery, series
    from yont_io.domain.dataport import RAW

    url = databases[0]
    monkeypatch.setattr(settings, "database_url", url)
    rng = random.Random(4)
    accepted, received = {}, {}
    marks = []
    for turn in range(40):
        rows = []
        for _ in range(rng.randint(1, 12)):
            signal = rng.choice(["flow", "head", "level"])
            rows.append(row(
                rng.choice(["{s}-{n}", "{s}:{n}", "{n}", "{s}-0{n}", "{s}{n}Z"]).format(s=signal, n=rng.randint(1, 30)),
                minute=rng.randint(0, 20), value=rng.choice([None, 1.0, 2.5, round(rng.random(), 3)]),
                revision=rng.choice([1, 1, 1, 2, 3]), signal=signal, epoch=rng.choice("12"),
                equipment_id=rng.choice([UNIT, "generator-2"]), unit=rng.choice(["m", "cm"]),
                quality=rng.choice(["good", "good", "bad"]), withdrawn=rng.random() < 0.15,
            ))
        with connect(url) as db:
            answers = (single if turn % 3 == 0 else batch)(db, rows)
            for r, answer in zip(rows, answers, strict=True):
                key = (r["epoch"], r["record_id"], r["revision"])
                known = accepted.get(key)
                expected = "accepted" if known is None else "duplicate" if known == r else "conflict"
                assert answer["result"] == expected, (turn, key)
                accepted.setdefault(key, r)
            at = db.execute("SELECT now() AS at").fetchone()["at"]
            for key in accepted:
                received.setdefault(key, at)
            marks.append(at)
    reader = Principal("reader", "Reader", frozenset(), frozenset({SITE}))
    order = ("source_time", "source", "signal", "epoch", "record_id", "revision")
    with connect(url) as db:
        ranks = {r["v"]: i for i, r in enumerate(db.execute(
            "SELECT DISTINCT record_id AS v FROM source_records ORDER BY record_id"))}
        assert {k: received[k] for k in accepted} == {
            (r["epoch"], r["record_id"], r["revision"]): r["received_at"]
            for r in db.execute("SELECT * FROM source_records")
        }

    def expect(q):
        known = q.known_at or marks[-1]
        pool = {k: wide(r) for k, r in accepted.items() if received[k] <= known}
        newest = {}
        for epoch, rid, revision in pool:
            newest[epoch, rid] = max(revision, newest.get((epoch, rid), 0))
        picked = [
            r for (epoch, rid, revision), r in pool.items()
            if (q.history or (revision == newest[epoch, rid] and not r["withdrawn"]))
            and r["equipment_id"] == q.equipment_id and q.signal in (None, r["signal"])
            and (q.start is None or r["source_time"] >= q.start) and (q.end is None or r["source_time"] < q.end)
        ]

        def rank(r):
            return [ranks[r[k]] if k == "record_id" else r[k] for k in order]

        latest = q.order == "desc" or (q.start is None and q.end is None)
        picked.sort(key=lambda r: rank(r)[1:])
        picked.sort(key=lambda r: r["source_time"], reverse=latest)
        page = picked[: q.limit]
        if latest and q.order == "asc":
            page.sort(key=lambda r: [r[k] for k in order])  # the API turns the page around in Python
        return page, len(picked) > q.limit

    for _ in range(150):
        start = T0 + timedelta(minutes=rng.randint(0, 15))
        q = SeriesQuery(
            site_id=SITE, equipment_id=rng.choice([UNIT, "generator-2"]), signal=rng.choice([None, "flow", "head"]),
            start=rng.choice([None, start]), end=rng.choice([None, start + timedelta(minutes=5)]),
            known_at=rng.choice([None, None, rng.choice(marks)]), order=rng.choice(["asc", "desc"]),
            history=rng.random() < 0.3, limit=rng.choice([1, 3, 10, 500]),
        )
        page, truncated = expect(q)
        got = series(q, reader)
        assert [{k: r[k] for k in WIDE.split(",")} for r in got["samples"]] == page, q
        assert got["truncated"] == truncated
        assert all(r["received_at"] == received[r["epoch"], r["record_id"], r["revision"]] for r in got["samples"])
    with connect(url) as db:
        q = SeriesQuery(site_id=SITE, equipment_id=UNIT, signal="flow", start=T0, end=T0 + timedelta(hours=1), limit=500)
        expected = sorted(expect(q)[0], key=lambda r: (r["source_time"], r["epoch"], ranks[r["record_id"]]))
        raw = db.execute(RAW, {"site": SITE, "equipment": UNIT, "source": SOURCE, "name": "flow", "start": q.start,
                               "end": q.end, "limit": 500}).fetchall()
        assert [(r["time"], r["value"], r["record_id"], r["revision"]) for r in raw] == [
            (r["source_time"], r["value"], r["record_id"], r["revision"]) for r in expected
        ]
        for relation in ("measurements", "all_measurements"):
            assert json.loads(encoded(stored(db, relation))) == json.loads(encoded(sorted(
                map(wide, accepted.values()), key=lambda r: (r["epoch"], r["record_id"].encode(), r["revision"]))))

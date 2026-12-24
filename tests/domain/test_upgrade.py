"""An existing historian moves to the slim layout without losing or changing a row, and can go back."""

from datetime import timedelta
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
from yont_io.config import settings
from yont_io.domain import initialize, upgrade
from yont_io.domain.archive import chunk_list, prune, verify_archive
from yont_io.domain.batch import ingest_batch
from yont_io.domain.store import connect, digest, encoded, ingest
from yont_io.migrate import DIRECTORY

from tests.domain.test_ingest_semantics import RECORD_IDS, SITE, T0, WIDE, row, stored, wide

RELATIONS = (*upgrade.OLD, "all_measurements", "effective_measurements", "source_conflicts")
KEYS = ("site_id", "source", "epoch", "record_id", "revision")


@pytest.fixture()
def first(service_urls):
    """A historian and a journal as the last release with the first layout left them, still empty."""
    created = []
    try:
        for base in service_urls:
            name = "yont_io_upgrade_" + uuid4().hex
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
            created.append((base, name))
        pair = [make_conninfo(base, dbname=name) for base, name in created]
        with connect(pair[0]) as db:
            if db.execute("SELECT 1 FROM pg_available_extensions WHERE name='timescaledb'").fetchone():
                db.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
            db.execute("CREATE TABLE schema_migrations(version text PRIMARY KEY,applied_at timestamptz DEFAULT now())")
            for path in sorted((DIRECTORY / "domain").glob("000[1-4]_*.sql")):
                db.execute(path.read_text(encoding="utf-8"), prepare=False)
                db.execute("INSERT INTO schema_migrations(version) VALUES (%s)", ("domain/" + path.stem,))
            if upgrade.timescale(db):
                db.execute("SELECT create_hypertable('measurements','source_time')")
        yield pair
    finally:
        for base, name in created:
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def put(db, r, table="measurements", pending=True, received=None):
    """Store an accepted record the way the first layout did."""
    r = wide(r)
    keys, sha = [r[k] for k in KEYS], digest(r)
    db.execute(
        "INSERT INTO source_records VALUES (%s,%s,%s,%s,%s,%s,coalesce(%s,now()))", (*keys, sha, received)
    )
    if table:
        db.execute(f"INSERT INTO {table}({WIDE}) VALUES ({','.join(['%s'] * 12)})", [r[k] for k in WIDE.split(",")])
    db.execute("INSERT INTO measurement_receipts VALUES (%s,%s,%s,%s,%s,%s,'accepted',%s)", (*keys, sha, pending))


def conflict(db, r):
    keys = [r[k] for k in KEYS]
    db.execute("INSERT INTO source_conflicts VALUES (%s,%s,%s,%s,%s,%s,%s)", (*keys, digest(r), Jsonb(r)))
    db.execute("INSERT INTO measurement_receipts VALUES (%s,%s,%s,%s,%s,%s,'conflict',true)", (*keys, digest(r)))


def fill(url):
    """Five weeks of varied records, with a pruned period, a closed one, corrections and conflicts."""
    week = timedelta(days=7)
    with connect(url) as db:
        for i, rid in enumerate(RECORD_IDS):
            put(db, row(rid, minute=i, value=[None, float(i), i / 7][i % 3], quality=["good", "bad", "Şüpheli"][i % 3]),
                received=T0 + timedelta(minutes=i))
        for i in range(1200):
            at = T0 + timedelta(minutes=35 * i)
            put(db, row(f"generator-{i % 3}-power-{int(at.timestamp())}", source_time=at.isoformat(), signal="power",
                        value=i * 0.1, unit="MW", equipment_id=f"generator-{i % 3}", withdrawn=i % 50 == 0,
                        source=["pg-report", "opcua-report"][i % 2], epoch=str(i % 4 // 3)), pending=i % 9 == 0)
        put(db, row("a", revision=2, minute=9000, value=-0.0, signal="head", unit="m"))
        put(db, row("a", revision=5, minute=1, withdrawn=True))
        put(db, row("late", source_time=(T0 - 4 * week).isoformat()), "measurement_corrections")
        for i in range(5):
            put(db, row(f"archived-{i}", source_time=(T0 - 4 * week + timedelta(minutes=i)).isoformat()), "replayed_archive")
        put(db, row("7", revision=2), "measurement_corrections")
        conflict(db, row("a", value=99.0))
        conflict(db, row("7", value=98.0))
        if upgrade.timescale(db):
            chunk = db.execute(
                """SELECT range_start,range_end FROM timescaledb_information.chunks
                   WHERE hypertable_name='measurements' ORDER BY range_start LIMIT 1"""
            ).fetchone()
            start, end = chunk["range_start"], chunk["range_end"]
        else:
            start, end = T0.replace(hour=0), T0.replace(hour=0) + week
        generation = uuid4()
        db.execute("INSERT INTO archive_periods VALUES (%s,%s,%s,'closed',%s,NULL)",
                   (start, end, generation, chunk_list(db, start, end, "measurements")))
    return generation


def contents(url, receipts=True):
    names = [n for n in RELATIONS if receipts or n != "measurement_receipts"]
    with connect(url) as db:
        return {n: sorted(encoded(r) for r in db.execute(f"SELECT * FROM {n}").fetchall()) for n in names}


def tables(url):
    with connect(url) as db:
        return {r["relname"]: r["relkind"] for r in db.execute(
            "SELECT relname,relkind FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','v')")}


def test_a_small_historian_is_carried_over_at_start(first, tmp_path):
    url = first[0]
    generation = fill(url)
    before = contents(url)
    initialize(*first, SITE)
    assert contents(url) == before
    shape = tables(url)
    assert all(shape[name] == "v" and shape["legacy_" + name] == "r" for name in upgrade.OLD)
    initialize(*first, SITE)
    assert contents(url) == before
    with connect(url) as db:
        for name in upgrade.OLD:
            assert len(before[name]) == db.execute(f"SELECT count(*) AS n FROM legacy_{name}").fetchone()["n"]
        tags = {(r["equipment_id"], r["source"], r["name"]) for r in db.execute("SELECT * FROM explorer_tags")}
        assert ("generator-1", "pg-report", "head") in tags and len(tags) == 8
        # Records from before the upgrade are recognised, whatever their identifier looks like.
        old = {r["record_id"]: r for r in stored(db) if r["revision"] == 1}
        assert ingest(db, old["ölçüm-ş-12"])["result"] == "duplicate"
        again = ingest_batch(db, [{**old[rid], "source_time": old[rid]["source_time"].isoformat()} for rid in RECORD_IDS])
        assert {r["result"] for r in again} == {"conflict"}, "the text of the time is part of the digest"
        assert len(stored(db)) == len(before["all_measurements"])
    # The closed period can still be archived and pruned: it now names the new chunks.
    manifest = verify_archive(url, generation, tmp_path / "a", tmp_path / "b")
    prune(url, generation)
    after = contents(url, receipts=False)
    assert after["all_measurements"] == before["all_measurements"]
    assert len(after["measurements"]) == len(before["measurements"]) - manifest["count"]


def test_a_new_historian_keeps_no_trace_of_the_first_layout(databases):
    shape = tables(databases[0])
    assert all(shape[name] == "v" for name in upgrade.OLD)
    assert not [name for name in shape if name.startswith("legacy_") or name == "historian_upgrade"]


def test_a_large_historian_is_not_touched_at_start(first, monkeypatch):
    url = first[0]
    fill(url)
    before, shape = contents(url), tables(url)
    monkeypatch.setattr(upgrade, "SMALL", 1000)
    with pytest.raises(upgrade.NotUpgraded, match="upgrade copy"):
        initialize(*first, SITE)
    assert (contents(url), tables(url)) == (before, shape)
    with connect(url) as db:
        assert not db.execute("SELECT 1 FROM schema_migrations WHERE version LIKE 'domain/0005%'").fetchone()
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", "1")
    upgrade.copy(url)
    assert contents(url) == before, "the installation keeps working on its tables during the copy"
    with pytest.raises(upgrade.NotUpgraded):
        initialize(*first, SITE)
    upgrade.finish(url)
    initialize(*first, SITE)
    assert contents(url) == before


@pytest.mark.parametrize("carry", ["1", "0"])
def test_an_interrupted_copy_resumes_beside_running_ingest(first, monkeypatch, carry):
    url = first[0]
    fill(url)
    monkeypatch.setattr(upgrade, "SLICE", 3)
    monkeypatch.setattr(upgrade, "MARGIN", 1)
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", carry)
    monkeypatch.setattr(settings, "receipt_outbox", carry == "1")
    register, calls = upgrade.register, []

    def failing(db, rows):
        register(db, rows)
        calls.append(1)
        if len(calls) in (4, 9):
            raise psycopg.OperationalError("the connection was lost")

    monkeypatch.setattr(upgrade, "register", failing)
    for turn in range(2):
        with pytest.raises(psycopg.OperationalError):
            upgrade.copy(url)
        with connect(url) as db:
            copied = db.execute("SELECT count(*) AS n FROM historian_ledger").fetchone()["n"]
            assert 0 < copied < 1200
            assert copied == db.execute("SELECT count(*) AS n FROM historian_points").fetchone()["n"]
            # The old release goes on writing: new times, old times and a further revision.
            put(db, row(f"live-{turn}", minute=60000 + turn))
            put(db, row(f"past-{turn}", minute=turn))
            put(db, row("a", revision=10 + turn, minute=5))
    upgrade.copy(url)
    upgrade.copy(url)
    with connect(url) as db:
        put(db, row("last"))
    before = contents(url)
    upgrade.finish(url)
    after = contents(url)
    receipts = after.pop("measurement_receipts")
    if carry == "1":
        assert receipts == before["measurement_receipts"]
    else:
        assert [r.replace('"pending":true', '"pending":false') for r in before["measurement_receipts"]] == receipts
    assert after == {k: v for k, v in before.items() if k != "measurement_receipts"}
    upgrade.finish(url)


def test_rows_missed_behind_the_copy_are_found_before_switching(first, monkeypatch):
    url = first[0]
    fill(url)
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", "1")
    monkeypatch.setattr(upgrade, "MARGIN", 0)
    before = contents(url)
    upgrade.copy(url)
    with connect(url) as db:
        db.execute("DELETE FROM historian_ledger WHERE seq%2=1 AND name_id IN (SELECT id FROM historian_names WHERE stem LIKE 'gen%')")
        db.execute("DELETE FROM historian_samples m WHERE NOT EXISTS (SELECT 1 FROM historian_ledger l WHERE (l.name_id,l.seq,l.revision)=(m.name_id,m.seq,m.revision))")
    upgrade.finish(url)
    assert contents(url) == before


def test_a_difference_stops_the_switch(first, monkeypatch):
    url = first[0]
    fill(url)
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", "1")
    before = contents(url)
    upgrade.copy(url)
    with connect(url) as db:
        db.execute("UPDATE historian_samples SET value=value+1e-9 WHERE value=1.0")
    with pytest.raises(upgrade.NotUpgraded, match="measurements"):
        upgrade.finish(url)
    assert contents(url) == before and tables(url)["measurements"] == "r"
    with connect(url) as db:
        put(db, row("still writable"))


def test_ledger_entries_and_measurements_without_their_partner(first, monkeypatch):
    url = first[0]
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", "1")
    with connect(url) as db:
        put(db, row("lost-1"), table=None)
        put(db, row("kept-1"))
    before = contents(url)
    upgrade.copy(url)
    upgrade.finish(url)
    assert contents(url) == before
    with connect(url) as db:
        assert ingest(db, wide(row("lost-1")))["result"] == "duplicate"
        assert ingest_batch(db, [row("lost-1", value=3.0)])[0]["result"] == "conflict"
    upgrade.revert(url)
    with connect(url) as db:
        db.execute("DELETE FROM source_records WHERE record_id='kept-1'")
        db.execute("TRUNCATE historian_ledger,historian_samples,historian_upgrade")
    with pytest.raises(upgrade.NotUpgraded, match="without an entry"):
        upgrade.copy(url)


def test_the_way_back_keeps_what_was_accepted_since(first, monkeypatch):
    url = first[0]
    fill(url)
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", "1")
    original = tables(url)
    before = contents(url)
    upgrade.copy(url)
    upgrade.finish(url)
    with connect(url) as db:
        rows = [row("new-1"), row("a", revision=11, minute=70000), row("new-2", signal="other", unit="x", withdrawn=True)]
        ingest_batch(db, rows)
        ingest(db, row("ölçüm-ş-12", revision=2, minute=2))
        ingest(db, row("new-1", value=5.0))
        db.execute("DELETE FROM receipt_outbox WHERE record_id='new-2'")
    after = contents(url)
    upgrade.revert(url)
    assert contents(url) == after and set(after["source_records"]) > set(before["source_records"])
    assert {k: v for k, v in tables(url).items() if k in original} == original
    with connect(url) as db:
        assert not db.execute("SELECT 1 FROM pg_class WHERE relname LIKE 'legacy%'").fetchone()
        put(db, row("after the return"))
    again = contents(url)
    upgrade.copy(url)
    upgrade.finish(url)
    assert contents(url) == again
    with pytest.raises(SystemExit, match="--confirm"):
        upgrade.drop_legacy(url, [])
    with connect(url) as db:
        name = db.info.dbname
    upgrade.drop_legacy(url, [name])
    assert contents(url) == again and not [t for t in tables(url) if t.startswith("legacy_")]
    with pytest.raises(SystemExit, match="no old tables"):
        upgrade.revert(url)


def test_an_administrator_leaves_everything_to_the_owner_and_readers_keep_their_grants(first, monkeypatch):
    url = first[0]
    suffix = uuid4().hex[:12]
    owner, reader = "yont_io_owner_" + suffix, "yont_io_reader_" + suffix
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", "0")
    fill(url)
    with connect(url) as db:
        name = db.info.dbname
        db.execute(f"CREATE ROLE {owner}; CREATE ROLE {reader}; ALTER DATABASE {name} OWNER TO {owner}")
        for table, kind in tables(url).items():
            db.execute(f"ALTER {'VIEW' if kind == 'v' else 'TABLE'} {table} OWNER TO {owner}")
        db.execute(f"GRANT SELECT ON measurements,source_records,effective_measurements TO {reader}")
    try:
        before = contents(url, receipts=False)
        upgrade.copy(url)
        upgrade.finish(url)
        with connect(url) as db:
            foreign = db.execute(
                """SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','v')
                   AND relowner<>%s::regrole""", (owner,)
            ).fetchall()
            assert foreign == []
            db.execute(f"SET ROLE {reader}")
            for relation in ("measurements", "source_records", "effective_measurements"):
                assert db.execute(f"SELECT count(*) AS n FROM {relation}").fetchone()["n"] == len(before[relation])
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute("SELECT 1 FROM historian_ledger")
    finally:
        with connect(url) as db:
            db.execute(f"DROP OWNED BY {reader}; REASSIGN OWNED BY {owner} TO CURRENT_USER; DROP ROLE {reader}; DROP ROLE {owner}")

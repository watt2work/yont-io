from pathlib import Path
from threading import Barrier, Thread
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from yont_io.migrate import DIRECTORY, migrate

SCOPES = ("core", "site", "domain", "notify")
LEGACY = Path(__file__).with_name("legacy")


@pytest.fixture()
def blank(service_urls):
    base = service_urls[0]
    created = []

    def make():
        name = "yont_io_migrate_test_" + uuid4().hex
        with psycopg.connect(base, autocommit=True) as db:
            db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
        created.append(name)
        return make_conninfo(base, dbname=name)

    try:
        yield make
    finally:
        for name in created:
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def run_all(dsn):
    done = []
    for scope in SCOPES:
        with psycopg.connect(dsn, row_factory=dict_row) as db:
            done += migrate(db, scope)
    return done


def catalog(dsn):
    """Everything about the shape of the schema that is not row data, independent of column order."""
    with psycopg.connect(dsn) as db:

        def rows(query):
            return sorted(tuple(map(str, r)) for r in db.execute(query).fetchall())

        return {
            "columns": rows(
                """SELECT table_name,column_name,data_type,is_nullable,column_default,is_identity
                   FROM information_schema.columns WHERE table_schema='public'"""
            ),
            "constraints": rows(
                """SELECT conrelid::regclass::text,conname,pg_get_constraintdef(oid)
                   FROM pg_constraint WHERE connamespace='public'::regnamespace"""
            ),
            "indexes": rows("SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public'"),
            "triggers": rows(
                "SELECT tgrelid::regclass::text,tgname,pg_get_triggerdef(oid) FROM pg_trigger WHERE NOT tgisinternal"
            ),
            "functions": rows(
                """SELECT proname,pg_get_functiondef(oid) FROM pg_proc
                   WHERE pronamespace='public'::regnamespace AND prokind<>'a'"""  # aggregates (citext) have no body
            ),
            "views": rows("SELECT viewname,definition FROM pg_views WHERE schemaname='public'"),
            "policies": rows("SELECT tablename,policyname,qual FROM pg_policies WHERE schemaname='public'"),
            "tables": rows("SELECT relname,relkind FROM pg_class WHERE relnamespace='public'::regnamespace"),
        }


def test_every_scope_has_numbered_files_without_gaps():
    for scope in SCOPES:
        numbers = [int(p.name[:4]) for p in (DIRECTORY / scope).glob("*.sql")]
        assert numbers and sorted(numbers) == list(range(1, len(numbers) + 1)), scope


def test_empty_and_legacy_databases_converge_on_one_schema(blank):
    fresh, legacy = blank(), blank()
    run_all(fresh)
    with psycopg.connect(legacy) as db:
        # A database as the 26 Nov release left it, before any ALTER-style evolution.
        db.execute((LEGACY / "schema_2026-11-26.sql").read_text(encoding="utf-8"))
        db.execute((LEGACY / "domain_schema_2026-11-26.sql").read_text(encoding="utf-8"))
        landing = db.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_name='sw_install' AND column_name='landing'"
        ).fetchone()
    assert landing is None, "the legacy fixture must be behind today's schema"
    assert catalog(fresh) != catalog(legacy), "the comparison must be able to see a difference"
    run_all(legacy)
    before, after = catalog(fresh), catalog(legacy)
    for key in before:
        assert before[key] == after[key], key


def test_applied_versions_are_recorded_once_and_a_rerun_does_nothing(blank):
    dsn = blank()
    first = run_all(dsn)
    assert first and len(first) == len(set(first))
    assert run_all(dsn) == []
    with psycopg.connect(dsn) as db:
        recorded = [r[0] for r in db.execute("SELECT version FROM schema_migrations ORDER BY version")]
    assert recorded == sorted(first)
    assert {v.split("/")[0] for v in recorded} == set(SCOPES)


def test_concurrent_starts_do_not_race(blank):
    dsn = blank()
    gate = Barrier(4)
    errors = []

    def start():
        try:
            gate.wait(timeout=10)
            run_all(dsn)
        except Exception as error:  # reported to the main thread below
            errors.append(repr(error))

    threads = [Thread(target=start) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    assert errors == []
    with psycopg.connect(dsn) as db:
        count = db.execute("SELECT count(*) FROM schema_migrations").fetchone()[0]
    assert count == len(list(DIRECTORY.glob("*/*.sql")))

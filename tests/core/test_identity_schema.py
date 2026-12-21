from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from yont_io.migrate import migrate

LEGACY = Path(__file__).with_name("legacy") / "schema_2026-11-26.sql"


@pytest.fixture()
def database(service_urls):
    base, name = service_urls[0], "yont_io_identity_test_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    try:
        yield make_conninfo(base, dbname=name)
    finally:
        with psycopg.connect(base, autocommit=True) as db:
            db.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def test_existing_users_and_sessions_survive_the_identity_migration(database):
    with psycopg.connect(database, row_factory=dict_row) as db:
        db.execute(LEGACY.read_text(encoding="utf-8"))
        db.execute("INSERT INTO sw_user(subject,display_name,roles,sites) VALUES ('operator','Op','{operator}','{hes-a}')")
        db.execute(
            "INSERT INTO sw_session(token_hash,subject,expires_at) VALUES ('h','operator',now()+interval '1 day')"
        )
        migrate(db, "core")
        user = db.execute("SELECT * FROM sw_user WHERE subject='operator'").fetchone()
        assert user["email"] is None and user["status"] == "active" and user["created_at"]
        assert user["last_login_at"] is None and user["platform_admin"] is False
        session = db.execute("SELECT * FROM sw_session WHERE token_hash='h'").fetchone()
        assert session["created_at"] and session["method"] is None and session["ip"] is None
        db.execute("UPDATE sw_user SET active=false WHERE subject='operator'")
        assert db.execute("SELECT status FROM sw_user").fetchone()["status"] == "disabled"


def test_email_is_unique_regardless_of_case_and_identities_are_unique(database):
    with psycopg.connect(database, row_factory=dict_row) as db:
        migrate(db, "core")
        insert = "INSERT INTO sw_user(subject,display_name,roles,sites,email) VALUES (%s,'n','{operator}','{s}',%s)"
        db.execute(insert, ("u:1", "Ada@Example.test"))
        db.execute(insert, ("u:null1", None))
        db.execute(insert, ("u:null2", None))  # several accounts without an email are fine
        with pytest.raises(psycopg.errors.UniqueViolation):
            db.execute(insert, ("u:2", "ada@example.test"))
        db.rollback()
        migrate(db, "core")
        db.execute(insert, ("u:1", "ada@example.test"))
        link = "INSERT INTO auth_identity(provider,provider_subject,user_subject,email) VALUES ('google','sub','u:1','a@b')"
        db.execute(link)
        with pytest.raises(psycopg.errors.UniqueViolation):
            db.execute(link)

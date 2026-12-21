from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from yont_io.domain import initialize
from yont_io.domain.store import connect


@pytest.fixture()
def databases(service_urls):
    originals = service_urls
    created = []
    try:
        for base in originals:
            name = "yont_io_test_" + uuid4().hex
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
            created.append((base, name))
        pair = [make_conninfo(base, dbname=name) for base, name in created]
        with connect(pair[0]) as db:
            if db.execute("SELECT 1 FROM pg_available_extensions WHERE name='timescaledb'").fetchone():
                db.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
        initialize(*pair, "hes-a")
        yield pair
    finally:
        for base, name in created:
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))

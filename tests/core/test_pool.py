import threading

import psycopg
import pytest
from psycopg_pool import ConnectionPool
from yont_io import db as database
from yont_io.config import settings
from yont_io.observability import request_id_var


@pytest.fixture()
def checkouts(monkeypatch):
    seen = []
    real = ConnectionPool.getconn

    def counting(self, *args, **kwargs):
        # Background workers (scheduler, scans) also use the pool: count only this request or this thread.
        seen.append((request_id_var.get(), threading.get_ident()))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(ConnectionPool, "getconn", counting)
    return seen


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/api/v1/session"), ("get", "/api/v1/session/presence"), ("post", "/api/v1/session/presence")],
)
def test_principal_and_handler_share_one_pool_checkout(installation, login, checkouts, method, path):
    login(installation, "operator")
    checkouts.clear()
    response = getattr(installation, method)(path)
    assert response.status_code in (200, 204), response.text
    assert len(checkouts) >= 1
    assert sum(1 for request_id, _ in checkouts if request_id is not None) == 1, checkouts


def test_unconverted_endpoints_run_on_the_pool(installation, login, checkouts):
    login(installation, "operator")
    checkouts.clear()
    assert installation.get("/api/v1/modules").status_code in (200, 404)
    assert any(request_id for request_id, _ in checkouts), "plain connect() calls run on the pool in the app"


def test_dedicated_connection_is_never_pooled(installation, checkouts):
    checkouts.clear()
    with database.dedicated() as db:
        assert isinstance(db, psycopg.Connection)
        db.autocommit = True
        assert db.execute("SELECT pg_try_advisory_lock(424242) AS ok").fetchone()["ok"]
    assert threading.get_ident() not in {thread for _, thread in checkouts}
    # Closing the dedicated connection released the session lock; a pooled connection could keep it.
    with psycopg.connect(settings.database_url) as other:
        assert other.execute("SELECT pg_try_advisory_lock(424242)").fetchone()[0]


def test_journal_connections_stay_outside_the_pool(installation, checkouts):
    checkouts.clear()
    with database.connect(settings.journal_url) as db:
        db.execute("SELECT 1")
    assert threading.get_ident() not in {thread for _, thread in checkouts}

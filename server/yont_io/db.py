"""PostgreSQL access: a connection pool for the application database, plain connections for everything else.

While the application runs (`start_pools`, called from the lifespan) `connect()` serves the historian
database and the identity database from a pool, so a request no longer opens a new server connection per
`with connect()` block. Outside the application (scripts, tests that never start it) and for the
independent journal database `connect()` opens a plain connection, as before.

`request_db` shares one pooled connection between `get_principal_shared` and the handler of a request.
Session-scoped state (advisory locks, autocommit) must not live on a pooled connection: use `dedicated()`.
"""

import threading
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

_lock = threading.Lock()
_pools: dict[str, ConnectionPool] = {}
_active = False


def _plain(dsn):
    return psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5)


def _pooled_dsns():
    return {dsn for dsn in (settings.database_url, settings.identity_url) if dsn}


def _pool(dsn):
    with _lock:
        pool = _pools.get(dsn)
        if pool is None:
            pool = ConnectionPool(
                dsn,
                min_size=1,
                max_size=settings.db_pool_max,
                timeout=settings.db_pool_timeout,
                max_idle=300,
                open=False,
                check=ConnectionPool.check_connection,
                kwargs={"row_factory": dict_row, "connect_timeout": 5, "prepare_threshold": None},
            )
            pool.open()
            _pools[dsn] = pool
        return pool


def start_pools():
    """Serve `connect()` from pools until `stop_pools`. Pools open lazily, one per database."""
    global _active
    _active = True


def stop_pools():
    global _active
    _active = False
    with _lock:
        pools = list(_pools.values())
        _pools.clear()
    for pool in pools:
        pool.close(timeout=5)


def connect(dsn=None):
    """A transaction context (`with connect() as db`): commit on success, rollback on error."""
    dsn = dsn or settings.database_url
    if _active and dsn in _pooled_dsns():
        return _pool(dsn).connection()
    return _plain(dsn)


@contextmanager
def dedicated(dsn=None):
    """A connection that never joins the pool: for session advisory locks and autocommit work."""
    with _plain(dsn or settings.database_url) as db:
        yield db


@contextmanager
def scope(db, dsn=None):
    """A transaction on the shared request connection `db`, or on a connection of its own when `db` is None."""
    if db is None:
        with connect(dsn) as own:
            yield own
    else:
        with db.transaction():
            yield db


def request_db():
    """Dependency: the one connection a request shares between its principal lookup and its handler.

    Cached per request by FastAPI. Handlers open their own work with `with db.transaction():`.
    """
    with connect(settings.identity_url or None) as db:
        yield db

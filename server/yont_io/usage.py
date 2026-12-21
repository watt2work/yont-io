"""Short-lived, installation-scoped copies of the authorized facility usage summary."""

from functools import lru_cache
from threading import Lock

from psycopg import IsolationLevel
from pydantic import BaseModel, Field, ValidationError

from .config import settings
from .db import connect

TTL_SECONDS = 30
# A site API serves one installation. Coalesce simultaneous misses inside each worker.
_fill_lock = Lock()


class ModuleUsage(BaseModel):
    module: str
    actions: int = Field(ge=0)
    users: int = Field(ge=0)


class Usage(BaseModel):
    site_id: str
    daily_active: int = Field(ge=0)
    weekly_active: int = Field(ge=0)
    items: list[ModuleUsage]


def read_usage(site):
    with connect() as db:
        # Both aggregates describe the same database snapshot, including concurrent audit writes.
        db.isolation_level = IsolationLevel.REPEATABLE_READ
        counts = db.execute(
            """SELECT count(DISTINCT subject) FILTER(WHERE at>=now()-interval '1 day') AS daily_active,
                      count(DISTINCT subject) AS weekly_active FROM sw_audit WHERE site_id=%s AND
                      at>=now()-interval '7 days'""",
            (site,),
        ).fetchone()
        items = db.execute(
            """SELECT module,count(*) AS actions,count(DISTINCT subject) AS users FROM sw_audit
               WHERE site_id=%s AND at>=now()-interval '7 days' GROUP BY module ORDER BY actions DESC,module""",
            (site,),
        ).fetchall()
    return {**counts, "items": items, "site_id": site}


@lru_cache(maxsize=1)
def redis_client(url):
    from redis import Redis
    from redis.backoff import NoBackoff
    from redis.retry import Retry

    return Redis.from_url(url, socket_timeout=0.1, socket_connect_timeout=0.1, retry=Retry(NoBackoff(), 0))


def cached_read(client, key, site):
    value = client.get(key)
    if value is not None:
        try:
            result = Usage.model_validate_json(value, strict=True)
        except ValidationError:
            return None
        if result.site_id == site:
            return result.model_dump()
    return None


def site_usage(site):
    if not settings.usage_redis_url:
        return read_usage(site)
    from redis.exceptions import RedisError

    client = redis_client(settings.usage_redis_url)
    key = f"yont_io:usage:v1:{settings.instance_id}:{site}"
    try:
        hit = cached_read(client, key, site)
        if hit is not None:
            return hit
        with _fill_lock:
            hit = cached_read(client, key, site)
            if hit is not None:
                return hit
            result = read_usage(site)
            try:
                client.set(key, Usage(**result).model_dump_json(), ex=TTL_SECONDS)
            except RedisError:
                pass  # The database already supplied this response.
            return result
    except RedisError:
        return read_usage(site)

"""Postgres based rate limits and per-user quotas (one `sw_rate_hit` row per counted request)."""

import ipaddress

from fastapi import HTTPException

from .config import settings
from .db import connect

HOUR = 3600
DAY = 86400


class Limited(Exception):
    def __init__(self, retry_after):
        super().__init__(retry_after)
        self.retry_after = retry_after


def hit(bucket, key, limit, window):
    """Count one request in `bucket` for `key`; raise `Limited` when `limit` requests fell in `window` seconds.

    The advisory lock serialises concurrent hits of one key so the limit is exact.
    """
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,2))", (bucket + ":" + key,))
        if bucket == "ai":
            user = db.execute("SELECT ai_daily_quota FROM sw_user WHERE subject=%s", (key,)).fetchone()
            if user and user["ai_daily_quota"] is not None:
                limit = user["ai_daily_quota"]
        db.execute("DELETE FROM sw_rate_hit WHERE at < now() - interval '2 days'")
        row = db.execute(
            """SELECT count(*) AS n FROM sw_rate_hit
               WHERE bucket=%s AND key=%s AND at > now() - make_interval(secs => %s)""",
            (bucket, key, window),
        ).fetchone()
        if limit <= 0:
            raise Limited(window)
        if row["n"] >= limit:
            wait = db.execute(
                """SELECT greatest(1, ceil(extract(epoch FROM at + make_interval(secs => %s) - now())))::int AS s
                   FROM sw_rate_hit WHERE bucket=%s AND key=%s AND at > now()-make_interval(secs => %s)
                   ORDER BY at OFFSET %s LIMIT 1""",
                (window, bucket, key, window, row["n"] - limit),
            ).fetchone()["s"]
            raise Limited(wait)
        db.execute("INSERT INTO sw_rate_hit(bucket,key) VALUES (%s,%s)", (bucket, key))


def network(address, v4=32, v6=64):
    """The rate key of a caller. One IPv6 customer holds a whole /64 or more, so its addresses count together."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    ip = getattr(ip, "ipv4_mapped", None) or ip
    prefix = v6 if ip.version == 6 else v4
    return str(ip) if prefix == ip.max_prefixlen else str(ipaddress.ip_network((ip, prefix), strict=False))


def enforce(bucket, key, limit, window, message):
    try:
        hit(bucket, key, limit, window)
    except Limited as limited:
        raise HTTPException(429, message, headers={"Retry-After": str(limited.retry_after)}) from None


def ai_quota(principal):
    """Daily per-user quota for the endpoints that cost model time."""
    enforce("ai", principal.subject, settings.ai_daily_quota, DAY, "Günlük yapay zekâ kotası doldu.")


def write_limit(principal):
    """Hourly per-user ceiling on open-ended record creation."""
    enforce("write", principal.subject, settings.write_hourly_limit, HOUR,
            "Çok fazla kayıt oluşturdunuz, biraz bekleyin.")

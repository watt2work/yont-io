"""Storage and HTTP ingress for the hosted synthetic fleet."""
import hmac
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

LEGACY_SITE_TARGET = "demo-hes"
# The first hosted fleet. An unscoped account holding all of it, or the legacy HES grant, has fleet-wide access.
FIRST_FLEET = frozenset({"demo-hes", "demo-res", "demo-ges", "demo-termik"})


def login_role(db, name, key):
    # A deployment can restart without keeping new credentials on the container filesystem.
    password = hmac.digest(key.encode(), name.encode(), "sha256").hex()
    role = sql.Identifier(name)
    exists = db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (name,)).fetchone()
    command = "ALTER ROLE {} PASSWORD {}" if exists else "CREATE ROLE {} LOGIN PASSWORD {}"
    db.execute(sql.SQL(command).format(role, sql.Literal(password)))
    return password


def extend_legacy_memberships(db, legacy_site, sites):
    # Keep the original grant for rollback. A manually scoped account follows only its HES.
    db.execute("""
        UPDATE sw_user SET sites=ARRAY(
            SELECT DISTINCT grant_id FROM unnest(sites || CASE
                WHEN local_override OR equipment IS NOT NULL THEN ARRAY[%s]::text[] ELSE %s::text[] END)
                AS grant_id ORDER BY grant_id)
        WHERE sites=ARRAY[%s]::text[]
        """, (LEGACY_SITE_TARGET, sites, legacy_site))


def fleet_grants(grants, scoped, legacy_site, sites):
    """An account's grants once the fleet has `sites`: fleet-wide access follows facilities added later."""
    held = set(grants)
    if scoped or not (legacy_site in held or FIRST_FLEET <= held):
        return sorted(held)
    return sorted(held | set(sites))


def extend_fleet_memberships(db, legacy_site, sites):
    rows = db.execute("SELECT subject, sites, local_override OR equipment IS NOT NULL FROM sw_user FOR UPDATE").fetchall()
    for subject, grants, scoped in rows:
        extended = fleet_grants(grants, scoped, legacy_site, sites)
        if set(extended) != set(grants):
            db.execute("UPDATE sw_user SET sites=%s WHERE subject=%s", (extended, subject))


def identity_reader(base, legacy_site, sites, key):
    name = "yont_io_fleet_reader"
    with psycopg.connect(base) as db:
        db.execute("SELECT pg_advisory_xact_lock(700312518)")
        password = login_role(db, name, key)
        db.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO yont_io_fleet_reader").format(sql.Identifier(db.info.dbname)))
        db.execute("GRANT USAGE ON SCHEMA public TO yont_io_fleet_reader")
        db.execute("GRANT SELECT ON sw_user, sw_session, sw_visit TO yont_io_fleet_reader")
        extend_legacy_memberships(db, legacy_site, sites)
        extend_fleet_memberships(db, legacy_site, sites)
    return make_conninfo(base, user=name, password=password)


def site_database(base, name, key, historian=False):
    # Each site owns only its dedicated database on each cluster.
    with psycopg.connect(base, autocommit=True) as db:
        db.execute("SELECT pg_advisory_lock(700312519)")
        owner = db.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=%s", (name,)).fetchone()
        if owner and owner[0] != name:
            raise RuntimeError(f"The existing {name} database has a different owner.")
        password = login_role(db, name, key)
        ident = sql.Identifier(name)
        if not owner:
            db.execute(sql.SQL("CREATE DATABASE {} OWNER {} TEMPLATE template0").format(ident, ident))
        db.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(ident))
        if historian:
            extensions = Path(__file__).resolve().parents[1] / "db/extensions.sql"
            with psycopg.connect(make_conninfo(base, dbname=name)) as target:
                target.execute(extensions.read_text())
    return make_conninfo(base, dbname=name, user=name, password=password)


def gateway_config(port, authority, peers, *, hydro_monitor=None, cfb_monitor=None, voice_socket=None):
    lines = ["{", "  admin off", "  auto_https off", "  persist_config off", "}", f":{port} {{", "  route {"]
    if voice_socket:
        lines.extend([
            "    @emaWorker path /api/v1/report-voice/worker/claim /api/v1/report-voice/worker/result/*",
            f"    reverse_proxy @emaWorker unix/{voice_socket}",
        ])
    monitors = [
        ("hydro", hydro_monitor, "demo-hes", "generator-1", "/metrics"),
        ("cfb", cfb_monitor, "demo-termik", "cfb-sim-1", "/cfb-metrics"),
    ]
    for name, peer, site, asset, _ in monitors:
        if not peer:
            continue
        # Each complete Grafana surface, including datasource queries, requires its own equipment grant.
        lines.extend([
            f"    @{name}Dashboard path /{name}-observe /{name}-observe/*",
            f"    handle @{name}Dashboard {{",
            "      route {",
            f"        forward_auth {peer} {{",
            f"          uri /api/v1/{name}-monitor/access?site_id={site}&equipment_id={asset}",
            "          header_up -X-YONT-IO-*",
            "        }",
            f"        reverse_proxy {name}-grafana:3000 {{",
            "          header_up -Cookie",
            "          header_up -Authorization",
            "          header_up -X-YONT-IO-*",
            "          header_up -X-WEBAUTH-USER",
            "          header_down -Set-Cookie",
            "        }",
            "      }",
            "    }",
            f"    @{name}WorkerMetrics path /api/v1/worker/{name}-monitor/metrics",
            f"    respond @{name}WorkerMetrics 404",
        ])
    for site, peer in peers.items():
        lines.extend([
            f"    handle_path /sites/{site}/* {{",
            "      route {",
            "        @private path /api/v1/ingest/* /api/v1/integrations/* /api/v1/worker/* /api/v1/session/* /api/v1/openapi.json",
            "        respond @private 404",
            "        @browser path /api/v1/* /scenes/*",
            f"        reverse_proxy @browser {peer} {{",
            "          header_up -X-YONT-IO-Proxy-Token",
            "          header_up -X-YONT-IO-Client-CN",
            "        }",
            "        respond 404",
            "      }",
            "    }",
        ])
    lines.extend(["    @unscoped path /sites/* /scenes/*", "    respond @unscoped 404",
                  f"    reverse_proxy {authority}", "  }", "}"])
    if hydro_monitor or cfb_monitor:
        lines.extend([":9187 {", "  bind {$YONT_IO_HYDRO_METRICS_BIND}"])
        for name, peer, _, _, route in monitors:
            if peer:
                lines.extend([
                    f"  handle {route} {{",
                    f"    rewrite * /api/v1/worker/{name}-monitor/metrics",
                    f"    reverse_proxy {peer} {{",
                    f"      header_up X-YONT-IO-Proxy-Token {{env.YONT_IO_{name.upper()}_METRICS_TOKEN}}",
                    "    }",
                    "  }",
                ])
        lines.extend(["  respond 404", "}"])
    return "\n".join(lines) + "\n"

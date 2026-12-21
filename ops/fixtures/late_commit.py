"""Hold an earlier PostgreSQL sequence allocation open while a later record becomes visible."""

import json
import os
import subprocess
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from psycopg import sql


def database(dsn, name):
    u = urlsplit(dsn)
    return urlunsplit((u.scheme, u.netloc, "/" + name, u.query, u.fragment))


def main():
    root = Path(__file__).resolve().parents[2]
    edge = root / "edge/target/debug/yont-io-edge"
    ident = uuid4().hex[:10]
    name = "late_source_" + ident
    reader = os.environ["EDGE_REPORT_DSN"]
    admin = f"postgresql://fixture:{quote(os.environ['MAIN_PASSWORD'], safe='')}@127.0.0.1:55434/report"
    with psycopg.connect(admin, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    admin = database(admin, name)
    with psycopg.connect(admin) as db:
        db.execute("""CREATE TABLE raw_power(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            source_time timestamptz NOT NULL,value double precision NOT NULL)""")
        db.execute("""CREATE VIEW public.yont_io_power_report AS SELECT id::text AS record_id,1::bigint AS revision,
            source_time,value FROM raw_power""")
        db.execute("GRANT SELECT ON public.yont_io_power_report TO yont_io_report")
    start = "2026-11-25T08:00:00Z"
    end = "2026-11-25T08:01:00Z"
    env = {
        **os.environ,
        "EDGE_SOURCE_EPOCH": "late-commit-" + ident,
        "EDGE_REPORT_DSN": database(reader, name),
        "EDGE_SPOOL": str(root / "ops/.local/spool" / (name + ".db")),
    }

    def observe():
        result = json.loads(
            subprocess.check_output([edge, "scan", "pg-report", start, end], env=env, text=True)
        )
        checked = json.loads(
            subprocess.check_output(
                [edge, "backfill", "pg-report", str(result["snapshot"])], env=env, text=True
            )
        )
        assert checked["verified"]
        return result["records"]

    with psycopg.connect(admin) as held:
        earlier = held.execute(
            "INSERT INTO raw_power(source_time,value) VALUES(%s,47) RETURNING id", (start,)
        ).fetchone()[0]
        with psycopg.connect(admin) as committed:
            later = committed.execute(
                "INSERT INTO raw_power(source_time,value) VALUES(%s,48) RETURNING id", (start,)
            ).fetchone()[0]
        assert earlier < later
        before = observe()
    after = observe()
    with psycopg.connect(os.environ["YONT_IO_DATABASE_URL"]) as db:
        cuts = db.execute(
            "SELECT expected_count,actual_count,verified,reopened_at IS NOT NULL FROM source_reconciliations WHERE epoch=%s ORDER BY checked_at",
            (env["EDGE_SOURCE_EPOCH"],),
        ).fetchall()
    assert before == 1 and after == 2 and cuts == [(1, 1, True, True), (2, 2, True, False)]
    print(
        json.dumps(
            {
                "source": "PostgreSQL repeatable-read reporting view",
                "earlier_id": earlier,
                "later_id": later,
                "visible_while_earlier_uncommitted": before,
                "visible_after_commit": after,
                "first_verified_cut_reopened": cuts[0][3],
                "new_cut_verified": cuts[1][2],
                "new_digest_count": cuts[1][1],
            }
        )
    )


if __name__ == "__main__":
    main()

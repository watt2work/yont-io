"""Carry a historian from its first tables to the slim layout of migrations/domain/0005_slim_historian.sql.

    python -m yont_io.domain.upgrade [--database NAME ...] status | copy | finish | revert | drop-legacy

`copy` runs beside the live installation, commits slice by slice and may be stopped and repeated at any time.
`finish` holds back writers, copies what arrived meanwhile, compares every row of both layouts and only then
switches the published names over in one transaction. The old tables stay as legacy_*; `revert` puts them back,
together with everything accepted since. `drop-legacy` deletes them, which cannot be undone.

A start of the application does the whole upgrade by itself while a historian is small, and refuses to start on a
larger one that has not been switched: it neither waits for hours nor touches the data.
"""

import argparse
import time

from psycopg.conninfo import make_conninfo

from ..config import env, settings
from ..migrate import migrate
from .historian import SAMPLE, SUPERSEDED, WIDE, numbered, register
from .store import connect

SMALL = 100_000  # records a start may carry over by itself
SLICE = 2_000  # heap blocks per transaction (16 MB)
MARGIN = 2_000  # blocks at the end of a table read again later: a commit may still have been in flight there
KEYS = "site_id,source,epoch,record_id,revision"
TARGETS = {
    "measurements": "historian_samples",
    "measurement_corrections": "historian_corrections",
    "replayed_archive": "historian_replays",
}
OLD = (*TARGETS, "source_records", "measurement_receipts")
LEDGER = KEYS + ",digest,received_at"
RECEIPT = KEYS + ",digest,status"


def _wide(table):
    return f"""SELECT s.site_id,s.source,s.epoch,historian_record_id(n.stem,m.seq) AS record_id,m.revision,s.equipment_id,
        s.signal,m.source_time,m.value,s.unit,m.quality,m.withdrawn FROM {table} m
        JOIN historian_series s ON s.id=m.series_id LEFT JOIN historian_names n ON n.id=m.name_id"""


# The published names. Reports, dashboards and the diagnostic scripts read these; the server's own frequent
# queries use the tables behind them.
VIEWS = {name: _wide(table) for name, table in TARGETS.items()} | {
    "source_records": """SELECT n.site_id,n.source,n.epoch,historian_record_id(n.stem,l.seq) AS record_id,l.revision,
        encode(l.digest,'hex') AS digest,l.received_at FROM historian_ledger l JOIN historian_names n ON n.id=l.name_id""",
    "all_measurements": f"SELECT {WIDE} FROM historian_records",
    "effective_measurements": f"SELECT {WIDE} FROM historian_records m WHERE NOT {SUPERSEDED}",
    # Every answer ever given follows from the ledger and the conflicts; the outbox knows which are still to be sent.
    "measurement_receipts": f"""SELECT a.*,o.digest IS NOT NULL AS pending FROM (
        SELECT {KEYS},digest,'accepted' AS status FROM source_records
        UNION ALL SELECT {KEYS},digest,'conflict' FROM source_conflicts) a
        LEFT JOIN receipt_outbox o USING ({KEYS},digest)""",
}
FIRST_VIEWS = {
    "all_measurements": " UNION ALL ".join(f"SELECT * FROM {name}" for name in TARGETS),
    "effective_measurements": """SELECT DISTINCT ON (site_id,source,epoch,record_id) * FROM all_measurements
        ORDER BY site_id,source,epoch,record_id,revision DESC""",
}


class NotUpgraded(RuntimeError):
    """The historian still has its first layout and cannot be switched here and now."""


def switched(db):
    kind = db.execute("SELECT relkind FROM pg_class WHERE oid=to_regclass('source_records')").fetchone()
    return bool(kind) and kind["relkind"] == "v"


def timescale(db):
    return bool(db.execute("SELECT 1 FROM pg_extension WHERE extname='timescaledb'").fetchone())


def hypertable(db):
    if not timescale(db):
        return
    # Archive periods cover whole chunks, so an installation keeps the chunk length it already has.
    old = db.execute(
        """SELECT time_interval FROM timescaledb_information.dimensions
           WHERE hypertable_schema=current_schema() AND hypertable_name='measurements'"""
    ).fetchone()
    db.execute(
        """SELECT create_hypertable('historian_samples','source_time',if_not_exists=>TRUE,migrate_data=>TRUE,
           create_default_indexes=>FALSE,chunk_time_interval=>%s::interval)""",
        (old and old["time_interval"],),
    )


def ensure(db):
    """At start, inside the caller's transaction: a small or empty historian is switched, a large one refused."""
    hypertable(db)
    if switched(db):
        return
    size = db.execute(
        "SELECT count(*) AS n FROM (SELECT 1 FROM source_records LIMIT %s) s", (SMALL + 1,)
    ).fetchone()["n"]
    if size > SMALL:
        raise NotUpgraded(
            f"This historian keeps more than {SMALL} records in its first layout. Run "
            "'python -m yont_io.domain.upgrade copy' and then 'finish' before starting this version; "
            "see docs/historian-upgrade.md. Nothing has been changed."
        )
    db.execute(f"LOCK TABLE {','.join(OLD)} IN ACCESS EXCLUSIVE MODE")
    for _ in copy_slices(db):
        pass
    complete(db, settings.receipt_outbox)


# --- copying -------------------------------------------------------------------------------------------------


def heaps(db):
    """Every physical table with samples, as (heap, slim table), oldest chunk first."""
    for name, target in TARGETS.items():
        chunks = []
        if timescale(db):
            chunks = db.execute(
                """SELECT format('%%I.%%I',chunk_schema,chunk_name) AS heap FROM timescaledb_information.chunks
                   WHERE hypertable_schema=current_schema() AND hypertable_name=%s ORDER BY range_start,chunk_name""",
                (name,),
            ).fetchall()
        yield from ((heap, target) for heap in ([c["heap"] for c in chunks] or [name]))


def copy_slices(db):
    """Copy what is missing, one slice per step. The caller may commit after each: the position is part of it."""
    db.execute(
        """CREATE TABLE IF NOT EXISTS historian_upgrade(
               step text PRIMARY KEY, position bigint NOT NULL, at timestamptz NOT NULL DEFAULT now())"""
    )
    for heap, target in list(heaps(db)):
        blocks = db.execute("SELECT pg_relation_size(%s::regclass)/current_setting('block_size')::int AS n", (heap,))
        blocks = blocks.fetchone()["n"]
        done = db.execute("SELECT position FROM historian_upgrade WHERE step=%s", (heap,)).fetchone()
        for first in range(done["position"] if done else 0, blocks, SLICE):
            last = min(first + SLICE, blocks)
            rows = copy_blocks(db, heap, target, first, last)
            db.execute(
                """INSERT INTO historian_upgrade(step,position) VALUES (%s,%s) ON CONFLICT(step)
                   DO UPDATE SET position=excluded.position,at=now()""",
                (heap, max(first, min(last, blocks - MARGIN))),
            )
            yield heap, last, blocks, rows


def copy_blocks(db, heap, target, first, last):
    db.execute("DROP TABLE IF EXISTS pg_temp.upgrade_slice,pg_temp.upgrade_rows")
    # Neighbouring rows arrived together, so their ledger entries are neighbours too: one index lookup each beats
    # reading the whole ledger, which is what the planner would do for a slice of this size.
    plan = ("enable_hashjoin", "enable_mergejoin", "max_parallel_workers_per_gather")
    for name in plan:
        db.execute(f"SET LOCAL {name}=0")
    db.execute(
        f"""CREATE TEMP TABLE upgrade_slice AS SELECT {",".join("m." + c for c in WIDE.split(","))},
            historian_stem(m.record_id) AS stem,historian_seq(m.record_id) AS seq,r.digest,r.received_at
            FROM {heap} m LEFT JOIN source_records r USING({KEYS})
            WHERE m.ctid>='({first},0)'::tid AND m.ctid<'({last},0)'::tid"""
    )
    for name in plan:
        db.execute(f"SET LOCAL {name} TO DEFAULT")
    db.execute("ANALYZE pg_temp.upgrade_slice")
    if db.execute("SELECT 1 FROM pg_temp.upgrade_slice WHERE digest IS NULL LIMIT 1").fetchone():
        raise NotUpgraded(f"{heap} holds a measurement without an entry in source_records.")
    register(db, "pg_temp.upgrade_slice")
    # Only what the new ledger does not know yet, so repeating a slice adds nothing. Sorted by series: neighbours
    # in a chart become neighbours on disk.
    db.execute(
        f"""CREATE TEMP TABLE upgrade_rows AS SELECT * FROM ({numbered("pg_temp.upgrade_slice")}) m
            WHERE NOT EXISTS (SELECT 1 FROM historian_ledger l
                              WHERE (l.name_id,l.seq,l.revision)=(m.name_id,m.seq,m.revision))
            ORDER BY series_id,source_time"""
    )
    db.execute(
        """INSERT INTO historian_ledger(received_at,source_time,seq,name_id,revision,series_id,digest)
           SELECT received_at,source_time,seq,name_id,revision,series_id,decode(digest,'hex') FROM pg_temp.upgrade_rows"""
    )
    return db.execute(f"INSERT INTO {target}({SAMPLE}) SELECT {SAMPLE} FROM pg_temp.upgrade_rows").rowcount


# --- switching -----------------------------------------------------------------------------------------------


def fingerprint(db, columns, relation):
    """Row count and the sum of a 64 bit hash over the text of every row; the order of the rows does not matter."""
    return db.execute(
        f"""SELECT count(*) AS rows,coalesce(sum(hashtextextended(ROW({columns})::text,0)),0)::text AS content
            FROM {relation}"""
    ).fetchone()


def compare(db, receipts):
    """Old table against new view, row for row. The view texts are the ones that will be published."""
    db.execute("SET LOCAL timezone='UTC'")
    pairs = {name: (WIDE, name) for name in TARGETS}
    pairs["source_records"] = (LEDGER, "source_records")
    report = {
        name: {"old": fingerprint(db, columns, old), "new": fingerprint(db, columns, f"({VIEWS[name]}) slim")}
        for name, (columns, old) in pairs.items()
    }
    if receipts:
        report["pending receipts"] = {
            "old": fingerprint(db, RECEIPT, "(SELECT * FROM measurement_receipts WHERE pending) old"),
            "new": fingerprint(db, RECEIPT, "receipt_outbox"),
        }
    return report


def differences(report):
    return [name for name, sides in report.items() if sides["old"] != sides["new"]]


def complete(db, receipts, say=lambda text: None):
    """Verify and switch, in the caller's transaction, which already keeps writers out of the old tables."""
    if receipts:
        db.execute(
            f"""INSERT INTO receipt_outbox({RECEIPT}) SELECT {RECEIPT} FROM measurement_receipts WHERE pending
                ON CONFLICT DO NOTHING"""
        )
    report = compare(db, receipts)
    if differences(report):
        # Space freed by an aborted insert may have been filled behind the copy, and a ledger entry may have lost
        # its measurement. Read everything once more; what is there already is skipped.
        say("differences found, reading the old tables again: " + ", ".join(differences(report)))
        db.execute("DELETE FROM historian_upgrade")
        for _ in copy_slices(db):
            pass
        db.execute(
            """INSERT INTO historian_names(site_id,source,epoch,stem)
                SELECT DISTINCT site_id,source,epoch,historian_stem(record_id) FROM source_records
                EXCEPT SELECT site_id,source,epoch,stem FROM historian_names;
                INSERT INTO historian_ledger(received_at,seq,name_id,revision,digest)
                SELECT r.received_at,historian_seq(r.record_id),n.id,r.revision,decode(r.digest,'hex')
                FROM source_records r JOIN historian_names n ON (n.site_id,n.source,n.epoch,n.stem)=
                (r.site_id,r.source,r.epoch,historian_stem(r.record_id)) ON CONFLICT DO NOTHING"""
        )
        report = compare(db, receipts)
        if wrong := differences(report):
            raise NotUpgraded(f"Old and new rows differ in {', '.join(wrong)}: {report}. Nothing was switched.")
    for name, sides in report.items():
        say(f"{name}: {sides['old']['rows']} rows, content {sides['old']['content']} in both layouts")
    from .archive import chunk_list

    for period in db.execute("SELECT * FROM archive_periods WHERE status<>'pruned'").fetchall():
        db.execute(
            "UPDATE archive_periods SET chunks=%s WHERE generation=%s",
            (chunk_list(db, period["period_start"], period["period_end"]), period["generation"]),
        )
    publish(db)
    for table in ("series", "names", "ledger", "samples", "corrections", "replays"):
        db.execute(f"ANALYZE historian_{table}")
    return report


def publish(db):
    """Give the published names to the views. Old tables with rows are kept as legacy_*, empty ones removed."""
    empty = not any(db.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone() for name in OLD)
    readers = db.execute(
        """SELECT DISTINCT c.relname,CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(a.grantee))
           END AS reader FROM pg_class c, aclexplode(c.relacl) a WHERE c.oid=ANY(%s::text[]::regclass[])
           AND a.privilege_type='SELECT' AND a.grantee<>c.relowner""",
        (list(OLD),),
    ).fetchall()
    for name in OLD:
        db.execute(f"ALTER TABLE {name} RENAME TO legacy_{name}")
    for name, body in VIEWS.items():
        db.execute(f"CREATE OR REPLACE VIEW {name} AS {body}")
    for grant in readers:
        db.execute(f"GRANT SELECT ON {grant['relname']} TO {grant['reader']}")
    if empty:
        db.execute(f"DROP TABLE {','.join('legacy_' + name for name in OLD)},historian_upgrade")
    else:
        db.execute(
            "INSERT INTO historian_upgrade(step,position) VALUES ('switched',0) ON CONFLICT(step) DO UPDATE SET at=now()"
        )


# --- commands ------------------------------------------------------------------------------------------------


def session(url):
    """A connection acting as the owner of the historian, also when an administrator of the cluster logs in."""
    db = connect(url)
    owner = db.execute(
        "SELECT quote_ident(pg_get_userbyid(relowner)) AS name FROM pg_class WHERE oid=to_regclass('source_records')"
    ).fetchone()
    if not owner:
        raise SystemExit("This database has no historian.")
    db.execute(f"SET ROLE {owner['name']}")
    db.execute("SET jit=off")
    db.commit()
    return db


def status(url):
    with session(url) as db:
        done = switched(db)
        print("layout:", "slim" if done else "first")
        for r in db.execute(
            """SELECT c.relname,pg_size_pretty(CASE WHEN h.hypertable_name IS NULL THEN pg_total_relation_size(c.oid)
                 ELSE hypertable_size(c.oid) END) AS size FROM pg_class c
               LEFT JOIN timescaledb_information.hypertables h
                 ON (h.hypertable_schema,h.hypertable_name)=(c.relnamespace::regnamespace::text,c.relname)
               WHERE c.relkind='r' AND c.relnamespace=current_schema()::regnamespace
                 AND (c.relname LIKE 'historian%%' OR c.relname LIKE 'legacy_%%' OR c.relname='receipt_outbox'
                      OR c.relname=ANY(%s)) ORDER BY 1"""
            if timescale(db)
            else """SELECT relname,pg_size_pretty(pg_total_relation_size(oid)) AS size FROM pg_class
               WHERE relkind='r' AND relnamespace=current_schema()::regnamespace
                 AND (relname LIKE 'historian%%' OR relname LIKE 'legacy_%%' OR relname='receipt_outbox'
                      OR relname=ANY(%s)) ORDER BY 1""",
            (list(OLD),),
        ).fetchall():
            print(f"  {r['relname']}: {r['size']}")
        if db.execute("SELECT to_regclass('historian_upgrade') AS t").fetchone()["t"]:
            for r in db.execute("SELECT step,position,at FROM historian_upgrade ORDER BY at").fetchall():
                print(f"  {r['at']:%Y-%m-%d %H:%M:%S} {r['step']} {r['position']}")


def copy(url):
    with session(url) as db:
        if switched(db):
            print("already switched")
            return
        migrate(db, "domain")
        hypertable(db)
        db.commit()
        # A lost commit is a repeated slice, because the position is committed with the rows.
        db.execute("SET synchronous_commit=off")
        started, total = time.monotonic(), 0
        for heap, block, blocks, rows in copy_slices(db):
            db.commit()
            total += rows
            print(f"{heap}: block {block}/{blocks}, {total} rows, {total / (time.monotonic() - started):.0f}/s", flush=True)
        for table in ("series", "names", "ledger", "samples"):
            db.execute(f"ANALYZE historian_{table}")


def finish(url):
    if env("RECEIPT_OUTBOX") not in ("0", "1"):
        raise SystemExit(
            "Set YONT_IO_RECEIPT_OUTBOX for this command as in the installation: 1 carries the receipts that the "
            "relay still has to deliver, 0 leaves them behind."
        )
    with session(url) as gate:
        if switched(gate):
            print("already switched")
            return
        gate.execute(f"LOCK TABLE {','.join(OLD)} IN SHARE MODE")  # readers go on, writers wait
        copy(url)
        complete(gate, settings.receipt_outbox, say=lambda text: print(text, flush=True))
    print("switched; the old tables remain as legacy_*")


def revert(url):
    """Give the published names back to the first tables, with everything accepted since the switch."""
    with session(url) as db:
        if not switched(db) or not db.execute("SELECT to_regclass('legacy_source_records') AS t").fetchone()["t"]:
            raise SystemExit("There are no old tables to return to.")
        db.execute(
            """LOCK TABLE historian_ledger,historian_samples,historian_corrections,historian_replays,receipt_outbox
               IN ACCESS EXCLUSIVE MODE"""
        )
        if db.execute(
            """SELECT 1 FROM archive_periods p WHERE status='pruned' AND EXISTS (SELECT 1 FROM legacy_measurements m
               WHERE m.source_time>=p.period_start AND m.source_time<p.period_end)"""
        ).fetchone():
            raise SystemExit("An archive period was pruned after the switch; the old tables no longer match it.")
        # An hour of overlap covers transactions that began before the switch.
        db.execute(
            f"""CREATE TEMP TABLE upgrade_back ON COMMIT DROP AS SELECT n.site_id,n.source,n.epoch,
                historian_record_id(n.stem,l.seq) AS record_id,l.revision,encode(l.digest,'hex') AS digest,l.received_at
                FROM historian_ledger l JOIN historian_names n ON n.id=l.name_id
                WHERE l.received_at>=(SELECT at-interval '1 hour' FROM historian_upgrade WHERE step='switched')
                AND NOT EXISTS (SELECT 1 FROM legacy_source_records o WHERE (o.{",o.".join(KEYS.split(","))})=
                (n.site_id,n.source,n.epoch,historian_record_id(n.stem,l.seq),l.revision))"""
        )
        db.execute("ANALYZE pg_temp.upgrade_back")
        rows = db.execute(f"INSERT INTO legacy_source_records({LEDGER}) SELECT {LEDGER} FROM pg_temp.upgrade_back").rowcount
        for name, table in TARGETS.items():
            db.execute(
                f"""INSERT INTO legacy_{name}({WIDE}) SELECT m.* FROM pg_temp.upgrade_back b
                    JOIN historian_names n ON (n.site_id,n.source,n.epoch,n.stem)=
                         (b.site_id,b.source,b.epoch,historian_stem(b.record_id))
                    JOIN historian_ledger l ON (l.name_id,l.seq,l.revision)=(n.id,historian_seq(b.record_id),b.revision)
                    JOIN LATERAL ({_wide(table)} WHERE m.series_id=l.series_id AND m.source_time=l.source_time
                         AND (m.name_id,m.seq,m.revision)=(l.name_id,l.seq,l.revision)) m ON true"""
            )
        db.execute(
            f"""INSERT INTO legacy_measurement_receipts({RECEIPT},pending)
                SELECT {",".join("r." + c for c in RECEIPT.split(","))},false FROM (
                  SELECT *,'accepted' AS status FROM pg_temp.upgrade_back) r ON CONFLICT DO NOTHING;
                INSERT INTO legacy_measurement_receipts({RECEIPT},pending) SELECT {RECEIPT},true FROM receipt_outbox
                ON CONFLICT({KEYS},digest) DO UPDATE SET pending=true"""
        )
        db.execute(f"DROP VIEW {','.join(OLD)}")
        for name in OLD:
            db.execute(f"ALTER TABLE legacy_{name} RENAME TO {name}")
        for name, body in FIRST_VIEWS.items():
            db.execute(f"CREATE OR REPLACE VIEW {name} AS {body}")
        from .archive import chunk_list

        for period in db.execute("SELECT * FROM archive_periods WHERE status<>'pruned'").fetchall():
            db.execute(
                "UPDATE archive_periods SET chunks=%s WHERE generation=%s",
                (chunk_list(db, period["period_start"], period["period_end"], "measurements"), period["generation"]),
            )
        db.execute("DELETE FROM historian_upgrade WHERE step='switched'")
    print(f"returned to the first layout; {rows} records accepted since the switch were carried back")


def drop_legacy(url, confirmed):
    with session(url) as db:
        name = db.info.dbname
        if not switched(db):
            raise SystemExit("The historian still uses these tables.")
        if name not in confirmed:
            raise SystemExit(f"This deletes the old tables for good. Repeat with --confirm {name}")
        db.execute(f"DROP TABLE IF EXISTS {','.join('legacy_' + t for t in OLD)},historian_upgrade")
    print(f"{name}: old tables deleted")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m yont_io.domain.upgrade", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["status", "copy", "finish", "revert", "drop-legacy"])
    parser.add_argument("--database", action="append", help="another database of the same server; may be repeated")
    parser.add_argument("--confirm", action="append", default=[], metavar="DATABASE",
                        help="drop-legacy: a database whose old tables are deleted; may be repeated")
    args = parser.parse_args(argv)
    if not settings.database_url:
        raise SystemExit("Set YONT_IO_DATABASE_URL.")
    for name in args.database or [None]:
        url = make_conninfo(settings.database_url, **({"dbname": name} if name else {}))
        print(f"== {name or 'historian'}", flush=True)
        if args.command == "drop-legacy":
            drop_legacy(url, args.confirm)
        else:
            {"status": status, "copy": copy, "finish": finish, "revert": revert}[args.command](url)


if __name__ == "__main__":
    try:
        main()
    except NotUpgraded as problem:
        raise SystemExit(str(problem)) from None

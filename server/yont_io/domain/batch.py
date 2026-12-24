"""Bounded, atomic COPY ingestion shared by backfill HTTP and the source replay exercise."""

from ..config import settings
from .historian import SAMPLE, numbered, register
from .sources import reopen_ranges
from .store import Jsonb, digest, encoded, evaluate, lock_stream

KEYS = "site_id,source,epoch,record_id,revision"
COLUMNS = KEYS + ",equipment_id,signal,source_time,value,unit,quality,withdrawn"
RECEIPT_KEYS = KEYS + ",digest"
RECORD = "name_id,seq,revision"


def ingest_batch(db, rows, historical=False, *, evaluate_rules=True):
    if not 1 <= len(rows) <= 1000:
        raise ValueError("Batch size outside 1–1000")
    scope = {(row["site_id"], row["source"]) for row in rows}
    if len(scope) != 1:
        raise ValueError("Each batch requires one site and one source")
    site, source = next(iter(scope))
    for epoch in sorted({row["epoch"] for row in rows}):
        db.execute(
            "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))", (encoded([site, source, epoch]),)
        )
    db.execute("""CREATE TEMP TABLE IF NOT EXISTS ingest_stage(
        pos int PRIMARY KEY,site_id text,source text,epoch text,record_id text,revision int,
        equipment_id text,signal text,source_time timestamptz,value double precision,unit text,
        quality text,withdrawn boolean,digest text,incoming jsonb,status text,frozen boolean,
        name_id int,series_id int,
        stem text GENERATED ALWAYS AS (historian_stem(record_id)) STORED,
        seq bigint GENERATED ALWAYS AS (historian_seq(record_id)) STORED
        ) ON COMMIT DELETE ROWS""")
    db.execute("TRUNCATE pg_temp.ingest_stage")
    with db.cursor().copy(f"COPY pg_temp.ingest_stage(pos,{COLUMNS},digest,incoming) FROM STDIN") as copy:
        for pos, row in enumerate(rows):
            copy.write_row(
                (
                    pos,
                    *(row[k] for k in COLUMNS.split(",")[:-1]),
                    row.get("withdrawn", False),
                    digest(row),
                    Jsonb(row),
                )
            )
    # Dictionaries before streams, as in store.ingest, so the two paths never wait for each other in a circle.
    register(db, "pg_temp.ingest_stage")
    db.execute(f"""UPDATE pg_temp.ingest_stage s SET name_id=k.name_id,series_id=k.series_id
        FROM ({numbered("(SELECT pos,site_id,source,epoch,stem,equipment_id,signal,unit FROM pg_temp.ingest_stage)")}) k
        WHERE s.pos=k.pos""")
    for equipment in sorted({row["equipment_id"] for row in rows}):
        lock_stream(db, site, equipment)
    db.execute("SELECT pg_advisory_xact_lock_shared(22876420)")
    db.execute(f"""WITH first AS (
         SELECT DISTINCT ON ({RECORD}) * FROM pg_temp.ingest_stage ORDER BY {RECORD},pos
       ), inserted AS (
         INSERT INTO historian_ledger({RECORD},series_id,source_time,digest)
         SELECT {RECORD},series_id,source_time,decode(digest,'hex') FROM first ORDER BY {RECORD}
         ON CONFLICT DO NOTHING RETURNING {RECORD}
       ) UPDATE pg_temp.ingest_stage s SET status='accepted' FROM first JOIN inserted USING({RECORD})
         WHERE s.pos=first.pos""")
    db.execute("""UPDATE pg_temp.ingest_stage s
        SET status=CASE WHEN decode(s.digest,'hex')=l.digest THEN 'duplicate' ELSE 'conflict' END
        FROM historian_ledger l WHERE (s.name_id,s.seq,s.revision)=(l.name_id,l.seq,l.revision) AND s.status IS NULL""")
    # A revision follows its record into a closed period. Revisions entering in this very batch are judged alone.
    db.execute("""UPDATE pg_temp.ingest_stage s SET frozen=EXISTS(
       SELECT 1 FROM archive_periods a WHERE (s.source_time>=a.period_start AND s.source_time<a.period_end)
         OR (s.revision>1 AND EXISTS (SELECT 1 FROM historian_ledger l WHERE (l.name_id,l.seq)=(s.name_id,s.seq)
             AND l.source_time>=a.period_start AND l.source_time<a.period_end
             AND NOT EXISTS (SELECT 1 FROM pg_temp.ingest_stage b WHERE b.status='accepted'
                 AND (b.name_id,b.seq,b.revision)=(l.name_id,l.seq,l.revision)))))
       WHERE s.status='accepted'""")
    for table, frozen in (("historian_samples", False), ("historian_corrections", True)):
        db.execute(
            f"INSERT INTO {table}({SAMPLE}) SELECT {SAMPLE} FROM pg_temp.ingest_stage WHERE status='accepted' AND frozen=%s",
            (frozen,),
        )
    db.execute(f"""INSERT INTO source_conflicts SELECT {RECEIPT_KEYS},incoming FROM pg_temp.ingest_stage
        WHERE status='conflict' ON CONFLICT DO NOTHING""")
    if settings.receipt_outbox:
        # As in store.ingest: a repeated record is answered as accepted, after any delivery in progress.
        db.execute(f"""INSERT INTO receipt_outbox SELECT DISTINCT {RECEIPT_KEYS},
            CASE status WHEN 'duplicate' THEN 'accepted' ELSE status END FROM pg_temp.ingest_stage ORDER BY {RECEIPT_KEYS}
            ON CONFLICT ({RECEIPT_KEYS}) DO UPDATE SET status=excluded.status""")
    db.execute("""INSERT INTO explorer_tags(site_id,equipment_id,source,name)
        SELECT DISTINCT site_id,equipment_id,source,signal FROM pg_temp.ingest_stage WHERE status='accepted'
        ORDER BY 1,2,3,4 ON CONFLICT DO NOTHING""")
    if evaluate_rules:
        for row in db.execute("""SELECT * FROM pg_temp.ingest_stage s WHERE status='accepted'
            AND (signal='bearing_temperature' OR EXISTS (
                SELECT 1 FROM explorer_tags t JOIN explorer_rules r ON r.tag_ids @> ARRAY[t.id]
                WHERE (t.site_id,t.equipment_id,t.source,t.name)=(s.site_id,s.equipment_id,s.source,s.signal)
                AND t.active AND r.active AND NOT r.managed))
            AND NOT EXISTS(SELECT 1 FROM historian_ledger l WHERE (l.name_id,l.seq)=(s.name_id,s.seq)
            AND l.revision>s.revision) ORDER BY pos""").fetchall():
            evaluate(db, row, historical)
    receipts = db.execute(
        f"SELECT {RECEIPT_KEYS},status AS result FROM pg_temp.ingest_stage ORDER BY pos"
    ).fetchall()
    from .conditioning import enqueue

    enqueue(
        db,
        [row for row, receipt in zip(rows, receipts, strict=True) if receipt["result"] == "accepted"],
        historical,
    )
    changed = [(r["epoch"], r["record_id"]) for r in receipts if r["result"] != "duplicate"]
    if changed:
        reopen_ranges(db, site, source, changed)
    return receipts

"""Reconciliation compares a stable source snapshot and the same half-open historian interval."""

import hashlib
from uuid import uuid4

from .store import encoded


def reconcile(db, site, source, epoch, start, end, expected_count, expected_digest):
    if start >= end:
        raise ValueError("Empty interval")
    # Serialize corrections against the snapshot watermark. Independent sources keep separate locks.
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (encoded([site, source, epoch]),))
    state = hashlib.sha256(b"[")
    total = conflicts = 0
    with db.cursor(name="reconcile_" + uuid4().hex) as rows:
        rows.itersize = 2048
        # OFFSET 0 and the subquery for the digest: read each series and each ledger entry through its index,
        # however large the storage chunk around the interval and the ledger have become.
        rows.execute(
            """SELECT DISTINCT historian_record_id(n.stem,m.seq) COLLATE "C" AS record_id,m.revision,
            encode((SELECT l.digest FROM historian_ledger l
                    WHERE (l.name_id,l.seq,l.revision)=(m.name_id,m.seq,m.revision)),'hex') AS digest,
            EXISTS(SELECT 1 FROM source_conflicts c WHERE (c.site_id,c.source,c.epoch,c.record_id,c.revision)=
                (n.site_id,n.source,n.epoch,historian_record_id(n.stem,m.seq),m.revision)) AS conflict
            FROM historian_series s CROSS JOIN LATERAL (SELECT * FROM historian_points p
                WHERE p.series_id=s.id AND p.source_time>=%s AND p.source_time<%s OFFSET 0) m
            JOIN historian_names n ON n.id=m.name_id
            WHERE s.site_id=%s AND s.source=%s AND s.epoch=%s
            ORDER BY record_id,m.revision""",
            (start, end, site, source, epoch),
        )
        for row in rows:
            if total:
                state.update(b",")
            state.update(encoded([row["record_id"], row["revision"], row["digest"]]).encode())
            total += 1
            conflicts += int(row["conflict"])
    state.update(b"]")
    actual = state.hexdigest()
    return db.execute(
        """INSERT INTO source_reconciliations(check_id,site_id,source,epoch,range_start,range_end,
        expected_count,actual_count,expected_digest,actual_digest,open_conflicts,verified)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (
            uuid4(),
            site,
            source,
            epoch,
            start,
            end,
            expected_count,
            total,
            expected_digest,
            actual,
            conflicts,
            total == expected_count and actual == expected_digest and not conflicts,
        ),
    ).fetchone()


def reopen_ranges(db, site, source, keys):
    if not db.execute(
        """SELECT 1 FROM source_reconciliations WHERE site_id=%s AND source=%s AND verified
        AND reopened_at IS NULL LIMIT 1""",
        (site, source),
    ).fetchone():
        return
    epochs = [key[0] for key in keys]
    records = [key[1] for key in keys]
    db.execute(
        """UPDATE source_reconciliations c SET reopened_at=clock_timestamp()
        WHERE c.site_id=%s AND c.source=%s AND c.verified AND c.reopened_at IS NULL AND EXISTS (
          SELECT 1 FROM unnest(%s::text[],%s::text[]) changed(epoch,record_id)
          JOIN historian_names n ON (n.epoch,n.stem)=(changed.epoch,historian_stem(changed.record_id))
          JOIN historian_ledger l ON (l.name_id,l.seq)=(n.id,historian_seq(changed.record_id))
          WHERE (n.site_id,n.source,n.epoch)=(c.site_id,c.source,c.epoch)
            AND l.source_time>=c.range_start AND l.source_time<c.range_end)""",
        (site, source, epochs, records),
    )

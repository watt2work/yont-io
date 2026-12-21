"""Consume ZIP attachments from the facility feedback store, including earlier submissions."""

import asyncio
import logging

from .db import connect
from .study_archives import RejectedArchive, ScannerUnavailable, archive_digest, inspect_archive, scan_archive

log = logging.getLogger(__name__)
IDLE_SECONDS = 5


def process_next():
    with connect() as db:
        # One ClamAV process per facility database, even with multiple API workers.
        if not db.execute("SELECT pg_try_advisory_xact_lock(701914228) AS acquired").fetchone()["acquired"]:
            return False
        obj = db.execute(
            """SELECT b.id,b.payload,b.sha256,f.owner,f.description
               FROM sw_feedback_blob b JOIN sw_feedback f ON f.id=b.feedback_id
               LEFT JOIN sw_study_scan s ON s.id=b.id
               LEFT JOIN sw_study_card c ON c.id=b.id
               WHERE f.kind='artifacts' AND b.media_type='application/zip' AND
                  (s.id IS NULL OR s.digest<>b.sha256 OR (s.state='clean' AND c.id IS NULL) OR
                   (s.state='pending' AND s.attempted_at < now()-interval '2 minutes'))
               ORDER BY s.attempted_at NULLS FIRST,b.created_at,b.id LIMIT 1 FOR UPDATE OF b SKIP LOCKED"""
        ).fetchone()
        if not obj:
            return False
        raw = bytes(obj["payload"])
        state, reason = "clean", None
        try:
            if archive_digest(raw) != obj["sha256"]:
                raise RejectedArchive("integrity")
            scan_archive(raw, inspect_archive(raw))
        except RejectedArchive as exc:
            state, reason = "rejected", str(exc)
        except Exception as exc:
            # A scanner or parser failure must block only this attachment, and never create a card.
            if not isinstance(exc, (ScannerUnavailable, OSError)):
                log.exception("Inspection failed for feedback ZIP %s", obj["id"])
            state, reason = "pending", "scanner"
        db.execute(
            """INSERT INTO sw_study_scan(id,digest,state,reason) VALUES (%s,%s,%s,%s)
               ON CONFLICT(id) DO UPDATE SET digest=excluded.digest,state=excluded.state,
               reason=excluded.reason,attempted_at=clock_timestamp()""",
            (obj["id"], obj["sha256"], state, reason),
        )
        if state == "clean":
            db.execute(
                """INSERT INTO sw_study_card(id,description,contributors) VALUES (%s,%s,%s)
                   ON CONFLICT(id) DO NOTHING""",
                (obj["id"], obj["description"][:1000], [obj["owner"]]),
            )
        return True


async def run(stop: asyncio.Event):
    while not stop.is_set():
        try:
            if await asyncio.to_thread(process_next):
                continue
        except Exception:
            # Any failure must leave the worker alive; the next pass retries.
            log.exception("Could not process the feedback ZIP queue")
        try:
            await asyncio.wait_for(stop.wait(), timeout=IDLE_SECONDS)
        except TimeoutError:
            pass

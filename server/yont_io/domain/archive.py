"""Operator-invoked closed-period archive, verify and prune operations."""

import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

from .historian import SAMPLE, WIDE, numbered, register
from .store import Jsonb, connect, encoded


def chunk_list(db, start, end, hypertable="historian_samples"):
    if not db.execute("SELECT 1 FROM pg_extension WHERE extname='timescaledb'").fetchone():
        return []
    chunks = db.execute(
        """SELECT chunk_schema,chunk_name,range_start,range_end FROM timescaledb_information.chunks
        WHERE hypertable_schema=current_schema() AND hypertable_name=%s
          AND range_start < %s AND range_end > %s ORDER BY range_start,chunk_name""",
        (hypertable, end, start),
    ).fetchall()
    if any(c["range_start"] < start or c["range_end"] > end for c in chunks):
        raise ValueError("Archive period must cover complete chunks")
    return [c["chunk_schema"] + "." + c["chunk_name"] for c in chunks]


def freeze(url, start, end):
    if start >= end:
        raise ValueError("Empty period")
    with connect(url) as db:
        db.execute("SELECT pg_advisory_xact_lock(22876420)")
        existing = db.execute(
            "SELECT * FROM archive_periods WHERE period_start<%s AND period_end>%s", (end, start)
        ).fetchone()
        if existing:
            if existing["period_start"] == start and existing["period_end"] == end:
                return existing["generation"]
            raise ValueError("Overlapping archive periods")
        generation = uuid4()
        chunks = chunk_list(db, start, end)
        db.execute(
            "INSERT INTO archive_periods VALUES (%s,%s,%s,'closed',%s,NULL)", (start, end, generation, chunks)
        )
        return generation


def file_digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_archive(url, generation, first, second):
    paths = [Path(d).resolve() / f"{generation}.jsonl" for d in (first, second)]
    if paths[0] == paths[1]:
        raise ValueError("Two distinct storage destinations required")
    with connect(url) as db:
        period = db.execute(
            "SELECT * FROM archive_periods WHERE generation=%s FOR UPDATE", (generation,)
        ).fetchone()
        if period["status"] == "pruned":
            return period["manifest"]
        count = 0
        temp = paths[0].with_suffix("." + uuid4().hex + ".tmp")
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with temp.open("xb") as out, db.cursor(name="archive_rows") as rows:
                rows.execute(
                    """SELECT * FROM measurements WHERE source_time>=%s AND source_time<%s
                    ORDER BY site_id,source,epoch,record_id,revision,source_time""",
                    (period["period_start"], period["period_end"]),
                )
                for row in rows:
                    out.write((encoded(row) + "\n").encode())
                    count += 1
                out.flush()
                os.fsync(out.fileno())
            checksum = file_digest(temp)
            for path in paths:
                if not path.exists():
                    import shutil

                    staged = path.with_suffix("." + uuid4().hex + ".tmp")
                    try:
                        with temp.open("rb") as src, staged.open("xb") as dst:
                            shutil.copyfileobj(src, dst)
                            dst.flush()
                            os.fsync(dst.fileno())
                        os.link(staged, path)
                    finally:
                        staged.unlink(missing_ok=True)
                if file_digest(path) != checksum:
                    raise ValueError("Archive readback checksum mismatch")
            manifest = {
                "sha256": checksum,
                "count": count,
                "paths": [str(p) for p in paths],
                "chunks": period["chunks"],
            }
            db.execute(
                "UPDATE archive_periods SET status='verified',manifest=%s WHERE generation=%s",
                (Jsonb(manifest), generation),
            )
            return manifest
        finally:
            temp.unlink(missing_ok=True)


def prune(url, generation):
    with connect(url) as db:
        period = db.execute(
            "SELECT * FROM archive_periods WHERE generation=%s FOR UPDATE", (generation,)
        ).fetchone()
        if period["status"] == "pruned":
            return
        if period["status"] != "verified":
            raise ValueError("Verify the archive first")
        start, end = period["period_start"], period["period_end"]
        if chunk_list(db, start, end) != period["chunks"]:
            raise ValueError("Chunk list changed")
        manifest = period["manifest"]
        if any(file_digest(Path(path)) != manifest["sha256"] for path in manifest["paths"]):
            raise ValueError("Archive readback failed")
        # Keep a SQL read-through copy for interval queries in this local reference implementation.
        db.execute(
            """CREATE TEMP TABLE archive_stage(site_id text,source text,epoch text,record_id text,revision int,
               equipment_id text,signal text,source_time timestamptz,value double precision,unit text,quality text,
               withdrawn boolean,stem text GENERATED ALWAYS AS (historian_stem(record_id)) STORED,
               seq bigint GENERATED ALWAYS AS (historian_seq(record_id)) STORED) ON COMMIT DROP"""
        )
        with (
            Path(manifest["paths"][0]).open(encoding="utf-8") as rows,
            db.cursor().copy(f"COPY pg_temp.archive_stage({WIDE}) FROM STDIN") as copy,
        ):
            for raw in rows:
                row = json.loads(raw)
                copy.write_row([row[k] for k in WIDE.split(",")])
        db.execute("ANALYZE pg_temp.archive_stage")
        register(db, "pg_temp.archive_stage")
        db.execute(
            f"INSERT INTO historian_replays({SAMPLE}) SELECT {SAMPLE} FROM ({numbered('pg_temp.archive_stage')}) rows"
        )
        if not db.execute("SELECT 1 FROM pg_extension WHERE extname='timescaledb'").fetchone():
            db.execute("DELETE FROM historian_samples WHERE source_time>=%s AND source_time<%s", (start, end))
        else:
            db.execute(
                "SELECT drop_chunks('historian_samples',older_than=>%s::timestamptz,newer_than=>%s::timestamptz)",
                (end, start),
            )
        db.execute("UPDATE archive_periods SET status='pruned' WHERE generation=%s", (generation,))

"""Versioned SQL migrations.

Files live in `migrations/<scope>/NNNN_name.sql`. A scope is the set of files one start-up path owns:
`core` (identity and workspace, also what a platform instance needs), `site` (feedback, studies,
administration, extensions), `domain` (historian) and `notify` (mail and event console). Every scope
shares one `schema_migrations` table in the target database; a version is recorded as `<scope>/<file stem>`.

The baseline files are the schema files that used to run on every start, moved verbatim. They are
idempotent, so a database that predates the table is brought up to the baseline shape and then recorded:
existing and empty databases converge on the same schema. Later changes are new numbered files and
never edit an applied one.
"""

import re
from pathlib import Path

DIRECTORY = Path(__file__).with_name("migrations")
LOCK = 700312498
NAME = re.compile(r"^\d{4}_[a-z0-9_]+\.sql$")


def pending(scope, applied):
    files = sorted(p for p in (DIRECTORY / scope).iterdir() if NAME.match(p.name))
    if not files:
        raise RuntimeError(f"No migrations for scope {scope!r}.")
    return [(f"{scope}/{p.stem}", p) for p in files if f"{scope}/{p.stem}" not in applied]


def migrate(db, scope):
    """Apply the pending migrations of `scope` inside the caller's transaction; return their versions.

    The advisory lock is transaction scoped, so concurrent starts queue behind the first one and then find
    everything applied. It is taken before `schema_migrations` is created because that statement races too.
    """
    db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
    db.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations(
               version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"""
    )
    applied = {row["version"] for row in db.execute("SELECT version FROM schema_migrations").fetchall()}
    done = []
    for version, path in pending(scope, applied):
        db.execute(path.read_text(encoding="utf-8"), prepare=False)
        db.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (version,))
        done.append(version)
    return done

"""Check row policies for two specific documents inside the scoped portal database."""

import json
import os
import sys
from uuid import UUID

import psycopg

ids = [UUID(value) for value in sys.argv[1:]]
assert len(ids) == 2
result = {}
with psycopg.connect(os.environ["YONT_IO_DATABASE_URL"]) as db:
    vector_version = db.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
    db.execute("SET LOCAL ROLE pg_read_all_data")
    for label, role, site, equipment, expected in (
        ("operator", "operator", "hes-a", "generator-1", [ids[0]]),
        ("fde", "fde", "hes-a", "generator-1", ids),
        ("other_equipment", "operator", "hes-a", "generator-2", []),
        ("other_site", "operator", "hes-b", "generator-1", []),
    ):
        for key, value in (
            ("site_id", site),
            ("roles", role),
            ("all_equipment", "false"),
            ("equipment", equipment),
        ):
            db.execute("SELECT set_config(%s,%s,true)", ("yont_io." + key, value))
        counts = {}
        for table, column in (("sw_doc", "id"), ("sw_vector_768", "doc_id"), ("sw_vector_1024", "doc_id")):
            seen = {
                row[0] for row in db.execute(f"SELECT {column} FROM {table} WHERE {column}=ANY(%s)", (ids,))
            }
            assert seen == set(expected), (label, table, seen)
            counts[table] = len(seen)
        result[label] = counts
print(
    json.dumps(
        {"pgvector": vector_version, "database_test_role": "pg_read_all_data", "rows": result}, indent=2
    )
)

#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=reader_password="$READER_PASSWORD" <<'SQL'
BEGIN;
CREATE ROLE yont_io_report LOGIN PASSWORD :'reader_password';
ALTER ROLE yont_io_report SET default_transaction_read_only = on;
CREATE TABLE source_records(record_id text, revision bigint, source_time timestamptz, value double precision, quality text DEFAULT 'good', withdrawn boolean DEFAULT false, PRIMARY KEY(record_id,revision));
INSERT INTO source_records(record_id,revision,source_time,value) VALUES ('fixture-pg-1',1, '2026-11-26 10:00:00Z',48.0),('fixture-pg-2',1,'2026-11-26 10:01:00Z',48.1);
CREATE VIEW yont_io_power_report AS SELECT * FROM source_records;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO yont_io_report;
GRANT SELECT ON yont_io_power_report TO yont_io_report;
COMMIT;
SQL

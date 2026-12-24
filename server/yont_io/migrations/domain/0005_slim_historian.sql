-- The historian's slim layout. Every text that repeats from record to record is stored once.
--
--   historian_series   who measures what: (site, equipment, source, signal, epoch, unit)
--   historian_names    the constant part of the record identifiers of one (site, source, epoch)
--   historian_ledger   one row per accepted record revision: content digest, arrival, and where its sample is.
--                      Its key decides accepted/duplicate/conflict.
--   historian_samples  the measured values (a hypertable when TimescaleDB is installed)
--   historian_corrections, historian_replays   the same row for closed and for pruned archive periods
--   receipt_outbox     answers the relay still has to deliver; a delivered answer is deleted
--
-- A record identifier is split into its constant part and the decimal number at its end, which is unique, needs
-- no pattern agreed with the source, and is exact for any text: "unit-1-power-1797000000" is the pair
-- ("unit-1-power-", 1797000000), and an identifier without such a number is its own constant part with -1.
-- Zeros in front of the number belong to the constant part, so "7", "07" and "007" stay three identifiers.
--
-- The published names (measurements, source_records, all_measurements, ...) become views over these tables once
-- the rows of the old tables have been carried over: see yont_io/domain/upgrade.py.

CREATE FUNCTION historian_stem(record_id text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT regexp_replace(record_id,'(?:[1-9][0-9]{0,17}|0)$','') $$;
CREATE FUNCTION historian_seq(record_id text) RETURNS bigint LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT coalesce(substring(record_id FROM '(?:[1-9][0-9]{0,17}|0)$')::bigint,-1) $$;
CREATE FUNCTION historian_record_id(stem text, seq bigint) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT CASE WHEN seq<0 THEN stem ELSE stem||seq::text END $$;

CREATE TABLE historian_series (
 id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 site_id text NOT NULL, equipment_id text NOT NULL, source text NOT NULL, signal text NOT NULL,
 epoch text NOT NULL, unit text NOT NULL,
 UNIQUE(site_id,equipment_id,source,signal,epoch,unit)
);
CREATE TABLE historian_names (
 id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 site_id text NOT NULL, source text NOT NULL, epoch text NOT NULL, stem text NOT NULL,
 UNIQUE(site_id,source,epoch,stem)
);
-- Column order avoids alignment padding. The numbers refer to the two dictionaries above, whose rows are never
-- deleted; no foreign keys, because they would be checked for every measurement.
CREATE TABLE historian_ledger (
 received_at timestamptz NOT NULL DEFAULT now(), source_time timestamptz, seq bigint NOT NULL,
 name_id integer NOT NULL, revision integer NOT NULL CHECK(revision>0), series_id integer, digest bytea NOT NULL,
 PRIMARY KEY(name_id,seq,revision)
);
-- Nearly every read asks whether a record was corrected later. Corrections are few, so their own index is small.
CREATE INDEX historian_ledger_corrected ON historian_ledger(name_id,seq,revision) WHERE revision>1;
-- One record revision has one sample: the ledger key guarantees it. Two records may share a series and an instant.
CREATE TABLE historian_samples (
 source_time timestamptz NOT NULL, value double precision, seq bigint NOT NULL, series_id integer NOT NULL,
 name_id integer NOT NULL, revision integer NOT NULL, withdrawn boolean NOT NULL, quality text NOT NULL
);
CREATE INDEX historian_samples_series ON historian_samples(series_id,source_time);
CREATE TABLE historian_corrections (LIKE historian_samples INCLUDING ALL);
CREATE TABLE historian_replays (LIKE historian_samples INCLUDING ALL);

CREATE TABLE receipt_outbox (
 site_id text,source text,epoch text,record_id text,revision int,digest text,status text NOT NULL,
 PRIMARY KEY(site_id,source,epoch,record_id,revision,digest)
);

-- Every stored sample, whichever table holds it.
CREATE VIEW historian_points AS
 SELECT * FROM historian_samples UNION ALL SELECT * FROM historian_corrections UNION ALL SELECT * FROM historian_replays;
-- The same with its texts, receipt and keys. The left joins cost nothing for a query that does not use them.
CREATE VIEW historian_records AS
 SELECT s.site_id,s.source,s.epoch,historian_record_id(n.stem,p.seq) AS record_id,p.revision,s.equipment_id,s.signal,
        p.source_time,p.value,s.unit,p.quality,p.withdrawn,l.received_at,l.digest,p.series_id,p.name_id,p.seq
 FROM historian_points p JOIN historian_series s ON s.id=p.series_id
 LEFT JOIN historian_names n ON n.id=p.name_id
 LEFT JOIN historian_ledger l ON (l.name_id,l.seq,l.revision)=(p.name_id,p.seq,p.revision);

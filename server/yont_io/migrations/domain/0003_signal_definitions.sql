-- What a signal means, independent of the source that reports it: kind, unit, bilingual description,
-- normal operating range (not an alarm limit), derivation for computed signals, codes for state signals.
CREATE TABLE IF NOT EXISTS signal_versions (
 site_id text,equipment_id text,signal text,revision int CHECK(revision>0),
 kind text NOT NULL CHECK(kind IN ('measured','derived','state')),unit text NOT NULL,
 description_tr text NOT NULL,description_en text NOT NULL,normal_low double precision,normal_high double precision,
 derivation text,states jsonb,document text NOT NULL,valid_from timestamptz NOT NULL,valid_until timestamptz,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),author text NOT NULL,
 CHECK(valid_until IS NULL OR valid_until>valid_from),
 CHECK(normal_low IS NULL OR normal_high IS NULL OR normal_low<=normal_high),
 CHECK((kind='derived')=(derivation IS NOT NULL)),CHECK((kind='state')=(states IS NOT NULL)),
 PRIMARY KEY(site_id,equipment_id,signal,revision)
);

CREATE TABLE IF NOT EXISTS source_records (
 site_id text, source text, epoch text, record_id text, revision integer CHECK(revision>0),
 digest text NOT NULL, received_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(site_id,source,epoch,record_id,revision)
);
CREATE TABLE IF NOT EXISTS measurements (
 site_id text NOT NULL, source text NOT NULL, epoch text NOT NULL, record_id text NOT NULL, revision int NOT NULL,
 equipment_id text NOT NULL, signal text NOT NULL, source_time timestamptz NOT NULL,
 value double precision, unit text NOT NULL, quality text NOT NULL, withdrawn boolean NOT NULL DEFAULT false,
 PRIMARY KEY(site_id,source,epoch,record_id,revision,source_time)
);
CREATE INDEX IF NOT EXISTS measure_window ON measurements(site_id,equipment_id,signal,source_time);
CREATE TABLE IF NOT EXISTS source_conflicts (
 site_id text,source text,epoch text,record_id text,revision int,digest text,incoming jsonb NOT NULL,
 PRIMARY KEY(site_id,source,epoch,record_id,revision,digest)
);
CREATE TABLE IF NOT EXISTS streams (
 site_id text,equipment_id text, generation uuid NOT NULL,seq bigint NOT NULL DEFAULT 0,
 PRIMARY KEY(site_id,equipment_id)
);
CREATE TABLE IF NOT EXISTS alarms (
 alarm_id uuid PRIMARY KEY,site_id text NOT NULL,equipment_id text NOT NULL,signal text NOT NULL,
 state text NOT NULL,acknowledged boolean DEFAULT false, opened_at timestamptz NOT NULL,
 closed_at timestamptz,revision int NOT NULL DEFAULT 1,evidence jsonb NOT NULL,case_id uuid
);
CREATE TABLE IF NOT EXISTS event_changes (
 transition_id uuid PRIMARY KEY,site_id text,equipment_id text,generation uuid,seq bigint,
 alarm_id uuid NOT NULL, revision int NOT NULL,kind text NOT NULL, payload jsonb NOT NULL,
 changed_at timestamptz NOT NULL DEFAULT now(),UNIQUE(site_id,equipment_id,generation,seq)
);
CREATE TABLE IF NOT EXISTS event_outbox (
 transition_id uuid PRIMARY KEY REFERENCES event_changes,site_id text NOT NULL,equipment_id text NOT NULL,
 status text NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS maintenance_cases (
 case_id uuid PRIMARY KEY,alarm_id uuid NOT NULL REFERENCES alarms,state text NOT NULL,owner_name text NOT NULL,
 pending_owner text,details jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS human_actions (
 action_id uuid PRIMARY KEY,body jsonb NOT NULL,digest text NOT NULL,status text NOT NULL
);
CREATE TABLE IF NOT EXISTS domain_seeds (site_id text,version text,PRIMARY KEY(site_id,version));
CREATE TABLE IF NOT EXISTS measurement_receipts (
 site_id text,source text,epoch text,record_id text,revision int,digest text,status text NOT NULL,
 pending boolean NOT NULL DEFAULT true,PRIMARY KEY(site_id,source,epoch,record_id,revision,digest)
);
CREATE TABLE IF NOT EXISTS measurement_corrections (LIKE measurements INCLUDING ALL);
CREATE TABLE IF NOT EXISTS archive_periods (
 period_start timestamptz PRIMARY KEY, period_end timestamptz NOT NULL,generation uuid UNIQUE NOT NULL,
 status text NOT NULL, chunks text[], manifest jsonb
);
CREATE TABLE IF NOT EXISTS replayed_archive (LIKE measurements INCLUDING ALL);
CREATE OR REPLACE VIEW all_measurements AS
 SELECT * FROM measurements UNION ALL SELECT * FROM measurement_corrections UNION ALL SELECT * FROM replayed_archive;
CREATE OR REPLACE VIEW effective_measurements AS
 SELECT DISTINCT ON (site_id,source,epoch,record_id) * FROM all_measurements
 ORDER BY site_id,source,epoch,record_id,revision DESC;
CREATE TABLE IF NOT EXISTS source_reconciliations (
 check_id uuid PRIMARY KEY, site_id text,source text,epoch text,range_start timestamptz,range_end timestamptz,
 expected_count bigint,actual_count bigint,expected_digest text,actual_digest text,verified boolean,
 checked_at timestamptz DEFAULT now()
);
ALTER TABLE streams ADD COLUMN IF NOT EXISTS baseline_snapshot boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS publication_recoveries (
 site_id text,recovery_id uuid, restarted_at timestamptz DEFAULT now(), PRIMARY KEY(site_id,recovery_id)
);
CREATE TABLE IF NOT EXISTS sensor_versions (
 site_id text,equipment_id text,signal text,source text,assignment_id text,revision int CHECK(revision>0),
 sensor_id text NOT NULL,unit text NOT NULL,normalized_unit text NOT NULL,scale double precision NOT NULL,
 offset_value double precision NOT NULL,document text NOT NULL,valid_from timestamptz NOT NULL,
 valid_until timestamptz,recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),author text NOT NULL,
 CHECK(valid_until IS NULL OR valid_until>valid_from), PRIMARY KEY(site_id,equipment_id,signal,source,assignment_id,revision)
);
CREATE TABLE IF NOT EXISTS kpi_versions (
 site_id text,equipment_id text,kpi_id text,revision int CHECK(revision>0),formula text NOT NULL,
 unit text NOT NULL,owner text NOT NULL,missing_behavior text NOT NULL,parameters jsonb NOT NULL,
 valid_from timestamptz NOT NULL,valid_until timestamptz,recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK(valid_until IS NULL OR valid_until>valid_from),PRIMARY KEY(site_id,equipment_id,kpi_id,revision)
);
ALTER TABLE source_reconciliations ADD COLUMN IF NOT EXISTS reopened_at timestamptz;
ALTER TABLE source_reconciliations ADD COLUMN IF NOT EXISTS open_conflicts bigint NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS source_reconciliation_ranges ON source_reconciliations(site_id,source,epoch,range_start,range_end);
CREATE TABLE IF NOT EXISTS condition_dirty (
 site_id text,equipment_id text,source text,epoch text,window_start timestamptz,
 historical boolean NOT NULL,PRIMARY KEY(site_id,equipment_id,source,epoch,window_start)
);
CREATE TABLE IF NOT EXISTS condition_waves (
 wave_id uuid PRIMARY KEY,site_id text,equipment_id text,source text,epoch text,window_start timestamptz,
 axis text NOT NULL,unit text NOT NULL,sample_rate double precision NOT NULL,metadata jsonb NOT NULL,
 sha256 text NOT NULL,data bytea NOT NULL,UNIQUE(site_id,equipment_id,source,epoch,window_start,sha256)
);
CREATE TABLE IF NOT EXISTS condition_features (
 feature_id uuid NOT NULL,window_start timestamptz NOT NULL,site_id text NOT NULL,equipment_id text NOT NULL,
 source text NOT NULL,epoch text NOT NULL,version text NOT NULL,revision int NOT NULL,
 input_digest text NOT NULL,inputs jsonb NOT NULL,outputs jsonb NOT NULL,wave_id uuid,
 computed_at timestamptz NOT NULL DEFAULT clock_timestamp(),PRIMARY KEY(feature_id,window_start),
 UNIQUE(site_id,equipment_id,source,epoch,version,window_start,revision)
);
CREATE TABLE IF NOT EXISTS condition_labels (
 site_id text,equipment_id text,feature_id uuid,horizon_seconds int,revision int,
 healthy boolean NOT NULL,label smallint CHECK(label IN(0,1)),provenance text NOT NULL,author text NOT NULL,
 recorded_at timestamptz DEFAULT now(),PRIMARY KEY(site_id,equipment_id,feature_id,horizon_seconds,revision)
);
CREATE TABLE IF NOT EXISTS condition_rules (
 site_id text,equipment_id text,source text,epoch text,policy text,last_window timestamptz,
 alarm_id uuid,PRIMARY KEY(site_id,equipment_id,source,epoch,policy)
);
CREATE TABLE IF NOT EXISTS condition_reviews (
 feature_id uuid,policy text,reason text,created_at timestamptz DEFAULT now(),PRIMARY KEY(feature_id,policy)
);
CREATE TABLE IF NOT EXISTS condition_models (
 model_id uuid PRIMARY KEY,site_id text,equipment_id text,method text,feature_version text NOT NULL,
 artifact jsonb NOT NULL,sha256 text NOT NULL,metrics jsonb NOT NULL,data_manifest jsonb NOT NULL,
 state text NOT NULL,trained_by text NOT NULL,created_at timestamptz DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS condition_active_model ON condition_models(site_id,equipment_id,method) WHERE state='active';
CREATE TABLE IF NOT EXISTS condition_approvals (
 model_id uuid REFERENCES condition_models,role_name text,subject text,reason text NOT NULL,sha256 text NOT NULL,
 approved_at timestamptz DEFAULT now(),PRIMARY KEY(model_id,role_name),UNIQUE(model_id,subject)
);
CREATE TABLE IF NOT EXISTS condition_releases (
 release_id uuid PRIMARY KEY,site_id text,equipment_id text,model_id uuid,previous_id uuid,
 subject text,reason text NOT NULL,changed_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS condition_scores (
 score_id uuid,window_start timestamptz,site_id text,equipment_id text,model_id uuid,feature_id uuid,
 value double precision NOT NULL,evidence jsonb NOT NULL,mode text NOT NULL,created_at timestamptz DEFAULT now(),
 PRIMARY KEY(score_id,window_start)
);
CREATE TABLE IF NOT EXISTS condition_score_jobs (
 feature_id uuid,model_id uuid,status text DEFAULT 'pending',PRIMARY KEY(feature_id,model_id)
);
CREATE INDEX IF NOT EXISTS measurement_receipts_pending ON measurement_receipts(site_id,source,epoch,record_id,revision,digest) WHERE pending;
ALTER TABLE condition_models ADD COLUMN IF NOT EXISTS signature text;
ALTER TABLE condition_score_jobs ADD COLUMN IF NOT EXISTS historical boolean NOT NULL DEFAULT true;
CREATE TABLE IF NOT EXISTS condition_wave_copies (
 wave_id uuid REFERENCES condition_waves, location text, verified_at timestamptz DEFAULT clock_timestamp(),
 PRIMARY KEY(wave_id,location)
);
CREATE TABLE IF NOT EXISTS condition_tracking (
 model_id uuid PRIMARY KEY REFERENCES condition_models, run_id text NOT NULL, experiment_id text NOT NULL,
 tracked_at timestamptz DEFAULT clock_timestamp()
);

-- Shared tag identities for measurement ingestion, sensor assignments and historian queries.
CREATE TABLE IF NOT EXISTS explorer_tags (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, equipment_id text NOT NULL,
 source text NOT NULL, name text NOT NULL, descriptor text NOT NULL DEFAULT '', condition text NOT NULL DEFAULT '',
 eng_units text NOT NULL DEFAULT '', comment text NOT NULL DEFAULT '', instrument_tag text NOT NULL DEFAULT '',
 active boolean NOT NULL DEFAULT true, revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(site_id,equipment_id,source,name)
);
CREATE INDEX IF NOT EXISTS dataport_tag_lookup ON explorer_tags(site_id,name,equipment_id,source,id);
CREATE OR REPLACE FUNCTION explorer_dictionary_tag() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO explorer_tags(site_id,equipment_id,source,name,created_at)
 VALUES(NEW.site_id,NEW.equipment_id,NEW.source,NEW.signal,NEW.recorded_at) ON CONFLICT DO NOTHING;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER explorer_dictionary_catalog AFTER INSERT ON sensor_versions
 FOR EACH ROW EXECUTE FUNCTION explorer_dictionary_tag();

CREATE INDEX IF NOT EXISTS explorer_measure_latest ON measurements(site_id,equipment_id,source,signal,source_time DESC);
CREATE INDEX IF NOT EXISTS explorer_correction_latest ON measurement_corrections(site_id,equipment_id,source,signal,source_time DESC);
CREATE INDEX IF NOT EXISTS explorer_replay_latest ON replayed_archive(site_id,equipment_id,source,signal,source_time DESC);

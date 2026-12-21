ALTER TABLE sw_feedback
    ADD COLUMN IF NOT EXISTS module text NOT NULL DEFAULT 'general',
    ADD COLUMN IF NOT EXISTS content_revision integer NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS create_hash text,
    ADD COLUMN IF NOT EXISTS target_hours integer NOT NULL DEFAULT 168,
    ADD COLUMN IF NOT EXISTS alarm_id uuid,
    ADD COLUMN IF NOT EXISTS alarm_equipment text;
CREATE INDEX IF NOT EXISTS sw_feedback_site_date ON sw_feedback(site_id,created_at DESC,id DESC);

-- Binary objects stay in the facility backup and transaction boundary. Lists never select the payload.
CREATE TABLE IF NOT EXISTS sw_feedback_blob (
    id uuid PRIMARY KEY, site_id text NOT NULL, uploader text NOT NULL, feedback_id uuid REFERENCES sw_feedback ON DELETE CASCADE,
    filename text NOT NULL, media_type text NOT NULL, size integer NOT NULL, sha256 text NOT NULL, payload bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), CHECK (octet_length(payload)=size)
);
CREATE INDEX IF NOT EXISTS sw_feedback_blob_parent ON sw_feedback_blob(feedback_id);
CREATE INDEX IF NOT EXISTS sw_feedback_blob_staging ON sw_feedback_blob(site_id,uploader,created_at) WHERE feedback_id IS NULL;

CREATE TABLE IF NOT EXISTS sw_feedback_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, feedback_id uuid NOT NULL REFERENCES sw_feedback ON DELETE CASCADE,
    at timestamptz NOT NULL DEFAULT clock_timestamp(), kind text NOT NULL, status text, actor text, body text
);
CREATE INDEX IF NOT EXISTS sw_feedback_event_parent ON sw_feedback_event(feedback_id,at,id);
-- Import observed transitions from older installations. A snapshot is a state observation, not a timed delivery.
INSERT INTO sw_feedback_event(feedback_id,at,kind,status,actor)
SELECT f.id,f.created_at,'status','open',f.owner FROM sw_feedback f
WHERE NOT EXISTS (SELECT 1 FROM sw_feedback_event e WHERE e.feedback_id=f.id);
INSERT INTO sw_feedback_event(feedback_id,at,kind,status,actor)
SELECT f.id,a.at,'status',a.action,a.subject FROM sw_feedback f JOIN sw_audit a ON a.detail->>'id'=f.id::text
WHERE a.module='feedback' AND a.site_id=f.site_id AND a.action IN ('accepted','in_progress','tested','released','rolled_back','closed')
AND NOT EXISTS (SELECT 1 FROM sw_feedback_event e WHERE e.feedback_id=f.id AND e.kind='status' AND e.status<>'open')
AND NOT EXISTS (SELECT 1 FROM sw_feedback_event e WHERE e.feedback_id=f.id AND e.kind='snapshot');
INSERT INTO sw_feedback_event(feedback_id,at,kind,status)
SELECT f.id,greatest(f.updated_at,f.created_at),'snapshot',f.status FROM sw_feedback f
WHERE f.status IS DISTINCT FROM (SELECT e.status FROM sw_feedback_event e WHERE e.feedback_id=f.id AND e.status IS NOT NULL ORDER BY e.at DESC,e.id DESC LIMIT 1);

CREATE OR REPLACE FUNCTION sw_feedback_record_status() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO sw_feedback_event(feedback_id,at,kind,status) VALUES
          (NEW.id,CASE WHEN TG_OP='INSERT' THEN NEW.created_at ELSE clock_timestamp() END,'status',NEW.status);
    END IF;
    RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER sw_feedback_status AFTER INSERT OR UPDATE OF status ON sw_feedback
    FOR EACH ROW EXECUTE FUNCTION sw_feedback_record_status();

CREATE TABLE IF NOT EXISTS sw_feedback_policy (
    site_id text PRIMARY KEY, revision integer NOT NULL, template text NOT NULL, target_hours integer NOT NULL,
    model_id text NOT NULL, input_price numeric, output_price numeric, currency text NOT NULL
);
CREATE TABLE IF NOT EXISTS sw_feedback_run (
    session_id uuid PRIMARY KEY REFERENCES sw_ai_session ON DELETE CASCADE,
    feedback_id uuid NOT NULL REFERENCES sw_feedback ON DELETE CASCADE, fingerprint text NOT NULL,
    model_id text NOT NULL, model_revision text NOT NULL, prompt text NOT NULL, plan text, code text, error text,
    input_price numeric, output_price numeric, currency text NOT NULL, UNIQUE(feedback_id,fingerprint)
);
CREATE TABLE IF NOT EXISTS sw_feedback_usage (
    session_id uuid REFERENCES sw_feedback_run ON DELETE CASCADE, stage text NOT NULL,
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, input_tokens bigint, output_tokens bigint, ai_seconds numeric
);
ALTER TABLE sw_feedback_usage ADD COLUMN IF NOT EXISTS ai_seconds numeric;
CREATE INDEX IF NOT EXISTS sw_feedback_usage_session ON sw_feedback_usage(session_id,id);
CREATE INDEX IF NOT EXISTS sw_ai_session_feedback ON sw_ai_session(feedback_id);

-- Recorded attachment verdicts are also readable when upgrading an existing facility.
CREATE TABLE IF NOT EXISTS sw_study_scan (
    id uuid PRIMARY KEY REFERENCES sw_feedback_blob(id) ON DELETE CASCADE,
    digest text NOT NULL, state text NOT NULL CHECK (state IN ('pending','rejected','clean')),
    reason text, attempted_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

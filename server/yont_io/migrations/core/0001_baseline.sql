CREATE TABLE IF NOT EXISTS sw_install (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    instance_id text NOT NULL UNIQUE, enterprise text NOT NULL, site_id text NOT NULL,
    preferences jsonb NOT NULL DEFAULT '{}', revision bigint NOT NULL DEFAULT 1
);
ALTER TABLE sw_install ADD COLUMN IF NOT EXISTS landing jsonb NOT NULL DEFAULT '{}',
                       ADD COLUMN IF NOT EXISTS landing_revision bigint NOT NULL DEFAULT 1,
                       ADD COLUMN IF NOT EXISTS map_colors jsonb NOT NULL DEFAULT '{}',
                       ADD COLUMN IF NOT EXISTS map_revision bigint NOT NULL DEFAULT 1,
                       ADD COLUMN IF NOT EXISTS fleet_columns jsonb NOT NULL DEFAULT '[]',
                       ADD COLUMN IF NOT EXISTS fleet_revision bigint NOT NULL DEFAULT 1;
CREATE TABLE IF NOT EXISTS sw_user (
    subject text PRIMARY KEY, display_name text NOT NULL, roles text[] NOT NULL,
    sites text[] NOT NULL, equipment text[], active boolean NOT NULL DEFAULT true,
    local_override boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS sw_session (
    token_hash text PRIMARY KEY, subject text REFERENCES sw_user(subject) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
ALTER TABLE sw_session ADD COLUMN IF NOT EXISTS last_seen_at timestamptz;
CREATE INDEX IF NOT EXISTS sw_session_seen ON sw_session(last_seen_at) WHERE last_seen_at IS NOT NULL;
ALTER TABLE sw_user ADD COLUMN IF NOT EXISTS dataport_date_format text NOT NULL DEFAULT 'locale';
CREATE TABLE IF NOT EXISTS sw_dataport_search (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner text NOT NULL REFERENCES sw_user(subject) ON DELETE CASCADE,
    name text NOT NULL, visibility text NOT NULL CHECK (visibility IN ('personal','shared')),
    site text, filters jsonb NOT NULL, UNIQUE(owner,name)
);
CREATE INDEX IF NOT EXISTS sw_session_expiry ON sw_session(expires_at);
CREATE TABLE IF NOT EXISTS sw_plant_card (
    site_id text PRIMARY KEY, active boolean NOT NULL DEFAULT true,
    icon text NOT NULL DEFAULT 'auto', description text NOT NULL DEFAULT '',
    labels text[] NOT NULL DEFAULT '{}', contributors text[] NOT NULL DEFAULT '{}',
    card_color text, accent_color text, revision bigint NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sw_plant_card_reaction (
    site_id text NOT NULL REFERENCES sw_plant_card(site_id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('like','favorite')),
    subject text NOT NULL REFERENCES sw_user(subject) ON DELETE CASCADE,
    PRIMARY KEY(site_id,kind,subject)
);
CREATE TABLE IF NOT EXISTS sw_asset (
    site_id text NOT NULL, id text NOT NULL, name text NOT NULL, kind text NOT NULL,
    capacity_mw real, longitude double precision, latitude double precision,
    signals text[] NOT NULL DEFAULT '{}', PRIMARY KEY(site_id,id)
);
ALTER TABLE sw_asset ADD COLUMN IF NOT EXISTS technology text,
                     ADD COLUMN IF NOT EXISTS capacity_mwh real,
                     ADD COLUMN IF NOT EXISTS connected_to text,
                     ADD COLUMN IF NOT EXISTS commissioned date,
                     ADD COLUMN IF NOT EXISTS attributes jsonb NOT NULL DEFAULT '{}';
CREATE TABLE IF NOT EXISTS sw_source (
    cn text PRIMARY KEY, site_id text NOT NULL, source_id text NOT NULL, active boolean NOT NULL DEFAULT true,
    UNIQUE(site_id,source_id)
);
CREATE TABLE IF NOT EXISTS sw_vision (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), legacy boolean NOT NULL DEFAULT false,
    site_id text NOT NULL, owner text NOT NULL, document jsonb NOT NULL, revision int NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
-- Existing personal boards keep their document, revision, owner and legacy URL.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid='sw_vision'::regclass
                   AND attname='id' AND NOT attisdropped) THEN
        ALTER TABLE sw_vision DROP CONSTRAINT sw_vision_pkey,
            ADD COLUMN id uuid NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
            ADD COLUMN legacy boolean NOT NULL DEFAULT true,
            ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
        ALTER TABLE sw_vision ALTER COLUMN legacy SET DEFAULT false;
    END IF;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS sw_vision_personal_board ON sw_vision(site_id,owner) WHERE legacy;
CREATE INDEX IF NOT EXISTS sw_vision_site ON sw_vision(site_id,updated_at DESC);
CREATE TABLE IF NOT EXISTS sw_vision_home (
    site_id text NOT NULL, subject text NOT NULL, start_id uuid REFERENCES sw_vision(id) ON DELETE SET NULL,
    PRIMARY KEY(site_id,subject)
);
CREATE TABLE IF NOT EXISTS sw_vision_activity (
    display_id uuid REFERENCES sw_vision(id) ON DELETE CASCADE, subject text NOT NULL,
    favourite boolean NOT NULL DEFAULT false, last_opened timestamptz, PRIMARY KEY(display_id,subject)
);
CREATE TABLE IF NOT EXISTS sw_vision_folder (
    site_id text NOT NULL, owner text NOT NULL, path text NOT NULL, PRIMARY KEY(site_id,owner,path)
);
CREATE TABLE IF NOT EXISTS sw_trend_item (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, equipment_id text NOT NULL,
    owner text NOT NULL, name text NOT NULL, shared boolean NOT NULL DEFAULT false,
    payload jsonb NOT NULL, revision integer NOT NULL DEFAULT 1, updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(site_id,equipment_id) REFERENCES sw_asset(site_id,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS sw_trend_scope ON sw_trend_item(site_id,equipment_id,owner);
CREATE TABLE IF NOT EXISTS sw_feedback (
    id uuid PRIMARY KEY, site_id text NOT NULL, equipment_id text, owner text NOT NULL,
    title text NOT NULL, description text NOT NULL, kind text NOT NULL, status text NOT NULL DEFAULT 'open',
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    release_ref text, test_ref text, change_ref text, resolution text
);
CREATE TABLE IF NOT EXISTS sw_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(),
    subject text NOT NULL, site_id text, module text NOT NULL, action text NOT NULL, detail jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS sw_audit_period ON sw_audit(site_id,at);
CREATE TABLE IF NOT EXISTS sw_artifact (
    id uuid PRIMARY KEY, site_id text NOT NULL, author text NOT NULL, title text NOT NULL,
    description text NOT NULL, version text NOT NULL, source_html text NOT NULL,
    equipment_ids text[] NOT NULL, digest text NOT NULL, status text NOT NULL DEFAULT 'draft',
    reviewed_by text, signature text, created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(site_id,title,version)
);
CREATE TABLE IF NOT EXISTS sw_ai_session (
    id uuid PRIMARY KEY, site_id text NOT NULL, owner text NOT NULL, tool text NOT NULL, task text NOT NULL,
    branch text, change_ref text, status text NOT NULL, cost numeric, currency text,
    cost_source text, started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz
);
CREATE TABLE IF NOT EXISTS sw_ai_seat (
    site_id text NOT NULL, subject text NOT NULL, provider text NOT NULL, expires_on date,
    PRIMARY KEY(site_id,subject,provider)
);
CREATE TABLE IF NOT EXISTS sw_preview_ticket (
    token_hash text PRIMARY KEY, artifact_id uuid REFERENCES sw_artifact(id),
    subject text NOT NULL REFERENCES sw_user(subject), digest text NOT NULL, expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS sw_doc (
    id uuid PRIMARY KEY, site_id text NOT NULL, equipment_id text NOT NULL, title text NOT NULL,
    body text NOT NULL, allowed_roles text[] NOT NULL, revision integer NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sw_doc_revision (
    id uuid NOT NULL, revision integer NOT NULL, site_id text NOT NULL, title text NOT NULL,
    body text NOT NULL, equipment_id text NOT NULL, allowed_roles text[] NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(id,revision)
);
CREATE TABLE IF NOT EXISTS sw_index_profile (
    site_id text PRIMARY KEY, active_dimension integer NOT NULL CHECK(active_dimension IN (768,1024)),
    generation integer NOT NULL DEFAULT 1
);
ALTER TABLE sw_artifact ADD COLUMN IF NOT EXISTS source_python text;
CREATE TABLE IF NOT EXISTS sw_artifact_job (
    id uuid PRIMARY KEY, artifact_id uuid NOT NULL REFERENCES sw_artifact(id), digest text NOT NULL,
    site_id text NOT NULL, subject text NOT NULL REFERENCES sw_user(subject), selector jsonb NOT NULL,
    state text NOT NULL, lease_hash text, expires_at timestamptz, result jsonb, reason text,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sw_artifact_job_pending ON sw_artifact_job(site_id,created_at) WHERE state IN ('queued','running');
CREATE TABLE IF NOT EXISTS sw_forge_delivery (
    id text PRIMARY KEY, digest text NOT NULL, event text NOT NULL, feedback_id uuid,
    site_id text NOT NULL, received_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE sw_ai_session ADD COLUMN IF NOT EXISTS feedback_id uuid REFERENCES sw_feedback(id);

ALTER TABLE sw_artifact ADD COLUMN IF NOT EXISTS runtime_digest text;

ALTER TABLE sw_source ADD COLUMN IF NOT EXISTS equipment_ids text[];
ALTER TABLE sw_preview_ticket ADD COLUMN IF NOT EXISTS platform boolean NOT NULL DEFAULT false;
ALTER TABLE sw_artifact_job ADD COLUMN IF NOT EXISTS platform boolean NOT NULL DEFAULT false;
ALTER TABLE sw_install ADD COLUMN IF NOT EXISTS explorer_columns text[] NOT NULL DEFAULT
 ARRAY['technology','plant','vendor','capacity','units','unit','alarms','tags'],
 ADD COLUMN IF NOT EXISTS explorer_captions jsonb NOT NULL DEFAULT '{}',
 ADD COLUMN IF NOT EXISTS explorer_revision integer NOT NULL DEFAULT 1;

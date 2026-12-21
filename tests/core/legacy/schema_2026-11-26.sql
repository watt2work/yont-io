CREATE TABLE IF NOT EXISTS sw_install (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    instance_id text NOT NULL UNIQUE, enterprise text NOT NULL, site_id text NOT NULL,
    preferences jsonb NOT NULL DEFAULT '{}', revision bigint NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sw_user (
    subject text PRIMARY KEY, display_name text NOT NULL, roles text[] NOT NULL,
    sites text[] NOT NULL, equipment text[], active boolean NOT NULL DEFAULT true,
    local_override boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS sw_session (
    token_hash text PRIMARY KEY, subject text REFERENCES sw_user(subject) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS sw_session_expiry ON sw_session(expires_at);
CREATE TABLE IF NOT EXISTS sw_asset (
    site_id text NOT NULL, id text NOT NULL, name text NOT NULL, kind text NOT NULL,
    capacity_mw real, longitude double precision, latitude double precision,
    signals text[] NOT NULL DEFAULT '{}', PRIMARY KEY(site_id,id)
);
CREATE TABLE IF NOT EXISTS sw_source (
    cn text PRIMARY KEY, site_id text NOT NULL, source_id text NOT NULL, active boolean NOT NULL DEFAULT true,
    UNIQUE(site_id,source_id)
);
CREATE TABLE IF NOT EXISTS sw_vision (
    site_id text NOT NULL, owner text NOT NULL, document jsonb NOT NULL, revision int NOT NULL,
    PRIMARY KEY(site_id,owner)
);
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

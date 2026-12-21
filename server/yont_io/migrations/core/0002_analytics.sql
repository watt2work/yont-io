ALTER TABLE sw_session ADD COLUMN IF NOT EXISTS analytics_id uuid NOT NULL DEFAULT gen_random_uuid();
CREATE UNIQUE INDEX IF NOT EXISTS sw_session_analytics ON sw_session(analytics_id);
-- History survives session expiry and contains no cookie material.
CREATE TABLE IF NOT EXISTS sw_visit (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, session_id uuid NOT NULL, tab_id uuid NOT NULL,
 subject text NOT NULL, site_id text, module text NOT NULL, attentive boolean NOT NULL,
 started_at timestamptz NOT NULL, last_at timestamptz NOT NULL, closed boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX IF NOT EXISTS sw_visit_open ON sw_visit(session_id,tab_id) WHERE NOT closed;
CREATE INDEX IF NOT EXISTS sw_visit_window ON sw_visit(site_id,last_at);
CREATE INDEX IF NOT EXISTS sw_visit_user ON sw_visit(subject,started_at);

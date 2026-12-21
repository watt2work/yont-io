CREATE TABLE IF NOT EXISTS sw_access_group (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, name text NOT NULL,
 roles text[] NOT NULL, members text[] NOT NULL, UNIQUE(site_id,name)
);
CREATE TABLE IF NOT EXISTS sw_responsibility (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, module text NOT NULL, duty text NOT NULL,
 subject text REFERENCES sw_user, group_id uuid REFERENCES sw_access_group ON DELETE CASCADE,
 CHECK ((subject IS NULL) <> (group_id IS NULL))
);
CREATE TABLE IF NOT EXISTS sw_module_fde (
 site_id text NOT NULL, module text NOT NULL, subject text NOT NULL REFERENCES sw_user, PRIMARY KEY(site_id,module)
);
CREATE TABLE IF NOT EXISTS sw_dev_batch (
 session_id uuid PRIMARY KEY REFERENCES sw_ai_session ON DELETE CASCADE, module text NOT NULL, prompt text NOT NULL
);
CREATE TABLE IF NOT EXISTS sw_batch_item (
 session_id uuid REFERENCES sw_dev_batch ON DELETE CASCADE, feedback_id uuid REFERENCES sw_feedback ON DELETE CASCADE,
 PRIMARY KEY(session_id,feedback_id)
);
CREATE INDEX IF NOT EXISTS sw_batch_feedback ON sw_batch_item(feedback_id);
CREATE TABLE IF NOT EXISTS sw_ai_measure (
 session_id uuid PRIMARY KEY REFERENCES sw_ai_session ON DELETE CASCADE, module text NOT NULL,
 model text, input_tokens bigint, output_tokens bigint, ai_seconds numeric,
 added integer, removed integer, billing text NOT NULL CHECK (billing IN ('api','subscription','local'))
);
ALTER TABLE sw_feedback_usage ADD COLUMN IF NOT EXISTS ai_seconds numeric;
CREATE TABLE IF NOT EXISTS sw_merged_pr (
 site_id text NOT NULL, repo text NOT NULL, number integer NOT NULL, merged_at timestamptz NOT NULL,
 session_id uuid REFERENCES sw_ai_session ON DELETE SET NULL, added integer, removed integer,
 PRIMARY KEY(site_id,repo,number)
);
CREATE INDEX IF NOT EXISTS sw_pr_period ON sw_merged_pr(site_id,merged_at);
CREATE TABLE IF NOT EXISTS sw_ai_price (
 site_id text NOT NULL, kind text NOT NULL CHECK (kind IN ('model','plan')), name text NOT NULL, effective date NOT NULL,
 input_usd numeric, output_usd numeric, monthly_usd numeric, source text NOT NULL, verified date NOT NULL,
 PRIMARY KEY(site_id,kind,name,effective)
);
CREATE TABLE IF NOT EXISTS sw_subscription (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, label text NOT NULL, plan text NOT NULL,
 provider text NOT NULL, starts_on date NOT NULL, ends_on date, contract_usd numeric, legacy_key text,
 UNIQUE(site_id,label), UNIQUE(site_id,legacy_key), CHECK(ends_on IS NULL OR ends_on >= starts_on)
);
CREATE TABLE IF NOT EXISTS sw_seat_change (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, seat_id uuid NOT NULL REFERENCES sw_subscription,
 subject text, actor text NOT NULL, at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS sw_seat_history ON sw_seat_change(seat_id,at,id);
-- Earlier assignments have no known start time. Their observable history starts at migration.
WITH imported AS (
 INSERT INTO sw_subscription(site_id,label,plan,provider,starts_on,ends_on,legacy_key)
 SELECT site_id,provider||' / '||subject,provider,provider,least(current_date,expires_on),expires_on,provider||'/'||subject
 FROM sw_ai_seat ON CONFLICT DO NOTHING RETURNING id,site_id,legacy_key
)
INSERT INTO sw_seat_change(seat_id,subject,actor)
SELECT i.id,a.subject,'migration' FROM imported i JOIN sw_ai_seat a ON a.site_id=i.site_id AND a.provider||'/'||a.subject=i.legacy_key;
CREATE TABLE IF NOT EXISTS sw_classic_sdlc (
 site_id text PRIMARY KEY, hours_per_pr numeric NOT NULL, hourly_usd numeric NOT NULL, review_hours_per_pr numeric NOT NULL
);
CREATE TABLE IF NOT EXISTS sw_module_connection (
 site_id text NOT NULL, module text NOT NULL, enabled boolean NOT NULL, PRIMARY KEY(site_id,module)
);
CREATE TABLE IF NOT EXISTS sw_cron (
 site_id text NOT NULL, job text NOT NULL, enabled boolean NOT NULL, expression text NOT NULL, next_at timestamptz NOT NULL,
 PRIMARY KEY(site_id,job)
);
CREATE TABLE IF NOT EXISTS sw_cron_log (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, site_id text NOT NULL, job text NOT NULL,
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz, state text NOT NULL, detail text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sw_cron_log_page ON sw_cron_log(site_id,id DESC);
CREATE TABLE IF NOT EXISTS sw_mail_service (site_id text PRIMARY KEY, enabled boolean NOT NULL DEFAULT true);
CREATE TABLE IF NOT EXISTS sw_mail_template (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, name text NOT NULL, subject text NOT NULL,
 body text NOT NULL, UNIQUE(site_id,name)
);
CREATE TABLE IF NOT EXISTS sw_mail_rule (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, event text NOT NULL,
 recipient text NOT NULL, template_id uuid NOT NULL REFERENCES sw_mail_template ON DELETE CASCADE, enabled boolean NOT NULL,
 UNIQUE(site_id,event,recipient,template_id)
);
CREATE TABLE IF NOT EXISTS sw_model_call (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, owner text NOT NULL, module text NOT NULL, model text NOT NULL,
 started_at timestamptz NOT NULL, input_tokens bigint, output_tokens bigint, ai_seconds numeric
);
CREATE INDEX IF NOT EXISTS sw_model_call_range ON sw_model_call(site_id,started_at);

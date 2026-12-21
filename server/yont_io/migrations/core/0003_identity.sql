-- Email and Google identities, one-time login codes, richer sessions and rate-limit hits.
CREATE EXTENSION IF NOT EXISTS citext;
ALTER TABLE sw_user ADD COLUMN IF NOT EXISTS email citext,
                    ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
                    ADD COLUMN IF NOT EXISTS last_login_at timestamptz,
                    ADD COLUMN IF NOT EXISTS status text GENERATED ALWAYS AS
                        (CASE WHEN active THEN 'active' ELSE 'disabled' END) STORED,
                    ADD COLUMN IF NOT EXISTS platform_admin boolean NOT NULL DEFAULT false,
                    ADD COLUMN IF NOT EXISTS platform_admin_manual boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX IF NOT EXISTS sw_user_email ON sw_user(email);
CREATE TABLE IF NOT EXISTS auth_identity (
    provider text NOT NULL CHECK (provider IN ('email','google')),
    provider_subject text NOT NULL,
    user_subject text NOT NULL REFERENCES sw_user(subject) ON DELETE CASCADE,
    email citext NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (provider, provider_subject)
);
CREATE INDEX IF NOT EXISTS auth_identity_user ON auth_identity(user_subject);
CREATE TABLE IF NOT EXISTS sw_login_code (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email_hash text NOT NULL,
    code_hmac text NOT NULL,
    expires_at timestamptz NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    consumed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    ip text
);
CREATE INDEX IF NOT EXISTS sw_login_code_email ON sw_login_code(email_hash, created_at);
ALTER TABLE sw_session ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
                       ADD COLUMN IF NOT EXISTS ip text,
                       ADD COLUMN IF NOT EXISTS user_agent text,
                       ADD COLUMN IF NOT EXISTS method text;
CREATE INDEX IF NOT EXISTS sw_session_subject ON sw_session(subject);
-- Postgres based rate limits and per-user quotas: one row per counted request.
CREATE TABLE IF NOT EXISTS sw_rate_hit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bucket text NOT NULL,
    key text NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sw_rate_hit_lookup ON sw_rate_hit(bucket, key, at);
CREATE INDEX IF NOT EXISTS sw_rate_hit_age ON sw_rate_hit(at);

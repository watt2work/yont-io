CREATE TABLE IF NOT EXISTS sw_extension_release (
    digest text PRIMARY KEY,
    release_id text UNIQUE NOT NULL,
    manifest jsonb NOT NULL,
    signature text NOT NULL,
    model_evidence jsonb NOT NULL DEFAULT '[]'::jsonb,
    registered_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sw_extension_head (
    site_id text PRIMARY KEY,
    generation bigint NOT NULL DEFAULT 1,
    active_digest text REFERENCES sw_extension_release(digest)
);

CREATE TABLE IF NOT EXISTS sw_extension_history (
    site_id text NOT NULL,
    generation bigint NOT NULL,
    operation text NOT NULL CHECK (operation IN ('apply','rollback')),
    prior_digest text REFERENCES sw_extension_release(digest),
    active_digest text REFERENCES sw_extension_release(digest),
    actor text NOT NULL,
    reason text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (site_id,generation)
);

-- Every installation owns its queue. Only the shared portal issues synthetic trial access.
CREATE TABLE sw_sp_access (
    subject text PRIMARY KEY REFERENCES sw_user(subject),
    state text NOT NULL CHECK (state IN ('pending','approved','rejected','revoked')),
    requested_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz
);
CREATE TABLE sw_sp_access_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, subject text NOT NULL,
    actor text NOT NULL, state text NOT NULL, at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE sw_sp_worker (
    name text PRIMARY KEY, seen_at timestamptz NOT NULL, adapter text NOT NULL
);
CREATE TABLE sw_sp_run (
    id uuid PRIMARY KEY, owner text NOT NULL, kind text NOT NULL,
    language text NOT NULL, worker text NOT NULL, packet jsonb, alarm_id uuid, case_revision integer,
    state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','done','failed','cancelled')),
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    lease_hash text, lease_until timestamptz, result jsonb, error text
);
CREATE INDEX sw_sp_run_waiting ON sw_sp_run(worker,created_at) WHERE state IN ('queued','running');
CREATE INDEX sw_sp_run_owner ON sw_sp_run(owner,created_at DESC);

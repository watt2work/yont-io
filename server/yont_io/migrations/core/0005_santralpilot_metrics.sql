ALTER TABLE sw_sp_run ADD COLUMN started_at timestamptz, ADD COLUMN timing jsonb;

CREATE TABLE sw_sp_resource (
    worker text NOT NULL, slot bigint NOT NULL,
    observed_at timestamptz NOT NULL DEFAULT now(),
    sample jsonb NOT NULL, PRIMARY KEY (worker, slot)
);
CREATE INDEX sw_sp_resource_time ON sw_sp_resource (observed_at);

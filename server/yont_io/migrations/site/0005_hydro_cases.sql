CREATE TABLE sw_hydro_model_version (
    site_id text NOT NULL,
    equipment_id text NOT NULL,
    case_id text NOT NULL CHECK (case_id ~ '^C(0[1-9]|1[0-7])$'),
    version uuid NOT NULL DEFAULT gen_random_uuid(),
    metadata jsonb NOT NULL,
    model jsonb NOT NULL,
    trained_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (site_id, equipment_id, case_id, version),
    FOREIGN KEY (site_id, equipment_id) REFERENCES sw_asset(site_id, id)
);

CREATE TABLE sw_hydro_shadow_head (
    site_id text NOT NULL,
    equipment_id text NOT NULL,
    case_id text NOT NULL,
    version uuid,
    generation bigint NOT NULL DEFAULT 0 CHECK (generation >= 0),
    changed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (site_id, equipment_id, case_id),
    FOREIGN KEY (site_id, equipment_id) REFERENCES sw_asset(site_id, id),
    FOREIGN KEY (site_id, equipment_id, case_id, version) REFERENCES sw_hydro_model_version
);

CREATE TABLE sw_hydro_shadow_history (
    site_id text NOT NULL,
    equipment_id text NOT NULL,
    case_id text NOT NULL,
    generation bigint NOT NULL CHECK (generation > 0),
    operation text NOT NULL CHECK (operation IN ('promote', 'rollback', 'deactivate')),
    prior_version uuid,
    version uuid,
    actor text NOT NULL,
    changed_at timestamptz NOT NULL,
    PRIMARY KEY (site_id, equipment_id, case_id, generation),
    UNIQUE (site_id, equipment_id, case_id, generation, version),
    FOREIGN KEY (site_id, equipment_id, case_id) REFERENCES sw_hydro_shadow_head,
    FOREIGN KEY (site_id, equipment_id, case_id, prior_version) REFERENCES sw_hydro_model_version,
    FOREIGN KEY (site_id, equipment_id, case_id, version) REFERENCES sw_hydro_model_version,
    CHECK ((operation = 'deactivate') = (version IS NULL))
);

CREATE TABLE sw_hydro_shadow_observation (
    site_id text NOT NULL,
    equipment_id text NOT NULL,
    case_id text NOT NULL,
    observation_id text NOT NULL,
    observed_at timestamptz NOT NULL,
    source text NOT NULL CHECK (source IN ('synthetic', 'replay')),
    input_sha256 text NOT NULL,
    version uuid NOT NULL,
    generation bigint NOT NULL,
    result jsonb NOT NULL,
    actor text NOT NULL,
    evaluated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (site_id, equipment_id, case_id, observation_id),
    FOREIGN KEY (site_id, equipment_id, case_id, generation, version) REFERENCES sw_hydro_shadow_history(site_id, equipment_id, case_id, generation, version)
);
CREATE INDEX sw_hydro_shadow_observation_recent
    ON sw_hydro_shadow_observation(site_id, equipment_id, case_id, evaluated_at DESC, observation_id DESC);

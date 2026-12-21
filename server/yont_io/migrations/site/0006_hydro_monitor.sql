CREATE TABLE sw_hydro_monitor_model (
    site_id text NOT NULL,
    equipment_id text NOT NULL,
    case_id text NOT NULL CHECK (case_id ~ '^C(0[1-9]|1[0-7])$'),
    version text NOT NULL,
    package jsonb NOT NULL,
    active boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (site_id, equipment_id, case_id, version),
    FOREIGN KEY (site_id, equipment_id) REFERENCES sw_asset(site_id, id)
);
CREATE UNIQUE INDEX sw_hydro_monitor_active
    ON sw_hydro_monitor_model(site_id, equipment_id, case_id) WHERE active;

CREATE TABLE sw_hydro_monitor_score (
    site_id text NOT NULL,
    equipment_id text NOT NULL,
    case_id text NOT NULL,
    version text NOT NULL,
    window_start timestamptz NOT NULL,
    window_end timestamptz NOT NULL,
    result jsonb NOT NULL,
    input_sha256 text NOT NULL,
    evaluated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (site_id, equipment_id, case_id, version, window_end),
    FOREIGN KEY (site_id, equipment_id, case_id, version) REFERENCES sw_hydro_monitor_model,
    CHECK (window_start < window_end)
);
CREATE INDEX sw_hydro_monitor_recent
    ON sw_hydro_monitor_score(site_id, equipment_id, window_end DESC);
CREATE INDEX sw_hydro_monitor_anomalies
    ON sw_hydro_monitor_score(site_id, equipment_id, window_end DESC, case_id)
    WHERE result @> '{"anomaly":true,"status":"ok"}';

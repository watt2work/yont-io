CREATE TABLE sw_c01_review (
    site_id text NOT NULL, equipment_id text NOT NULL, alarm_id uuid NOT NULL,
    ref uuid NOT NULL DEFAULT gen_random_uuid(), decision_time timestamptz NOT NULL,
    packet jsonb NOT NULL, provenance jsonb NOT NULL, proposal jsonb, review jsonb,
    common_use boolean NOT NULL DEFAULT false, cachyos_transfer boolean NOT NULL DEFAULT false,
    revision integer NOT NULL DEFAULT 1, PRIMARY KEY(site_id,alarm_id), UNIQUE(ref),
    FOREIGN KEY(site_id,equipment_id) REFERENCES sw_asset(site_id,id)
);

CREATE TABLE sw_c01_change (
    ref uuid NOT NULL REFERENCES sw_c01_review(ref), revision integer NOT NULL,
    actor text NOT NULL, at timestamptz NOT NULL DEFAULT clock_timestamp(), change jsonb NOT NULL,
    PRIMARY KEY(ref,revision)
);

CREATE TABLE sw_c01_export (
    ref uuid NOT NULL REFERENCES sw_c01_review(ref), revision integer NOT NULL, sha256 text NOT NULL,
    exported_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(ref,revision)
);

-- Conservatively group all episodes from one site, including overlapping incident windows and translations.
CREATE TABLE sw_c01_site_group (site_id text PRIMARY KEY, family uuid NOT NULL UNIQUE DEFAULT gen_random_uuid());
CREATE TABLE sw_c01_export_adapter (
    ref uuid NOT NULL, revision integer NOT NULL, dataset_sha256 text NOT NULL, adapter_sha256 text NOT NULL,
    PRIMARY KEY(ref,revision,dataset_sha256,adapter_sha256),
    FOREIGN KEY(ref,revision) REFERENCES sw_c01_export(ref,revision)
);

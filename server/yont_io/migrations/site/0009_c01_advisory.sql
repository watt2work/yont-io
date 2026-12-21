CREATE TABLE sw_c01_advisory (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ref uuid NOT NULL REFERENCES sw_c01_review(ref),
    case_revision integer NOT NULL,
    actor text NOT NULL,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    proposal jsonb NOT NULL
);
CREATE INDEX sw_c01_advisory_case ON sw_c01_advisory(ref,case_revision);

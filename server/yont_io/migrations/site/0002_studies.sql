CREATE INDEX IF NOT EXISTS sw_feedback_studies ON sw_feedback(id) WHERE kind='artifacts';
CREATE TABLE IF NOT EXISTS sw_study_card (
    id uuid PRIMARY KEY REFERENCES sw_study_scan(id) ON DELETE CASCADE,
    description text NOT NULL, category text NOT NULL DEFAULT '',
    icon text NOT NULL DEFAULT 'auto', labels text[] NOT NULL DEFAULT '{}', contributors text[] NOT NULL DEFAULT '{}',
    card_color text, accent_color text, active boolean NOT NULL DEFAULT true, revision bigint NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sw_study_reaction (
    card_id uuid NOT NULL REFERENCES sw_study_card(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('like','favorite')), subject text NOT NULL REFERENCES sw_user(subject) ON DELETE CASCADE,
    PRIMARY KEY(card_id,kind,subject)
);

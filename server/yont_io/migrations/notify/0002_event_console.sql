CREATE TABLE IF NOT EXISTS sw_event_mark (
    site_id text NOT NULL, subject text NOT NULL, kind text NOT NULL CHECK (kind IN ('favorite','watch')),
    target uuid NOT NULL, PRIMARY KEY(site_id,subject,kind,target)
);
CREATE TABLE IF NOT EXISTS sw_event_activity (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, equipment_id text, alarm_id uuid,
    actor text NOT NULL, action text NOT NULL, detail text NOT NULL DEFAULT '', changed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS sw_event_activity_time ON sw_event_activity(site_id,changed_at DESC,id);
CREATE INDEX IF NOT EXISTS sw_event_action_alarm ON event_changes(alarm_id,kind,changed_at);
CREATE INDEX IF NOT EXISTS sw_event_page ON alarms(site_id,opened_at DESC,alarm_id DESC);
CREATE TABLE IF NOT EXISTS sw_event_report (
    id uuid PRIMARY KEY, site_id text NOT NULL, owner text NOT NULL, name text NOT NULL, recipient text NOT NULL,
    frequency text NOT NULL, lookback_hours int NOT NULL, filters jsonb NOT NULL, grants text[],
    enabled boolean NOT NULL DEFAULT true, next_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE sw_event_report ADD COLUMN IF NOT EXISTS shared_identity boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS sw_event_report_due ON sw_event_report(site_id,next_at) WHERE enabled;
CREATE TABLE IF NOT EXISTS sw_event_report_run (
    delivery_id uuid PRIMARY KEY REFERENCES sw_mail_delivery, report_id uuid NOT NULL REFERENCES sw_event_report,
    window_start timestamptz NOT NULL, window_end timestamptz NOT NULL, UNIQUE(report_id,window_end)
);

CREATE OR REPLACE VIEW sw_event_records AS
 SELECT e.alarm_id,e.site_id,e.equipment_id,e.rule_id,e.signal,e.opened_at,e.closed_at,e.state,e.acknowledged,
        e.evidence,e.case_id,e.revision,r.name AS event,coalesce(nullif(e.evidence->>'rule',''),r.name) AS template,
        coalesce(plant.name,e.site_id) AS plant,coalesce(unit.name,e.equipment_id) AS unit,
        CASE WHEN lower(e.evidence->>'severity') IN ('critical','warning','info') THEN lower(e.evidence->>'severity')
             WHEN r.managed AND e.evidence->>'rule'='bearing-thermal-v1' THEN 'critical'
             WHEN r.managed THEN 'warning' ELSE 'unclassified' END AS severity,
        count(*) OVER (PARTITION BY e.site_id,e.equipment_id,e.rule_id) AS times_fired,
        ack.actor AS acknowledged_by,ack.at AS acknowledged_at,comment.actor AS commented_by,
        comment.at AS commented_at,comment.note AS annotation,
        greatest(0,extract(epoch FROM coalesce(e.closed_at,now())-e.opened_at))::bigint AS duration,
        extract(epoch FROM ack.at-e.opened_at)::bigint AS ack_after,
        extract(epoch FROM comment.at-e.opened_at)::bigint AS comment_after
 FROM explorer_events e JOIN explorer_rules r ON r.id=e.rule_id
 LEFT JOIN sw_asset unit ON (unit.site_id,unit.id)=(e.site_id,e.equipment_id)
 LEFT JOIN sw_asset plant ON plant.site_id=e.site_id AND plant.id=e.site_id
 LEFT JOIN LATERAL (SELECT payload->>'actor' AS actor,coalesce((payload->>'requested_at')::timestamptz,changed_at) AS at
                    FROM event_changes WHERE alarm_id=e.alarm_id AND kind='acknowledge' ORDER BY changed_at,seq LIMIT 1) ack ON true
 LEFT JOIN LATERAL (SELECT payload->>'actor' AS actor,coalesce((payload->>'requested_at')::timestamptz,changed_at) AS at,
                    coalesce(nullif(payload#>>'{details,note}',''),payload#>>'{details,outcome}') AS note
                    FROM event_changes WHERE alarm_id=e.alarm_id AND payload ? 'actor'
                    AND coalesce(nullif(payload#>>'{details,note}',''),nullif(payload#>>'{details,outcome}','')) IS NOT NULL
                    ORDER BY changed_at DESC,seq DESC LIMIT 1) comment ON true;

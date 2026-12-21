CREATE TABLE IF NOT EXISTS sw_mail_settings(
 site_id text PRIMARY KEY, recipient text NOT NULL, subject_template text NOT NULL,
 enabled boolean NOT NULL DEFAULT false, revision integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sw_mail_delivery(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, equipment_id text,
 transition_id uuid UNIQUE, recipient text NOT NULL, subject text NOT NULL, body text NOT NULL,
 state text NOT NULL DEFAULT 'queued', attempts integer NOT NULL DEFAULT 0,
 next_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, delivered_at timestamptz, reason text
);
CREATE OR REPLACE FUNCTION sw_queue_alarm_mail() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO sw_mail_delivery(site_id,equipment_id,transition_id,recipient,subject,body)
  SELECT n.site_id,n.equipment_id,n.transition_id,m.recipient,
         replace(replace(m.subject_template,'{equipment}',n.equipment_id),'{transition}',e.kind),
         'yont.io '||n.site_id||' / '||n.equipment_id||E'\n'||e.kind||E'\n'||e.alarm_id::text
  FROM (SELECT NEW.*) n JOIN event_changes e USING(transition_id)
  JOIN sw_mail_settings m ON m.site_id=n.site_id AND m.enabled
  WHERE e.kind IN ('opened','returned_to_normal')
  ON CONFLICT(transition_id) DO NOTHING;
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER sw_event_mail AFTER INSERT ON event_outbox
 FOR EACH ROW EXECUTE FUNCTION sw_queue_alarm_mail();

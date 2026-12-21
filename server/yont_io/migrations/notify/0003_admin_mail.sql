ALTER TABLE sw_mail_delivery ADD COLUMN IF NOT EXISTS queued_at timestamptz NOT NULL DEFAULT now(),
 ADD COLUMN IF NOT EXISTS request_key text;
CREATE UNIQUE INDEX IF NOT EXISTS sw_mail_once ON sw_mail_delivery(site_id,request_key) WHERE request_key IS NOT NULL;
CREATE TABLE IF NOT EXISTS sw_mail_request (
 site_id text NOT NULL,id uuid NOT NULL,digest text NOT NULL,recipient_count integer NOT NULL, PRIMARY KEY(site_id,id)
);
CREATE INDEX IF NOT EXISTS sw_mail_history ON sw_mail_delivery(site_id,queued_at DESC,id DESC);
CREATE OR REPLACE FUNCTION sw_mail_rules_enqueue() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE site text; kind text; event_key text; asset text;
BEGIN
 IF TG_TABLE_NAME='sw_feedback' THEN
   site:=NEW.site_id; kind:='feedback.created'; event_key:=NEW.id::text; asset:=NEW.equipment_id;
 ELSE
   site:=NEW.site_id; asset:=NEW.equipment_id; event_key:=NEW.transition_id::text;
   SELECT 'alarm.'||e.kind INTO kind FROM event_changes e WHERE e.transition_id=NEW.transition_id;
 END IF;
 INSERT INTO sw_mail_delivery(site_id,equipment_id,recipient,subject,body,request_key)
 SELECT site,asset,r.recipient,
   replace(replace(t.subject,'{site}',site),'{event}',kind),
   replace(replace(replace(t.body,'{site}',site),'{event}',kind),'{equipment}',coalesce(asset,'')),
   'rule/'||r.id||'/'||event_key
 FROM sw_mail_rule r JOIN sw_mail_template t ON t.id=r.template_id AND t.site_id=r.site_id
 WHERE r.site_id=site AND r.event=kind AND r.enabled
 AND NOT EXISTS (SELECT 1 FROM sw_mail_service s WHERE s.site_id=site AND NOT s.enabled)
 ON CONFLICT DO NOTHING;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER sw_rule_feedback AFTER INSERT ON sw_feedback FOR EACH ROW EXECUTE FUNCTION sw_mail_rules_enqueue();
CREATE OR REPLACE TRIGGER sw_rule_alarm AFTER INSERT ON event_outbox FOR EACH ROW EXECUTE FUNCTION sw_mail_rules_enqueue();

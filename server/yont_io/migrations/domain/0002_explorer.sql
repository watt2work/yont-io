CREATE TABLE IF NOT EXISTS explorer_rules (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), site_id text NOT NULL, equipment_id text NOT NULL,
 name text NOT NULL, managed boolean NOT NULL DEFAULT false, descriptor text NOT NULL DEFAULT '',
 operator text NOT NULL DEFAULT 'system' CHECK (operator IN ('system','gt','lt','bad')),
 threshold double precision, tag_ids uuid[] NOT NULL DEFAULT '{}', input_signals text[] NOT NULL DEFAULT '{}',
 active boolean NOT NULL DEFAULT true, revision integer NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(site_id,equipment_id,name,managed)
);
ALTER TABLE explorer_rules ADD COLUMN IF NOT EXISTS severity text NOT NULL DEFAULT 'unclassified'
 CHECK (severity IN ('critical','warning','info','unclassified'));
CREATE INDEX IF NOT EXISTS explorer_rule_tags ON explorer_rules USING gin(tag_ids) WHERE active AND NOT managed;
CREATE TABLE IF NOT EXISTS explorer_rule_state (
 rule_id uuid REFERENCES explorer_rules, tag_id uuid REFERENCES explorer_tags,
 sample_time timestamptz NOT NULL, record_key text[] NOT NULL, sample_revision integer NOT NULL,
 alarm_id uuid REFERENCES alarms, PRIMARY KEY(rule_id,tag_id)
);
CREATE TABLE IF NOT EXISTS explorer_changes (
 seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, site_id text NOT NULL, equipment_id text NOT NULL,
 entity text NOT NULL, record_id uuid NOT NULL, name text NOT NULL, action text NOT NULL, actor text NOT NULL,
 delta smallint NOT NULL DEFAULT 0, changed_at timestamptz NOT NULL DEFAULT now(), detail jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS explorer_changes_scope ON explorer_changes(site_id,changed_at DESC,seq DESC);
CREATE TABLE IF NOT EXISTS explorer_routing (
 site_id text NOT NULL, equipment_id text NOT NULL DEFAULT '', approver text NOT NULL, approver_email text NOT NULL,
 assignee text NOT NULL, assignee_email text NOT NULL, requester_roles text[] NOT NULL, revision int NOT NULL DEFAULT 1,
 PRIMARY KEY(site_id,equipment_id)
);
CREATE TABLE IF NOT EXISTS explorer_requests (
 id uuid PRIMARY KEY, site_id text NOT NULL, equipment_id text NOT NULL, name text NOT NULL, reason text NOT NULL,
 tag_ids uuid[] NOT NULL, requester text NOT NULL, approver text NOT NULL, assignee text NOT NULL,
 assignee_email text NOT NULL, approval_digest text, state text NOT NULL DEFAULT 'pending',
 approval_mail uuid, assignment_mail uuid, rule_id uuid REFERENCES explorer_rules,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION explorer_record_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous jsonb; difference int; action_name text;
BEGIN
 previous := CASE WHEN TG_OP='UPDATE' THEN to_jsonb(OLD) END;
 difference := NEW.active::int - coalesce((previous->>'active')::boolean::int,0);
 action_name := CASE WHEN difference < 0 THEN 'removed' WHEN difference > 0 THEN 'added' ELSE 'updated' END;
 INSERT INTO explorer_changes(site_id,equipment_id,entity,record_id,name,action,actor,delta,changed_at,detail)
 VALUES(NEW.site_id,NEW.equipment_id,TG_ARGV[0],NEW.id,NEW.name,action_name,
        coalesce(nullif(current_setting('yont_io.explorer_actor',true),''),'historian'),difference,
        CASE WHEN TG_OP='INSERT' THEN NEW.created_at ELSE now() END,
        jsonb_build_object('before',previous,'after',to_jsonb(NEW)));
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER explorer_tag_history AFTER INSERT OR UPDATE ON explorer_tags
 FOR EACH ROW EXECUTE FUNCTION explorer_record_change('tag');
CREATE OR REPLACE TRIGGER explorer_alarm_history AFTER INSERT OR UPDATE ON explorer_rules
 FOR EACH ROW EXECUTE FUNCTION explorer_record_change('alarm');

CREATE OR REPLACE FUNCTION explorer_register_bearing(site text, unit_id text, since timestamptz)
RETURNS void LANGUAGE sql AS $$
 INSERT INTO explorer_rules(site_id,equipment_id,name,managed,descriptor,input_signals,created_at)
 VALUES(site,unit_id,'bearing_temperature',true,'≥ 80 °C / ≤ 75 °C',ARRAY['bearing_temperature'],since),
       (site,unit_id,'bearing_temperature.quality',true,'quality ≠ good',ARRAY['bearing_temperature'],since),
       (site,unit_id,'bearing-rise-v1',true,'slope > 0.5 °C/min × 2',ARRAY['bearing_temperature','active_power'],since)
 ON CONFLICT DO NOTHING;
$$;
CREATE OR REPLACE FUNCTION explorer_bearing_rules() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM explorer_register_bearing(NEW.site_id,NEW.equipment_id,NEW.created_at);
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER explorer_bearing_catalog AFTER INSERT ON explorer_tags
 FOR EACH ROW WHEN (NEW.name='bearing_temperature') EXECUTE FUNCTION explorer_bearing_rules();

CREATE OR REPLACE FUNCTION explorer_observed_rule() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO explorer_rules(site_id,equipment_id,name,managed,input_signals)
 VALUES(NEW.site_id,NEW.equipment_id,NEW.signal,true,
        CASE WHEN NEW.signal LIKE 'model-%' THEN ARRAY['bearing_temperature','active_power','vibration_waveform']
             ELSE ARRAY[split_part(NEW.signal,'.',1)] END) ON CONFLICT DO NOTHING;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER explorer_observed_catalog AFTER INSERT ON alarms
 FOR EACH ROW WHEN (NOT (NEW.evidence ? 'explorer_rule_id')) EXECUTE FUNCTION explorer_observed_rule();

CREATE OR REPLACE FUNCTION explorer_model_rule(site text, unit_id text, method text, model uuid, since timestamptz)
RETURNS void LANGUAGE sql AS $$
 INSERT INTO explorer_rules(site_id,equipment_id,name,managed,descriptor,input_signals,created_at)
 VALUES(site,unit_id,'model-'||method,true,'Model '||model::text,
        ARRAY['bearing_temperature','active_power','vibration_waveform'],since)
 ON CONFLICT (site_id,equipment_id,name,managed) DO UPDATE
 SET descriptor=excluded.descriptor, revision=explorer_rules.revision+1
 WHERE explorer_rules.descriptor IS DISTINCT FROM excluded.descriptor;
$$;
CREATE OR REPLACE FUNCTION explorer_model_released() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous_actor text := current_setting('yont_io.explorer_actor',true);
BEGIN
 PERFORM set_config('yont_io.explorer_actor',NEW.subject,true);
 PERFORM explorer_model_rule(NEW.site_id,NEW.equipment_id,m.method,NEW.model_id,NEW.changed_at)
 FROM condition_models m WHERE m.model_id=NEW.model_id;
 PERFORM set_config('yont_io.explorer_actor',coalesce(previous_actor,''),true);
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER explorer_model_catalog AFTER INSERT ON condition_releases
 FOR EACH ROW EXECUTE FUNCTION explorer_model_released();
SELECT explorer_model_rule(m.site_id,m.equipment_id,m.method,m.model_id,min(r.changed_at))
 FROM condition_models m JOIN condition_releases r USING(model_id) WHERE m.state='active'
 GROUP BY m.model_id,m.site_id,m.equipment_id,m.method;

CREATE OR REPLACE VIEW explorer_events AS
 SELECT a.*, r.id AS rule_id FROM alarms a JOIN explorer_rules r ON
   r.site_id=a.site_id AND r.equipment_id=a.equipment_id AND
   (CASE WHEN a.evidence ? 'explorer_rule_id' THEN r.id::text=a.evidence->>'explorer_rule_id'
         ELSE r.managed AND r.name=a.signal END);
CREATE INDEX IF NOT EXISTS explorer_lifecycle ON explorer_changes(record_id,changed_at DESC,seq DESC) WHERE delta<>0;
CREATE INDEX IF NOT EXISTS explorer_alarm_scope ON alarms(site_id,equipment_id,signal);

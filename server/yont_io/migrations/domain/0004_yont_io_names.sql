-- Refresh explorer audit functions on installations created before the current setting name.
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
CREATE OR REPLACE FUNCTION explorer_model_released() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE previous_actor text := current_setting('yont_io.explorer_actor',true);
BEGIN
 PERFORM set_config('yont_io.explorer_actor',NEW.subject,true);
 PERFORM explorer_model_rule(NEW.site_id,NEW.equipment_id,m.method,NEW.model_id,NEW.changed_at)
 FROM condition_models m WHERE m.model_id=NEW.model_id;
 PERFORM set_config('yont_io.explorer_actor',coalesce(previous_actor,''),true);
 RETURN NEW;
END $$;

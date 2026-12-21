CREATE TABLE IF NOT EXISTS sw_vector_1024 (
    doc_id uuid PRIMARY KEY REFERENCES sw_doc(id) ON DELETE CASCADE, revision integer NOT NULL,
    model_digest text NOT NULL, vector vector(1024) NOT NULL);
CREATE TABLE IF NOT EXISTS sw_vector_768 (
    doc_id uuid PRIMARY KEY REFERENCES sw_doc(id) ON DELETE CASCADE, revision integer NOT NULL,
    model_digest text NOT NULL, vector vector(768) NOT NULL);
CREATE INDEX IF NOT EXISTS sw_vector_1024_cosine ON sw_vector_1024 USING hnsw (vector vector_cosine_ops);
CREATE INDEX IF NOT EXISTS sw_vector_768_cosine ON sw_vector_768 USING hnsw (vector vector_cosine_ops);
ALTER TABLE sw_doc ENABLE ROW LEVEL SECURITY;
ALTER TABLE sw_doc FORCE ROW LEVEL SECURITY;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname=current_schema() AND tablename='sw_doc' AND policyname='yont_io_doc_scope') THEN
    CREATE POLICY yont_io_doc_scope ON sw_doc USING (
      site_id=current_setting('yont_io.site_id',true)
      AND (current_setting('yont_io.all_equipment',true)='true'
           OR equipment_id=ANY(string_to_array(current_setting('yont_io.equipment',true),',')))
      AND (cardinality(allowed_roles)=0 OR allowed_roles && string_to_array(current_setting('yont_io.roles',true),','))
    );
  END IF;
END $$;
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['sw_vector_1024','sw_vector_768'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname=current_schema() AND tablename=t AND policyname='yont_io_vector_scope') THEN
      EXECUTE format('CREATE POLICY yont_io_vector_scope ON %I USING (EXISTS (SELECT 1 FROM sw_doc d WHERE d.id=doc_id))', t);
    END IF;
  END LOOP;
END $$;

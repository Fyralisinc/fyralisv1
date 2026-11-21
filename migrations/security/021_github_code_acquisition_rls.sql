DO $rls$
DECLARE name text;
BEGIN
    FOREACH name IN ARRAY ARRAY['github_code_acquisitions','github_code_requests','github_code_files']
    LOOP
        EXECUTE format('ALTER TABLE retrieval.%I ENABLE ROW LEVEL SECURITY',name);
        IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='retrieval'
                       AND tablename=name AND policyname='fyralis_tenant_isolation') THEN
            EXECUTE format('CREATE POLICY fyralis_tenant_isolation ON retrieval.%I
                USING (tenant_id=NULLIF(current_setting(''fyralis.tenant_id'',true),''''))
                WITH CHECK (tenant_id=NULLIF(current_setting(''fyralis.tenant_id'',true),''''))',name);
        END IF;
    END LOOP;
END
$rls$;

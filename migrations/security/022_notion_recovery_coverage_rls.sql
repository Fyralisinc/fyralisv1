-- Fresh001 creates this exact policy; incremental deployments need the same forward gate.
DO $rls$
DECLARE name text;
BEGIN
    FOREACH name IN ARRAY ARRAY['notion_capture_staging','notion_resource_coverage_current']
    LOOP
        EXECUTE format('ALTER TABLE connector_runtime.%I ENABLE ROW LEVEL SECURITY',name);
        IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='connector_runtime'
                       AND tablename=name AND policyname='fyralis_tenant_isolation') THEN
            EXECUTE format('CREATE POLICY fyralis_tenant_isolation ON connector_runtime.%I
                USING (tenant_id=NULLIF(current_setting(''fyralis.tenant_id'',true),''''))
                WITH CHECK (tenant_id=NULLIF(current_setting(''fyralis.tenant_id'',true),''''))',name);
        END IF;
    END LOOP;
END
$rls$;

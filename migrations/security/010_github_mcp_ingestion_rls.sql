ALTER TABLE connector_runtime.github_mcp_observations ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.github_mcp_cycles ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.github_mcp_cycle_resources ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.github_source_identity_aliases ENABLE ROW LEVEL SECURITY;

DO $github_mcp_ingestion_rls$
DECLARE
    target record;
BEGIN
    FOR target IN
        SELECT * FROM (VALUES
            ('connector_runtime', 'github_mcp_observations'),
            ('connector_runtime', 'github_mcp_cycles'),
            ('connector_runtime', 'github_mcp_cycle_resources'),
            ('connector_runtime', 'github_source_identity_aliases')
        ) AS targets(schema_name, relation_name)
    LOOP
        IF NOT EXISTS (
            SELECT 1
            FROM pg_policy
            JOIN pg_class ON pg_class.oid = pg_policy.polrelid
            JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
            WHERE pg_namespace.nspname = target.schema_name
              AND pg_class.relname = target.relation_name
              AND pg_policy.polname = 'fyralis_tenant_isolation'
        ) THEN
            EXECUTE format(
                'CREATE POLICY fyralis_tenant_isolation ON %I.%I '
                'USING (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), '''')) '
                'WITH CHECK (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), ''''))',
                target.schema_name,
                target.relation_name
            );
        END IF;
    END LOOP;
END
$github_mcp_ingestion_rls$;

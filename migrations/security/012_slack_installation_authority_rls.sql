ALTER TABLE connector_runtime.slack_installation_authorities ENABLE ROW LEVEL SECURITY;

DO $slack_installation_authority_rls$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_policy
        JOIN pg_class ON pg_class.oid = pg_policy.polrelid
        JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
        WHERE pg_namespace.nspname = 'connector_runtime'
          AND pg_class.relname = 'slack_installation_authorities'
          AND pg_policy.polname = 'fyralis_tenant_isolation'
    ) THEN
        CREATE POLICY fyralis_tenant_isolation
            ON connector_runtime.slack_installation_authorities
            USING (tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), ''))
            WITH CHECK (tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), ''));
    END IF;
END
$slack_installation_authority_rls$;

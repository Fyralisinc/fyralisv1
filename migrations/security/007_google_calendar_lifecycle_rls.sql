ALTER TABLE connector_runtime.google_calendar_lifecycle_revisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.current_google_calendar_lifecycle ENABLE ROW LEVEL SECURITY;

DO $google_calendar_lifecycle_rls$
DECLARE
    relation_name text;
BEGIN
    FOREACH relation_name IN ARRAY ARRAY[
        'google_calendar_lifecycle_revisions',
        'current_google_calendar_lifecycle'
    ]
    LOOP
        IF NOT EXISTS (
            SELECT 1
            FROM pg_policy
            JOIN pg_class ON pg_class.oid = pg_policy.polrelid
            JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
            WHERE pg_namespace.nspname = 'connector_runtime'
              AND pg_class.relname = relation_name
              AND pg_policy.polname = 'fyralis_tenant_isolation'
        ) THEN
            EXECUTE format(
                'CREATE POLICY fyralis_tenant_isolation ON connector_runtime.%I '
                'USING (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), '''')) '
                'WITH CHECK (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), ''''))',
                relation_name
            );
        END IF;
    END LOOP;
END
$google_calendar_lifecycle_rls$;

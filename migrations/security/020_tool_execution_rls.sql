DO $tool_execution_rls$
DECLARE
    target record;
BEGIN
    FOR target IN
        SELECT relation.relname AS table_name
        FROM pg_class AS relation
        JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
        JOIN pg_attribute AS attribute
          ON attribute.attrelid = relation.oid
         AND attribute.attname = 'tenant_id'
         AND NOT attribute.attisdropped
        WHERE namespace.nspname = 'tool_execution'
          AND relation.relkind = 'r'
        ORDER BY relation.relname
    LOOP
        EXECUTE format(
            'ALTER TABLE tool_execution.%I ENABLE ROW LEVEL SECURITY',
            target.table_name
        );
        IF NOT EXISTS (
            SELECT 1
            FROM pg_policy
            JOIN pg_class ON pg_class.oid = pg_policy.polrelid
            JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
            WHERE pg_namespace.nspname = 'tool_execution'
              AND pg_class.relname = target.table_name
              AND pg_policy.polname = 'fyralis_tenant_isolation'
        ) THEN
            EXECUTE format(
                'CREATE POLICY fyralis_tenant_isolation ON tool_execution.%I '
                'USING (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), '''')) '
                'WITH CHECK (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), ''''))',
                target.table_name
            );
        END IF;
    END LOOP;
END
$tool_execution_rls$;

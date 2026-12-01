DO $tenant_rls$
DECLARE
    target record;
BEGIN
    FOR target IN
        SELECT namespace.nspname AS schema_name, relation.relname AS table_name
        FROM pg_class AS relation
        JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
        JOIN pg_attribute AS attribute
          ON attribute.attrelid = relation.oid
         AND attribute.attname = 'tenant_id'
         AND NOT attribute.attisdropped
        WHERE namespace.nspname IN (
            'connector_runtime', 'evidence', 'ingestion', 'memory', 'objects',
            'retrieval', 'semantic_runs', 'workflow_assimilation',
            'workflow_reconciliation'
        )
          AND relation.relkind = 'r'
        ORDER BY namespace.nspname, relation.relname
    LOOP
        EXECUTE format(
            'ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',
            target.schema_name,
            target.table_name
        );
        EXECUTE format(
            'CREATE POLICY fyralis_tenant_isolation ON %I.%I '
            'USING (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), '''')) '
            'WITH CHECK (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), ''''))',
            target.schema_name,
            target.table_name
        );
    END LOOP;
END
$tenant_rls$;

COMMENT ON POLICY fyralis_tenant_isolation ON evidence.items IS
    'Runtime query-bug containment; tenant context must be bound on every process-role session';

ALTER TABLE connector_runtime.grafana_webhook_replay_claims ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.grafana_telemetry_custody ENABLE ROW LEVEL SECURITY;

DO $grafana_runtime_durability_rls$
DECLARE
    relation_name text;
BEGIN
    FOREACH relation_name IN ARRAY ARRAY[
        'grafana_webhook_replay_claims',
        'grafana_telemetry_custody'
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
$grafana_runtime_durability_rls$;

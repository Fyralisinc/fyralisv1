-- These relations can be added after an older installation already recorded the
-- generic tenant-policy migration. Converge that upgrade with a fresh bundle;
-- retain WhatsApp's source-specific FORCE RLS and policies unchanged.
DO $migration$
DECLARE target regclass;
BEGIN
    FOREACH target IN ARRAY ARRAY[
        'connector_runtime.whatsapp_gateway_repair_requests'::regclass,
        'connector_runtime.whatsapp_intake_reviews'::regclass,
        'workflow_assimilation.learning_pending_receipts'::regclass
    ] LOOP
        EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', target);
        EXECUTE format('DROP POLICY IF EXISTS fyralis_tenant_isolation ON %s', target);
        EXECUTE format(
            'CREATE POLICY fyralis_tenant_isolation ON %s '
            'USING (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), '''')) '
            'WITH CHECK (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), ''''))',
            target
        );
    END LOOP;
END
$migration$;

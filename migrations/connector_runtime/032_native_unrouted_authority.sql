-- Unrouted historical custody and append-before-handoff recovery have no grounding
-- work row. They must not be mistaken for a non-managed source by current reads.
DO $migration$
DECLARE
    definition text;
    old_guard text := 'IF NOT FOUND OR work.source_type <> ''github'' THEN RETURN true; END IF;';
    new_guard text := $guard$
    IF NOT FOUND THEN
        RETURN NOT EXISTS (
            SELECT 1 FROM evidence.items item
            JOIN evidence.source_descriptors descriptor
              ON descriptor.tenant_id=item.tenant_id
             AND descriptor.source_instance_id=item.source_instance_id
             AND descriptor.descriptor_version=item.source_descriptor_version
            JOIN connector_runtime.ingestion_installations native
              ON native.tenant_id=item.tenant_id
             AND native.source_instance_id=item.source_instance_id
            JOIN connector_runtime.source_connection_snapshots managed
              ON managed.tenant_id=native.tenant_id
             AND managed.connector_installation_id=native.connector_installation_id
            WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
              AND descriptor.source_type='github' AND native.source_type='github'
        );
    END IF;
    IF work.source_type <> 'github' THEN RETURN true; END IF;
    $guard$;
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure
    ) INTO definition;
    IF position(old_guard IN definition) = 0 THEN
        RAISE EXCEPTION 'native authority work guard differs from the approved 030 contract';
    END IF;
    EXECUTE replace(definition, old_guard, new_guard);
END
$migration$;

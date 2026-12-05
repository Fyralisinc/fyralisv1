-- Extend the same INVOKER current-read/claim guard for fabricated ERP qualification.
-- Every prior provider/document branch remains byte-for-byte after this early branch.
DO $migration$
DECLARE
    definition text;
    marker text := E'BEGIN\n';
    replacement text := $body$BEGIN
    -- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_BEGIN
    IF EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN evidence.source_descriptors descriptor
          ON descriptor.tenant_id=item.tenant_id AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
          AND descriptor.source_type='erp_synthetic'
    ) THEN
        SELECT w.*, item.source_item_key INTO work
        FROM ingestion.grounding_readiness_work w
        JOIN evidence.items item USING (tenant_id,evidence_id)
        WHERE w.tenant_id=requested_tenant AND w.evidence_id=requested_evidence LIMIT 1;
        -- Pending, historical/unrouted and append-before-handoff custody never grants ordinary release.
        IF NOT FOUND THEN RETURN false; END IF;
        SELECT * INTO auth FROM evidence.evidence_authorization_heads
        WHERE tenant_id=requested_tenant AND evidence_id=requested_evidence;
        IF NOT FOUND OR NOT auth.authorized THEN RETURN false; END IF;
        SELECT * INTO runtime FROM connector_runtime.ingestion_installations
        WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
          AND connector_installation_id=work.connector_installation_id AND source_type='erp_synthetic';
        IF NOT FOUND OR NOT runtime.enabled OR runtime.paused
           OR auth.authority_snapshot->>'synthetic_authority_digest' IS DISTINCT FROM runtime.authority_digest
        THEN RETURN false; END IF;
        IF work.primary_object_claim->>'reference_namespace' IS DISTINCT FROM 'erp_synthetic.resource.identity.v1'
           OR work.primary_object_claim->>'reference_value' IS DISTINCT FROM
              requested_tenant || '/' || split_part(work.source_item_key,'/',2)
        THEN RETURN false; END IF;
        IF NOT EXISTS (
            SELECT 1 FROM connector_runtime.ingestion_resources resource
            WHERE resource.tenant_id=runtime.tenant_id AND resource.source_instance_id=runtime.source_instance_id
              AND resource.connector_installation_id=runtime.connector_installation_id
              AND resource.installation_generation=runtime.installation_generation AND resource.enabled
              AND resource.resource_id IN (split_part(work.source_item_key,'/',2),
                  split_part(work.source_item_key,'/',2)||':live',split_part(work.source_item_key,'/',2)||':backfill')
        ) THEN RETURN false; END IF;
        IF NOT EXISTS (
            SELECT 1 FROM evidence.source_items source
            WHERE source.tenant_id=requested_tenant AND source.source_instance_id=work.source_instance_id
              AND source.source_item_key=work.source_item_key AND source.current_head_evidence_id=requested_evidence
        ) THEN RETURN false; END IF;
        IF NOT EXISTS (
            SELECT 1 FROM ingestion.normalized_delivery_receipts receipt
            WHERE receipt.tenant_id=requested_tenant AND receipt.evidence_id=requested_evidence
              AND receipt.grounding_work_id=work.grounding_work_id
              AND receipt.outcome='EVIDENCE_STORED_PENDING_GROUNDING'
              AND receipt.validated_authority @> jsonb_build_object(
                'tenant_id',requested_tenant,'source_instance_id',work.source_instance_id,
                'connector_installation_id',work.connector_installation_id,
                'installation_generation',runtime.installation_generation,
                'source_type','erp_synthetic','authority_digest',runtime.authority_digest)
        ) THEN RETURN false; END IF;
        SELECT * INTO installation FROM ingestion.installation_authorization_heads
        WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id;
        IF NOT FOUND OR NOT installation.active
           OR installation.installation_generation<>runtime.installation_generation
           OR installation.connector_installation_id<>work.connector_installation_id
           OR installation.authority_version IS DISTINCT FROM
              (auth.authority_snapshot->>'installation_version')::bigint
        THEN RETURN false; END IF;
        SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads
        WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
          AND reference_namespace=work.primary_object_claim->>'reference_namespace'
          AND reference_value=work.primary_object_claim->>'reference_value';
        IF NOT FOUND OR primary_head.lifecycle_state<>'active'
           OR primary_head.authority_version IS DISTINCT FROM
              (auth.authority_snapshot->>'primary_lifecycle_version')::bigint
        THEN RETURN false; END IF;
        SELECT * INTO item_head FROM ingestion.item_lifecycle_heads
        WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
          AND source_item_key=work.source_item_key;
        IF NOT FOUND OR item_head.lifecycle_state<>'active'
           OR item_head.authority_version IS DISTINCT FROM
              (auth.authority_snapshot->>'item_lifecycle_version')::bigint
        THEN RETURN false; END IF;
        scope_index := 0;
        FOR scope_identity IN SELECT * FROM (VALUES
            ('installation','connector.installation.id',work.connector_installation_id),
            ('primary',work.primary_object_claim->>'reference_namespace',work.primary_object_claim->>'reference_value'),
            ('item','source.item.key',work.source_item_key)
        ) AS scopes(kind,namespace,value) LOOP
            SELECT * INTO scope_head FROM ingestion.scope_authorization_heads
            WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
              AND scope_kind=scope_identity.kind AND reference_namespace=scope_identity.namespace
              AND reference_value=scope_identity.value;
            scope_version := (auth.authority_snapshot->'scope_versions'->>scope_index)::bigint;
            IF NOT FOUND OR scope_head.access_state<>'allowed'
               OR scope_head.authority_version IS DISTINCT FROM scope_version
            THEN RETURN false; END IF;
            scope_index := scope_index+1;
        END LOOP;
        RETURN true;
    END IF;
    -- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_END
$body$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure)
      INTO definition;
    IF position('ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_BEGIN' IN definition)>0 THEN RETURN; END IF;
    IF (SELECT prosecdef FROM pg_proc WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure)
       OR (length(definition)-length(replace(definition,marker,'')))/length(marker)<>1
    THEN RAISE EXCEPTION 'synthetic guard requires the existing INVOKER native authority contract'; END IF;
    EXECUTE replace(definition,marker,replacement);
END
$migration$;

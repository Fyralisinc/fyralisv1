-- A stopped projector must not leave managed GitHub reads/admission authorized.
-- Legacy component/trial sources without a managed lifecycle keep their existing contract.
CREATE FUNCTION evidence.current_native_source_authority_valid(
    requested_tenant text, requested_evidence text
) RETURNS boolean LANGUAGE plpgsql STABLE AS $$
DECLARE
    work record;
    auth record;
    runtime record;
    lifecycle record;
    installation record;
    primary_head record;
    item_head record;
    scope_head record;
    scope_version bigint;
    scope_index integer := 0;
    scope_identity record;
BEGIN
    SELECT w.*, e.source_item_key, d.source_type INTO work
    FROM ingestion.grounding_readiness_work w
    JOIN evidence.items e USING (tenant_id, evidence_id)
    JOIN evidence.source_descriptors d
      ON d.tenant_id=e.tenant_id AND d.source_instance_id=e.source_instance_id
     AND d.descriptor_version=e.source_descriptor_version
    WHERE w.tenant_id=requested_tenant AND w.evidence_id=requested_evidence LIMIT 1;
    IF NOT FOUND OR work.source_type <> 'github' THEN RETURN true; END IF;

    SELECT * INTO auth FROM evidence.evidence_authorization_heads
    WHERE tenant_id=requested_tenant AND evidence_id=requested_evidence;
    SELECT * INTO lifecycle FROM connector_runtime.source_connection_snapshots
    WHERE tenant_id=requested_tenant AND connector_installation_id=work.connector_installation_id
    ORDER BY installation_generation DESC LIMIT 1;
    IF NOT FOUND AND NOT COALESCE(auth.authority_snapshot ? 'managed_source', false)
    THEN RETURN true; END IF;
    IF NOT COALESCE(auth.authorized, false) OR lifecycle.snapshot IS NULL
       OR lifecycle.snapshot->>'state' NOT IN ('active', 'healthy')
    THEN RETURN false; END IF;
    SELECT * INTO runtime FROM connector_runtime.ingestion_installations
    WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
      AND connector_installation_id=work.connector_installation_id;
    IF NOT FOUND OR NOT runtime.enabled OR runtime.paused
       OR runtime.installation_generation <> lifecycle.installation_generation
       OR (auth.authority_snapshot->'managed_source'->>'generation')::bigint
            IS DISTINCT FROM runtime.installation_generation
       OR auth.authority_snapshot->'managed_source'->>'authority_digest'
            IS DISTINCT FROM runtime.authority_digest
    THEN RETURN false; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM evidence.source_items source
        WHERE source.tenant_id=requested_tenant AND source.source_instance_id=work.source_instance_id
          AND source.source_item_key=work.source_item_key
          AND source.current_head_evidence_id=requested_evidence
    ) THEN RETURN false; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM ingestion.normalized_delivery_receipts receipt
        WHERE receipt.tenant_id=requested_tenant AND receipt.evidence_id=requested_evidence
          AND receipt.grounding_work_id=work.grounding_work_id
          AND receipt.outcome='EVIDENCE_STORED_PENDING_GROUNDING'
          AND receipt.validated_authority @> jsonb_build_object(
              'tenant_id', requested_tenant, 'source_instance_id', work.source_instance_id,
              'connector_installation_id', work.connector_installation_id,
              'installation_generation', runtime.installation_generation, 'source_type', 'github')
    ) THEN RETURN false; END IF;
    SELECT * INTO installation FROM ingestion.installation_authorization_heads
    WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id;
    IF NOT FOUND OR NOT installation.active
       OR installation.installation_generation <> runtime.installation_generation
       OR installation.connector_installation_id <> work.connector_installation_id
       OR installation.authority_version IS DISTINCT FROM
          (auth.authority_snapshot->>'installation_version')::bigint
    THEN RETURN false; END IF;
    SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads
    WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
      AND reference_namespace=work.primary_object_claim->>'reference_namespace'
      AND reference_value=work.primary_object_claim->>'reference_value';
    IF NOT FOUND OR primary_head.lifecycle_state <> 'active'
       OR primary_head.authority_version IS DISTINCT FROM
          (auth.authority_snapshot->>'primary_lifecycle_version')::bigint
    THEN RETURN false; END IF;
    SELECT * INTO item_head FROM ingestion.item_lifecycle_heads
    WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
      AND source_item_key=work.source_item_key;
    IF NOT FOUND OR item_head.lifecycle_state <> 'active'
       OR item_head.authority_version IS DISTINCT FROM
          (auth.authority_snapshot->>'item_lifecycle_version')::bigint
    THEN RETURN false; END IF;
    FOR scope_identity IN SELECT * FROM (VALUES
        ('installation', 'connector.installation.id', work.connector_installation_id),
        ('primary', work.primary_object_claim->>'reference_namespace',
                    work.primary_object_claim->>'reference_value'),
        ('item', 'source.item.key', work.source_item_key)
    ) AS scopes(kind, namespace, value) LOOP
        SELECT * INTO scope_head FROM ingestion.scope_authorization_heads
        WHERE tenant_id=requested_tenant AND source_instance_id=work.source_instance_id
          AND scope_kind=scope_identity.kind AND reference_namespace=scope_identity.namespace
          AND reference_value=scope_identity.value;
        scope_version := (auth.authority_snapshot->'scope_versions'->>scope_index)::bigint;
        IF NOT FOUND OR scope_head.access_state <> 'allowed'
           OR scope_head.authority_version IS DISTINCT FROM scope_version
        THEN RETURN false; END IF;
        scope_index := scope_index + 1;
    END LOOP;
    RETURN true;
END
$$;

CREATE OR REPLACE FUNCTION evidence.document_evidence_visible_at(
    requested_tenant text, requested_evidence text,
    requested_principal text, requested_groups text[],
    requested_catalog_version bigint, requested_entitlement_version bigint
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.document_evidence_arrival_visible_at(
        requested_tenant, requested_evidence, requested_principal, requested_groups,
        requested_catalog_version, requested_entitlement_version
    ) AND COALESCE((
        SELECT head.authorized AND head.required_compartments <@ requested_groups
        FROM evidence.evidence_authorization_heads head
        WHERE head.tenant_id=requested_tenant AND head.evidence_id=requested_evidence
    ), true)
    AND evidence.current_native_source_authority_valid(requested_tenant, requested_evidence)
$$;

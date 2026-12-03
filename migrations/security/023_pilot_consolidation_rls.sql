-- Different pilot histories ran the original inventory-based RLS migrations
-- before different tables existed. Reconcile their tenant boundaries explicitly.
DO $pilot_rls$
DECLARE
    target regclass;
BEGIN
    FOREACH target IN ARRAY ARRAY[
        'connector_runtime.fireflies_transcript_custody'::regclass,
        'connector_runtime.miro_capture_checkpoints'::regclass,
        'connector_runtime.miro_runtime_checkpoints'::regclass,
        'connector_runtime.source_credential_versions'::regclass,
        'connector_runtime.source_oauth_authorization_states'::regclass,
        'connector_runtime.whatsapp_gateway_messages'::regclass,
        'objects.native_identity_support'::regclass,
        'product_private.ask_thread_turns'::regclass,
        'product_private.ask_threads'::regclass,
        'product_private.goal_writing'::regclass,
        'semantic_runs.canonical_read_versions'::regclass,
        'semantic_runs.frozen_run_blocks'::regclass,
        'semantic_runs.human_request_events'::regclass,
        'semantic_runs.human_requests'::regclass,
        'semantic_runs.media_uploads'::regclass,
        'tool_execution.goal_pursuit_events'::regclass,
        'tool_execution.goal_pursuits'::regclass
    ] LOOP
        EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', target);
        IF NOT EXISTS (
            SELECT FROM pg_policy WHERE polrelid = target AND polname = 'fyralis_tenant_isolation'
        ) THEN
            EXECUTE format(
                'CREATE POLICY fyralis_tenant_isolation ON %s '
                'USING (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), '''')) '
                'WITH CHECK (tenant_id = NULLIF(current_setting(''fyralis.tenant_id'', true), ''''))',
                target
            );
        END IF;
    END LOOP;

    -- These tables already install their own tenant policy in their immutable SQL.
    FOREACH target IN ARRAY ARRAY[
        'connector_runtime.figma_folder_inventory_heads'::regclass,
        'connector_runtime.whatsapp_gateway_ack_deliveries'::regclass,
        'connector_runtime.whatsapp_gateway_edge_inbox'::regclass,
        'connector_runtime.whatsapp_gateway_legacy_acknowledgements'::regclass,
        'connector_runtime.whatsapp_gateway_sent_provider_ids'::regclass,
        'connector_runtime.whatsapp_gateway_sessions'::regclass,
        'connector_runtime.whatsapp_media_allowance_grants'::regclass,
        'connector_runtime.whatsapp_media_allowances'::regclass,
        'connector_runtime.whatsapp_media_jobs'::regclass,
        'connector_runtime.whatsapp_product_questions'::regclass
    ] LOOP
        EXECUTE format('DROP POLICY IF EXISTS fyralis_tenant_isolation ON %s', target);
    END LOOP;
END
$pilot_rls$;

-- When manufacturing shipped first, connector 036 later replaced the public
-- media wrapper. Re-establish the connector's current authority check under
-- the helper name and always apply the media gate to its result.
CREATE OR REPLACE FUNCTION evidence.document_evidence_visible_before_media_at(
    requested_tenant text, requested_evidence text,
    requested_principal text, requested_groups text[],
    requested_catalog_version bigint, requested_entitlement_version bigint
) RETURNS boolean LANGUAGE plpgsql STABLE AS $$
DECLARE permitted boolean;
BEGIN
    SELECT evidence.document_evidence_arrival_visible_at(
        requested_tenant,requested_evidence,requested_principal,requested_groups,
        requested_catalog_version,requested_entitlement_version
    ) AND COALESCE((SELECT head.authorized AND head.required_compartments <@ requested_groups
                   FROM evidence.evidence_authorization_heads head
                   WHERE head.tenant_id=requested_tenant AND head.evidence_id=requested_evidence),true)
      AND evidence.current_native_source_authority_valid(requested_tenant,requested_evidence)
      INTO permitted;
    IF permitted IS DISTINCT FROM true THEN RETURN false; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN evidence.source_descriptors descriptor ON descriptor.tenant_id=item.tenant_id
         AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
          AND descriptor.source_type='notion'
    ) THEN RETURN true; END IF;
    IF EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN connector_runtime.ingestion_installations native ON native.tenant_id=item.tenant_id
         AND native.source_instance_id=item.source_instance_id AND native.source_type='notion'
        JOIN connector_runtime.notion_installation_authorities authority ON authority.tenant_id=native.tenant_id
         AND authority.source_instance_id=native.source_instance_id AND authority.connector_installation_id=native.connector_installation_id
         AND authority.installation_generation=native.installation_generation AND authority.authority_kind='resources'
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
    ) THEN
        RETURN NOT EXISTS (
            SELECT 1 FROM evidence.document_revision_sections section
            JOIN evidence.document_heads head ON head.tenant_id=section.tenant_id
             AND head.source_instance_id=section.source_instance_id AND head.document_key=section.document_key
             AND head.current_revision_key=section.revision_key
            JOIN evidence.document_revision_attributes page_reference ON page_reference.tenant_id=head.tenant_id
             AND page_reference.source_instance_id=head.source_instance_id AND page_reference.document_key=head.document_key
             AND page_reference.revision_key=head.current_revision_key AND page_reference.attribute_key='source_primary_reference_value'
            LEFT JOIN evidence.document_revision_attributes row_source ON row_source.tenant_id=head.tenant_id
             AND row_source.source_instance_id=head.source_instance_id AND row_source.document_key=head.document_key
             AND row_source.revision_key=head.current_revision_key AND row_source.attribute_key='notion_data_source_id'
            JOIN connector_runtime.ingestion_installations native ON native.tenant_id=head.tenant_id
             AND native.source_instance_id=head.source_instance_id AND native.source_type='notion'
            JOIN connector_runtime.notion_installation_authorities authority ON authority.tenant_id=native.tenant_id
             AND authority.source_instance_id=native.source_instance_id AND authority.connector_installation_id=native.connector_installation_id
             AND authority.installation_generation=native.installation_generation AND authority.authority_kind='resources'
            CROSS JOIN LATERAL (
                SELECT page->'access' AS access FROM jsonb_array_elements(authority.authority_payload->'selected_pages') page
                  WHERE row_source.attribute_value IS NULL AND page->>'page_id'=page_reference.attribute_value
                UNION ALL
                SELECT resource->'access' AS access FROM jsonb_array_elements(authority.authority_payload->'selected_data_sources') resource
                  WHERE row_source.attribute_value=resource->>'data_source_id'
            ) selected
            WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
              AND NOT (ARRAY(SELECT value FROM jsonb_array_elements_text(selected.access->'required_compartments') value) <@ requested_groups)
        );
    END IF;
    RETURN NOT EXISTS (
          SELECT 1 FROM evidence.document_revision_sections section
          JOIN evidence.document_heads head ON head.tenant_id=section.tenant_id
           AND head.source_instance_id=section.source_instance_id AND head.document_key=section.document_key
           AND head.current_revision_key=section.revision_key
          JOIN evidence.document_entitlement_heads current_entitlement ON current_entitlement.tenant_id=head.tenant_id
           AND current_entitlement.source_instance_id=head.source_instance_id AND current_entitlement.document_key=head.document_key
          JOIN evidence.document_entitlement_transitions entitlement ON entitlement.tenant_id=current_entitlement.tenant_id
           AND entitlement.source_instance_id=current_entitlement.source_instance_id AND entitlement.document_key=current_entitlement.document_key
           AND entitlement.entitlement_version=current_entitlement.entitlement_version
          JOIN connector_runtime.notion_single_operator_authorizations assignment
            ON assignment.tenant_id=head.tenant_id AND assignment.source_instance_id=head.source_instance_id
           AND assignment.principal_id='notion-ingestion' AND assignment.authority_kind='pages'
           AND head.document_key='notion:page:' || assignment.resource_id
           AND entitlement.source_acl_version='notion-ingestion-service-v1:' || assignment.installation_generation::text || ':' || assignment.policy_version::text || ':' || assignment.authorization_digest
          JOIN connector_runtime.notion_installation_authorities authority ON authority.tenant_id=assignment.tenant_id
           AND authority.source_instance_id=assignment.source_instance_id AND authority.connector_installation_id=assignment.connector_installation_id
           AND authority.installation_generation=assignment.installation_generation
          CROSS JOIN LATERAL jsonb_array_elements(authority.authority_payload->'selected_pages') page
          WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
            AND page->>'page_id'=assignment.resource_id
            AND NOT (ARRAY(SELECT value FROM jsonb_array_elements_text(page->'access'->'required_compartments') value) <@ requested_groups)
      );
END
$$;

CREATE OR REPLACE FUNCTION evidence.document_evidence_visible_at(requested_tenant text,requested_evidence text,requested_principal text,requested_groups text[],requested_catalog_version bigint,requested_entitlement_version bigint)
RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT evidence.document_evidence_visible_before_media_at(requested_tenant,requested_evidence,requested_principal,requested_groups,requested_catalog_version,requested_entitlement_version)
 AND evidence.media_source_visible(requested_tenant,requested_evidence,requested_groups)
$$;

-- Already-authorized canonical writes maintain their marker in the same transaction.
-- Reserve trigger attachment for its owner; process roles receive no marker write grant.
ALTER FUNCTION semantic_runs.bump_canonical_read_version()
    SECURITY DEFINER SET search_path TO pg_catalog, pg_temp;
REVOKE ALL ON FUNCTION semantic_runs.bump_canonical_read_version() FROM PUBLIC;

-- A global-domain mutation invalidates every bound tenant's prepared read stamp.
CREATE POLICY canonical_global_marker_read ON semantic_runs.canonical_read_versions FOR SELECT
    USING (tenant_id = '' AND NULLIF(current_setting('fyralis.tenant_id', true), '') IS NOT NULL);

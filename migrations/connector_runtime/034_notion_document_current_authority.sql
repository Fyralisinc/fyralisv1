-- Managed Notion documents use their canonical document/entitlement owner, not Evidence grounding.
-- The existing current-use function guards reads and downstream admission even if a projector stops.
DO $migration$
DECLARE
    definition text;
    marker text := E'BEGIN\n    SELECT w.*, e.source_item_key, d.source_type INTO work';
    replacement text := $body$BEGIN
    IF EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN evidence.source_descriptors descriptor
          ON descriptor.tenant_id=item.tenant_id AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        JOIN connector_runtime.ingestion_installations native
          ON native.tenant_id=item.tenant_id AND native.source_instance_id=item.source_instance_id
         AND native.source_type='notion'
        JOIN connector_runtime.source_connection_snapshots managed
          ON managed.tenant_id=native.tenant_id AND managed.connector_installation_id=native.connector_installation_id
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
          AND descriptor.source_type='notion'
    ) THEN
        RETURN 1 = (
            SELECT count(*) FROM evidence.document_revision_sections section
            JOIN evidence.document_heads head
              ON head.tenant_id=section.tenant_id AND head.source_instance_id=section.source_instance_id
             AND head.document_key=section.document_key AND head.current_revision_key=section.revision_key
            JOIN evidence.document_entitlement_heads entitlement_head
              ON entitlement_head.tenant_id=head.tenant_id AND entitlement_head.source_instance_id=head.source_instance_id
             AND entitlement_head.document_key=head.document_key
            JOIN evidence.document_entitlement_transitions entitlement
              ON entitlement.tenant_id=entitlement_head.tenant_id
             AND entitlement.source_instance_id=entitlement_head.source_instance_id
             AND entitlement.document_key=entitlement_head.document_key
             AND entitlement.entitlement_version=entitlement_head.entitlement_version
            JOIN connector_runtime.notion_single_operator_authorizations assignment
              ON assignment.tenant_id=head.tenant_id AND assignment.source_instance_id=head.source_instance_id
             AND assignment.authority_kind='pages' AND assignment.principal_id='notion-ingestion'
             AND head.document_key='notion:page:' || assignment.resource_id
            JOIN connector_runtime.ingestion_installations native
              ON native.tenant_id=assignment.tenant_id AND native.source_instance_id=assignment.source_instance_id
             AND native.connector_installation_id=assignment.connector_installation_id
             AND native.installation_generation=assignment.installation_generation
             AND native.source_type='notion' AND native.enabled AND NOT native.paused
            JOIN connector_runtime.notion_installation_authorities authority
              ON authority.tenant_id=native.tenant_id AND authority.source_instance_id=native.source_instance_id
             AND authority.connector_installation_id=native.connector_installation_id
             AND authority.installation_generation=native.installation_generation
             AND authority.authority_kind='pages' AND authority.authority_digest=native.authority_digest
            JOIN LATERAL (
                SELECT installation_generation,snapshot FROM connector_runtime.source_connection_snapshots latest
                WHERE latest.tenant_id=native.tenant_id AND latest.connector_installation_id=native.connector_installation_id
                ORDER BY installation_generation DESC LIMIT 1
            ) managed_lifecycle ON managed_lifecycle.installation_generation=native.installation_generation
            WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
              AND head.is_active AND entitlement_head.is_active
              AND managed_lifecycle.snapshot->>'state' IN ('active','healthy')
              AND managed_lifecycle.snapshot->>'authority_reference'=authority.authority_payload->>'workspace_id'
              AND ARRAY(SELECT value FROM jsonb_array_elements_text(managed_lifecycle.snapshot->'selected_scope_ids') value ORDER BY value)
                  = ARRAY(SELECT page->>'page_id' FROM jsonb_array_elements(authority.authority_payload->'selected_pages') page ORDER BY page->>'page_id')
              AND EXISTS (SELECT 1 FROM jsonb_array_elements(authority.authority_payload->'selected_pages') page WHERE page->>'page_id'=assignment.resource_id)
              AND entitlement.source_acl_version='notion-ingestion-service-v1:' || assignment.installation_generation::text || ':' || assignment.policy_version::text || ':' || assignment.authorization_digest
              AND NOT EXISTS (
                  SELECT 1 FROM evidence.document_revision_sections sibling
                  WHERE sibling.tenant_id=head.tenant_id AND sibling.source_instance_id=head.source_instance_id
                    AND sibling.document_key=head.document_key AND sibling.revision_key=head.current_revision_key
                    AND NOT EXISTS (
                        SELECT 1 FROM objects.current_evidence_bindings binding
                        JOIN objects.evidence_binding_decisions decision
                          ON decision.tenant_id=binding.tenant_id AND decision.binding_id=binding.binding_id
                         AND decision.resolution_kind='resolved'
                        JOIN objects.evidence_binding_objects target
                          ON target.tenant_id=binding.tenant_id AND target.binding_id=binding.binding_id
                        JOIN objects.objects object ON object.tenant_id=target.tenant_id AND object.object_id=target.object_id
                         AND object.object_kind='document'
                        JOIN objects.object_source_refs reference ON reference.tenant_id=object.tenant_id AND reference.object_id=object.object_id
                         AND reference.source_instance_id=head.source_instance_id
                         AND reference.reference_namespace='notion.page.id' AND reference.reference_value=assignment.resource_id
                        WHERE binding.tenant_id=sibling.tenant_id AND binding.evidence_id=sibling.evidence_id
                          AND 1=(SELECT count(*) FROM objects.evidence_binding_objects exact_target
                                 WHERE exact_target.tenant_id=binding.tenant_id AND exact_target.binding_id=binding.binding_id)
                    )
              )
        );
    END IF;
    SELECT w.*, e.source_item_key, d.source_type INTO work$body$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure) INTO definition;
    IF position(marker IN definition)=0 THEN
        RAISE EXCEPTION 'native authority entry differs from approved 030-033 contract';
    END IF;
    EXECUTE replace(definition,marker,replacement);
END
$migration$;

-- Current reviewed classifications constrain reads independently of immutable historical labels.
CREATE OR REPLACE FUNCTION evidence.document_evidence_visible_at(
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

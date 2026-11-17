-- One immutable V2 parent grant; legacy V1 contracts remain immutable and readable.
ALTER TABLE connector_runtime.notion_installation_authorities
    DROP CONSTRAINT notion_installation_authorities_authority_kind_check;
ALTER TABLE connector_runtime.notion_installation_authorities
    ADD CONSTRAINT notion_installation_authorities_authority_kind_check
    CHECK (authority_kind IN ('pages','data_sources','resources'));

DO $migration$
DECLARE
    definition text;
    marker text := E'BEGIN\n    IF EXISTS (';
    replacement text := $body$BEGIN
    IF EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN evidence.source_descriptors descriptor
          ON descriptor.tenant_id=item.tenant_id AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        JOIN connector_runtime.ingestion_installations native
          ON native.tenant_id=item.tenant_id AND native.source_instance_id=item.source_instance_id
         AND native.source_type='notion'
        JOIN connector_runtime.notion_installation_authorities parent
          ON parent.tenant_id=native.tenant_id AND parent.source_instance_id=native.source_instance_id
         AND parent.connector_installation_id=native.connector_installation_id
         AND parent.installation_generation=native.installation_generation AND parent.authority_kind='resources'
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
            JOIN evidence.document_revision_attributes page_reference
              ON page_reference.tenant_id=head.tenant_id AND page_reference.source_instance_id=head.source_instance_id
             AND page_reference.document_key=head.document_key AND page_reference.revision_key=head.current_revision_key
             AND page_reference.attribute_key='source_primary_reference_value'
            LEFT JOIN evidence.document_revision_attributes row_source
              ON row_source.tenant_id=head.tenant_id AND row_source.source_instance_id=head.source_instance_id
             AND row_source.document_key=head.document_key AND row_source.revision_key=head.current_revision_key
             AND row_source.attribute_key='notion_data_source_id'
            JOIN connector_runtime.notion_single_operator_authorizations assignment
              ON assignment.tenant_id=head.tenant_id AND assignment.source_instance_id=head.source_instance_id
             AND assignment.authority_kind=CASE WHEN row_source.attribute_value IS NULL THEN 'pages' ELSE 'data_sources' END
             AND assignment.principal_id='notion-ingestion'
             AND assignment.resource_id=COALESCE(row_source.attribute_value,page_reference.attribute_value)
             AND head.document_key=CASE WHEN row_source.attribute_value IS NULL
                 THEN 'notion:page:' || page_reference.attribute_value
                 ELSE 'notion:data_source:' || row_source.attribute_value || ':page:' || page_reference.attribute_value END
            JOIN connector_runtime.ingestion_installations native
              ON native.tenant_id=assignment.tenant_id AND native.source_instance_id=assignment.source_instance_id
             AND native.connector_installation_id=assignment.connector_installation_id
             AND native.installation_generation=assignment.installation_generation
             AND native.source_type='notion' AND native.enabled AND NOT native.paused
            JOIN connector_runtime.notion_installation_authorities authority
              ON authority.tenant_id=native.tenant_id AND authority.source_instance_id=native.source_instance_id
             AND authority.connector_installation_id=native.connector_installation_id
             AND authority.installation_generation=native.installation_generation
             AND authority.authority_kind='resources' AND authority.authority_digest=native.authority_digest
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
                  = ARRAY(SELECT scope FROM (
                      SELECT 'page:' || (page->>'page_id') AS scope FROM jsonb_array_elements(authority.authority_payload->'selected_pages') page
                      UNION ALL
                      SELECT 'data_source:' || (resource->>'data_source_id') AS scope FROM jsonb_array_elements(authority.authority_payload->'selected_data_sources') resource
                    ) selected ORDER BY scope)
              AND authority.authority_payload->>'schema_version'='notion-managed-authority-v2'
              AND authority.authority_payload->>'enabled'='true'
              AND CASE WHEN row_source.attribute_value IS NULL THEN
                  EXISTS (SELECT 1 FROM jsonb_array_elements(authority.authority_payload->'selected_pages') page WHERE page->>'page_id'=assignment.resource_id)
                ELSE EXISTS (SELECT 1 FROM jsonb_array_elements(authority.authority_payload->'selected_data_sources') resource WHERE resource->>'data_source_id'=assignment.resource_id)
                  AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(authority.authority_payload->'selected_pages') page WHERE page->>'page_id'=page_reference.attribute_value)
                END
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
                         AND reference.reference_namespace='notion.page.id' AND reference.reference_value=page_reference.attribute_value
                        WHERE binding.tenant_id=sibling.tenant_id AND binding.evidence_id=sibling.evidence_id
                          AND 1=(SELECT count(*) FROM objects.evidence_binding_objects exact_target
                                 WHERE exact_target.tenant_id=binding.tenant_id AND exact_target.binding_id=binding.binding_id)
                    )
              )
        );
    END IF;
    IF EXISTS ($body$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure) INTO definition;
    IF position(marker IN definition)=0 THEN
        RAISE EXCEPTION 'native authority entry differs from approved 034-035 contract';
    END IF;
    EXECUTE replace(definition,marker,replacement);
END
$migration$;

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

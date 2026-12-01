-- Current visibility reads the existing atomic heads; historical snapshot reads stay unchanged.
CREATE OR REPLACE FUNCTION evidence.current_document_evidence_visible(
    requested_tenant text, requested_evidence text,
    requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT NOT EXISTS (
        SELECT 1 FROM evidence.document_revision_sections section
        WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
    ) OR EXISTS (
        SELECT 1 FROM evidence.document_revision_sections section
        JOIN evidence.document_heads head
          ON head.tenant_id=section.tenant_id
         AND head.source_instance_id=section.source_instance_id
         AND head.document_key=section.document_key
         AND head.current_revision_key=section.revision_key
        JOIN evidence.document_entitlement_heads entitlement
          ON entitlement.tenant_id=head.tenant_id
         AND entitlement.source_instance_id=head.source_instance_id
         AND entitlement.document_key=head.document_key
        WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
          AND head.is_active AND entitlement.is_active
          AND (entitlement.tenant_visible OR EXISTS (
              SELECT 1 FROM evidence.document_entitlement_acl_entries acl
              WHERE acl.tenant_id=entitlement.tenant_id
                AND acl.source_instance_id=entitlement.source_instance_id
                AND acl.document_key=entitlement.document_key
                AND acl.entitlement_version=entitlement.entitlement_version
                AND ((acl.entry_kind='principal' AND acl.entry_value=requested_principal)
                  OR (acl.entry_kind='group' AND acl.entry_value=ANY(requested_groups)))
          ))
    )
$$;

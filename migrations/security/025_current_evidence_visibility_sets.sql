-- Current reads share the document and entitlement heads maintained atomically by
-- the document ledger. Frozen reads continue to resolve historical transitions.
CREATE FUNCTION evidence.current_document_evidence_visible_ids(
    requested_tenant text, requested_ids text[],
    requested_principal text, requested_groups text[]
) RETURNS SETOF text LANGUAGE sql STABLE AS $$
    WITH candidates AS MATERIALIZED (
        SELECT item.evidence_id, descriptor.source_type,
               receipt.evidence_id IS NOT NULL AS has_receipt
        FROM evidence.items item
        JOIN evidence.source_descriptors descriptor
          ON (descriptor.tenant_id, descriptor.source_instance_id, descriptor.descriptor_version) =
             (item.tenant_id, item.source_instance_id, item.source_descriptor_version)
        LEFT JOIN evidence.evidence_authorization_heads receipt
          ON (receipt.tenant_id, receipt.evidence_id) = (item.tenant_id, item.evidence_id)
        WHERE item.tenant_id = requested_tenant AND item.evidence_id = ANY(requested_ids)
    ), sections AS MATERIALIZED (
        SELECT section.evidence_id, section.tenant_id, section.source_instance_id,
               section.document_key, section.revision_key
        FROM evidence.document_revision_sections section
        JOIN candidates candidate ON candidate.evidence_id = section.evidence_id
        WHERE section.tenant_id = requested_tenant
    ), visible_sections AS MATERIALIZED (
        SELECT DISTINCT section.evidence_id
        FROM sections section
        JOIN evidence.document_heads head
          ON (head.tenant_id, head.source_instance_id, head.document_key, head.current_revision_key) =
             (section.tenant_id, section.source_instance_id, section.document_key, section.revision_key)
        JOIN evidence.document_entitlement_heads entitlement
          ON (entitlement.tenant_id, entitlement.source_instance_id, entitlement.document_key) =
             (head.tenant_id, head.source_instance_id, head.document_key)
        WHERE head.is_active AND entitlement.is_active AND (
            entitlement.tenant_visible OR EXISTS (
                SELECT 1 FROM evidence.document_entitlement_acl_entries acl
                WHERE (acl.tenant_id, acl.source_instance_id, acl.document_key, acl.entitlement_version) =
                      (entitlement.tenant_id, entitlement.source_instance_id,
                       entitlement.document_key, entitlement.entitlement_version)
                  AND ((acl.entry_kind = 'principal' AND acl.entry_value = requested_principal)
                    OR (acl.entry_kind = 'group' AND acl.entry_value = ANY(requested_groups)))
            )
        )
    )
    SELECT candidate.evidence_id
    FROM candidates candidate
    WHERE (NOT EXISTS (SELECT 1 FROM sections WHERE evidence_id = candidate.evidence_id)
        OR candidate.evidence_id IN (SELECT evidence_id FROM visible_sections))
      AND CASE
          WHEN candidate.has_receipt OR candidate.source_type IN ('github', 'notion')
          THEN evidence.current_document_evidence_visible(
              requested_tenant, candidate.evidence_id, requested_principal, requested_groups
          )
          ELSE evidence.media_source_visible(requested_tenant, candidate.evidence_id, requested_groups)
      END
$$;

CREATE OR REPLACE FUNCTION objects.identity_support_visible(
    tenant text, ids text[], viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN cardinality(ids) <= 1 THEN NOT EXISTS (
        SELECT 1 FROM unnest(ids) AS id
        WHERE NOT EXISTS (
            SELECT 1 FROM evidence.items item
            WHERE item.tenant_id = tenant AND item.evidence_id = id
              AND item.access_compartments <@ compartments
              AND evidence.current_document_evidence_visible(tenant, id, viewer, compartments)
        )
    ) ELSE NOT EXISTS (
        WITH readable AS MATERIALIZED (
            SELECT visible.id
            FROM evidence.current_document_evidence_visible_ids(tenant, ids, viewer, compartments) AS visible(id)
            JOIN evidence.items item ON item.tenant_id = tenant AND item.evidence_id = visible.id
            WHERE item.access_compartments <@ compartments
        )
        SELECT 1 FROM unnest(ids) AS requested(id)
        WHERE NOT EXISTS (SELECT 1 FROM readable WHERE id = requested.id)
    ) END
$$;

-- A producer may group immutable observations whose semantic effects must not overtake one
-- another. The catalog sequence records accepted publication order, including equal timestamps.
CREATE FUNCTION evidence.document_route_ordering_neighbors(
    requested_tenant text, requested_source text, requested_document text, requested_generation bigint
) RETURNS TABLE (is_predecessor boolean, unsettled boolean)
LANGUAGE sql STABLE AS $$
    WITH target AS (
        SELECT marker.*, transition.catalog_version, access.acl_digest
        FROM evidence.document_revision_attributes marker
        JOIN evidence.document_head_transitions transition
          USING (tenant_id, source_instance_id, document_key, revision_key)
        JOIN evidence.document_route_outbox route
          USING (tenant_id, source_instance_id, document_key, revision_key, generation)
        JOIN evidence.document_entitlement_transitions access
          USING (tenant_id, source_instance_id, document_key, entitlement_version)
        WHERE (marker.tenant_id, marker.source_instance_id, marker.document_key, route.generation)
            = (requested_tenant, requested_source, requested_document, requested_generation)
          AND marker.attribute_key='route_ordering_series'
    ), related AS (
        SELECT neighbor.*, false AS legacy
        FROM target
        JOIN evidence.document_revision_attributes neighbor
          USING (tenant_id, source_instance_id, attribute_key, attribute_value)
        UNION ALL
        -- Older producers can be ordered using an existing structured identity attribute.
        -- Only an exact audience from the recorded native entitlement may participate.
        SELECT neighbor.*, true AS legacy
        FROM target
        JOIN evidence.document_revision_attributes legacy_key
          USING (tenant_id, source_instance_id, document_key, revision_key)
        JOIN evidence.document_revision_attributes legacy_identity
          USING (tenant_id, source_instance_id, document_key, revision_key)
        JOIN evidence.document_revision_attributes neighbor
          ON (neighbor.tenant_id, neighbor.source_instance_id, neighbor.attribute_key, neighbor.attribute_value)
           = (legacy_identity.tenant_id, legacy_identity.source_instance_id,
              legacy_identity.attribute_key, legacy_identity.attribute_value)
        WHERE legacy_key.attribute_key='route_ordering_legacy_attribute'
          AND legacy_identity.attribute_key=legacy_key.attribute_value
          AND NOT EXISTS (
              SELECT 1 FROM evidence.document_revision_attributes opted
              WHERE (opted.tenant_id, opted.source_instance_id, opted.document_key, opted.revision_key)
                  = (neighbor.tenant_id, neighbor.source_instance_id, neighbor.document_key, neighbor.revision_key)
                AND opted.attribute_key='route_ordering_series'
          )
    )
    SELECT related_transition.catalog_version < target.catalog_version,
           (
               route.status='processing' OR (related.legacy AND route.status='pending') OR EXISTS (
                   SELECT 1 FROM evidence.document_route_members member
                   JOIN evidence.route_outbox semantic
                     ON semantic.tenant_id=member.tenant_id AND semantic.evidence_id=member.new_evidence_id
                    AND semantic.semantic_route='assimilate' AND semantic.reassessment_of_event_id IS NULL
                   WHERE (member.tenant_id, member.event_id)=(route.tenant_id, route.event_id)
                     AND semantic.status<>'published'
               )
           )
    FROM related
    JOIN evidence.document_head_transitions related_transition
      ON (related_transition.tenant_id, related_transition.source_instance_id,
          related_transition.document_key, related_transition.revision_key)
       = (related.tenant_id, related.source_instance_id, related.document_key, related.revision_key)
    JOIN evidence.document_route_outbox route
      ON (route.tenant_id, route.source_instance_id, route.document_key, route.generation)
       = (related_transition.tenant_id, related_transition.source_instance_id,
          related_transition.document_key, related_transition.generation)
    JOIN evidence.document_entitlement_transitions access
      ON (access.tenant_id, access.source_instance_id, access.document_key, access.entitlement_version)
       = (route.tenant_id, route.source_instance_id, route.document_key, route.entitlement_version)
    CROSS JOIN target
    WHERE related_transition.catalog_version <> target.catalog_version
      AND (NOT related.legacy OR (
          related_transition.catalog_version < target.catalog_version AND access.acl_digest=target.acl_digest
      ))
$$;

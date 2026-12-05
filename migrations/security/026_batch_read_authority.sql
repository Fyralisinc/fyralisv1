-- Check the membership and authority of each matched Slack event once, even when
-- many originals from the same event appear in a saved receipt.
CREATE FUNCTION evidence.hidden_media_evidence_ids(requested_tenant text, requested_ids text[], requested_groups text[])
RETURNS SETOF text LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT DISTINCT matched.evidence_id FROM semantic_runs.human_request_events event
 CROSS JOIN LATERAL unnest(event.media_evidence_ids) AS matched(evidence_id)
  WHERE event.tenant_id=requested_tenant AND event.media_evidence_ids && requested_ids
   AND matched.evidence_id = ANY(requested_ids)
   AND event.media_context->>'origin'='slack'
   AND (COALESCE((event.media_context->>'retired')::boolean,false) OR NOT EXISTS (
    SELECT 1 FROM ingestion.installation_authorization_heads installation
    JOIN ingestion.scope_authorization_heads scope USING(tenant_id,source_instance_id)
    WHERE installation.tenant_id=event.tenant_id
      AND installation.source_instance_id=event.media_context->'authority'->>'source_instance_id'
      AND installation.connector_installation_id=event.media_context->'authority'->>'connector_installation_id'
      AND installation.installation_generation=(event.media_context->'authority'->>'installation_generation')::bigint
      AND installation.active AND scope.scope_kind='primary'
      AND scope.reference_namespace='slack.channel.id'
      AND scope.reference_value=event.media_context->>'channel_id'
      AND scope.access_state='allowed' AND scope.required_compartments <@ requested_groups
      AND NOT EXISTS (
       SELECT 1 FROM ingestion.primary_lifecycle_heads primary_head
       WHERE primary_head.tenant_id=event.tenant_id AND primary_head.source_instance_id=installation.source_instance_id
        AND primary_head.reference_namespace='slack.channel.id'
        AND primary_head.reference_value=event.media_context->>'channel_id' AND primary_head.lifecycle_state!='active'
      )
   ) OR EXISTS (
    SELECT 1 FROM ingestion.item_lifecycle_heads item
    WHERE item.tenant_id=event.tenant_id AND item.source_instance_id=event.media_context->'authority'->>'source_instance_id'
      AND item.source_item_key=(event.media_context->>'channel_id')||':'||(event.media_context->>'message_ts')
      AND item.lifecycle_state!='active'
   ))
$$;
CREATE OR REPLACE FUNCTION evidence.media_source_visible(requested_tenant text, requested_evidence text, requested_groups text[])
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT NOT EXISTS (
    SELECT 1 FROM evidence.hidden_media_evidence_ids(
        requested_tenant, ARRAY[requested_evidence], requested_groups
    )
 )
$$;

-- Current document heads and legacy sources are resolved as sets. Notion's
-- current resource policy can only affect sources with a native authority row.
CREATE OR REPLACE FUNCTION evidence.current_document_evidence_visible_ids(
    requested_tenant text, requested_ids text[],
    requested_principal text, requested_groups text[]
) RETURNS SETOF text LANGUAGE sql STABLE AS $$
    WITH candidates AS MATERIALIZED (
        SELECT item.evidence_id, item.source_instance_id, descriptor.source_type,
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
    ), document_members AS (
        SELECT DISTINCT evidence_id FROM sections
    ), managed_notion_sources AS MATERIALIZED (
        SELECT DISTINCT authority.source_instance_id
        FROM connector_runtime.notion_installation_authorities authority
        WHERE authority.tenant_id = requested_tenant
    ), hidden_media AS MATERIALIZED (
        SELECT evidence_id FROM evidence.hidden_media_evidence_ids(
            requested_tenant, requested_ids, requested_groups
        ) AS hidden(evidence_id)
    )
    SELECT candidate.evidence_id
    FROM candidates candidate
    LEFT JOIN document_members member USING (evidence_id)
    LEFT JOIN visible_sections visible USING (evidence_id)
    LEFT JOIN managed_notion_sources notion USING (source_instance_id)
    LEFT JOIN hidden_media hidden USING (evidence_id)
    WHERE (member.evidence_id IS NULL OR visible.evidence_id IS NOT NULL)
      AND hidden.evidence_id IS NULL
      AND CASE
          WHEN candidate.has_receipt OR candidate.source_type = 'github'
            OR (candidate.source_type = 'notion' AND notion.source_instance_id IS NOT NULL)
          THEN evidence.current_document_evidence_visible(
              requested_tenant, candidate.evidence_id, requested_principal, requested_groups
          )
          ELSE true
      END
$$;

-- Resolve all identity definition originals in one read. Semantic support is
-- conjunctive, while native observations independently reassert a fact.
CREATE FUNCTION objects.visible_identity_ids(
    requested_tenant text, requested_ids text[], requested_principal text, requested_groups text[]
) RETURNS SETOF text LANGUAGE sql STABLE AS $$
    WITH identities AS MATERIALIZED (
        SELECT object_id FROM objects.objects
        WHERE tenant_id = requested_tenant AND object_id = ANY(requested_ids)
    ), native AS MATERIALIZED (
        SELECT support.object_id, support.fact_kind, support.fact_key, support.evidence_id
        FROM identities JOIN objects.native_identity_support support USING (object_id)
        WHERE support.tenant_id = requested_tenant AND support.fact_kind IN ('object', 'label')
    ), semantic AS MATERIALIZED (
        SELECT support.object_id, original.evidence_id
        FROM identities JOIN objects.identity_definition_support support USING (object_id)
        CROSS JOIN LATERAL unnest(support.evidence_ids) original(evidence_id)
        WHERE support.tenant_id = requested_tenant
    ), originals AS (
        SELECT evidence_id FROM native UNION SELECT evidence_id FROM semantic
    ), readable AS MATERIALIZED (
        SELECT item.evidence_id
        FROM evidence.current_document_evidence_visible_ids(
            requested_tenant, ARRAY(SELECT evidence_id FROM originals),
            requested_principal, requested_groups
        ) AS visible(evidence_id)
        JOIN evidence.items item USING (evidence_id)
        WHERE item.tenant_id = requested_tenant AND item.access_compartments <@ requested_groups
    ), native_permission AS (
        SELECT native.object_id,
            bool_or(native.fact_kind = 'object') AS is_native,
            bool_or(native.fact_kind = 'object' AND native.fact_key = native.object_id
                    AND readable.evidence_id IS NOT NULL) AS has_object,
            bool_or(native.fact_kind = 'label' AND readable.evidence_id IS NOT NULL) AS has_label
        FROM native LEFT JOIN readable USING (evidence_id)
        GROUP BY native.object_id
    ), hidden_semantic AS (
        SELECT DISTINCT object_id FROM semantic LEFT JOIN readable USING (evidence_id)
        WHERE readable.evidence_id IS NULL
    )
    SELECT identities.object_id FROM identities
    LEFT JOIN native_permission USING (object_id)
    LEFT JOIN hidden_semantic USING (object_id)
    WHERE CASE WHEN native_permission.is_native
        THEN native_permission.has_object AND native_permission.has_label
        ELSE hidden_semantic.object_id IS NULL
    END
$$;

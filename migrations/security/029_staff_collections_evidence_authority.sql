-- A dated observation has an explicit audience. Its reader must also retain
-- live read authority on the installation and every contributing workspace.
CREATE FUNCTION evidence.staff_collections_source_allowed(
    requested_tenant text, requested_evidence text, requested_principal text
) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
    WITH target AS (
        SELECT section.tenant_id, section.source_instance_id, section.document_key, section.revision_key
        FROM evidence.document_revision_sections section
        WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
          AND section.source_instance_id='fyralis:staff-collections-case:v1'
    ), authority AS (
        SELECT attr.attribute_key, attr.attribute_value
        FROM target
        JOIN evidence.document_revision_attributes attr
            USING (tenant_id, source_instance_id, document_key, revision_key)
        WHERE starts_with(attr.attribute_key, 'authority_resource_')
           OR attr.attribute_key='authority_connection'
    )
    SELECT NOT EXISTS (SELECT 1 FROM target) OR (
        EXISTS (
            SELECT 1 FROM authority WHERE starts_with(attribute_key, 'authority_resource_')
        ) AND EXISTS (
            SELECT 1
            FROM tool_execution.grants g
            JOIN tool_execution.connections c ON c.tenant_id=g.tenant_id
              AND c.connection_id=g.payload_json::jsonb->>'connection_id'
            WHERE g.tenant_id=requested_tenant AND g.principal_id=requested_principal
              AND g.tool_id='artifact.preview' AND g.tool_version=1
              AND g.payload_json::jsonb->>'effect'='read'
              AND NOT (g.payload_json::jsonb->>'revoked')::boolean
              AND (g.payload_json::jsonb->>'valid_until')::timestamptz > statement_timestamp()
              AND c.payload_json::jsonb->>'provider'='local_workspace'
              AND c.connection_id=(
                  SELECT attribute_value FROM authority WHERE attribute_key='authority_connection'
              )
              AND (c.payload_json::jsonb->>'active')::boolean
              AND c.payload_json::jsonb->>'generation'=g.payload_json::jsonb->>'connection_generation'
              AND NOT EXISTS (
                  SELECT 1 FROM authority r
                  WHERE starts_with(r.attribute_key, 'authority_resource_')
                    AND NOT ((g.payload_json::jsonb->'resource_ids') ? r.attribute_value)
              )
        )
    )
$$;

ALTER FUNCTION evidence.document_evidence_visible_at(text,text,text,text[],bigint,bigint)
    RENAME TO document_evidence_visible_before_staff_collections_at;
CREATE FUNCTION evidence.document_evidence_visible_at(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[],
    requested_catalog_version bigint, requested_entitlement_version bigint
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.document_evidence_visible_before_staff_collections_at(
        requested_tenant,requested_evidence,requested_principal,requested_groups,
        requested_catalog_version,requested_entitlement_version
    ) AND evidence.staff_collections_source_allowed(requested_tenant,requested_evidence,requested_principal)
$$;

ALTER FUNCTION evidence.current_document_evidence_visible(text,text,text,text[])
    RENAME TO current_document_evidence_visible_before_staff_collections;
CREATE FUNCTION evidence.current_document_evidence_visible(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.current_document_evidence_visible_before_staff_collections(
        requested_tenant,requested_evidence,requested_principal,requested_groups
    ) AND evidence.staff_collections_source_allowed(requested_tenant,requested_evidence,requested_principal)
$$;

ALTER FUNCTION evidence.current_grounding_evidence_visible(text,text,text,text[])
    RENAME TO current_grounding_evidence_visible_before_staff_collections;
CREATE FUNCTION evidence.current_grounding_evidence_visible(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.current_grounding_evidence_visible_before_staff_collections(
        requested_tenant,requested_evidence,requested_principal,requested_groups
    ) AND evidence.staff_collections_source_allowed(requested_tenant,requested_evidence,requested_principal)
$$;

DO $migration$
DECLARE definition text;
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_document_evidence_visible_ids(text,text[],text,text[])'::regprocedure
    ) INTO definition;
    IF position('''github'', ''jagadamba_receivables_case''' IN definition)=0 THEN
        RAISE EXCEPTION 'Collections scope requires the current set visibility gate';
    END IF;
    EXECUTE replace(
        definition,
        '''github'', ''jagadamba_receivables_case''',
        '''github'', ''jagadamba_receivables_case'', ''staff_collections_case'''
    );
END
$migration$;

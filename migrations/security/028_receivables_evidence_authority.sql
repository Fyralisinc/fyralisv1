-- A collections projection has the same live ERP grant as its original. Normal document
-- entitlements then limit the case and its staff notes to the signed owner.
CREATE FUNCTION evidence.receivables_case_source_allowed(
    requested_tenant text, requested_evidence text, requested_principal text
) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT NOT EXISTS (
        SELECT 1 FROM evidence.items item
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
          AND item.source_instance_id='fyralis:jagadamba-receivables-case:v1'
    ) OR EXISTS (
        SELECT 1
        FROM tool_execution.grants g
        JOIN tool_execution.connections c ON c.tenant_id=g.tenant_id
          AND c.connection_id=g.payload_json::jsonb->>'connection_id'
        WHERE g.tenant_id=requested_tenant AND g.principal_id=requested_principal
          AND g.tool_id='artifact.preview' AND g.tool_version=1
          AND g.payload_json::jsonb->>'effect'='read'
          AND NOT (g.payload_json::jsonb->>'revoked')::boolean
          AND (g.payload_json::jsonb->>'valid_until')::timestamptz > statement_timestamp()
          AND (g.payload_json::jsonb->'resource_ids') ? 'erp-receivables'
          AND c.payload_json::jsonb->>'provider'='local_workspace'
          AND (c.payload_json::jsonb->>'active')::boolean
          AND c.payload_json::jsonb->>'generation'=g.payload_json::jsonb->>'connection_generation'
    )
$$;

ALTER FUNCTION evidence.document_evidence_visible_at(text,text,text,text[],bigint,bigint)
    RENAME TO document_evidence_visible_before_receivables_at;
CREATE FUNCTION evidence.document_evidence_visible_at(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[],
    requested_catalog_version bigint, requested_entitlement_version bigint
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.document_evidence_visible_before_receivables_at(
        requested_tenant, requested_evidence, requested_principal, requested_groups,
        requested_catalog_version, requested_entitlement_version
    ) AND evidence.receivables_case_source_allowed(requested_tenant,requested_evidence,requested_principal)
$$;

ALTER FUNCTION evidence.current_document_evidence_visible(text,text,text,text[])
    RENAME TO current_document_evidence_visible_before_receivables;
CREATE FUNCTION evidence.current_document_evidence_visible(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.current_document_evidence_visible_before_receivables(
        requested_tenant, requested_evidence, requested_principal, requested_groups
    ) AND evidence.receivables_case_source_allowed(requested_tenant,requested_evidence,requested_principal)
$$;

ALTER FUNCTION evidence.current_grounding_evidence_visible(text,text,text,text[])
    RENAME TO current_grounding_evidence_visible_before_receivables;
CREATE FUNCTION evidence.current_grounding_evidence_visible(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.current_grounding_evidence_visible_before_receivables(
        requested_tenant, requested_evidence, requested_principal, requested_groups
    ) AND evidence.receivables_case_source_allowed(requested_tenant,requested_evidence,requested_principal)
$$;

-- Preserve the set-based path for all existing sources.
DO $migration$
DECLARE definition text;
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_document_evidence_visible_ids(text,text[],text,text[])'::regprocedure
    ) INTO definition;
    IF position('WHEN candidate.has_receipt OR candidate.source_type = ''github''' IN definition)=0 THEN
        RAISE EXCEPTION 'Collections scope requires the current set visibility gate';
    END IF;
    EXECUTE replace(
        definition,
        'WHEN candidate.has_receipt OR candidate.source_type = ''github''',
        'WHEN candidate.has_receipt OR candidate.source_type IN (''github'', ''jagadamba_receivables_case'')'
    );
END
$migration$;


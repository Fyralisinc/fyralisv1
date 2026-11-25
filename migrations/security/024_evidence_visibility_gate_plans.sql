-- Plan each visibility predicate independently. Combining the receipt, document and
-- native source checks in one statement is costly when a saved answer has many originals.
DO $migration$
DECLARE
    definition text;
    combined text := $old$    SELECT evidence.document_evidence_arrival_visible_at(
        requested_tenant,requested_evidence,requested_principal,requested_groups,
        requested_catalog_version,requested_entitlement_version
    ) AND COALESCE((SELECT head.authorized AND head.required_compartments <@ requested_groups
                   FROM evidence.evidence_authorization_heads head
                   WHERE head.tenant_id=requested_tenant AND head.evidence_id=requested_evidence),true)
      AND evidence.current_native_source_authority_valid(requested_tenant,requested_evidence)
      INTO permitted;
    IF permitted IS DISTINCT FROM true THEN RETURN false; END IF;$old$;
    separate text := $new$    IF evidence.document_evidence_arrival_visible_at(
        requested_tenant,requested_evidence,requested_principal,requested_groups,
        requested_catalog_version,requested_entitlement_version
    ) IS DISTINCT FROM true THEN
        RETURN false;
    END IF;
    IF COALESCE((SELECT head.authorized AND head.required_compartments <@ requested_groups
                 FROM evidence.evidence_authorization_heads head
                 WHERE head.tenant_id=requested_tenant AND head.evidence_id=requested_evidence),
                true) IS DISTINCT FROM true THEN
        RETURN false;
    END IF;
    IF evidence.current_native_source_authority_valid(requested_tenant,requested_evidence)
        IS DISTINCT FROM true THEN
        RETURN false;
    END IF;$new$;
BEGIN
    SELECT pg_get_functiondef(
        'evidence.document_evidence_visible_before_media_at(text,text,text,text[],bigint,bigint)'::regprocedure
    ) INTO definition;
    IF position(combined IN definition) = 0 THEN
        RAISE EXCEPTION 'Evidence visibility gate differs from its expected definition';
    END IF;
    definition := replace(definition, E'DECLARE permitted boolean;\n', '');
    EXECUTE replace(definition, combined, separate);
END
$migration$;

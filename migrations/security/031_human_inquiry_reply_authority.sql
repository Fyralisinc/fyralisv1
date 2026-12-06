-- Replies can quote named-reader records. Preserve the signed question's exact
-- Evidence dependencies and recheck them with the reader's live authority.
CREATE FUNCTION evidence.human_inquiry_reply_sources_visible(
    requested_tenant text, requested_reply text, requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN NOT EXISTS (
        SELECT 1
        FROM evidence.items reply
        CROSS JOIN LATERAL jsonb_array_elements(reply.attributes) attribute
        CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE WHEN attribute->>0='inquiry_source_evidence_ids'
                THEN (attribute->>1)::jsonb ELSE '[]'::jsonb END
        ) AS basis(evidence_id)
        LEFT JOIN evidence.items source ON source.tenant_id=reply.tenant_id
            AND source.evidence_id=basis.evidence_id
            AND source.evidence_sequence<reply.evidence_sequence
        WHERE reply.tenant_id=requested_tenant AND reply.evidence_id=requested_reply
          AND reply.source_instance_id='fyralis:human-inquiry-answers:v1'
          AND NOT COALESCE(
              source.access_compartments <@ requested_groups
              AND evidence.current_document_evidence_visible(
                  requested_tenant,source.evidence_id,requested_principal,requested_groups
              ), false
          )
    );
END
$$;

ALTER FUNCTION evidence.document_evidence_visible_at(text,text,text,text[],bigint,bigint)
    RENAME TO document_evidence_visible_before_inquiry_reply_at;
CREATE FUNCTION evidence.document_evidence_visible_at(
    tenant text, item text, viewer text, groups text[], catalog bigint, entitlement bigint
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.document_evidence_visible_before_inquiry_reply_at(
        tenant,item,viewer,groups,catalog,entitlement
    ) AND evidence.human_inquiry_reply_sources_visible(tenant,item,viewer,groups)
$$;

ALTER FUNCTION evidence.current_grounding_evidence_visible(text,text,text,text[])
    RENAME TO current_grounding_evidence_visible_before_inquiry_reply;
CREATE FUNCTION evidence.current_grounding_evidence_visible(
    tenant text, item text, viewer text, groups text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT evidence.current_grounding_evidence_visible_before_inquiry_reply(
        tenant,item,viewer,groups
    ) AND evidence.human_inquiry_reply_sources_visible(tenant,item,viewer,groups)
$$;

ALTER FUNCTION evidence.current_document_evidence_visible_ids(text,text[],text,text[])
    RENAME TO current_document_evidence_visible_ids_before_inquiry_reply;
CREATE FUNCTION evidence.current_document_evidence_visible_ids(
    tenant text, items text[], viewer text, groups text[]
) RETURNS SETOF text LANGUAGE sql STABLE AS $$
    SELECT visible.evidence_id
    FROM evidence.current_document_evidence_visible_ids_before_inquiry_reply(
        tenant,items,viewer,groups
    ) AS visible(evidence_id)
    JOIN evidence.items item ON item.tenant_id=tenant AND item.evidence_id=visible.evidence_id
    WHERE CASE WHEN item.source_instance_id='fyralis:human-inquiry-answers:v1'
        THEN evidence.human_inquiry_reply_sources_visible(tenant,item.evidence_id,viewer,groups)
        ELSE true END
$$;

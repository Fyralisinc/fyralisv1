-- Leased native Reconciliation can inspect accepted history for one SAP item.
-- Ordinary authority (including the current-head guard) is deliberately unchanged.
CREATE OR REPLACE FUNCTION evidence.sap_reconciliation_history_visible(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE plpgsql STABLE SECURITY INVOKER AS $$
DECLARE
    purpose jsonb;
    previous evidence.items%ROWTYPE;
    successor evidence.items%ROWTYPE;
    anchor evidence.items%ROWTYPE;
    old_work ingestion.grounding_readiness_work%ROWTYPE;
    new_work ingestion.grounding_readiness_work%ROWTYPE;
    old_snapshot jsonb;
    new_auth evidence.evidence_authorization_heads%ROWTYPE;
    owned boolean := false;
BEGIN
    purpose := NULLIF(current_setting('fyralis.sap_reconciliation',true),'')::jsonb;
    IF purpose IS NULL OR purpose->>'tenant' IS DISTINCT FROM requested_tenant
       OR purpose->>'viewer' IS DISTINCT FROM requested_principal
       OR purpose->'groups' IS DISTINCT FROM to_jsonb(requested_groups)
       OR purpose->>'new' = requested_evidence
    THEN RETURN false; END IF;

    SELECT * INTO successor FROM evidence.items
    WHERE tenant_id=requested_tenant AND evidence_id=purpose->>'new';
    IF NOT FOUND THEN RETURN false; END IF;
    -- Call the complete pre-purpose policy. A revoked/disabled/stale successor
    -- cannot be used to authorize its historical inputs.
    IF NOT evidence.current_document_evidence_visible_before_sap_reconciliation(
        requested_tenant,successor.evidence_id,requested_principal,requested_groups
    ) THEN RETURN false; END IF;

    SELECT * INTO previous FROM evidence.items
    WHERE tenant_id=requested_tenant AND evidence_id=requested_evidence;
    IF NOT FOUND OR previous.source_instance_id<>successor.source_instance_id
       OR previous.source_item_key<>successor.source_item_key
       OR previous.evidence_sequence>=successor.evidence_sequence
       OR NOT previous.access_compartments <@ requested_groups
       OR NOT successor.access_compartments <@ requested_groups
    THEN RETURN false; END IF;
    SELECT * INTO anchor FROM evidence.items
    WHERE tenant_id=requested_tenant AND evidence_id=purpose->>'old';
    IF NOT FOUND OR anchor.source_instance_id<>successor.source_instance_id
       OR anchor.source_item_key<>successor.source_item_key
       OR anchor.evidence_sequence>=successor.evidence_sequence
    THEN RETURN false; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM evidence.source_descriptors d
        WHERE d.tenant_id=requested_tenant AND d.source_instance_id=previous.source_instance_id
          AND d.descriptor_version=previous.source_descriptor_version AND d.source_type='sap_b1'
    ) OR EXISTS (
        SELECT 1 FROM evidence.document_revision_sections
        WHERE tenant_id=requested_tenant AND evidence_id IN (previous.evidence_id,successor.evidence_id)
    ) THEN RETURN false; END IF;

    IF purpose->>'kind'='route' THEN
        SELECT EXISTS (
            SELECT 1 FROM evidence.route_outbox route
            JOIN evidence.items captured ON captured.tenant_id=route.tenant_id
              AND captured.evidence_id=route.new_head_evidence_id
            WHERE route.tenant_id=requested_tenant AND route.event_id=purpose->>'id'
              AND route.old_head_evidence_id=anchor.evidence_id AND route.semantic_route='reconcile'
              AND route.status='processing' AND route.claimed_by=purpose->>'owner'
              AND route.lease_until>statement_timestamp()
              AND captured.source_instance_id=successor.source_instance_id
              AND captured.source_item_key=successor.source_item_key
              AND captured.evidence_sequence<=successor.evidence_sequence
        ) INTO owned;
    ELSE
        IF NOT EXISTS (
            SELECT 1 FROM workflow_reconciliation.scopes s
            WHERE s.tenant_id=requested_tenant AND s.scope_id=purpose->>'id'
              AND s.trigger_kind='source_revision' AND s.old_head_evidence_id=anchor.evidence_id
              AND s.new_head_evidence_id=successor.evidence_id
              AND s.generation=(purpose->>'generation')::integer
              AND s.principal_digest=purpose->>'principal_digest'
              AND s.status IN ('pending','running')
        ) THEN RETURN false; END IF;
        IF purpose->>'kind'='admission' THEN
            SELECT EXISTS (
                SELECT 1 FROM workflow_reconciliation.admissions a
                WHERE a.tenant_id=requested_tenant AND a.scope_id=purpose->>'id'
                  AND a.generation=(purpose->>'generation')::integer AND a.status='running'
                  AND a.current_attempt=(purpose->>'attempt')::integer
                  AND a.claimed_by=purpose->>'owner' AND a.lease_until>statement_timestamp()
            ) INTO owned;
        ELSIF purpose->>'kind'='target' THEN
            SELECT EXISTS (
                SELECT 1 FROM workflow_reconciliation.targets t
                WHERE t.tenant_id=requested_tenant AND t.scope_id=purpose->>'id'
                  AND t.impact_root_id=purpose->>'target' AND t.status='running'
                  AND t.required_generation=(purpose->>'generation')::integer
                  AND t.current_attempt=(purpose->>'attempt')::integer
                  AND t.claimed_by=purpose->>'owner' AND t.lease_until>statement_timestamp()
            ) INTO owned;
        END IF;
    END IF;
    IF NOT owned THEN RETURN false; END IF;

    SELECT * INTO old_work FROM ingestion.grounding_readiness_work
    WHERE tenant_id=requested_tenant AND evidence_id=previous.evidence_id;
    IF NOT FOUND THEN RETURN false; END IF;
    SELECT * INTO new_work FROM ingestion.grounding_readiness_work
    WHERE tenant_id=requested_tenant AND evidence_id=successor.evidence_id;
    IF NOT FOUND OR new_work.current_state<>'READY_FOR_THINK'
       OR old_work.connector_installation_id<>new_work.connector_installation_id
       OR old_work.installation_generation<>new_work.installation_generation
    THEN RETURN false; END IF;
    SELECT * INTO new_auth FROM evidence.evidence_authorization_heads
    WHERE tenant_id=requested_tenant AND evidence_id=successor.evidence_id;
    IF NOT FOUND OR NOT new_auth.authorized THEN RETURN false; END IF;
    -- Supersession deliberately parks the OLD mutable authorization head. Use its
    -- immutable ready decision as provenance, not as present-day permission.
    SELECT d.authority_snapshot INTO old_snapshot
    FROM evidence.route_authorization_decisions d
    WHERE d.tenant_id=requested_tenant AND d.grounding_work_id=old_work.grounding_work_id
      AND d.decision='READY_FOR_THINK'
      AND d.authority_snapshot->>'current_head_evidence_id'=previous.evidence_id
      AND d.authority_snapshot->>'sap_b1_authority_digest'=
          new_auth.authority_snapshot->>'sap_b1_authority_digest'
    ORDER BY d.decided_at DESC,d.authorization_decision_id LIMIT 1;
    IF NOT FOUND THEN RETURN false; END IF;
    -- The immutable READY decision records the complete union of arrival and
    -- installation/primary/item scope labels. Retain those labels even if the
    -- successor is less restrictive; no new history-table privilege is needed.
    IF jsonb_typeof(old_snapshot->'required_compartments') IS DISTINCT FROM 'array'
       OR NOT (old_snapshot->'required_compartments' <@ to_jsonb(requested_groups))
    THEN RETURN false; END IF;
    -- Unrouted/backfilled historical observations never gain release merely by
    -- sharing a key. Only formerly accepted canonical heads may support repair.
    RETURN EXISTS (
        SELECT 1 FROM evidence.route_outbox r
        WHERE r.tenant_id=requested_tenant AND r.new_head_evidence_id=previous.evidence_id
    ) AND EXISTS (
        SELECT 1 FROM ingestion.normalized_delivery_receipts receipt
        WHERE receipt.tenant_id=requested_tenant AND receipt.evidence_id=previous.evidence_id
          AND receipt.grounding_work_id=old_work.grounding_work_id
          AND receipt.outcome='EVIDENCE_STORED_PENDING_GROUNDING'
          AND receipt.validated_authority @> jsonb_build_object(
            'tenant_id',requested_tenant,'source_instance_id',previous.source_instance_id,
            'connector_installation_id',new_work.connector_installation_id,
            'installation_generation',new_work.installation_generation,'source_type','sap_b1',
            'authority_digest',new_auth.authority_snapshot->>'sap_b1_authority_digest')
    );
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
    RETURN false;
END
$$;

-- Preserve function OIDs (RLS and prepared callers can retain OID references).
-- Clone the previous complete policy once, then replace only its public body.
DO $migration$
DECLARE definition text;
BEGIN
    IF to_regprocedure('evidence.current_document_evidence_visible_before_sap_reconciliation(text,text,text,text[])') IS NULL THEN
        SELECT pg_get_functiondef('evidence.current_document_evidence_visible(text,text,text,text[])'::regprocedure) INTO definition;
        EXECUTE replace(definition,'FUNCTION evidence.current_document_evidence_visible(',
            'FUNCTION evidence.current_document_evidence_visible_before_sap_reconciliation(');
    END IF;
    IF to_regprocedure('evidence.document_evidence_visible_before_sap_reconciliation_at(text,text,text,text[],bigint,bigint)') IS NULL THEN
        SELECT pg_get_functiondef('evidence.document_evidence_visible_at(text,text,text,text[],bigint,bigint)'::regprocedure) INTO definition;
        EXECUTE replace(definition,'FUNCTION evidence.document_evidence_visible_at(',
            'FUNCTION evidence.document_evidence_visible_before_sap_reconciliation_at(');
    END IF;
END
$migration$;

CREATE OR REPLACE FUNCTION evidence.current_document_evidence_visible(
    requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]
) RETURNS boolean LANGUAGE plpgsql STABLE SECURITY INVOKER AS $$
BEGIN
    IF evidence.current_document_evidence_visible_before_sap_reconciliation(
        requested_tenant,requested_evidence,requested_principal,requested_groups
    ) THEN RETURN true; END IF;
    RETURN evidence.sap_reconciliation_history_visible(
        requested_tenant,requested_evidence,requested_principal,requested_groups);
END
$$;

CREATE OR REPLACE FUNCTION evidence.document_evidence_visible_at(
    tenant text, item text, viewer text, groups text[], catalog bigint, entitlement bigint
) RETURNS boolean LANGUAGE plpgsql STABLE SECURITY INVOKER AS $$
BEGIN
    IF evidence.document_evidence_visible_before_sap_reconciliation_at(
        tenant,item,viewer,groups,catalog,entitlement
    ) THEN RETURN true; END IF;
    RETURN evidence.sap_reconciliation_history_visible(tenant,item,viewer,groups);
END
$$;

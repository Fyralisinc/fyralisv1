-- Keep native source identity authority at the binding write boundary. This is
-- internal provenance, not a change to saved request/result JSON or their digests.
ALTER TABLE objects.evidence_binding_decisions
    ADD COLUMN native_source_reference jsonb;

CREATE INDEX object_binding_receipt_idx
    ON objects.object_command_receipts (
        tenant_id, (result_json #>> '{binding,binding_id}')
    ) WHERE command_kind = 'bind_evidence';

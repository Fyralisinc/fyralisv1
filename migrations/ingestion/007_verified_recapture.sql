-- Only new successful canonical handoffs attest trusted consumer authority.
-- Existing receipts deliberately remain NULL, including old-offset replay.
ALTER TABLE ingestion.normalized_delivery_receipts
    ADD COLUMN validated_authority jsonb;

ALTER TABLE ingestion.normalized_delivery_receipts
    ADD CONSTRAINT normalized_validated_authority_shape CHECK (
        validated_authority IS NULL OR (
            outcome IN ('EVIDENCE_STORED_PENDING_GROUNDING', 'NO_ROUTE_COMPLETE')
            AND jsonb_typeof(validated_authority) = 'object'
            AND validated_authority->>'tenant_id' = tenant_id
            AND validated_authority ?& ARRAY[
                'tenant_id', 'source_instance_id', 'connector_installation_id',
                'installation_generation', 'source_type'
            ]
        )
    );

CREATE INDEX normalized_verified_recapture_idx
    ON ingestion.normalized_delivery_receipts (tenant_id, evidence_id)
    WHERE validated_authority IS NOT NULL;

-- Preserve explicit current-generation scope denials across projector restarts.
ALTER TABLE ingestion.scope_authorization_heads
    ADD COLUMN installation_generation bigint CHECK (installation_generation >= 1);
ALTER TABLE ingestion.scope_authorization_transitions
    ADD COLUMN installation_generation bigint CHECK (installation_generation >= 1);

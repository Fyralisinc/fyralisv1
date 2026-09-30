ALTER TABLE ingestion.pipeline_delivery_receipts
    DROP CONSTRAINT pipeline_delivery_receipts_outcome_check,
    DROP CONSTRAINT pipeline_delivery_receipts_check;

ALTER TABLE ingestion.pipeline_delivery_receipts
    ADD CONSTRAINT pipeline_delivery_receipts_outcome_check
        CHECK (
            outcome IN (
                'CONTROL_COMPLETE',
                'AUTHORITY_TRANSITION_COMPLETE',
                'QUARANTINED'
            )
        ),
    ADD CONSTRAINT pipeline_delivery_receipts_shape_check
        CHECK (
            (outcome = 'CONTROL_COMPLETE' AND stage = 'control'
                AND schema_version IS NOT NULL AND reason IS NULL)
            OR
            (outcome = 'AUTHORITY_TRANSITION_COMPLETE' AND stage = 'normalized'
                AND schema_version = 'normalized-envelope-v1' AND reason IS NULL)
            OR
            (outcome = 'QUARANTINED' AND reason IS NOT NULL)
        );

COMMENT ON TABLE ingestion.pipeline_delivery_receipts IS
    'Metadata-only terminal custody for controls, applied authority transitions, and normalized records that cannot be authority-bound';

CREATE TABLE ingestion.pipeline_delivery_receipts (
    cluster_id text NOT NULL,
    stream_name text NOT NULL,
    partition_id bigint NOT NULL CHECK (partition_id >= 0),
    offset_id bigint NOT NULL CHECK (offset_id >= 0),
    stage text NOT NULL CHECK (stage IN ('normalized', 'control')),
    payload_digest char(64) NOT NULL,
    schema_version text,
    outcome text NOT NULL CHECK (outcome IN ('CONTROL_COMPLETE', 'QUARANTINED')),
    reason text,
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (cluster_id, stream_name, partition_id, offset_id),
    CHECK (
        (outcome = 'CONTROL_COMPLETE' AND stage = 'control'
            AND schema_version IS NOT NULL AND reason IS NULL)
        OR
        (outcome = 'QUARANTINED' AND reason IS NOT NULL)
    )
);

COMMENT ON TABLE ingestion.pipeline_delivery_receipts IS
    'Metadata-only terminal custody for controls and normalized records that cannot be authority-bound';

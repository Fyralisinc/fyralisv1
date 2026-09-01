CREATE SCHEMA IF NOT EXISTS connector_runtime;

CREATE TABLE connector_runtime.document_checkpoints (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    cursor_value text,
    checkpoint_generation bigint NOT NULL DEFAULT 0 CHECK (checkpoint_generation >= 0),
    requires_full_resync boolean NOT NULL DEFAULT false,
    last_error_code text,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id)
);

CREATE TABLE connector_runtime.document_sync_attempts (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    attempt_id text NOT NULL,
    start_cursor text,
    end_cursor text,
    full_resync boolean NOT NULL,
    occurrence_count integer NOT NULL DEFAULT 0 CHECK (occurrence_count >= 0),
    entitlement_count integer NOT NULL DEFAULT 0 CHECK (entitlement_count >= 0),
    status text NOT NULL CHECK (status IN ('running', 'complete', 'gap', 'failed')),
    error_code text,
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, source_instance_id, attempt_id)
);

CREATE INDEX connector_document_sync_attempt_status_idx
    ON connector_runtime.document_sync_attempts
        (tenant_id, source_instance_id, status, started_at);

COMMENT ON TABLE connector_runtime.document_checkpoints IS
    'Operational connector cursors advanced only after durable Evidence receipts';

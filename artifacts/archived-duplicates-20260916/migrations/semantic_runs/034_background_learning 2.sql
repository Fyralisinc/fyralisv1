-- Scheduling receipts are independent of ingestion cursors and semantic Learning journals.
CREATE TABLE semantic_runs.background_learning_jobs (
    tenant_id text NOT NULL,
    access_scope_digest text NOT NULL,
    principal_digest text NOT NULL,
    job_id text NOT NULL,
    batch_ids text[] NOT NULL,
    through_batch_count bigint NOT NULL CHECK (through_batch_count >= 5),
    observed_through_sequence bigint NOT NULL CHECK (observed_through_sequence >= 0),
    snapshot jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    result jsonb,
    created_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, job_id),
    UNIQUE (tenant_id, access_scope_digest, principal_digest, through_batch_count),
    CHECK ((status='running' AND completed_at IS NULL AND result IS NULL)
        OR (status IN ('completed','failed') AND completed_at IS NOT NULL AND result IS NOT NULL))
);

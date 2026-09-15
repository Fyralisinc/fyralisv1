CREATE TABLE semantic_runs.learning_passes (
    tenant_id text NOT NULL,
    learning_run_id text NOT NULL,
    seed_context_digest char(64) NOT NULL,
    protocol_version text NOT NULL DEFAULT 'native-learning-pass-v1'
        CHECK (protocol_version = 'native-learning-pass-v1'),
    status text NOT NULL CHECK (status IN ('inflight','completed')),
    terminal_outcome jsonb,
    PRIMARY KEY (tenant_id, learning_run_id),
    FOREIGN KEY (tenant_id, learning_run_id)
        REFERENCES semantic_runs.learning_batches (tenant_id, learning_run_id) ON DELETE RESTRICT,
    CHECK ((status = 'completed') = (terminal_outcome IS NOT NULL))
);
COMMENT ON TABLE semantic_runs.learning_passes IS
    'One native provider conversation over a frozen frontier; questions retain independent durable receipts.';

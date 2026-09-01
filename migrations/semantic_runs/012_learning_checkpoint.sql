ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD COLUMN learning_sequence bigint GENERATED ALWAYS AS IDENTITY;

CREATE UNIQUE INDEX object_local_state_learning_sequence_idx
    ON semantic_runs.object_local_state_entry_versions (tenant_id, learning_sequence);

CREATE INDEX object_local_state_learning_checkpoint_idx
    ON semantic_runs.object_local_state_entry_versions (
        tenant_id, access_scope_digest, formation_mode, learning_sequence
    );

CREATE TABLE semantic_runs.learning_checkpoints (
    tenant_id text NOT NULL,
    learning_scope text NOT NULL CHECK (length(learning_scope) > 0),
    access_scope_digest char(64) NOT NULL,
    last_processed_learning_sequence bigint NOT NULL DEFAULT 0 CHECK (
        last_processed_learning_sequence >= 0
    ),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, learning_scope, access_scope_digest)
);

CREATE TABLE semantic_runs.learning_batches (
    tenant_id text NOT NULL,
    learning_run_id text NOT NULL CHECK (length(learning_run_id) > 0),
    learning_scope text NOT NULL CHECK (length(learning_scope) > 0),
    access_scope_digest char(64) NOT NULL,
    from_learning_sequence bigint NOT NULL CHECK (from_learning_sequence >= 0),
    through_learning_sequence bigint NOT NULL CHECK (
        through_learning_sequence >= from_learning_sequence
    ),
    trigger_entry_version_ids text[] NOT NULL,
    request_digest char(64) NOT NULL,
    model_request jsonb,
    status text NOT NULL CHECK (
        status IN ('claimed', 'model_inflight', 'model_completed', 'completed', 'failed')
    ),
    provider_calls integer NOT NULL DEFAULT 0 CHECK (provider_calls BETWEEN 0 AND 1),
    model_response jsonb,
    model_response_digest char(64),
    state_transition jsonb,
    state_transition_digest char(64),
    terminal_outcome jsonb,
    error_code text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, learning_run_id),
    CHECK (
        (status = 'model_inflight' AND provider_calls = 1 AND model_response IS NULL)
        OR (status = 'model_completed' AND provider_calls = 1 AND model_response IS NOT NULL
            AND model_response_digest IS NOT NULL)
        OR (status = 'completed' AND terminal_outcome IS NOT NULL)
        OR (status = 'failed' AND error_code IS NOT NULL)
        OR (status = 'claimed' AND provider_calls = 0 AND model_response IS NULL)
    ),
    CHECK ((state_transition IS NULL) = (state_transition_digest IS NULL))
);

CREATE UNIQUE INDEX learning_one_active_batch_per_scope_idx
    ON semantic_runs.learning_batches (tenant_id, learning_scope, access_scope_digest)
    WHERE status IN ('claimed', 'model_inflight', 'model_completed');

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.learning_sequence IS
    'Global durable order used only for incremental Learning checkpoints';
COMMENT ON TABLE semantic_runs.learning_checkpoints IS
    'Monotonic per-scope cursor over meaning-changing State-entry transitions';
COMMENT ON TABLE semantic_runs.learning_batches IS
    'Exact frozen Learning membership and at-most-one provider attempt for explicit execution';

ALTER TABLE semantic_runs.learning_batches
    ADD COLUMN contract_version text NOT NULL DEFAULT 'learning-runtime-v2'
    CHECK (contract_version IN ('learning-runtime-v2', 'scientific-learning-v3'));

CREATE TABLE semantic_runs.learning_seeds (
    tenant_id text NOT NULL,
    seed_id text NOT NULL CHECK (length(seed_id) > 0),
    learning_run_id text NOT NULL,
    learning_scope text NOT NULL CHECK (length(learning_scope) > 0),
    access_scope_digest char(64) NOT NULL,
    seed_ordinal integer NOT NULL CHECK (seed_ordinal BETWEEN 1 AND 4),
    seed_digest char(64) NOT NULL,
    seed_json jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('queued', 'testing', 'completed', 'failed')),
    semantic_run_id text,
    terminal_outcome jsonb,
    error_code text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, seed_id),
    UNIQUE (tenant_id, learning_run_id, seed_ordinal),
    FOREIGN KEY (tenant_id, learning_run_id)
        REFERENCES semantic_runs.learning_batches (tenant_id, learning_run_id)
        ON DELETE RESTRICT,
    CHECK ((status = 'completed') = (terminal_outcome IS NOT NULL)),
    CHECK ((status = 'failed') = (error_code IS NOT NULL))
);

CREATE INDEX learning_seed_queue_idx
    ON semantic_runs.learning_seeds (
        tenant_id, learning_scope, access_scope_digest, status, created_at, seed_ordinal
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or v3 frontier discovery contract';
COMMENT ON TABLE semantic_runs.learning_seeds IS
    'Durable bounded hypotheses discovered from one scientific Learning frontier';

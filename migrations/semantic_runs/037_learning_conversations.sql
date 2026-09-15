CREATE TABLE semantic_runs.learning_conversations (
    tenant_id text NOT NULL,
    seed_id text NOT NULL,
    protocol_version text NOT NULL DEFAULT 'native-learning-candidate-v2'
        CHECK (protocol_version = 'native-learning-candidate-v2'),
    attempt_number integer NOT NULL DEFAULT 1 CHECK (attempt_number = 1),
    initial_context jsonb NOT NULL,
    initial_digest char(64) NOT NULL,
    issued_context jsonb NOT NULL,
    issued_digest char(64) NOT NULL,
    PRIMARY KEY (tenant_id, seed_id),
    FOREIGN KEY (tenant_id, seed_id, attempt_number)
        REFERENCES semantic_runs.attempts (tenant_id, semantic_run_id, attempt_number)
        ON DELETE RESTRICT
);
COMMENT ON TABLE semantic_runs.learning_conversations IS
    'Native single-question issued context; final output stays in the atomic attempt acknowledgement. No chain of thought.';

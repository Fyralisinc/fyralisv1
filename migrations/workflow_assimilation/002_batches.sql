CREATE TABLE IF NOT EXISTS workflow_assimilation.tenant_leases (
    tenant_id text PRIMARY KEY,
    lease_owner text,
    lease_until timestamptz,
    lease_generation bigint NOT NULL DEFAULT 0 CHECK (lease_generation >= 0),
    CHECK ((lease_owner IS NULL) = (lease_until IS NULL))
);

CREATE TABLE IF NOT EXISTS workflow_assimilation.batches (
    tenant_id text NOT NULL,
    batch_id text NOT NULL CHECK (length(batch_id) > 0),
    workflow_id text NOT NULL CHECK (length(workflow_id) > 0),
    policy_id text NOT NULL CHECK (length(policy_id) > 0),
    target_size integer NOT NULL CHECK (target_size >= 1 AND target_size <= 100),
    member_digest char(64) NOT NULL,
    principal_digest char(64) NOT NULL,
    config_digest char(64) NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'retryable', 'complete', 'failed')),
    current_attempt integer NOT NULL CHECK (current_attempt >= 1),
    semantic_run_id text NOT NULL CHECK (length(semantic_run_id) > 0),
    terminal_outcome jsonb,
    last_error_code text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, batch_id),
    UNIQUE (tenant_id, workflow_id),
    CHECK (
        (status = 'complete' AND terminal_outcome IS NOT NULL AND completed_at IS NOT NULL)
        OR
        (status = 'failed' AND completed_at IS NOT NULL
         AND (terminal_outcome IS NOT NULL OR last_error_code IS NOT NULL))
        OR
        (status IN ('running', 'retryable') AND terminal_outcome IS NULL
         AND completed_at IS NULL)
    )
);

CREATE TABLE IF NOT EXISTS workflow_assimilation.batch_members (
    tenant_id text NOT NULL,
    batch_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 1),
    event_id text NOT NULL CHECK (length(event_id) > 0),
    evidence_id text NOT NULL CHECK (length(evidence_id) > 0),
    event_digest char(64) NOT NULL,
    routed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, batch_id, ordinal),
    UNIQUE (tenant_id, event_id),
    FOREIGN KEY (tenant_id, batch_id)
        REFERENCES workflow_assimilation.batches (tenant_id, batch_id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS workflow_assimilation.batch_attempts (
    tenant_id text NOT NULL,
    batch_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    semantic_run_id text NOT NULL CHECK (length(semantic_run_id) > 0),
    status text NOT NULL CHECK (status IN ('running', 'retryable', 'complete', 'failed')),
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    PRIMARY KEY (tenant_id, batch_id, attempt_number),
    UNIQUE (tenant_id, semantic_run_id),
    FOREIGN KEY (tenant_id, batch_id)
        REFERENCES workflow_assimilation.batches (tenant_id, batch_id)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'running' AND outcome IS NULL AND error_code IS NULL
         AND finished_at IS NULL)
        OR
        (status = 'retryable' AND finished_at IS NOT NULL
         AND (outcome IS NOT NULL OR error_code IS NOT NULL))
        OR
        (status = 'complete' AND outcome IS NOT NULL AND finished_at IS NOT NULL)
        OR
        (status = 'failed' AND finished_at IS NOT NULL
         AND (outcome IS NOT NULL OR error_code IS NOT NULL))
    )
);

CREATE INDEX IF NOT EXISTS assimilation_batches_status
    ON workflow_assimilation.batches (tenant_id, status, updated_at);

COMMENT ON TABLE workflow_assimilation.batches IS
    'Durable ordered fixed-count assimilation transaction and terminal receipt';
COMMENT ON TABLE workflow_assimilation.tenant_leases IS
    'Session-free fencing that serializes assimilation batches within one tenant';
COMMENT ON TABLE workflow_assimilation.batch_members IS
    'Immutable routed Evidence membership fixed before Retrieval or model execution';
COMMENT ON TABLE workflow_assimilation.batch_attempts IS
    'Batch retry generations with their exact frozen Retrieval snapshot';

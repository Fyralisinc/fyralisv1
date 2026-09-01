CREATE SCHEMA IF NOT EXISTS workflow_assimilation;

CREATE TABLE IF NOT EXISTS workflow_assimilation.jobs (
    tenant_id text NOT NULL,
    event_id text NOT NULL CHECK (length(event_id) > 0),
    workflow_id text NOT NULL CHECK (length(workflow_id) > 0),
    evidence_id text NOT NULL CHECK (length(evidence_id) > 0),
    event_digest char(64) NOT NULL,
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
    PRIMARY KEY (tenant_id, event_id),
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

CREATE TABLE IF NOT EXISTS workflow_assimilation.attempts (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    semantic_run_id text NOT NULL CHECK (length(semantic_run_id) > 0),
    status text NOT NULL CHECK (status IN ('running', 'retryable', 'complete', 'failed')),
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    PRIMARY KEY (tenant_id, event_id, attempt_number),
    UNIQUE (tenant_id, semantic_run_id),
    FOREIGN KEY (tenant_id, event_id)
        REFERENCES workflow_assimilation.jobs (tenant_id, event_id)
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

CREATE INDEX IF NOT EXISTS assimilation_jobs_status
    ON workflow_assimilation.jobs (tenant_id, status, updated_at);

COMMENT ON SCHEMA workflow_assimilation IS
    'Owned exclusively by the initial Evidence assimilation workflow';
COMMENT ON TABLE workflow_assimilation.jobs IS
    'Durable outbox acknowledgement and terminal workflow receipt';
COMMENT ON TABLE workflow_assimilation.attempts IS
    'Retry generations with the exact frozen Retrieval snapshot needed for crash replay';

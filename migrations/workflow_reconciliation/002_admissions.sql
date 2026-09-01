CREATE TABLE workflow_reconciliation.admissions (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    generation integer NOT NULL CHECK (generation >= 1),
    status text NOT NULL CHECK (
        status IN ('pending', 'running', 'settled', 'failed', 'superseded')
    ),
    current_attempt integer NOT NULL DEFAULT 0 CHECK (current_attempt >= 0),
    lease_until timestamptz,
    claimed_by text,
    last_outcome jsonb,
    last_error_code text,
    updated_at timestamptz NOT NULL,
    settled_at timestamptz,
    PRIMARY KEY (tenant_id, scope_id, generation),
    FOREIGN KEY (tenant_id, scope_id)
        REFERENCES workflow_reconciliation.scopes (tenant_id, scope_id)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'running' AND lease_until IS NOT NULL AND claimed_by IS NOT NULL)
        OR
        (status <> 'running' AND lease_until IS NULL AND claimed_by IS NULL)
    ),
    CHECK (
        (
            status = 'settled'
            AND settled_at IS NOT NULL
            AND last_outcome IS NOT NULL
            AND last_error_code IS NULL
        )
        OR
        (
            status IN ('failed', 'superseded')
            AND settled_at IS NULL
            AND last_error_code IS NOT NULL
        )
        OR
        (
            status IN ('pending', 'running')
            AND settled_at IS NULL
            AND last_outcome IS NULL
            AND last_error_code IS NULL
        )
    )
);

CREATE TABLE workflow_reconciliation.admission_attempts (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    generation integer NOT NULL CHECK (generation >= 1),
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    semantic_run_id text NOT NULL CHECK (length(semantic_run_id) > 0),
    status text NOT NULL CHECK (status IN ('running', 'retryable', 'settled', 'failed')),
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    PRIMARY KEY (tenant_id, scope_id, generation, attempt_number),
    UNIQUE (tenant_id, semantic_run_id),
    FOREIGN KEY (tenant_id, scope_id, generation)
        REFERENCES workflow_reconciliation.admissions (tenant_id, scope_id, generation)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'running' AND outcome IS NULL AND error_code IS NULL AND finished_at IS NULL)
        OR
        (status = 'retryable' AND error_code IS NOT NULL AND finished_at IS NOT NULL)
        OR
        (status = 'settled' AND outcome IS NOT NULL AND error_code IS NULL
         AND finished_at IS NOT NULL)
        OR
        (status = 'failed' AND error_code IS NOT NULL AND finished_at IS NOT NULL)
    )
);

CREATE INDEX reconciliation_admission_claim_idx
    ON workflow_reconciliation.admissions (tenant_id, status, lease_until, updated_at);

COMMENT ON TABLE workflow_reconciliation.admissions IS
    'Mandatory newest-head admission units for source revisions with no direct target';
COMMENT ON TABLE workflow_reconciliation.admission_attempts IS
    'Frozen Retrieval snapshots and outcomes for source-head admission units';

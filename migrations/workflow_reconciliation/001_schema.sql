CREATE SCHEMA IF NOT EXISTS workflow_reconciliation;

CREATE TABLE workflow_reconciliation.scopes (
    tenant_id text NOT NULL,
    scope_id text NOT NULL CHECK (length(scope_id) > 0),
    trigger_kind text NOT NULL CHECK (
        trigger_kind IN ('source_revision', 'binding_correction', 'object_merge')
    ),
    subject_key text NOT NULL CHECK (length(subject_key) > 0),
    old_head_evidence_id text,
    new_head_evidence_id text,
    binding_id text,
    merge_id text,
    instruction text NOT NULL CHECK (length(btrim(instruction)) > 0),
    generation integer NOT NULL CHECK (generation >= 1),
    status text NOT NULL CHECK (status IN ('pending', 'running', 'complete', 'failed')),
    principal_digest char(64) NOT NULL,
    config_digest char(64) NOT NULL,
    last_error_code text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, scope_id),
    UNIQUE (tenant_id, trigger_kind, subject_key),
    CHECK (
        (
            trigger_kind = 'source_revision'
            AND old_head_evidence_id IS NOT NULL
            AND new_head_evidence_id IS NOT NULL
            AND binding_id IS NULL
            AND merge_id IS NULL
        )
        OR
        (
            trigger_kind = 'binding_correction'
            AND old_head_evidence_id IS NULL
            AND new_head_evidence_id IS NULL
            AND binding_id IS NOT NULL
            AND merge_id IS NULL
        )
        OR
        (
            trigger_kind = 'object_merge'
            AND old_head_evidence_id IS NULL
            AND new_head_evidence_id IS NULL
            AND binding_id IS NULL
            AND merge_id IS NOT NULL
        )
    ),
    CHECK (
        (status = 'complete' AND completed_at IS NOT NULL AND last_error_code IS NULL)
        OR
        (status = 'failed' AND completed_at IS NULL AND last_error_code IS NOT NULL)
        OR
        (status IN ('pending', 'running') AND completed_at IS NULL)
    )
);

CREATE TABLE workflow_reconciliation.triggers (
    tenant_id text NOT NULL,
    trigger_source text NOT NULL CHECK (trigger_source IN ('evidence', 'object')),
    event_id text NOT NULL CHECK (length(event_id) > 0),
    event_digest char(64) NOT NULL,
    scope_id text NOT NULL,
    generation integer NOT NULL CHECK (generation >= 1),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, trigger_source, event_id),
    FOREIGN KEY (tenant_id, scope_id)
        REFERENCES workflow_reconciliation.scopes (tenant_id, scope_id)
        ON DELETE RESTRICT
);

CREATE TABLE workflow_reconciliation.targets (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    impact_root_id text NOT NULL,
    proposition_id text NOT NULL,
    expected_version bigint NOT NULL CHECK (expected_version >= 1),
    required_generation integer NOT NULL CHECK (required_generation >= 1),
    settled_generation integer CHECK (settled_generation >= 1),
    status text NOT NULL CHECK (status IN ('pending', 'running', 'settled', 'failed')),
    current_attempt integer NOT NULL DEFAULT 0 CHECK (current_attempt >= 0),
    lease_until timestamptz,
    claimed_by text,
    last_outcome jsonb,
    last_error_code text,
    updated_at timestamptz NOT NULL,
    settled_at timestamptz,
    PRIMARY KEY (tenant_id, scope_id, impact_root_id),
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
            AND settled_generation = required_generation
            AND settled_at IS NOT NULL
            AND last_outcome IS NOT NULL
            AND last_error_code IS NULL
        )
        OR
        (
            status = 'failed'
            AND settled_generation IS NULL
            AND settled_at IS NULL
            AND last_error_code IS NOT NULL
        )
        OR
        (
            status IN ('pending', 'running')
            AND settled_generation IS NULL
            AND settled_at IS NULL
        )
    )
);

CREATE TABLE workflow_reconciliation.attempts (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    impact_root_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    generation integer NOT NULL CHECK (generation >= 1),
    semantic_run_id text NOT NULL CHECK (length(semantic_run_id) > 0),
    status text NOT NULL CHECK (status IN ('running', 'retryable', 'settled', 'failed')),
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    PRIMARY KEY (tenant_id, scope_id, impact_root_id, attempt_number),
    UNIQUE (tenant_id, semantic_run_id),
    FOREIGN KEY (tenant_id, scope_id, impact_root_id)
        REFERENCES workflow_reconciliation.targets (tenant_id, scope_id, impact_root_id)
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

CREATE INDEX reconciliation_target_claim_idx
    ON workflow_reconciliation.targets (tenant_id, status, lease_until, updated_at);

CREATE INDEX reconciliation_scope_coverage_idx
    ON workflow_reconciliation.scopes (tenant_id, status, updated_at);

COMMENT ON SCHEMA workflow_reconciliation IS
    'Owned exclusively by the Reconciliation workflow';
COMMENT ON TABLE workflow_reconciliation.scopes IS
    'Coalesced correction subject and latest mandatory-target generation';
COMMENT ON TABLE workflow_reconciliation.targets IS
    'Operational target accounts; canonical Proposition rows remain Semantic Ledger owned';
COMMENT ON TABLE workflow_reconciliation.attempts IS
    'Exact frozen Retrieval snapshots and terminal target-account receipts';

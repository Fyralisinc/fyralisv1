CREATE TABLE retrieval.code_index_jobs (
    tenant_id text NOT NULL,
    job_id text NOT NULL CHECK (job_id ~ '^cix_v1_[a-f0-9]{64}$'),
    generation_id text NOT NULL CHECK (generation_id ~ '^gix_v1_[a-f0-9]{64}$'),
    source_instance_id text NOT NULL CHECK (length(btrim(source_instance_id)) > 0),
    connector_installation_id text NOT NULL
        CHECK (length(btrim(connector_installation_id)) > 0),
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    provider_repository_id bigint NOT NULL CHECK (provider_repository_id >= 1),
    repository_commit_sha char(40) NOT NULL CHECK (repository_commit_sha ~ '^[a-f0-9]{40}$'),
    branch_role text NOT NULL CHECK (branch_role IN ('default', 'pull_request_head_overlay')),
    generation_identity jsonb NOT NULL CHECK (jsonb_typeof(generation_identity) = 'object'),
    custody_key text NOT NULL CHECK (length(btrim(custody_key)) > 0),
    custody_digest char(64) NOT NULL CHECK (custody_digest ~ '^[a-f0-9]{64}$'),
    maximum_file_bytes integer NOT NULL CHECK (maximum_file_bytes = 1000000),
    maximum_inventory_files integer NOT NULL CHECK (maximum_inventory_files = 100000),
    maximum_inventory_bytes bigint NOT NULL CHECK (maximum_inventory_bytes = 2000000000),
    expected_current_generation_id text,
    state text NOT NULL CHECK (
        state IN (
            'QUEUED', 'RUNNING', 'CANCEL_REQUESTED', 'COMPLETE', 'FAILED',
            'CANCELLED', 'SUPERSEDED'
        )
    ),
    attempt_number integer NOT NULL DEFAULT 0 CHECK (attempt_number >= 0),
    lease_owner text,
    lease_expires_at timestamptz,
    last_failure_code text,
    requested_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, job_id),
    UNIQUE (tenant_id, generation_id),
    CHECK (expected_current_generation_id IS NULL OR expected_current_generation_id ~ '^gix_v1_[a-f0-9]{64}$'),
    CHECK (
        (state IN ('RUNNING', 'CANCEL_REQUESTED')
            AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
        OR
        (state NOT IN ('RUNNING', 'CANCEL_REQUESTED')
            AND lease_owner IS NULL AND lease_expires_at IS NULL)
    ),
    CHECK (
        (state IN ('COMPLETE', 'CANCELLED', 'SUPERSEDED') AND completed_at IS NOT NULL)
        OR
        (state NOT IN ('COMPLETE', 'CANCELLED', 'SUPERSEDED') AND completed_at IS NULL)
    )
);

CREATE INDEX code_index_jobs_claim_idx
    ON retrieval.code_index_jobs (state, lease_expires_at, requested_at, tenant_id, job_id);

CREATE TABLE retrieval.code_index_attempts (
    tenant_id text NOT NULL,
    job_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    worker_id text NOT NULL CHECK (length(btrim(worker_id)) > 0),
    state text NOT NULL CHECK (
        state IN ('RUNNING', 'COMPLETE', 'FAILED', 'CANCELLED', 'SUPERSEDED')
    ),
    failure_code text,
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, job_id, attempt_number),
    FOREIGN KEY (tenant_id, job_id)
        REFERENCES retrieval.code_index_jobs (tenant_id, job_id)
        ON DELETE RESTRICT,
    CHECK (
        (state = 'RUNNING' AND completed_at IS NULL AND failure_code IS NULL)
        OR
        (state <> 'RUNNING' AND completed_at IS NOT NULL)
    )
);

CREATE TABLE retrieval.code_index_controls (
    tenant_id text NOT NULL,
    job_id text NOT NULL,
    control_sequence integer NOT NULL CHECK (control_sequence >= 1),
    action text NOT NULL CHECK (action IN ('CANCEL', 'RETRY')),
    requested_by text NOT NULL CHECK (length(btrim(requested_by)) > 0),
    requested_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, job_id, control_sequence),
    FOREIGN KEY (tenant_id, job_id)
        REFERENCES retrieval.code_index_jobs (tenant_id, job_id)
        ON DELETE RESTRICT
);

COMMENT ON TABLE retrieval.code_index_jobs IS
    'Durable exact-snapshot code-index jobs; custody contents remain outside PostgreSQL';
COMMENT ON TABLE retrieval.code_index_attempts IS
    'Content-free code-index worker attempt lifecycle receipts';
COMMENT ON TABLE retrieval.code_index_controls IS
    'Audited operator cancellation and retry requests for rebuildable code indexes';

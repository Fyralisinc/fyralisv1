ALTER TABLE retrieval.embedding_generations
    ADD COLUMN target_semantic_version bigint,
    ADD COLUMN target_evidence_sequence bigint;

UPDATE retrieval.embedding_generations
SET target_semantic_version = indexed_semantic_version,
    target_evidence_sequence = indexed_evidence_sequence,
    status = CASE WHEN status = 'building' THEN 'retiring' ELSE status END;

ALTER TABLE retrieval.embedding_generations
    ALTER COLUMN target_semantic_version SET NOT NULL,
    ALTER COLUMN target_evidence_sequence SET NOT NULL,
    ADD CONSTRAINT embedding_generation_target_semantic_nonnegative
        CHECK (target_semantic_version >= 0),
    ADD CONSTRAINT embedding_generation_target_evidence_nonnegative
        CHECK (target_evidence_sequence >= 0),
    ADD CONSTRAINT embedding_generation_index_within_target
        CHECK (
            indexed_semantic_version <= target_semantic_version
            AND indexed_evidence_sequence <= target_evidence_sequence
        );

CREATE TABLE retrieval.signal_index_jobs (
    tenant_id text NOT NULL,
    job_id text NOT NULL CHECK (job_id ~ '^six_v1_[a-f0-9]{64}$'),
    generation_id text NOT NULL,
    replaces_generation_id text,
    model_id text NOT NULL CHECK (length(btrim(model_id)) > 0),
    model_digest char(64) NOT NULL CHECK (model_digest ~ '^[a-f0-9]{64}$'),
    dimensions integer NOT NULL CHECK (dimensions = 512),
    target_semantic_version bigint NOT NULL CHECK (target_semantic_version >= 0),
    target_evidence_sequence bigint NOT NULL CHECK (target_evidence_sequence >= 0),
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
    FOREIGN KEY (tenant_id, generation_id)
        REFERENCES retrieval.embedding_generations (tenant_id, generation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, replaces_generation_id)
        REFERENCES retrieval.embedding_generations (tenant_id, generation_id)
        ON DELETE RESTRICT,
    CHECK (replaces_generation_id IS NULL OR replaces_generation_id <> generation_id),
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

CREATE INDEX signal_index_jobs_claim_idx
    ON retrieval.signal_index_jobs (state, lease_expires_at, requested_at, tenant_id, job_id);

CREATE TABLE retrieval.signal_index_attempts (
    tenant_id text NOT NULL,
    job_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    worker_id text NOT NULL CHECK (length(btrim(worker_id)) > 0),
    state text NOT NULL CHECK (
        state IN ('RUNNING', 'COMPLETE', 'FAILED', 'CANCELLED', 'SUPERSEDED')
    ),
    embedded_propositions integer NOT NULL DEFAULT 0 CHECK (embedded_propositions >= 0),
    embedded_evidence integer NOT NULL DEFAULT 0 CHECK (embedded_evidence >= 0),
    failure_code text,
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, job_id, attempt_number),
    FOREIGN KEY (tenant_id, job_id)
        REFERENCES retrieval.signal_index_jobs (tenant_id, job_id)
        ON DELETE RESTRICT,
    CHECK (
        (state = 'RUNNING' AND completed_at IS NULL AND failure_code IS NULL)
        OR
        (state <> 'RUNNING' AND completed_at IS NOT NULL)
    )
);

CREATE TABLE retrieval.signal_index_controls (
    tenant_id text NOT NULL,
    job_id text NOT NULL,
    control_sequence integer NOT NULL CHECK (control_sequence >= 1),
    action text NOT NULL CHECK (action IN ('CANCEL', 'RETRY')),
    requested_by text NOT NULL CHECK (length(btrim(requested_by)) > 0),
    requested_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, job_id, control_sequence),
    FOREIGN KEY (tenant_id, job_id)
        REFERENCES retrieval.signal_index_jobs (tenant_id, job_id)
        ON DELETE RESTRICT
);

COMMENT ON TABLE retrieval.signal_index_jobs IS
    'Durable source-neutral Evidence/Proposition embedding jobs with immutable cutoffs';
COMMENT ON TABLE retrieval.signal_index_attempts IS
    'Content-free signal-index worker attempt and checkpoint lifecycle receipts';
COMMENT ON TABLE retrieval.signal_index_controls IS
    'Audited operator cancellation and retry requests for derived signal indexes';

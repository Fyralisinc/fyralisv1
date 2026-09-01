ALTER TABLE semantic_runs.runs
    ADD COLUMN investigation_context jsonb;

CREATE TABLE semantic_runs.investigations (
    tenant_id text NOT NULL,
    investigation_id text NOT NULL CHECK (length(investigation_id) > 0),
    question text NOT NULL CHECK (length(btrim(question)) BETWEEN 1 AND 500),
    normalized_question text NOT NULL CHECK (length(normalized_question) > 0),
    status text NOT NULL CHECK (status IN ('open', 'resolved', 'rejected', 'expired')),
    access_compartments text[] NOT NULL DEFAULT '{}',
    created_by_run text NOT NULL,
    creation_ordinal integer NOT NULL CHECK (creation_ordinal >= 1),
    created_at timestamptz NOT NULL,
    created_evidence_sequence bigint NOT NULL CHECK (created_evidence_sequence >= 1),
    last_matched_evidence_sequence bigint NOT NULL CHECK (last_matched_evidence_sequence >= 1),
    last_evaluated_evidence_sequence bigint NOT NULL CHECK (last_evaluated_evidence_sequence >= 1),
    expires_after_evidence_sequence bigint NOT NULL CHECK (expires_after_evidence_sequence >= 1),
    closed_by_run text,
    closed_at timestamptz,
    close_reason text,
    last_effect_run text,
    last_effect_ordinal integer CHECK (last_effect_ordinal >= 1),
    last_effect_disposition text CHECK (
        last_effect_disposition IN ('keep_open', 'resolved', 'rejected')
    ),
    last_effect_digest text CHECK (last_effect_digest ~ '^[a-f0-9]{64}$'),
    search_document tsvector GENERATED ALWAYS AS (
        to_tsvector('simple', normalized_question)
    ) STORED,
    PRIMARY KEY (tenant_id, investigation_id),
    UNIQUE (tenant_id, created_by_run, creation_ordinal),
    FOREIGN KEY (tenant_id, created_by_run)
        REFERENCES semantic_runs.runs (tenant_id, semantic_run_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, closed_by_run)
        REFERENCES semantic_runs.runs (tenant_id, semantic_run_id)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'open' AND closed_by_run IS NULL AND closed_at IS NULL AND close_reason IS NULL)
        OR
        (status <> 'open' AND closed_by_run IS NOT NULL AND closed_at IS NOT NULL
         AND close_reason IS NOT NULL)
    ),
    CHECK (
        (last_effect_run IS NULL AND last_effect_ordinal IS NULL
         AND last_effect_disposition IS NULL AND last_effect_digest IS NULL)
        OR
        (last_effect_run IS NOT NULL AND last_effect_ordinal IS NOT NULL
         AND last_effect_disposition IS NOT NULL AND last_effect_digest IS NOT NULL)
    )
);

CREATE UNIQUE INDEX semantic_investigations_open_question
    ON semantic_runs.investigations (
        tenant_id,
        normalized_question,
        access_compartments
    )
    WHERE status = 'open';

CREATE INDEX semantic_investigations_open_evaluation
    ON semantic_runs.investigations (
        tenant_id,
        last_evaluated_evidence_sequence,
        investigation_id
    )
    WHERE status = 'open';

CREATE INDEX semantic_investigations_search
    ON semantic_runs.investigations USING gin (search_document)
    WHERE status = 'open';

CREATE TABLE semantic_runs.investigation_seed_evidence (
    tenant_id text NOT NULL,
    investigation_id text NOT NULL,
    evidence_id text NOT NULL,
    evidence_sequence bigint NOT NULL CHECK (evidence_sequence >= 1),
    PRIMARY KEY (tenant_id, investigation_id, evidence_id),
    FOREIGN KEY (tenant_id, investigation_id)
        REFERENCES semantic_runs.investigations (tenant_id, investigation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE INDEX semantic_investigation_seed_evidence_lookup
    ON semantic_runs.investigation_seed_evidence (tenant_id, evidence_id, investigation_id);

COMMENT ON TABLE semantic_runs.investigations IS
    'Access-controlled noncanonical questions activated by future Evidence';
COMMENT ON TABLE semantic_runs.investigation_seed_evidence IS
    'Operational opening receipts only; never canonical Proposition basis';
COMMENT ON COLUMN semantic_runs.runs.investigation_context IS
    'Frozen run-local frontier activation used for deterministic replay';

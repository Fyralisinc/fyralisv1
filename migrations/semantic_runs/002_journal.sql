CREATE TABLE semantic_runs.runs (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL CHECK (length(semantic_run_id) > 0),
    mode text NOT NULL CHECK (mode IN ('assimilate', 'reconcile', 'question')),
    request_digest char(64) NOT NULL,
    context_digest char(64) NOT NULL,
    config_digest char(64) NOT NULL,
    provider_id text NOT NULL CHECK (length(provider_id) > 0),
    model_version text NOT NULL CHECK (length(model_version) > 0),
    prompt_version text NOT NULL CHECK (length(prompt_version) > 0),
    protocol_version text NOT NULL CHECK (length(protocol_version) > 0),
    retrieval_version text NOT NULL CHECK (length(retrieval_version) > 0),
    visible_handles jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('active', 'model_inflight', 'completed')),
    semantic_calls integer NOT NULL DEFAULT 0 CHECK (semantic_calls >= 0),
    search_count integer NOT NULL DEFAULT 0 CHECK (search_count >= 0),
    repair_count integer NOT NULL DEFAULT 0 CHECK (repair_count >= 0),
    terminal_outcome jsonb,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, semantic_run_id),
    CHECK ((status = 'completed') = (terminal_outcome IS NOT NULL))
);

CREATE TABLE semantic_runs.attempts (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    attempt_id text NOT NULL CHECK (length(attempt_id) > 0),
    request_digest char(64) NOT NULL,
    status text NOT NULL CHECK (status IN ('inflight', 'completed', 'failed')),
    response_json jsonb,
    response_digest char(64),
    error_code text,
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, semantic_run_id, attempt_number),
    UNIQUE (tenant_id, attempt_id),
    FOREIGN KEY (tenant_id, semantic_run_id)
        REFERENCES semantic_runs.runs (tenant_id, semantic_run_id)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'inflight' AND response_json IS NULL AND response_digest IS NULL
         AND completed_at IS NULL)
        OR
        (status = 'completed' AND response_json IS NOT NULL AND response_digest IS NOT NULL
         AND completed_at IS NOT NULL)
        OR
        (status = 'failed' AND response_json IS NULL AND response_digest IS NULL
         AND completed_at IS NOT NULL AND error_code IS NOT NULL)
    )
);

CREATE TABLE semantic_runs.searches (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    search_ordinal integer NOT NULL CHECK (search_ordinal >= 1),
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    request_json jsonb NOT NULL,
    request_digest char(64) NOT NULL,
    result_digest char(64) NOT NULL,
    result_summary jsonb NOT NULL,
    completed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, semantic_run_id, search_ordinal),
    FOREIGN KEY (tenant_id, semantic_run_id, attempt_number)
        REFERENCES semantic_runs.attempts (tenant_id, semantic_run_id, attempt_number)
        ON DELETE RESTRICT
);

COMMENT ON TABLE semantic_runs.runs IS
    'Durable semantic state machine metadata and terminal acknowledgement receipt';
COMMENT ON TABLE semantic_runs.attempts IS
    'Strict provider responses or redacted error codes only; never private chain-of-thought';
COMMENT ON TABLE semantic_runs.searches IS
    'Search request plus content-redacted result receipt for deterministic recovery';

CREATE TABLE entity_resolution.ambiguity_cases (
    tenant_id text NOT NULL,
    ambiguity_case_id text NOT NULL CHECK (length(ambiguity_case_id) > 0),
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    context_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    observation_id text NOT NULL,
    candidate_set_id text NOT NULL,
    candidate_set_digest char(64) NOT NULL,
    shadow_receipt_id text NOT NULL,
    reasons text[] NOT NULL CHECK (
        cardinality(reasons) > 0
        AND reasons <@ ARRAY[
            'no_qualified_candidate',
            'candidate_tie',
            'hard_conflict',
            'incomplete_candidate_search',
            'below_resolution_threshold',
            'invalid_llm_output',
            'llm_ambiguous',
            'llm_conflict'
        ]::text[]
    ),
    candidate_search_complete boolean NOT NULL,
    has_hard_conflict boolean NOT NULL,
    candidate_references_json jsonb NOT NULL CHECK (
        jsonb_typeof(candidate_references_json) = 'array'
        AND jsonb_array_length(candidate_references_json) <= 100
    ),
    model_request_json jsonb NOT NULL CHECK (jsonb_typeof(model_request_json) = 'object'),
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL DEFAULT '{}',
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, ambiguity_case_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, candidate_set_id)
        REFERENCES entity_resolution.candidate_sets (tenant_id, candidate_set_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, shadow_receipt_id)
        REFERENCES entity_resolution.contextual_shadow_receipts
            (tenant_id, shadow_receipt_id)
        ON DELETE RESTRICT
);

CREATE INDEX ambiguity_cases_pending_idx
    ON entity_resolution.ambiguity_cases
        (tenant_id, created_at, ambiguity_case_id);

CREATE TABLE entity_resolution.ambiguity_attempts (
    tenant_id text NOT NULL,
    ambiguity_attempt_id text NOT NULL CHECK (length(ambiguity_attempt_id) > 0),
    ambiguity_case_id text NOT NULL,
    context_digest char(64) NOT NULL,
    model_id text NOT NULL CHECK (length(model_id) > 0),
    model_version text NOT NULL CHECK (length(model_version) > 0),
    model_digest char(64) NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'complete')),
    output_json jsonb,
    validated_resolution_json jsonb,
    error_message text,
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, ambiguity_attempt_id),
    UNIQUE (tenant_id, ambiguity_case_id, context_digest, model_digest),
    FOREIGN KEY (tenant_id, ambiguity_case_id)
        REFERENCES entity_resolution.ambiguity_cases (tenant_id, ambiguity_case_id)
        ON DELETE RESTRICT,
    CHECK (
        (
            status = 'running'
            AND output_json IS NULL
            AND validated_resolution_json IS NULL
            AND error_message IS NULL
            AND completed_at IS NULL
        )
        OR (
            status = 'complete'
            AND validated_resolution_json IS NOT NULL
            AND jsonb_typeof(validated_resolution_json) = 'object'
            AND (output_json IS NULL OR jsonb_typeof(output_json) = 'object')
            AND completed_at IS NOT NULL
        )
    )
);

CREATE INDEX ambiguity_attempts_case_idx
    ON entity_resolution.ambiguity_attempts
        (tenant_id, ambiguity_case_id, started_at, ambiguity_attempt_id);

COMMENT ON TABLE entity_resolution.ambiguity_cases IS
    'Immutable one-mention ambiguity contexts; batching never combines their model payloads';
COMMENT ON TABLE entity_resolution.ambiguity_attempts IS
    'At-most-once model attempts and deterministic two-state validation receipts';

ALTER TABLE entity_resolution.ambiguity_cases
    ADD COLUMN expected_current_binding_id text;

ALTER TABLE entity_resolution.runtime_jobs
    ADD COLUMN llm_resolution_count integer NOT NULL DEFAULT 0
        CHECK (llm_resolution_count >= 0);

ALTER TABLE entity_resolution.runtime_jobs
    DROP CONSTRAINT runtime_jobs_check1,
    ADD CHECK (
        observation_count = exact_link_count + contextual_link_count + review_count
            + unresolved_count + rejected_count + provisional_count + promotion_count
            + llm_resolution_count
    );

CREATE TABLE entity_resolution.ambiguity_effects (
    tenant_id text NOT NULL,
    ambiguity_effect_id text NOT NULL CHECK (length(ambiguity_effect_id) > 0),
    ambiguity_attempt_id text NOT NULL,
    ambiguity_case_id text NOT NULL,
    request_digest char(64) NOT NULL,
    result_json jsonb NOT NULL CHECK (jsonb_typeof(result_json) = 'object'),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, ambiguity_effect_id),
    UNIQUE (tenant_id, ambiguity_attempt_id),
    FOREIGN KEY (tenant_id, ambiguity_attempt_id)
        REFERENCES entity_resolution.ambiguity_attempts (tenant_id, ambiguity_attempt_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, ambiguity_case_id)
        REFERENCES entity_resolution.ambiguity_cases (tenant_id, ambiguity_case_id)
        ON DELETE RESTRICT
);

CREATE INDEX ambiguity_effects_case_idx
    ON entity_resolution.ambiguity_effects (tenant_id, ambiguity_case_id);

ALTER TABLE entity_resolution.provisional_resolution_operations
    DROP CONSTRAINT provisional_resolution_operations_authorization_basis_check,
    ADD CHECK (
        authorization_basis IN (
            'qualified_native_identifier',
            'qualified_independent_evidence',
            'reviewed'
        )
    ),
    DROP CONSTRAINT provisional_resolution_operations_check,
    ADD CHECK (
        (
            authorization_basis = 'reviewed'
            AND review_decision_id IS NOT NULL
        )
        OR (
            authorization_basis IN (
                'qualified_native_identifier',
                'qualified_independent_evidence'
            )
            AND review_decision_id IS NULL
        )
    );

COMMENT ON TABLE entity_resolution.ambiguity_effects IS
    'Crash-recoverable Object/provisional effects of deterministically validated LLM attempts';

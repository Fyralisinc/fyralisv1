CREATE TABLE entity_resolution.runtime_jobs (
    tenant_id text NOT NULL,
    runtime_job_id text NOT NULL CHECK (length(runtime_job_id) > 0),
    evidence_id text NOT NULL,
    activation_id text NOT NULL CHECK (length(activation_id) > 0),
    activation_version text NOT NULL CHECK (length(activation_version) > 0),
    activation text NOT NULL CHECK (
        activation IN ('exact_only', 'qualified_contextual', 'qualified_zero_seed')
    ),
    configuration_digest char(64) NOT NULL,
    request_digest char(64) NOT NULL,
    source_profile_id text NOT NULL CHECK (length(source_profile_id) > 0),
    source_profile_version integer NOT NULL CHECK (source_profile_version >= 1),
    extraction_id text,
    outcomes_json jsonb,
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL,
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    status text NOT NULL CHECK (status IN ('running', 'complete')),
    observation_count integer NOT NULL DEFAULT 0 CHECK (observation_count >= 0),
    exact_link_count integer NOT NULL DEFAULT 0 CHECK (exact_link_count >= 0),
    contextual_link_count integer NOT NULL DEFAULT 0 CHECK (contextual_link_count >= 0),
    review_count integer NOT NULL DEFAULT 0 CHECK (review_count >= 0),
    unresolved_count integer NOT NULL DEFAULT 0 CHECK (unresolved_count >= 0),
    rejected_count integer NOT NULL DEFAULT 0 CHECK (rejected_count >= 0),
    provisional_count integer NOT NULL DEFAULT 0 CHECK (provisional_count >= 0),
    promotion_count integer NOT NULL DEFAULT 0 CHECK (promotion_count >= 0),
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, runtime_job_id),
    UNIQUE (tenant_id, evidence_id, activation_id, activation_version),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, extraction_id)
        REFERENCES entity_resolution.extraction_receipts (tenant_id, extraction_id)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'running' AND extraction_id IS NULL AND outcomes_json IS NULL
            AND completed_at IS NULL)
        OR
        (status = 'complete' AND extraction_id IS NOT NULL
            AND jsonb_typeof(outcomes_json) = 'array' AND completed_at IS NOT NULL)
    ),
    CHECK (
        observation_count = exact_link_count + contextual_link_count + review_count
            + unresolved_count + rejected_count + provisional_count + promotion_count
    )
);

CREATE INDEX runtime_jobs_status_idx
    ON entity_resolution.runtime_jobs (tenant_id, status, started_at, runtime_job_id);

ALTER TABLE entity_resolution.review_effects
    DROP CONSTRAINT review_effects_effect_kind_check;

ALTER TABLE entity_resolution.review_effects
    ADD CONSTRAINT review_effects_effect_kind_check CHECK (
        effect_kind IN ('no_canonical_effect', 'stale_predecessor', 'binding', 'alias')
    );

ALTER TABLE entity_resolution.review_effects
    DROP CONSTRAINT review_effects_check;

ALTER TABLE entity_resolution.review_effects
    ADD CONSTRAINT review_effects_check CHECK (
        (
            effect_kind IN ('no_canonical_effect', 'stale_predecessor')
            AND object_command_id IS NULL
            AND object_result_json IS NULL
        )
        OR (
            effect_kind IN ('binding', 'alias')
            AND object_command_id IS NOT NULL
            AND object_result_json IS NOT NULL
            AND jsonb_typeof(object_result_json) = 'object'
        )
    );

CREATE TABLE entity_resolution.runtime_binding_predecessors (
    tenant_id text NOT NULL,
    runtime_job_id text NOT NULL,
    observation_id text NOT NULL,
    expected_binding_id text,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, runtime_job_id, observation_id),
    FOREIGN KEY (tenant_id, runtime_job_id)
        REFERENCES entity_resolution.runtime_jobs (tenant_id, runtime_job_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, expected_binding_id)
        REFERENCES objects.evidence_binding_decisions (tenant_id, binding_id)
        ON DELETE RESTRICT
);

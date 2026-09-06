CREATE TABLE entity_resolution.review_cases (
    tenant_id text NOT NULL,
    review_case_id text NOT NULL CHECK (length(review_case_id) > 0),
    candidate_set_id text NOT NULL,
    candidate_set_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    extraction_id text NOT NULL,
    observation_id text NOT NULL,
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 0),
    binding_cutoff bigint NOT NULL CHECK (binding_cutoff >= 0),
    expected_current_binding_id text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    open_request_digest char(64) NOT NULL,
    request_digest char(64) NOT NULL,
    opened_by text NOT NULL CHECK (length(opened_by) > 0),
    opened_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, review_case_id),
    UNIQUE (tenant_id, candidate_set_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, candidate_set_id)
        REFERENCES entity_resolution.candidate_sets (tenant_id, candidate_set_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, extraction_id, evidence_id)
        REFERENCES entity_resolution.extraction_receipts
            (tenant_id, extraction_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.review_decisions (
    tenant_id text NOT NULL,
    review_decision_id text NOT NULL CHECK (length(review_decision_id) > 0),
    review_case_id text NOT NULL,
    candidate_set_id text NOT NULL,
    candidate_set_digest char(64) NOT NULL,
    disposition text NOT NULL CHECK (
        disposition IN (
            'select_candidate',
            'select_existing_object',
            'leave_unresolved',
            'reject_extraction',
            'approve_alias',
            'reject_alias',
            'recommend_provisional'
        )
    ),
    selected_object_id text,
    alias_value text,
    reviewer_note text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    reviewed_by text NOT NULL CHECK (length(reviewed_by) > 0),
    reviewed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, review_decision_id),
    UNIQUE (tenant_id, review_case_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, review_case_id)
        REFERENCES entity_resolution.review_cases (tenant_id, review_case_id)
        ON DELETE RESTRICT,
    CHECK (
        (
            disposition IN (
                'select_candidate', 'select_existing_object', 'approve_alias', 'reject_alias'
            )
            AND selected_object_id IS NOT NULL
        )
        OR (
            disposition IN ('leave_unresolved', 'reject_extraction', 'recommend_provisional')
            AND selected_object_id IS NULL
        )
    ),
    CHECK (
        (disposition IN ('approve_alias', 'reject_alias') AND alias_value IS NOT NULL)
        OR (disposition NOT IN ('approve_alias', 'reject_alias') AND alias_value IS NULL)
    )
);

CREATE TABLE entity_resolution.review_effects (
    tenant_id text NOT NULL,
    review_effect_id text NOT NULL CHECK (length(review_effect_id) > 0),
    review_decision_id text NOT NULL,
    effect_kind text NOT NULL CHECK (
        effect_kind IN ('no_canonical_effect', 'binding', 'alias')
    ),
    object_command_id text,
    object_result_json jsonb,
    request_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, review_effect_id),
    UNIQUE (tenant_id, review_decision_id),
    UNIQUE (tenant_id, object_command_id),
    FOREIGN KEY (tenant_id, review_decision_id)
        REFERENCES entity_resolution.review_decisions (tenant_id, review_decision_id)
        ON DELETE RESTRICT,
    CHECK (
        (
            effect_kind = 'no_canonical_effect'
            AND object_command_id IS NULL
            AND object_result_json IS NULL
        )
        OR (
            effect_kind IN ('binding', 'alias')
            AND object_command_id IS NOT NULL
            AND object_result_json IS NOT NULL
            AND jsonb_typeof(object_result_json) = 'object'
        )
    )
);

COMMENT ON TABLE entity_resolution.review_cases IS
    'Immutable candidate review envelopes with an exact binding predecessor snapshot';
COMMENT ON TABLE entity_resolution.review_decisions IS
    'Append-only human dispositions; this table has no canonical write authority';
COMMENT ON TABLE entity_resolution.review_effects IS
    'Terminal receipts for public Object Registry commands or explicit no-effect decisions';

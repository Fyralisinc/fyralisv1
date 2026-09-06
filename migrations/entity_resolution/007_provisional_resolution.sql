ALTER TABLE entity_resolution.review_decisions
    DROP CONSTRAINT review_decisions_disposition_check,
    DROP CONSTRAINT review_decisions_check,
    ADD COLUMN selected_provisional_identity_id text,
    ADD CHECK (
        disposition IN (
            'select_candidate', 'select_existing_object', 'leave_unresolved',
            'reject_extraction', 'approve_alias', 'reject_alias',
            'recommend_provisional', 'approve_provisional_promotion',
            'approve_provisional_consolidation'
        )
    ),
    ADD CHECK (
        (
            disposition IN (
                'select_candidate', 'select_existing_object',
                'approve_alias', 'reject_alias'
            )
            AND selected_object_id IS NOT NULL
            AND selected_provisional_identity_id IS NULL
        )
        OR (
            disposition = 'approve_provisional_consolidation'
            AND num_nonnulls(selected_object_id, selected_provisional_identity_id) = 1
        )
        OR (
            disposition IN (
                'leave_unresolved', 'reject_extraction', 'recommend_provisional',
                'approve_provisional_promotion'
            )
            AND selected_object_id IS NULL
            AND selected_provisional_identity_id IS NULL
        )
    );

ALTER TABLE entity_resolution.provisional_identity_decisions
    DROP CONSTRAINT provisional_identity_decisions_status_check,
    DROP CONSTRAINT provisional_identity_decisions_check,
    ADD COLUMN canonical_object_id text,
    ADD COLUMN target_provisional_identity_id text,
    ADD COLUMN resolution_operation_id text,
    ADD CHECK (status IN ('open', 'promoted', 'consolidated', 'rejected', 'expired')),
    ADD CHECK (
        (decision_version = 1 AND status = 'open' AND supersedes_decision_id IS NULL)
        OR (decision_version > 1 AND status <> 'open' AND supersedes_decision_id IS NOT NULL)
    ),
    ADD CHECK (
        (
            status = 'promoted'
            AND canonical_object_id IS NOT NULL
            AND target_provisional_identity_id IS NULL
            AND resolution_operation_id IS NOT NULL
        )
        OR (
            status = 'consolidated'
            AND num_nonnulls(canonical_object_id, target_provisional_identity_id) = 1
            AND resolution_operation_id IS NOT NULL
        )
        OR (
            status IN ('open', 'rejected', 'expired')
            AND canonical_object_id IS NULL
            AND target_provisional_identity_id IS NULL
            AND resolution_operation_id IS NULL
        )
    ),
    ADD FOREIGN KEY (tenant_id, target_provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities
            (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT;

CREATE OR REPLACE VIEW entity_resolution.current_provisional_identity_decisions AS
SELECT decision.*
FROM entity_resolution.provisional_identity_decisions AS decision
WHERE NOT EXISTS (
    SELECT 1
    FROM entity_resolution.provisional_identity_decisions AS successor
    WHERE successor.tenant_id = decision.tenant_id
      AND successor.supersedes_decision_id = decision.provisional_decision_id
);

CREATE TABLE entity_resolution.provisional_resolution_operations (
    tenant_id text NOT NULL,
    resolution_operation_id text NOT NULL CHECK (length(resolution_operation_id) > 0),
    source_provisional_identity_id text NOT NULL,
    expected_source_decision_id text NOT NULL,
    resolution_kind text NOT NULL CHECK (
        resolution_kind IN (
            'promote_new_object',
            'consolidate_canonical_object',
            'consolidate_provisional_identity'
        )
    ),
    authorization_basis text NOT NULL CHECK (
        authorization_basis IN ('qualified_native_identifier', 'reviewed')
    ),
    promotion_policy_id text NOT NULL CHECK (length(promotion_policy_id) > 0),
    promotion_policy_version text NOT NULL CHECK (length(promotion_policy_version) > 0),
    promotion_policy_digest char(64) NOT NULL,
    qualification_digest char(64) NOT NULL,
    binding_plan_json jsonb NOT NULL CHECK (jsonb_typeof(binding_plan_json) = 'array'),
    review_decision_id text,
    target_object_id text,
    target_provisional_identity_id text,
    expected_target_decision_id text,
    registration_source_reference_json jsonb,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL DEFAULT '{}',
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, resolution_operation_id),
    UNIQUE (tenant_id, source_provisional_identity_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, source_provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities
            (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, expected_source_decision_id)
        REFERENCES entity_resolution.provisional_identity_decisions
            (tenant_id, provisional_decision_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, review_decision_id)
        REFERENCES entity_resolution.review_decisions (tenant_id, review_decision_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, target_provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities
            (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, expected_target_decision_id)
        REFERENCES entity_resolution.provisional_identity_decisions
            (tenant_id, provisional_decision_id)
        ON DELETE RESTRICT,
    CHECK (
        (
            authorization_basis = 'reviewed'
            AND review_decision_id IS NOT NULL
        )
        OR (
            authorization_basis = 'qualified_native_identifier'
            AND review_decision_id IS NULL
        )
    ),
    CHECK (
        (
            resolution_kind = 'promote_new_object'
            AND target_object_id IS NULL
            AND target_provisional_identity_id IS NULL
            AND expected_target_decision_id IS NULL
            AND jsonb_array_length(binding_plan_json) > 0
        )
        OR (
            resolution_kind = 'consolidate_canonical_object'
            AND target_object_id IS NOT NULL
            AND target_provisional_identity_id IS NULL
            AND expected_target_decision_id IS NULL
            AND jsonb_array_length(binding_plan_json) > 0
        )
        OR (
            resolution_kind = 'consolidate_provisional_identity'
            AND target_object_id IS NULL
            AND target_provisional_identity_id IS NOT NULL
            AND expected_target_decision_id IS NOT NULL
            AND jsonb_array_length(binding_plan_json) = 0
        )
    ),
    CHECK (
        registration_source_reference_json IS NULL
        OR jsonb_typeof(registration_source_reference_json) = 'object'
    )
);

CREATE TABLE entity_resolution.provisional_resolution_effects (
    tenant_id text NOT NULL,
    resolution_effect_id text NOT NULL CHECK (length(resolution_effect_id) > 0),
    resolution_operation_id text NOT NULL,
    effect_kind text NOT NULL CHECK (effect_kind IN ('object_registration', 'binding')),
    effect_key text NOT NULL CHECK (length(effect_key) > 0),
    object_command_id text NOT NULL CHECK (length(object_command_id) > 0),
    object_result_json jsonb NOT NULL CHECK (jsonb_typeof(object_result_json) = 'object'),
    request_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, resolution_effect_id),
    UNIQUE (tenant_id, resolution_operation_id, effect_key),
    UNIQUE (tenant_id, object_command_id),
    FOREIGN KEY (tenant_id, resolution_operation_id)
        REFERENCES entity_resolution.provisional_resolution_operations
            (tenant_id, resolution_operation_id)
        ON DELETE RESTRICT
);

CREATE INDEX provisional_resolution_effects_operation_idx
    ON entity_resolution.provisional_resolution_effects
        (tenant_id, resolution_operation_id, effect_kind, effect_key);

COMMENT ON TABLE entity_resolution.provisional_resolution_operations IS
    'Durable promotion/consolidation intents recorded before public Object commands';
COMMENT ON TABLE entity_resolution.provisional_resolution_effects IS
    'Append-only receipts for replayable Object registration and binding effects';

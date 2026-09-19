CREATE TABLE entity_resolution.promotion_assessments (
    tenant_id text NOT NULL,
    assessment_id text NOT NULL CHECK (length(assessment_id) > 0),
    provisional_identity_id text NOT NULL,
    expected_current_decision_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    evidence_set_digest char(64) NOT NULL,
    evidence_ids text[] NOT NULL CHECK (cardinality(evidence_ids) BETWEEN 1 AND 64),
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 0),
    binding_cutoff bigint NOT NULL CHECK (binding_cutoff >= 0),
    policy_id text NOT NULL CHECK (length(policy_id) > 0),
    policy_version text NOT NULL CHECK (length(policy_version) > 0),
    policy_digest char(64) NOT NULL,
    calibration_id text NOT NULL CHECK (length(calibration_id) > 0),
    calibration_version text NOT NULL CHECK (length(calibration_version) > 0),
    calibration_digest char(64) NOT NULL,
    mode text NOT NULL CHECK (mode IN ('shadow', 'active')),
    decision text NOT NULL CHECK (decision IN ('promote_new_object', 'remain_ambiguous')),
    reason_codes text[] NOT NULL CHECK (cardinality(reason_codes) >= 1),
    verified_references_json jsonb NOT NULL CHECK (jsonb_typeof(verified_references_json) = 'array'),
    hard_conflicts_json jsonb NOT NULL CHECK (jsonb_typeof(hard_conflicts_json) = 'array'),
    roots_json jsonb NOT NULL CHECK (jsonb_typeof(roots_json) = 'array'),
    graph_summary_json jsonb NOT NULL CHECK (jsonb_typeof(graph_summary_json) = 'object'),
    candidates_json jsonb NOT NULL CHECK (jsonb_typeof(candidates_json) = 'array'),
    candidate_search_truncated boolean NOT NULL,
    cohesion_lower_micro_nats bigint NOT NULL,
    effective_root_numerator numeric(30, 0) NOT NULL CHECK (effective_root_numerator >= 0),
    effective_root_denominator numeric(30, 0) NOT NULL CHECK (effective_root_denominator >= 0),
    source_diversity_numerator numeric(30, 0) NOT NULL CHECK (source_diversity_numerator >= 0),
    source_diversity_denominator numeric(30, 0) NOT NULL CHECK (source_diversity_denominator >= 0),
    minimum_medoid_edge_micro_nats bigint NOT NULL,
    assessment_digest char(64) NOT NULL,
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL DEFAULT '{}',
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, assessment_id),
    UNIQUE (tenant_id, command_id),
    UNIQUE (
        tenant_id, provisional_identity_id, expected_current_decision_id,
        evidence_set_digest, object_registry_version, binding_cutoff,
        policy_digest, calibration_digest, mode
    ),
    FOREIGN KEY (tenant_id, provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, expected_current_decision_id)
        REFERENCES entity_resolution.provisional_identity_decisions (tenant_id, provisional_decision_id)
        ON DELETE RESTRICT,
    CHECK (
        decision <> 'promote_new_object'
        OR (
            candidate_search_truncated = false
            AND jsonb_array_length(hard_conflicts_json) = 0
            AND reason_codes = ARRAY['qualified_sequential_evidence']::text[]
        )
    )
);

CREATE INDEX promotion_assessments_provisional_idx
    ON entity_resolution.promotion_assessments
        (tenant_id, provisional_identity_id, recorded_at, assessment_id);

COMMENT ON TABLE entity_resolution.promotion_assessments IS
    'Immutable, noncanonical CSEP shadow/active decisions; rows never create Objects or bindings';

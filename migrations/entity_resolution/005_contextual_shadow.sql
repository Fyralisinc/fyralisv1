CREATE TABLE entity_resolution.contextual_shadow_receipts (
    tenant_id text NOT NULL,
    shadow_receipt_id text NOT NULL CHECK (length(shadow_receipt_id) > 0),
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    extraction_id text NOT NULL,
    observation_id text NOT NULL,
    candidate_set_id text NOT NULL,
    candidate_set_digest char(64) NOT NULL,
    scorer_id text NOT NULL CHECK (length(scorer_id) > 0),
    scorer_version text NOT NULL CHECK (length(scorer_version) > 0),
    scorer_configuration_digest char(64) NOT NULL,
    calibration_id text NOT NULL CHECK (length(calibration_id) > 0),
    calibration_version text NOT NULL CHECK (length(calibration_version) > 0),
    calibration_digest char(64) NOT NULL,
    policy_id text NOT NULL CHECK (length(policy_id) > 0),
    policy_version text NOT NULL CHECK (length(policy_version) > 0),
    policy_digest char(64) NOT NULL,
    pair_score_count integer NOT NULL CHECK (
        pair_score_count >= 0 AND pair_score_count <= 100
    ),
    pair_scores_json jsonb NOT NULL CHECK (jsonb_typeof(pair_scores_json) = 'array'),
    exact_decision_json jsonb NOT NULL CHECK (jsonb_typeof(exact_decision_json) = 'object'),
    candidate_decision_json jsonb NOT NULL CHECK (
        jsonb_typeof(candidate_decision_json) = 'object'
    ),
    contextual_decision_json jsonb NOT NULL CHECK (
        jsonb_typeof(contextual_decision_json) = 'object'
    ),
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL DEFAULT '{}',
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, shadow_receipt_id),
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

CREATE INDEX entity_resolution_contextual_shadow_candidate_idx
    ON entity_resolution.contextual_shadow_receipts
        (tenant_id, candidate_set_id, recorded_at, shadow_receipt_id);

COMMENT ON TABLE entity_resolution.contextual_shadow_receipts IS
    'Immutable exact/candidate/contextual comparisons; shadow recommendations confer no authority';

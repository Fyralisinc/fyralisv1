CREATE TABLE entity_resolution.provisional_identities (
    tenant_id text NOT NULL,
    provisional_identity_id text NOT NULL CHECK (length(provisional_identity_id) > 0),
    shadow_receipt_id text NOT NULL,
    candidate_set_id text NOT NULL,
    candidate_set_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    extraction_id text NOT NULL,
    observation_id text NOT NULL,
    candidate_kind text NOT NULL CHECK (
        candidate_kind IN ('person', 'organization', 'project', 'system', 'document', 'other')
    ),
    proposed_name text NOT NULL CHECK (length(btrim(proposed_name)) > 0),
    normalized_name text NOT NULL CHECK (length(normalized_name) > 0),
    source_profile_id text NOT NULL CHECK (length(source_profile_id) > 0),
    source_profile_version bigint NOT NULL CHECK (source_profile_version >= 1),
    source_profile_digest char(64) NOT NULL,
    formation_policy_id text NOT NULL CHECK (length(formation_policy_id) > 0),
    formation_policy_version text NOT NULL CHECK (length(formation_policy_version) > 0),
    formation_policy_digest char(64) NOT NULL,
    qualification_digest char(64) NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL DEFAULT '{}',
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, provisional_identity_id),
    UNIQUE (tenant_id, shadow_receipt_id, formation_policy_digest),
    FOREIGN KEY (tenant_id, shadow_receipt_id)
        REFERENCES entity_resolution.contextual_shadow_receipts (tenant_id, shadow_receipt_id)
        ON DELETE RESTRICT,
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

CREATE INDEX provisional_identities_name_idx
    ON entity_resolution.provisional_identities
        (tenant_id, normalized_name, candidate_kind, provisional_identity_id);

CREATE TABLE entity_resolution.provisional_identity_decisions (
    tenant_id text NOT NULL,
    provisional_decision_id text NOT NULL CHECK (length(provisional_decision_id) > 0),
    provisional_identity_id text NOT NULL,
    decision_version bigint NOT NULL CHECK (decision_version >= 1),
    status text NOT NULL CHECK (status IN ('open', 'rejected', 'expired')),
    reason text NOT NULL CHECK (length(btrim(reason)) > 0),
    supersedes_decision_id text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, provisional_decision_id),
    UNIQUE (tenant_id, provisional_identity_id, decision_version),
    UNIQUE (tenant_id, supersedes_decision_id),
    FOREIGN KEY (tenant_id, provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities
            (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, supersedes_decision_id)
        REFERENCES entity_resolution.provisional_identity_decisions
            (tenant_id, provisional_decision_id)
        ON DELETE RESTRICT,
    CHECK (
        (decision_version = 1 AND status = 'open' AND supersedes_decision_id IS NULL)
        OR (decision_version > 1 AND status <> 'open' AND supersedes_decision_id IS NOT NULL)
    )
);

CREATE VIEW entity_resolution.current_provisional_identity_decisions AS
SELECT decision.*
FROM entity_resolution.provisional_identity_decisions AS decision
WHERE NOT EXISTS (
    SELECT 1
    FROM entity_resolution.provisional_identity_decisions AS successor
    WHERE successor.tenant_id = decision.tenant_id
      AND successor.supersedes_decision_id = decision.provisional_decision_id
);

CREATE TABLE entity_resolution.provisional_identity_observations (
    tenant_id text NOT NULL,
    provisional_observation_id text NOT NULL CHECK (length(provisional_observation_id) > 0),
    provisional_identity_id text NOT NULL,
    observation_id text NOT NULL,
    evidence_id text NOT NULL,
    extraction_id text NOT NULL,
    role text NOT NULL CHECK (role IN ('origin', 'supporting')),
    independence_key text NOT NULL CHECK (length(independence_key) > 0),
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, provisional_observation_id),
    UNIQUE (tenant_id, provisional_identity_id, observation_id),
    FOREIGN KEY (tenant_id, provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities
            (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, extraction_id, evidence_id)
        REFERENCES entity_resolution.extraction_receipts
            (tenant_id, extraction_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE INDEX provisional_observations_independence_idx
    ON entity_resolution.provisional_identity_observations
        (tenant_id, provisional_identity_id, independence_key, provisional_observation_id);

CREATE TABLE entity_resolution.provisional_formation_commands (
    tenant_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    provisional_identity_id text NOT NULL,
    disposition text NOT NULL CHECK (disposition IN ('formed', 'existing')),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id),
    FOREIGN KEY (tenant_id, provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities
            (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.provisional_observation_commands (
    tenant_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    provisional_observation_id text NOT NULL,
    disposition text NOT NULL CHECK (disposition IN ('recorded', 'existing')),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id),
    FOREIGN KEY (tenant_id, provisional_observation_id)
        REFERENCES entity_resolution.provisional_identity_observations
            (tenant_id, provisional_observation_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.provisional_transition_commands (
    tenant_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    provisional_identity_id text NOT NULL,
    provisional_decision_id text NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id),
    FOREIGN KEY (tenant_id, provisional_identity_id)
        REFERENCES entity_resolution.provisional_identities
            (tenant_id, provisional_identity_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, provisional_decision_id)
        REFERENCES entity_resolution.provisional_identity_decisions
            (tenant_id, provisional_decision_id)
        ON DELETE RESTRICT
);

COMMENT ON TABLE entity_resolution.provisional_identities IS
    'Contained noncanonical identities; rows are never Object IDs or canonical authority';
COMMENT ON TABLE entity_resolution.provisional_identity_observations IS
    'Evidence-anchored provisional support; source-item roots remain explicit for deduplication';

CREATE TABLE entity_resolution.candidate_sets (
    tenant_id text NOT NULL,
    candidate_set_id text NOT NULL CHECK (length(candidate_set_id) > 0),
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    extraction_id text NOT NULL,
    observation_id text NOT NULL,
    generator_version text NOT NULL CHECK (length(generator_version) > 0),
    normalizer_version text NOT NULL CHECK (length(normalizer_version) > 0),
    configuration_digest char(64) NOT NULL,
    identity_snapshot_digest char(64) NOT NULL,
    candidate_set_digest char(64) NOT NULL,
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 0),
    binding_cutoff bigint NOT NULL CHECK (binding_cutoff >= 0),
    object_scan_limit integer NOT NULL CHECK (
        object_scan_limit >= 1 AND object_scan_limit <= 10000
    ),
    object_scan_truncated boolean NOT NULL,
    top_k integer NOT NULL CHECK (top_k >= 1 AND top_k <= 100),
    candidate_count integer NOT NULL CHECK (
        candidate_count >= 0 AND candidate_count <= top_k
    ),
    candidates_json jsonb NOT NULL CHECK (jsonb_typeof(candidates_json) = 'array'),
    hard_conflicts_json jsonb NOT NULL CHECK (jsonb_typeof(hard_conflicts_json) = 'array'),
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL DEFAULT '{}',
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, candidate_set_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, extraction_id, evidence_id)
        REFERENCES entity_resolution.extraction_receipts
            (tenant_id, extraction_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE INDEX entity_resolution_candidate_sets_observation_idx
    ON entity_resolution.candidate_sets
        (tenant_id, observation_id, recorded_at, candidate_set_id);

COMMENT ON TABLE entity_resolution.candidate_sets IS
    'Immutable bounded candidate snapshots; candidates never confer canonical binding authority';

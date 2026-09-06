CREATE SCHEMA IF NOT EXISTS entity_resolution;
COMMENT ON SCHEMA entity_resolution IS
    'Owned exclusively by the noncanonical Entity Resolution component';

CREATE TABLE entity_resolution.extraction_receipts (
    tenant_id text NOT NULL,
    extraction_id text NOT NULL CHECK (length(extraction_id) > 0),
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    source_profile_id text NOT NULL CHECK (length(source_profile_id) > 0),
    source_profile_version bigint NOT NULL CHECK (source_profile_version >= 1),
    source_profile_digest char(64) NOT NULL,
    source_profile_json jsonb NOT NULL,
    pipeline_version text NOT NULL CHECK (length(pipeline_version) > 0),
    configuration_digest char(64) NOT NULL,
    principal_id text NOT NULL CHECK (length(principal_id) > 0),
    principal_compartments text[] NOT NULL DEFAULT '{}',
    access_policy_version bigint NOT NULL CHECK (access_policy_version >= 1),
    disposition text NOT NULL CHECK (disposition IN ('mentions_observed', 'no_mentions')),
    observation_count integer NOT NULL CHECK (observation_count >= 0),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, extraction_id),
    UNIQUE (tenant_id, command_id),
    UNIQUE (tenant_id, extraction_id, evidence_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    CHECK (
        (disposition = 'mentions_observed' AND observation_count > 0)
        OR (disposition = 'no_mentions' AND observation_count = 0)
    )
);

CREATE TABLE entity_resolution.mention_observations (
    tenant_id text NOT NULL,
    observation_id text NOT NULL CHECK (length(observation_id) > 0),
    extraction_id text NOT NULL,
    evidence_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    mention_text text NOT NULL CHECK (length(btrim(mention_text)) > 0),
    mention_start integer NOT NULL CHECK (mention_start >= 0),
    mention_end integer NOT NULL CHECK (mention_end > mention_start),
    extraction_method text NOT NULL CHECK (extraction_method IN ('source_native', 'generic')),
    extractor_id text NOT NULL CHECK (length(extractor_id) > 0),
    extractor_version text NOT NULL CHECK (length(extractor_version) > 0),
    candidate_kinds text[] NOT NULL CHECK (
        cardinality(candidate_kinds) > 0
        AND candidate_kinds <@ ARRAY[
            'person', 'organization', 'project', 'system', 'document', 'other'
        ]::text[]
    ),
    native_source_instance_id text,
    native_reference_namespace text,
    native_reference_value text,
    source_rule_id text,
    source_annotation_digest char(64),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, observation_id),
    UNIQUE (tenant_id, extraction_id, ordinal),
    FOREIGN KEY (tenant_id, extraction_id, evidence_id)
        REFERENCES entity_resolution.extraction_receipts
            (tenant_id, extraction_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    CHECK (
        (
            extraction_method = 'source_native'
            AND native_source_instance_id IS NOT NULL
            AND native_reference_namespace IS NOT NULL
            AND native_reference_value IS NOT NULL
            AND source_rule_id IS NOT NULL
            AND source_annotation_digest IS NOT NULL
        )
        OR (
            extraction_method = 'generic'
            AND native_source_instance_id IS NULL
            AND native_reference_namespace IS NULL
            AND native_reference_value IS NULL
            AND source_rule_id IS NULL
            AND source_annotation_digest IS NULL
        )
    )
);

CREATE INDEX entity_resolution_observations_evidence_idx
    ON entity_resolution.mention_observations
        (tenant_id, evidence_id, mention_start, mention_end, extraction_id, ordinal);

COMMENT ON TABLE entity_resolution.extraction_receipts IS
    'Immutable terminal extraction receipts, including durable no-mention outcomes';
COMMENT ON TABLE entity_resolution.mention_observations IS
    'Immutable Evidence-relative identity observations with no canonical Object authority';

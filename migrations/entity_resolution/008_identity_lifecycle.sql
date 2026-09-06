CREATE TABLE entity_resolution.alias_assertions (
    tenant_id text NOT NULL,
    alias_assertion_id text NOT NULL CHECK (length(alias_assertion_id) > 0),
    evidence_id text NOT NULL,
    observation_id text NOT NULL,
    object_id text NOT NULL,
    alias text NOT NULL CHECK (length(btrim(alias)) > 0),
    normalized_alias text NOT NULL CHECK (length(normalized_alias) > 0),
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    proposed_by text NOT NULL CHECK (length(proposed_by) > 0),
    proposed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, alias_assertion_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.alias_assertion_decisions (
    tenant_id text NOT NULL,
    alias_assertion_decision_id text NOT NULL CHECK (length(alias_assertion_decision_id) > 0),
    alias_assertion_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('approved', 'rejected', 'superseded')),
    supersedes_decision_id text,
    reviewer_note text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    decided_by text NOT NULL CHECK (length(decided_by) > 0),
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, alias_assertion_decision_id),
    UNIQUE (tenant_id, command_id),
    UNIQUE (tenant_id, supersedes_decision_id),
    FOREIGN KEY (tenant_id, alias_assertion_id)
        REFERENCES entity_resolution.alias_assertions (tenant_id, alias_assertion_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, supersedes_decision_id)
        REFERENCES entity_resolution.alias_assertion_decisions
            (tenant_id, alias_assertion_decision_id)
        ON DELETE RESTRICT
);

CREATE VIEW entity_resolution.current_alias_assertion_decisions AS
SELECT decision.*
FROM entity_resolution.alias_assertion_decisions AS decision
WHERE NOT EXISTS (
    SELECT 1
    FROM entity_resolution.alias_assertion_decisions AS successor
    WHERE successor.tenant_id = decision.tenant_id
      AND successor.supersedes_decision_id = decision.alias_assertion_decision_id
);

CREATE TABLE entity_resolution.alias_assertion_effects (
    tenant_id text NOT NULL,
    alias_assertion_decision_id text NOT NULL,
    object_command_id text NOT NULL CHECK (length(object_command_id) > 0),
    object_result_json jsonb NOT NULL CHECK (jsonb_typeof(object_result_json) = 'object'),
    request_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, alias_assertion_decision_id),
    UNIQUE (tenant_id, object_command_id),
    FOREIGN KEY (tenant_id, alias_assertion_decision_id)
        REFERENCES entity_resolution.alias_assertion_decisions
            (tenant_id, alias_assertion_decision_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.source_identifier_observations (
    tenant_id text NOT NULL,
    source_identifier_observation_id text NOT NULL
        CHECK (length(source_identifier_observation_id) > 0),
    evidence_id text NOT NULL,
    observation_id text NOT NULL,
    object_id text NOT NULL,
    source_instance_id text NOT NULL,
    reference_namespace text NOT NULL CHECK (length(reference_namespace) > 0),
    reference_value text NOT NULL CHECK (length(reference_value) > 0),
    verification text NOT NULL CHECK (verification IN ('unverified', 'verified', 'conflicting')),
    valid_from timestamptz,
    valid_to timestamptz,
    reviewer_note text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    observed_by text NOT NULL CHECK (length(observed_by) > 0),
    observed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_identifier_observation_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    CHECK (valid_from IS NULL OR valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE entity_resolution.source_identifier_effects (
    tenant_id text NOT NULL,
    source_identifier_observation_id text NOT NULL,
    expected_current_source_reference_id text NOT NULL,
    object_command_id text NOT NULL CHECK (length(object_command_id) > 0),
    object_result_json jsonb NOT NULL CHECK (jsonb_typeof(object_result_json) = 'object'),
    request_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_identifier_observation_id),
    UNIQUE (tenant_id, object_command_id),
    FOREIGN KEY (tenant_id, source_identifier_observation_id)
        REFERENCES entity_resolution.source_identifier_observations
            (tenant_id, source_identifier_observation_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.identity_review_constraints (
    tenant_id text NOT NULL,
    identity_constraint_id text NOT NULL CHECK (length(identity_constraint_id) > 0),
    evidence_id text NOT NULL,
    observation_id text NOT NULL,
    object_id text NOT NULL,
    constraint_kind text NOT NULL CHECK (constraint_kind IN ('must_link', 'cannot_link')),
    supersedes_constraint_id text,
    reviewer_note text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    recorded_by text NOT NULL CHECK (length(recorded_by) > 0),
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, identity_constraint_id),
    UNIQUE (tenant_id, command_id),
    UNIQUE (tenant_id, supersedes_constraint_id),
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, supersedes_constraint_id)
        REFERENCES entity_resolution.identity_review_constraints
            (tenant_id, identity_constraint_id)
        ON DELETE RESTRICT
);

CREATE VIEW entity_resolution.current_identity_review_constraints AS
SELECT constraint_record.*
FROM entity_resolution.identity_review_constraints AS constraint_record
WHERE NOT EXISTS (
    SELECT 1
    FROM entity_resolution.identity_review_constraints AS successor
    WHERE successor.tenant_id = constraint_record.tenant_id
      AND successor.supersedes_constraint_id = constraint_record.identity_constraint_id
);

CREATE TABLE entity_resolution.canonical_name_selections (
    tenant_id text NOT NULL,
    canonical_name_selection_id text NOT NULL CHECK (length(canonical_name_selection_id) > 0),
    evidence_id text NOT NULL,
    observation_id text NOT NULL,
    object_id text NOT NULL,
    canonical_name text NOT NULL CHECK (length(btrim(canonical_name)) > 0),
    normalized_name text NOT NULL CHECK (length(normalized_name) > 0),
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    selected_by text NOT NULL CHECK (length(selected_by) > 0),
    selected_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, canonical_name_selection_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.canonical_name_selection_effects (
    tenant_id text NOT NULL,
    canonical_name_selection_id text NOT NULL,
    object_command_id text NOT NULL CHECK (length(object_command_id) > 0),
    object_result_json jsonb NOT NULL CHECK (jsonb_typeof(object_result_json) = 'object'),
    request_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, canonical_name_selection_id),
    UNIQUE (tenant_id, object_command_id),
    FOREIGN KEY (tenant_id, canonical_name_selection_id)
        REFERENCES entity_resolution.canonical_name_selections
            (tenant_id, canonical_name_selection_id)
        ON DELETE RESTRICT
);

CREATE TABLE entity_resolution.direct_identity_dependencies (
    tenant_id text NOT NULL,
    dependency_kind text NOT NULL CHECK (
        dependency_kind IN (
            'alias', 'source_reference', 'canonical_name', 'review_constraint', 'promotion'
        )
    ),
    dependency_id text NOT NULL CHECK (length(dependency_id) > 0),
    dependent_kind text NOT NULL CHECK (dependent_kind IN ('candidate_set', 'binding')),
    dependent_id text NOT NULL CHECK (length(dependent_id) > 0),
    observation_id text NOT NULL,
    evidence_id text NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, dependency_kind, dependency_id, dependent_kind, dependent_id
    ),
    FOREIGN KEY (tenant_id, observation_id)
        REFERENCES entity_resolution.mention_observations (tenant_id, observation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE INDEX direct_identity_dependencies_lookup_idx
    ON entity_resolution.direct_identity_dependencies
        (tenant_id, dependency_kind, dependency_id, dependent_kind, dependent_id);

INSERT INTO entity_resolution.direct_identity_dependencies (
    tenant_id, dependency_kind, dependency_id, dependent_kind, dependent_id,
    observation_id, evidence_id, recorded_at
)
SELECT DISTINCT candidate_set.tenant_id,
       CASE generator ->> 'generator_kind'
           WHEN 'exact_source_reference' THEN 'source_reference'
           WHEN 'exact_approved_alias' THEN 'alias'
           ELSE 'canonical_name'
       END,
       identity_id.value,
       'candidate_set',
       candidate_set.candidate_set_id,
       candidate_set.observation_id,
       candidate_set.evidence_id,
       candidate_set.recorded_at
FROM entity_resolution.candidate_sets AS candidate_set
CROSS JOIN LATERAL jsonb_array_elements(candidate_set.candidates_json) AS candidate
CROSS JOIN LATERAL jsonb_array_elements(candidate -> 'generator_evidence') AS generator
CROSS JOIN LATERAL jsonb_array_elements_text(generator -> 'matched_identity_ids') AS identity_id(value)
WHERE generator ->> 'generator_kind' IN (
    'exact_source_reference', 'exact_approved_alias', 'exact_canonical_name'
)
ON CONFLICT DO NOTHING;

INSERT INTO entity_resolution.direct_identity_dependencies (
    tenant_id, dependency_kind, dependency_id, dependent_kind, dependent_id,
    observation_id, evidence_id, recorded_at
)
SELECT DISTINCT candidate_set.tenant_id, 'alias', alias.alias_id, 'candidate_set',
       candidate_set.candidate_set_id, candidate_set.observation_id,
       candidate_set.evidence_id, candidate_set.recorded_at
FROM entity_resolution.candidate_sets AS candidate_set
CROSS JOIN LATERAL jsonb_array_elements(candidate_set.candidates_json) AS candidate
CROSS JOIN LATERAL jsonb_array_elements(candidate -> 'generator_evidence') AS generator
CROSS JOIN LATERAL jsonb_array_elements_text(generator -> 'matched_values') AS value(item)
JOIN objects.object_aliases AS alias
  ON alias.tenant_id = candidate_set.tenant_id
 AND alias.object_id = candidate ->> 'object_id'
 AND alias.alias = value.item
WHERE generator ->> 'generator_kind' IN ('initial_surname', 'initials_abbreviation')
ON CONFLICT DO NOTHING;

INSERT INTO entity_resolution.direct_identity_dependencies (
    tenant_id, dependency_kind, dependency_id, dependent_kind, dependent_id,
    observation_id, evidence_id, recorded_at
)
SELECT DISTINCT candidate_set.tenant_id, 'canonical_name', object.object_id, 'candidate_set',
       candidate_set.candidate_set_id, candidate_set.observation_id,
       candidate_set.evidence_id, candidate_set.recorded_at
FROM entity_resolution.candidate_sets AS candidate_set
CROSS JOIN LATERAL jsonb_array_elements(candidate_set.candidates_json) AS candidate
CROSS JOIN LATERAL jsonb_array_elements(candidate -> 'generator_evidence') AS generator
CROSS JOIN LATERAL jsonb_array_elements_text(generator -> 'matched_values') AS value(item)
JOIN objects.objects AS object
  ON object.tenant_id = candidate_set.tenant_id
 AND object.object_id = candidate ->> 'object_id'
 AND object.canonical_name = value.item
WHERE generator ->> 'generator_kind' IN ('initial_surname', 'initials_abbreviation')
ON CONFLICT DO NOTHING;

CREATE TABLE entity_resolution.identity_reconsiderations (
    tenant_id text NOT NULL,
    identity_reconsideration_id text NOT NULL CHECK (length(identity_reconsideration_id) > 0),
    dependency_kind text NOT NULL CHECK (
        dependency_kind IN (
            'alias', 'source_reference', 'canonical_name', 'review_constraint', 'promotion'
        )
    ),
    dependency_id text NOT NULL CHECK (length(dependency_id) > 0),
    impact_json jsonb NOT NULL CHECK (jsonb_typeof(impact_json) = 'object'),
    replacement_candidate_set_ids text[] NOT NULL DEFAULT '{}',
    replacement_binding_ids text[] NOT NULL DEFAULT '{}',
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    reconsidered_by text NOT NULL CHECK (length(reconsidered_by) > 0),
    reconsidered_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, identity_reconsideration_id),
    UNIQUE (tenant_id, command_id)
);

COMMENT ON TABLE entity_resolution.alias_assertions IS
    'Evidence-backed alias proposals; only Object Registry status commands confer authority';
COMMENT ON TABLE entity_resolution.source_identifier_observations IS
    'Evidence-backed source identifier and accepted temporal semantics';
COMMENT ON TABLE entity_resolution.identity_review_constraints IS
    'Local reviewer must-link/cannot-link inputs; never a global identity graph';
COMMENT ON TABLE entity_resolution.direct_identity_dependencies IS
    'Direct-only reconsideration index; no transitive or global cluster expansion';

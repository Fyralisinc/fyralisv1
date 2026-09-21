ALTER TABLE entity_resolution.provisional_identity_observations
    ADD COLUMN ambiguity_case_id text,
    ADD COLUMN ambiguity_attempt_id text,
    ADD CONSTRAINT provisional_observation_ambiguity_pair_check CHECK (
        (ambiguity_case_id IS NULL) = (ambiguity_attempt_id IS NULL)
    ),
    ADD CONSTRAINT provisional_observation_ambiguity_case_fk FOREIGN KEY (
        tenant_id, ambiguity_case_id
    ) REFERENCES entity_resolution.ambiguity_cases (tenant_id, ambiguity_case_id)
        ON DELETE RESTRICT,
    ADD CONSTRAINT provisional_observation_ambiguity_attempt_fk FOREIGN KEY (
        tenant_id, ambiguity_attempt_id
    ) REFERENCES entity_resolution.ambiguity_attempts (tenant_id, ambiguity_attempt_id)
        ON DELETE RESTRICT;

CREATE UNIQUE INDEX provisional_observation_ambiguity_attempt_idx
    ON entity_resolution.provisional_identity_observations (tenant_id, ambiguity_attempt_id)
    WHERE ambiguity_attempt_id IS NOT NULL;

COMMENT ON COLUMN entity_resolution.provisional_identity_observations.ambiguity_attempt_id IS
    'Validated LLM adjudication provenance when a non-exact surface is attached to a provisional identity';

ALTER TABLE entity_resolution.provisional_resolution_effects
    DROP CONSTRAINT provisional_resolution_effects_effect_kind_check,
    ADD CONSTRAINT provisional_resolution_effects_effect_kind_check CHECK (
        effect_kind IN ('object_registration', 'alias', 'binding')
    );

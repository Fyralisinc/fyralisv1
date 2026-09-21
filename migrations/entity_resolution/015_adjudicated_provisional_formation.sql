ALTER TABLE entity_resolution.provisional_identities
    ADD COLUMN ambiguity_case_id text,
    ADD COLUMN ambiguity_attempt_id text,
    ADD CONSTRAINT provisional_identity_ambiguity_pair_check CHECK (
        (ambiguity_case_id IS NULL) = (ambiguity_attempt_id IS NULL)
    ),
    ADD CONSTRAINT provisional_identity_ambiguity_case_fk FOREIGN KEY (
        tenant_id, ambiguity_case_id
    ) REFERENCES entity_resolution.ambiguity_cases (tenant_id, ambiguity_case_id)
        ON DELETE RESTRICT,
    ADD CONSTRAINT provisional_identity_ambiguity_attempt_fk FOREIGN KEY (
        tenant_id, ambiguity_attempt_id
    ) REFERENCES entity_resolution.ambiguity_attempts (tenant_id, ambiguity_attempt_id)
        ON DELETE RESTRICT;

CREATE UNIQUE INDEX provisional_identity_ambiguity_attempt_idx
    ON entity_resolution.provisional_identities (tenant_id, ambiguity_attempt_id)
    WHERE ambiguity_attempt_id IS NOT NULL;

COMMENT ON COLUMN entity_resolution.provisional_identities.ambiguity_attempt_id IS
    'Validated LLM provenance when adjudication narrows a multi-kind mention to one kind';

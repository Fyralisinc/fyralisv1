ALTER TABLE objects.evidence_binding_decisions
    ADD COLUMN resolution_basis text CHECK (
        resolution_basis IN (
            'source_reference',
            'canonical_name',
            'approved_alias',
            'mixed_name_alias',
            'no_exact_match',
            'reviewed_contextual'
        )
    ),
    ADD COLUMN matched_source_reference_id text,
    ADD COLUMN matched_alias_ids text[],
    ADD COLUMN mention_observation_id text,
    ADD COLUMN extraction_id text,
    ADD COLUMN extractor_id text,
    ADD COLUMN extractor_version text,
    ADD COLUMN normalizer_version text,
    ADD COLUMN source_profile_digest char(64),
    ADD COLUMN resolver_configuration_digest char(64),
    ADD COLUMN candidate_set_digest char(64),
    ADD COLUMN decision_reason_codes text[],
    ADD CHECK (
        (
            resolution_basis IS NULL
            AND matched_source_reference_id IS NULL
            AND matched_alias_ids IS NULL
            AND mention_observation_id IS NULL
            AND extraction_id IS NULL
            AND extractor_id IS NULL
            AND extractor_version IS NULL
            AND normalizer_version IS NULL
            AND source_profile_digest IS NULL
            AND resolver_configuration_digest IS NULL
            AND candidate_set_digest IS NULL
            AND decision_reason_codes IS NULL
        )
        OR (
            resolution_basis IS NOT NULL
            AND matched_alias_ids IS NOT NULL
            AND mention_observation_id IS NOT NULL
            AND extraction_id IS NOT NULL
            AND extractor_id IS NOT NULL
            AND extractor_version IS NOT NULL
            AND normalizer_version IS NOT NULL
            AND source_profile_digest IS NOT NULL
            AND resolver_configuration_digest IS NOT NULL
            AND candidate_set_digest IS NOT NULL
            AND decision_reason_codes IS NOT NULL
            AND cardinality(decision_reason_codes) > 0
        )
    );

CREATE INDEX evidence_binding_decisions_observation_idx
    ON objects.evidence_binding_decisions (tenant_id, mention_observation_id)
    WHERE mention_observation_id IS NOT NULL;

COMMENT ON COLUMN objects.evidence_binding_decisions.resolution_basis IS
    'Null only for retained legacy bindings; new ER decisions record their exact basis';
COMMENT ON COLUMN objects.evidence_binding_decisions.mention_observation_id IS
    'ER mention observation provenance; cross-component integrity is checked before bind';
COMMENT ON COLUMN objects.evidence_binding_decisions.candidate_set_digest IS
    'Digest of the exact pre-decision Object match facts and representative candidates';

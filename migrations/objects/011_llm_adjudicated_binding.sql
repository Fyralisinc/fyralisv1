ALTER TABLE objects.evidence_binding_decisions
    DROP CONSTRAINT evidence_binding_decisions_resolution_basis_check,
    ADD CHECK (
        resolution_basis IN (
            'source_reference',
            'canonical_name',
            'approved_alias',
            'mixed_name_alias',
            'no_exact_match',
            'reviewed_contextual',
            'qualified_contextual',
            'llm_adjudicated'
        )
    ),
    ADD COLUMN ambiguity_case_id text,
    ADD COLUMN ambiguity_attempt_id text,
    ADD CHECK (
        (
            resolution_basis = 'llm_adjudicated'
            AND ambiguity_case_id IS NOT NULL
            AND ambiguity_attempt_id IS NOT NULL
        )
        OR (
            resolution_basis IS DISTINCT FROM 'llm_adjudicated'
            AND ambiguity_case_id IS NULL
            AND ambiguity_attempt_id IS NULL
        )
    );

CREATE UNIQUE INDEX evidence_binding_decisions_ambiguity_attempt_idx
    ON objects.evidence_binding_decisions (tenant_id, ambiguity_attempt_id)
    WHERE ambiguity_attempt_id IS NOT NULL;

COMMENT ON COLUMN objects.evidence_binding_decisions.ambiguity_attempt_id IS
    'Validated isolated LLM attempt; ObjectRegistry remains the canonical binding writer';

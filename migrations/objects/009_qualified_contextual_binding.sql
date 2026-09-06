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
            'qualified_contextual'
        )
    ),
    ADD COLUMN contextual_shadow_receipt_id text,
    ADD COLUMN contextual_scorer_configuration_digest char(64),
    ADD COLUMN contextual_calibration_digest char(64),
    ADD COLUMN contextual_policy_digest char(64),
    ADD COLUMN contextual_qualification_digest char(64),
    ADD CHECK (
        (
            resolution_basis = 'qualified_contextual'
            AND contextual_shadow_receipt_id IS NOT NULL
            AND contextual_scorer_configuration_digest IS NOT NULL
            AND contextual_calibration_digest IS NOT NULL
            AND contextual_policy_digest IS NOT NULL
            AND contextual_qualification_digest IS NOT NULL
        )
        OR (
            resolution_basis IS DISTINCT FROM 'qualified_contextual'
            AND contextual_shadow_receipt_id IS NULL
            AND contextual_scorer_configuration_digest IS NULL
            AND contextual_calibration_digest IS NULL
            AND contextual_policy_digest IS NULL
            AND contextual_qualification_digest IS NULL
        )
    );

CREATE UNIQUE INDEX evidence_binding_decisions_contextual_shadow_idx
    ON objects.evidence_binding_decisions (tenant_id, contextual_shadow_receipt_id)
    WHERE contextual_shadow_receipt_id IS NOT NULL;

COMMENT ON COLUMN objects.evidence_binding_decisions.contextual_shadow_receipt_id IS
    'Immutable contextual shadow receipt admitted by an exact source/kind activation rule';
COMMENT ON COLUMN objects.evidence_binding_decisions.contextual_qualification_digest IS
    'Digest of the held-out ER5 qualification artifact authorizing this contextual policy';

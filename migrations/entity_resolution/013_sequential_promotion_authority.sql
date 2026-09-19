ALTER TABLE entity_resolution.provisional_resolution_operations
    ADD COLUMN promotion_assessment_id text,
    ADD COLUMN promotion_assessment_digest char(64),
    ADD CONSTRAINT provisional_resolution_operations_promotion_assessment_fk
        FOREIGN KEY (tenant_id, promotion_assessment_id)
        REFERENCES entity_resolution.promotion_assessments (tenant_id, assessment_id)
        ON DELETE RESTRICT,
    DROP CONSTRAINT provisional_resolution_operations_authorization_basis_check,
    ADD CHECK (
        authorization_basis IN (
            'qualified_native_identifier',
            'qualified_independent_evidence',
            'qualified_sequential_evidence',
            'reviewed'
        )
    ),
    DROP CONSTRAINT provisional_resolution_operations_check,
    ADD CHECK (
        (
            authorization_basis = 'reviewed'
            AND review_decision_id IS NOT NULL
            AND promotion_assessment_id IS NULL
            AND promotion_assessment_digest IS NULL
        )
        OR (
            authorization_basis IN (
                'qualified_native_identifier',
                'qualified_independent_evidence'
            )
            AND review_decision_id IS NULL
            AND promotion_assessment_id IS NULL
            AND promotion_assessment_digest IS NULL
        )
        OR (
            authorization_basis = 'qualified_sequential_evidence'
            AND review_decision_id IS NULL
            AND promotion_assessment_id IS NOT NULL
            AND promotion_assessment_digest IS NOT NULL
            AND resolution_kind = 'promote_new_object'
        )
    );

COMMENT ON COLUMN entity_resolution.provisional_resolution_operations.promotion_assessment_id IS
    'Immutable CSEP authority revalidated immediately before this Object saga was recorded';

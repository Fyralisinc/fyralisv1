ALTER TABLE objects.evidence_binding_decisions
    ADD COLUMN review_case_id text,
    ADD COLUMN review_decision_id text,
    ADD CHECK (
        (
            resolution_basis = 'reviewed_contextual'
            AND review_case_id IS NOT NULL
            AND review_decision_id IS NOT NULL
        )
        OR (
            resolution_basis IS DISTINCT FROM 'reviewed_contextual'
            AND review_case_id IS NULL
            AND review_decision_id IS NULL
        )
    );

CREATE INDEX evidence_binding_decisions_review_idx
    ON objects.evidence_binding_decisions (tenant_id, review_case_id, review_decision_id)
    WHERE review_case_id IS NOT NULL;

COMMENT ON COLUMN objects.evidence_binding_decisions.review_decision_id IS
    'Human review provenance; membership and Evidence access are checked by the review bridge';
COMMENT ON COLUMN objects.evidence_binding_decisions.candidate_set_digest IS
    'Exact-match digest or frozen reviewed candidate-set digest used by this decision';

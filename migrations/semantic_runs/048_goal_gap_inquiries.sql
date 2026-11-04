-- Application admission is separate from the immutable read-only Question outcome.
CREATE TABLE semantic_runs.goal_gap_inquiry_admissions (
    tenant_id text NOT NULL,
    assessment_id text NOT NULL,
    record jsonb NOT NULL,
    PRIMARY KEY (tenant_id, assessment_id),
    FOREIGN KEY (tenant_id, assessment_id)
        REFERENCES semantic_runs.goal_gap_assessments (tenant_id, assessment_id)
);

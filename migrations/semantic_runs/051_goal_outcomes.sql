-- Derived prospective predictions and their immutable completed evaluation receipts.
CREATE TABLE semantic_runs.goal_expectations (
 tenant_id text NOT NULL,
 principal_id text NOT NULL,
 expectation_id text NOT NULL,
 goal_id text NOT NULL,
 next_run_id text NOT NULL,
 payload jsonb NOT NULL,
 status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','settled','cancelled')),
 latest_assessment_id text,
 created_at timestamptz NOT NULL,
 PRIMARY KEY (tenant_id,expectation_id),
 UNIQUE (tenant_id,next_run_id),
 FOREIGN KEY (tenant_id,next_run_id) REFERENCES semantic_runs.goal_next_runs (tenant_id,run_id),
 FOREIGN KEY (tenant_id,goal_id) REFERENCES semantic_runs.goal_entries (tenant_id,goal_id)
);
CREATE INDEX goal_expectations_parent_idx ON semantic_runs.goal_expectations
 (tenant_id,principal_id,goal_id,expectation_id);

CREATE TABLE semantic_runs.goal_outcome_assessments (
 tenant_id text NOT NULL,
 principal_id text NOT NULL,
 assessment_id text NOT NULL,
 expectation_id text NOT NULL,
 command_id text NOT NULL,
 frozen jsonb NOT NULL,
 status text NOT NULL CHECK (status IN ('pending','running','completed','failed')),
 released jsonb,
 failure_code text,
 promoted boolean NOT NULL DEFAULT false,
 followup text NOT NULL DEFAULT 'none' CHECK (followup IN ('none','pending','completed','not_applicable')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY (tenant_id,assessment_id),
 UNIQUE (tenant_id,principal_id,command_id),
 FOREIGN KEY (tenant_id,expectation_id) REFERENCES semantic_runs.goal_expectations,
 CHECK ((status='completed') = (released IS NOT NULL))
);
CREATE INDEX goal_outcome_history_idx ON semantic_runs.goal_outcome_assessments
 (tenant_id,principal_id,expectation_id,assessment_id);
ALTER TABLE semantic_runs.goal_expectations ADD CONSTRAINT goal_expectations_assessment_fk
 FOREIGN KEY (tenant_id,latest_assessment_id)
 REFERENCES semantic_runs.goal_outcome_assessments (tenant_id,assessment_id);

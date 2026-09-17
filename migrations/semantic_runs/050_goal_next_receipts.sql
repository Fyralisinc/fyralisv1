-- Operational receipts only; Next does not add a canonical plan or execution worker.
CREATE TABLE semantic_runs.goal_next_runs (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    run_id text NOT NULL,
    goal_id text NOT NULL,
    request_digest text NOT NULL,
    frozen jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('pending','running','completed','failed')),
    released jsonb,
    proposal_digest text,
    failure_code text,
    acceptance jsonb,
    followup_pending boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,run_id),
    UNIQUE (tenant_id,principal_id,command_id),
    FOREIGN KEY (tenant_id,goal_id) REFERENCES semantic_runs.goal_entries (tenant_id,goal_id),
    CHECK ((status='completed') = (released IS NOT NULL)),
    CHECK (acceptance IS NULL OR status='completed')
);
CREATE INDEX goal_next_runs_goal_idx ON semantic_runs.goal_next_runs
    (tenant_id,principal_id,goal_id,created_at DESC);
CREATE UNIQUE INDEX goal_next_acceptance_command_idx ON semantic_runs.goal_next_runs
    (tenant_id,principal_id,(acceptance->>'command_id')) WHERE acceptance IS NOT NULL;
COMMENT ON TABLE semantic_runs.goal_next_runs IS
    'Frozen application requests and releases. Internal reads do not authorize disclosure or acceptance.';

CREATE TABLE semantic_runs.goal_child_origins (
    tenant_id text NOT NULL,
    child_goal_id text NOT NULL,
    child_version_id text NOT NULL,
    parent_goal_id text NOT NULL,
    parent_version_id text NOT NULL,
    gap_assessment_id text NOT NULL,
    next_run_id text NOT NULL,
    acceptance_command_id text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,child_goal_id),
    UNIQUE (tenant_id,next_run_id),
    FOREIGN KEY (tenant_id,child_goal_id) REFERENCES semantic_runs.goal_entries (tenant_id,goal_id),
    FOREIGN KEY (tenant_id,child_version_id) REFERENCES semantic_runs.goal_versions (tenant_id,version_id),
    FOREIGN KEY (tenant_id,parent_goal_id) REFERENCES semantic_runs.goal_entries (tenant_id,goal_id),
    FOREIGN KEY (tenant_id,parent_version_id) REFERENCES semantic_runs.goal_versions (tenant_id,version_id),
    FOREIGN KEY (tenant_id,gap_assessment_id) REFERENCES semantic_runs.goal_gap_assessments (tenant_id,assessment_id),
    FOREIGN KEY (tenant_id,next_run_id) REFERENCES semantic_runs.goal_next_runs (tenant_id,run_id),
    CHECK (child_goal_id<>parent_goal_id)
);
CREATE INDEX goal_child_origins_parent_idx ON semantic_runs.goal_child_origins (tenant_id,parent_goal_id);

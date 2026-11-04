CREATE TABLE semantic_runs.goal_gap_views (
    tenant_id text NOT NULL,
    view_id text NOT NULL,
    root_id text NOT NULL,
    goal_id text NOT NULL,
    goal_version_id text NOT NULL,
    principal_id text NOT NULL,
    principal_digest text NOT NULL,
    latest_assessment_id text,
    requested_generation bigint NOT NULL DEFAULT 0,
    completed_generation bigint NOT NULL DEFAULT 0,
    next_due_at timestamptz,
    lease_owner text,
    lease_generation bigint NOT NULL DEFAULT 0,
    lease_until timestamptz,
    active_refresh_id text,
    active_generation bigint,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, view_id),
    UNIQUE (tenant_id, root_id, principal_digest),
    FOREIGN KEY (tenant_id, goal_version_id)
        REFERENCES semantic_runs.goal_versions (tenant_id, version_id),
    CHECK (completed_generation >= 0 AND requested_generation >= completed_generation)
);
CREATE INDEX goal_gap_views_due_idx ON semantic_runs.goal_gap_views
    (tenant_id, principal_digest, next_due_at) WHERE next_due_at IS NOT NULL;
CREATE INDEX goal_gap_views_goal_idx ON semantic_runs.goal_gap_views (tenant_id, goal_id);

CREATE TABLE semantic_runs.goal_gap_refreshes (
    tenant_id text NOT NULL,
    refresh_id text NOT NULL,
    canonical_refresh_id text NOT NULL,
    refresh_order bigint GENERATED ALWAYS AS IDENTITY,
    command_id text NOT NULL,
    principal_id text NOT NULL,
    principal_digest text NOT NULL,
    view_id text NOT NULL,
    status text NOT NULL CHECK (status IN
        ('pending', 'running', 'completed', 'obsolete', 'failed', 'indeterminate')),
    frozen_request jsonb,
    request_digest text,
    assessment_id text,
    failure_code text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, refresh_id),
    UNIQUE (tenant_id, principal_id, command_id),
    FOREIGN KEY (tenant_id, view_id)
        REFERENCES semantic_runs.goal_gap_views (tenant_id, view_id),
    FOREIGN KEY (tenant_id, canonical_refresh_id)
        REFERENCES semantic_runs.goal_gap_refreshes (tenant_id, refresh_id)
        DEFERRABLE INITIALLY DEFERRED
);
CREATE INDEX goal_gap_refresh_pending_idx ON semantic_runs.goal_gap_refreshes
    (tenant_id, principal_digest, refresh_order)
    WHERE refresh_id = canonical_refresh_id AND status IN ('pending', 'running');
CREATE INDEX goal_gap_refresh_view_idx ON semantic_runs.goal_gap_refreshes
    (tenant_id, view_id, created_at);

CREATE TABLE semantic_runs.goal_gap_assessments (
    tenant_id text NOT NULL,
    assessment_id text NOT NULL,
    view_id text NOT NULL,
    refresh_id text NOT NULL,
    question_run_id text NOT NULL,
    created_at timestamptz NOT NULL,
    publication_digest text NOT NULL,
    record jsonb NOT NULL,
    PRIMARY KEY (tenant_id, assessment_id),
    UNIQUE (tenant_id, refresh_id),
    FOREIGN KEY (tenant_id, view_id)
        REFERENCES semantic_runs.goal_gap_views (tenant_id, view_id),
    FOREIGN KEY (tenant_id, refresh_id)
        REFERENCES semantic_runs.goal_gap_refreshes (tenant_id, refresh_id),
    FOREIGN KEY (tenant_id, question_run_id)
        REFERENCES semantic_runs.runs (tenant_id, semantic_run_id)
);
CREATE INDEX goal_gap_assessment_history_idx ON semantic_runs.goal_gap_assessments
    (tenant_id, view_id, created_at DESC, assessment_id DESC);
ALTER TABLE semantic_runs.goal_gap_views ADD CONSTRAINT goal_gap_current_assessment_fk
    FOREIGN KEY (tenant_id, latest_assessment_id)
    REFERENCES semantic_runs.goal_gap_assessments (tenant_id, assessment_id)
    DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE semantic_runs.goal_gap_refreshes ADD CONSTRAINT goal_gap_refresh_assessment_fk
    FOREIGN KEY (tenant_id, assessment_id)
    REFERENCES semantic_runs.goal_gap_assessments (tenant_id, assessment_id)
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE semantic_runs.goal_gap_watches (
    tenant_id text NOT NULL,
    view_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN
        ('goal', 'object', 'evidence', 'source', 'state_entry', 'investigation')),
    key text NOT NULL CHECK (length(key) > 0),
    PRIMARY KEY (tenant_id, view_id, kind, key),
    FOREIGN KEY (tenant_id, view_id)
        REFERENCES semantic_runs.goal_gap_views (tenant_id, view_id)
);
CREATE INDEX goal_gap_watch_reverse_idx ON semantic_runs.goal_gap_watches
    (tenant_id, kind, key, view_id);
COMMENT ON TABLE semantic_runs.goal_gap_assessments IS
    'Immutable released QA receipts; not original Evidence. Reauthorize full input closure on every public read.';

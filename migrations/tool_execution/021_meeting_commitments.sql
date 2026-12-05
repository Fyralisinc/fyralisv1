CREATE TABLE tool_execution.commitment_drafts (
    tenant_id text NOT NULL,
    draft_id text NOT NULL CHECK (draft_id ~ '^[0-9a-f]{64}$'),
    event_id text NOT NULL CHECK (event_id ~ '^[0-9a-f]{64}$'),
    source_digest text NOT NULL CHECK (source_digest ~ '^[0-9a-f]{64}$'),
    drafted_by text NOT NULL,
    suggestions jsonb NOT NULL CHECK (jsonb_typeof(suggestions) = 'array'),
    confirmed_digest text CHECK (confirmed_digest ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (tenant_id, draft_id)
);

CREATE TABLE tool_execution.commitment_tasks (
    tenant_id text NOT NULL,
    task_id text NOT NULL CHECK (task_id ~ '^[0-9a-f]{64}$'),
    draft_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    assignee_id text NOT NULL,
    action text NOT NULL CHECK (length(action) BETWEEN 1 AND 500),
    due_date date NOT NULL,
    proof text NOT NULL CHECK (length(proof) BETWEEN 1 AND 500),
    reported_at timestamptz,
    verified_by text,
    verified_at timestamptz,
    evidence text,
    PRIMARY KEY (tenant_id, task_id),
    UNIQUE (tenant_id, draft_id, ordinal),
    FOREIGN KEY (tenant_id, draft_id) REFERENCES tool_execution.commitment_drafts (tenant_id, draft_id),
    CHECK (
        (verified_at IS NULL AND verified_by IS NULL AND evidence IS NULL)
        OR (verified_at IS NOT NULL AND verified_by IS NOT NULL AND verified_by <> assignee_id
            AND evidence IS NOT NULL AND length(evidence) BETWEEN 12 AND 1000)
    )
);

CREATE INDEX commitment_tasks_queue ON tool_execution.commitment_tasks (tenant_id, assignee_id, due_date);

ALTER TABLE tool_execution.commitment_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.commitment_drafts FORCE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.commitment_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.commitment_tasks FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.commitment_drafts
    USING (tenant_id = current_setting('fyralis.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));
CREATE POLICY fyralis_tenant_isolation ON tool_execution.commitment_tasks
    USING (tenant_id = current_setting('fyralis.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));

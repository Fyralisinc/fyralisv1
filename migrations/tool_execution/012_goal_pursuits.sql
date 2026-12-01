-- Control state only. Original Goal, Next, Decision, Work and Outcome stores remain canonical.
ALTER TABLE semantic_runs.goal_next_runs ADD COLUMN work_launch jsonb;
CREATE TABLE tool_execution.goal_pursuits (
    tenant_id text NOT NULL,
    pursuit_id text NOT NULL,
    principal_id text NOT NULL,
    goal_id text NOT NULL,
    goal_version text NOT NULL,
    record jsonb NOT NULL,
    lease_token text,
    lease_until timestamptz,
    PRIMARY KEY (tenant_id, pursuit_id),
    UNIQUE (tenant_id, goal_id, goal_version)
);
CREATE TABLE tool_execution.goal_pursuit_events (
    tenant_id text NOT NULL,
    pursuit_id text NOT NULL,
    sequence bigint GENERATED ALWAYS AS IDENTITY,
    command_id text NOT NULL,
    kind text NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (tenant_id, pursuit_id, sequence),
    UNIQUE (tenant_id, pursuit_id, command_id, kind),
    FOREIGN KEY (tenant_id, pursuit_id)
        REFERENCES tool_execution.goal_pursuits (tenant_id, pursuit_id)
);

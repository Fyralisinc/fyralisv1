CREATE TABLE semantic_runs.product_goal_pins (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    goal_id text NOT NULL,
    pinned_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, principal_id, goal_id)
);

COMMENT ON TABLE semantic_runs.product_goal_pins IS
'Per-user product preference; pinning changes Goal-space emphasis and never semantic Goal truth.';

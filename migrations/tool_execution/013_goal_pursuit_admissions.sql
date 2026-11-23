-- A separately authorized attempt preserves its predecessor's closed allowance and receipts.
ALTER TABLE tool_execution.goal_pursuits
    ADD COLUMN admission_number integer NOT NULL DEFAULT 1 CHECK (admission_number > 0),
    ADD COLUMN predecessor_id text;
ALTER TABLE tool_execution.goal_pursuits
    DROP CONSTRAINT goal_pursuits_tenant_id_goal_id_goal_version_key,
    ADD CONSTRAINT goal_pursuit_admission_unique
        UNIQUE (tenant_id, goal_id, goal_version, admission_number),
    ADD CONSTRAINT goal_pursuit_predecessor_fk
        FOREIGN KEY (tenant_id, predecessor_id) REFERENCES tool_execution.goal_pursuits;
CREATE UNIQUE INDEX goal_pursuit_outstanding_unique
    ON tool_execution.goal_pursuits (tenant_id, goal_id, goal_version)
    WHERE record->>'status' IN ('active','waiting','paused','needs_attention');

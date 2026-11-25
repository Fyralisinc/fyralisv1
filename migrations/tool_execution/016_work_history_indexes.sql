CREATE INDEX work_poll_order ON tool_execution.work (updated_at, tenant_id, principal_id, work_id)
WHERE frame_json::jsonb->>'status' IN ('queued', 'running', 'waiting');

CREATE INDEX work_assignment_pursuit_idx ON tool_execution.work (
    tenant_id, principal_id, ((frame_json::jsonb->'request'->'goal_step'->>'pursuit_id')),
    created_at, work_id
)
WHERE (frame_json::jsonb->'request'->'goal_step'->>'pursuit_id') IS NOT NULL;

-- One active owner of a Goal version across operator sessions. Historical jobs remain.
CREATE UNIQUE INDEX one_active_goal_completion
ON tool_execution.work (
    tenant_id,
    (frame_json::jsonb #>> '{request,goal_id}'),
    (frame_json::jsonb #>> '{request,goal_version}')
)
WHERE frame_json::jsonb -> 'request' -> 'goal_completion' IS NOT NULL
  AND frame_json::jsonb ->> 'status' IN ('queued', 'running', 'waiting', 'needs_attention');

-- Goal rejections remain journal facts. Index their explicitly recorded Object scope without
-- introducing another writer, projection table or ungrounded per-Goal status.
CREATE INDEX goal_rejection_scope_idx
    ON semantic_runs.runs USING gin ((goal_disposition -> 'scope_object_ids'))
    WHERE goal_disposition -> 'rejection' IS NOT NULL
      AND goal_disposition -> 'rejection' <> 'null'::jsonb;

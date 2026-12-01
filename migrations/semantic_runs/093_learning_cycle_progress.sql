-- A completed bounded cycle may yield a still-running frozen backlog to other maintenance.
-- Its result is an acknowledged prefix plus the exact next native pass, never completion.
ALTER TABLE semantic_runs.background_learning_jobs
    DROP CONSTRAINT background_learning_jobs_check;
ALTER TABLE semantic_runs.background_learning_jobs
    ADD CONSTRAINT background_learning_jobs_check
    CHECK (
        (status = 'running' AND completed_at IS NULL AND (
            result IS NULL OR COALESCE(
                jsonb_typeof(result) = 'object'
                AND result->>'status' = 'running'
                AND length(result->>'next_learning_run_id') > 0
                AND jsonb_typeof(result->'passes') = 'array'
                AND jsonb_array_length(result->'passes') > 0,
                false
            )
        ))
        OR (status IN ('completed', 'failed', 'budget_paused', 'publication_pending')
            AND completed_at IS NOT NULL AND result IS NOT NULL)
    );

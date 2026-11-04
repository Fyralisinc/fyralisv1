-- Acknowledged research can wait for inquiry capacity without completing or failing its pass.
ALTER TABLE semantic_runs.learning_passes DROP CONSTRAINT learning_passes_status_check;
ALTER TABLE semantic_runs.learning_passes DROP CONSTRAINT learning_passes_check;
ALTER TABLE semantic_runs.learning_passes
    ADD CONSTRAINT learning_passes_status_check
        CHECK (status IN ('inflight', 'budget_paused', 'publication_pending', 'completed')),
    ADD CONSTRAINT learning_passes_check
        CHECK ((status = 'inflight' AND terminal_outcome IS NULL)
            OR (status IN ('budget_paused', 'publication_pending', 'completed')
                AND terminal_outcome IS NOT NULL));

ALTER TABLE semantic_runs.background_learning_jobs
    DROP CONSTRAINT background_learning_jobs_status_check;
ALTER TABLE semantic_runs.background_learning_jobs
    DROP CONSTRAINT background_learning_jobs_check;
ALTER TABLE semantic_runs.background_learning_jobs
    ADD CONSTRAINT background_learning_jobs_status_check
        CHECK (status IN ('running', 'completed', 'failed', 'budget_paused', 'publication_pending')),
    ADD CONSTRAINT background_learning_jobs_check
        CHECK ((status = 'running' AND completed_at IS NULL AND result IS NULL)
            OR (status IN ('completed', 'failed', 'budget_paused', 'publication_pending')
                AND completed_at IS NOT NULL AND result IS NOT NULL));

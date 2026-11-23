-- Defaults are editable; already claimed Learning retains its execution contract.
-- NULL denotes legacy jobs, recoverable only by the original unconfigured path.
ALTER TABLE semantic_runs.background_learning_jobs
    ADD COLUMN execution_profile jsonb
        CHECK (execution_profile IS NULL OR jsonb_typeof(execution_profile) = 'object');

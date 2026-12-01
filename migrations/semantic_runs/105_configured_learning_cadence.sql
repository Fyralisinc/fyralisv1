-- Scheduling cadence is configured by the admitted worker profile. This column
-- records a cumulative positive prefix; the historical default of five is not
-- a storage invariant. Keep all job ownership/progress/recovery constraints.
ALTER TABLE semantic_runs.background_learning_jobs
    DROP CONSTRAINT background_learning_jobs_through_batch_count_check;

ALTER TABLE semantic_runs.background_learning_jobs
    ADD CONSTRAINT background_learning_jobs_through_batch_count_check
    CHECK (through_batch_count >= 1);

-- Preserve failed scheduling receipts before explicitly reopening eligible work.
ALTER TABLE semantic_runs.background_learning_jobs
    ADD COLUMN recovery_history jsonb NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(recovery_history) = 'array');

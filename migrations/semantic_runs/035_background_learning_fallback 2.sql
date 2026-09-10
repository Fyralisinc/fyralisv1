-- Preserve the caller-supplied company fallback across worker restart.
ALTER TABLE semantic_runs.background_learning_jobs ADD COLUMN fallback_owner_object_id text;

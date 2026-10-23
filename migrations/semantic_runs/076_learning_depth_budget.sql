-- Preserve historical receipts while admitting the new Learning contract.
ALTER TABLE semantic_runs.learning_batches
    DROP CONSTRAINT learning_batches_contract_version_check;

ALTER TABLE semantic_runs.learning_batches
    ADD CONSTRAINT learning_batches_contract_version_check
    CHECK (
        contract_version IN (
            'learning-runtime-v2',
            'scientific-learning-v3',
            'scientific-learning-v4',
            'scientific-learning-v5',
            'scientific-learning-v6',
            'scientific-learning-v7',
            'scientific-learning-v8',
            'scientific-learning-v9',
            'scientific-learning-v10',
            'scientific-learning-v11',
            'scientific-learning-v12',
            'scientific-learning-v13',
            'scientific-learning-v14',
            'scientific-learning-v15',
            'scientific-learning-v16',
            'scientific-learning-v17',
            'scientific-learning-v18',
            'scientific-learning-v19',
            'scientific-learning-v20',
            'scientific-learning-v21',
            'scientific-learning-v22',
            'scientific-learning-v23',
            'scientific-learning-v24',
            'scientific-learning-v25',
            'scientific-learning-v26',
            'scientific-learning-v27',
            'scientific-learning-v28',
            'scientific-learning-v29',
            'scientific-learning-v30',
            'scientific-learning-v31',
            'scientific-learning-v32',
            'scientific-learning-v33',
            'scientific-learning-v34',
            'scientific-learning-v35',
            'scientific-learning-v36'
        )
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or versioned scientific Learning contract';

-- Research interruption is distinct from a completed semantic decision.
ALTER TABLE semantic_runs.learning_passes
    ADD COLUMN budget_checkpoint jsonb,
    ADD COLUMN budget_checkpoints jsonb NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE semantic_runs.learning_passes DROP CONSTRAINT learning_passes_status_check;
ALTER TABLE semantic_runs.learning_passes DROP CONSTRAINT learning_passes_check;
ALTER TABLE semantic_runs.learning_passes
    ADD CONSTRAINT learning_passes_status_check
        CHECK (status IN ('inflight', 'budget_paused', 'completed')),
    ADD CONSTRAINT learning_passes_check
        CHECK ((status = 'inflight' AND terminal_outcome IS NULL)
            OR (status IN ('budget_paused', 'completed') AND terminal_outcome IS NOT NULL)),
    ADD CONSTRAINT learning_passes_budget_pause_check
        CHECK (status <> 'budget_paused' OR budget_checkpoint IS NOT NULL);

ALTER TABLE semantic_runs.background_learning_jobs
    DROP CONSTRAINT background_learning_jobs_status_check;
ALTER TABLE semantic_runs.background_learning_jobs
    DROP CONSTRAINT background_learning_jobs_check;
ALTER TABLE semantic_runs.background_learning_jobs
    ADD CONSTRAINT background_learning_jobs_status_check
        CHECK (status IN ('running', 'completed', 'failed', 'budget_paused')),
    ADD CONSTRAINT background_learning_jobs_check
        CHECK ((status = 'running' AND completed_at IS NULL AND result IS NULL)
            OR (status IN ('completed', 'failed', 'budget_paused')
                AND completed_at IS NOT NULL AND result IS NOT NULL));

COMMENT ON COLUMN semantic_runs.learning_passes.budget_checkpoint IS
    'Acknowledged resource interruption: exact issued-context digests and unexecuted next tool step.';
COMMENT ON COLUMN semantic_runs.learning_passes.budget_checkpoints IS
    'Preserved checkpoint history; explicit resumption never deletes prior research interruptions.';

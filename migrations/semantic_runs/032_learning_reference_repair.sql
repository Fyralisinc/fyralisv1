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
            'scientific-learning-v17'
        )
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or versioned scientific Learning contract';


-- Execution journal, not company knowledge. NULL preserves historical attempts unchanged.
ALTER TABLE semantic_runs.attempts ADD COLUMN repair_journal jsonb;
ALTER TABLE semantic_runs.attempts ADD CONSTRAINT learning_reference_repair_journal_shape CHECK (
    repair_journal IS NULL OR (jsonb_typeof(repair_journal)='object'
      AND repair_journal->>'version'='1'
      AND repair_journal->>'status' IN ('pending','inflight','completed','failed')
      AND repair_journal ? 'request_json' AND repair_journal ? 'request_digest')
);

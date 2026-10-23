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
            'scientific-learning-v36',
            'scientific-learning-v37',
            'scientific-learning-v38',
            'scientific-learning-v39',
            'scientific-learning-v40',
            'scientific-learning-v41',
            'scientific-learning-v42',
            'scientific-learning-v43',
            'scientific-learning-v44'
        )
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or versioned scientific Learning contract';

ALTER TABLE semantic_runs.learning_passes
    ADD COLUMN provider_sessions integer NOT NULL DEFAULT 0 CHECK (provider_sessions >= 0);
COMMENT ON COLUMN semantic_runs.learning_passes.provider_sessions IS
    'Provider dispatches recorded before launch, including failed sessions; historical receipts retain their original count.';
COMMENT ON TABLE semantic_runs.learning_passes IS
    'One frozen native Learning pass with independently journaled investigation conversations and a shared resource allowance.';

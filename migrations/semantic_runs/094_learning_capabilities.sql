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
            'scientific-learning-v44',
            'scientific-learning-v45',
            'scientific-learning-v46',
            'scientific-learning-v47',
            'scientific-learning-v48'
        )
    );

-- First-class Learning records. No State mirror or execution/intent authority.
CREATE TABLE semantic_runs.capability_publications (
    tenant_id text NOT NULL,
    scope_digest char(64) NOT NULL,
    publication_id text NOT NULL,
    command_digest char(64) NOT NULL,
    basis_digest char(64) NOT NULL,
    basis_cutoff bigint NOT NULL CHECK (basis_cutoff >= 0),
    request jsonb NOT NULL,
    context jsonb NOT NULL,
    records jsonb NOT NULL,
    conversation_prefix jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, scope_digest, publication_id)
);
CREATE TABLE semantic_runs.capability_versions (
    tenant_id text NOT NULL,
    scope_digest char(64) NOT NULL,
    capability_id text NOT NULL,
    version bigint NOT NULL CHECK (version >= 1),
    publication_id text NOT NULL,
    record jsonb NOT NULL,
    PRIMARY KEY (tenant_id, scope_digest, capability_id, version),
    FOREIGN KEY (tenant_id, scope_digest, publication_id)
        REFERENCES semantic_runs.capability_publications (tenant_id, scope_digest, publication_id)
);

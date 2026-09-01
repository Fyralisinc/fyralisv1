ALTER TABLE retrieval.embedding_generations
    ADD COLUMN indexed_evidence_sequence bigint NOT NULL DEFAULT 0
        CHECK (indexed_evidence_sequence >= 0);

CREATE TABLE retrieval.evidence_embeddings (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    evidence_id text NOT NULL,
    content_digest char(64) NOT NULL CHECK (content_digest ~ '^[a-f0-9]{64}$'),
    evidence_sequence bigint NOT NULL CHECK (evidence_sequence >= 1),
    embedding vector(512) NOT NULL,
    embedded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, generation_id, evidence_id),
    FOREIGN KEY (tenant_id, generation_id)
        REFERENCES retrieval.embedding_generations (tenant_id, generation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE INDEX retrieval_evidence_embeddings_cutoff_idx
    ON retrieval.evidence_embeddings
       (tenant_id, generation_id, evidence_sequence, evidence_id);

CREATE INDEX retrieval_evidence_embeddings_hnsw_idx
    ON retrieval.evidence_embeddings
    USING hnsw (embedding vector_cosine_ops);

COMMENT ON TABLE retrieval.evidence_embeddings IS
    'Rebuildable Evidence content vectors; rows are candidates, never canonical truth';

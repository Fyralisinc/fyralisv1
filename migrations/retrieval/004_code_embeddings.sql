CREATE TABLE retrieval.code_embedding_cache (
    tenant_id text NOT NULL,
    embedding_model_digest char(64) NOT NULL
        CHECK (embedding_model_digest ~ '^[a-f0-9]{64}$'),
    input_digest char(64) NOT NULL CHECK (input_digest ~ '^[a-f0-9]{64}$'),
    dimensions integer NOT NULL CHECK (dimensions = 768),
    embedding vector(768) NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, embedding_model_digest, input_digest)
);

CREATE TABLE retrieval.code_chunk_embeddings (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    chunk_id text NOT NULL,
    embedding_model_digest char(64) NOT NULL
        CHECK (embedding_model_digest ~ '^[a-f0-9]{64}$'),
    input_digest char(64) NOT NULL CHECK (input_digest ~ '^[a-f0-9]{64}$'),
    embedding vector(768) NOT NULL,
    PRIMARY KEY (tenant_id, generation_id, chunk_id),
    FOREIGN KEY (tenant_id, generation_id, chunk_id)
        REFERENCES retrieval.code_chunks (tenant_id, generation_id, chunk_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, embedding_model_digest, input_digest)
        REFERENCES retrieval.code_embedding_cache (
            tenant_id, embedding_model_digest, input_digest
        )
        ON DELETE RESTRICT
);

CREATE INDEX retrieval_code_chunk_embeddings_hnsw_idx
    ON retrieval.code_chunk_embeddings USING hnsw (embedding vector_cosine_ops);

COMMENT ON TABLE retrieval.code_embedding_cache IS
    'Tenant-scoped rebuildable code vectors reusable only for exact model and canonical input';
COMMENT ON TABLE retrieval.code_chunk_embeddings IS
    'Exact-generation derived code vectors; never canonical Evidence, Object or State';

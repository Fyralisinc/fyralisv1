CREATE EXTENSION IF NOT EXISTS vector;

CREATE SCHEMA IF NOT EXISTS retrieval;
COMMENT ON SCHEMA retrieval IS
    'Retrieval-owned derived indexes; canonical records remain in their owning schemas';

CREATE TABLE retrieval.embedding_generations (
    tenant_id text NOT NULL,
    generation_id text NOT NULL CHECK (length(btrim(generation_id)) > 0),
    model_id text NOT NULL CHECK (length(btrim(model_id)) > 0),
    model_digest char(64) NOT NULL CHECK (model_digest ~ '^[a-f0-9]{64}$'),
    dimensions integer NOT NULL CHECK (dimensions = 512),
    status text NOT NULL CHECK (status IN ('building', 'active', 'retiring')),
    indexed_semantic_version bigint NOT NULL DEFAULT 0
        CHECK (indexed_semantic_version >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    activated_at timestamptz,
    PRIMARY KEY (tenant_id, generation_id),
    CHECK (status <> 'active' OR activated_at IS NOT NULL)
);

CREATE UNIQUE INDEX retrieval_one_active_embedding_generation_idx
    ON retrieval.embedding_generations (tenant_id)
    WHERE status = 'active';

CREATE TABLE retrieval.proposition_embeddings (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    proposition_id text NOT NULL,
    meaning_digest char(64) NOT NULL CHECK (meaning_digest ~ '^[a-f0-9]{64}$'),
    created_semantic_version bigint NOT NULL CHECK (created_semantic_version >= 1),
    embedding vector(512) NOT NULL,
    embedded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, generation_id, proposition_id),
    FOREIGN KEY (tenant_id, generation_id)
        REFERENCES retrieval.embedding_generations (tenant_id, generation_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, proposition_id)
        REFERENCES memory.propositions (tenant_id, proposition_id)
        ON DELETE RESTRICT
);

CREATE INDEX retrieval_proposition_embeddings_cutoff_idx
    ON retrieval.proposition_embeddings
       (tenant_id, generation_id, created_semantic_version, proposition_id);

CREATE INDEX retrieval_proposition_embeddings_hnsw_idx
    ON retrieval.proposition_embeddings
    USING hnsw (embedding vector_cosine_ops);

COMMENT ON TABLE retrieval.embedding_generations IS
    'Immutable embedding configuration and indexed cutoff used to pin reproducible retrieval';
COMMENT ON TABLE retrieval.proposition_embeddings IS
    'Rebuildable Proposition meaning vectors; rows are candidates, never canonical truth';

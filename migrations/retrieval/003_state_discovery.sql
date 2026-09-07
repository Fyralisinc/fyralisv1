-- Derived State text vectors and exact discovery receipts. No raw Evidence vectors.
CREATE TABLE retrieval.state_text_embeddings (
    tenant_id text NOT NULL,
    model_digest text NOT NULL,
    text_digest text NOT NULL,
    embedding double precision[] NOT NULL CHECK (cardinality(embedding) = 512),
    PRIMARY KEY (tenant_id, model_digest, text_digest)
);

CREATE TABLE retrieval.state_discovery_results (
    tenant_id text NOT NULL,
    request_digest text NOT NULL,
    result_json jsonb NOT NULL,
    PRIMARY KEY (tenant_id, request_digest)
);

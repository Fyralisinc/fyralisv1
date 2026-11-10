CREATE TABLE retrieval.code_index_generations (
    tenant_id text NOT NULL,
    generation_id text NOT NULL CHECK (generation_id ~ '^gix_v1_[a-f0-9]{64}$'),
    source_instance_id text NOT NULL CHECK (length(btrim(source_instance_id)) > 0),
    connector_installation_id text NOT NULL
        CHECK (length(btrim(connector_installation_id)) > 0),
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    provider_repository_id bigint NOT NULL CHECK (provider_repository_id >= 1),
    repository_commit_sha char(40) NOT NULL CHECK (repository_commit_sha ~ '^[a-f0-9]{40}$'),
    identity jsonb NOT NULL CHECK (jsonb_typeof(identity) = 'object'),
    status text NOT NULL CHECK (status IN ('building', 'ready', 'current', 'failed', 'retired')),
    graph_digest char(64) NOT NULL CHECK (graph_digest ~ '^[a-f0-9]{64}$'),
    receipt jsonb NOT NULL CHECK (jsonb_typeof(receipt) = 'object'),
    created_at timestamptz NOT NULL,
    promoted_at timestamptz,
    PRIMARY KEY (tenant_id, generation_id),
    CHECK ((status = 'current') = (promoted_at IS NOT NULL) OR status = 'retired')
);

CREATE UNIQUE INDEX retrieval_one_current_code_generation_idx
    ON retrieval.code_index_generations (tenant_id, source_instance_id, provider_repository_id)
    WHERE status = 'current';

CREATE TABLE retrieval.code_repository_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL
        CHECK (length(btrim(connector_installation_id)) > 0),
    provider_repository_id bigint NOT NULL CHECK (provider_repository_id >= 1),
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    current_generation_id text NOT NULL,
    visible boolean NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, provider_repository_id),
    FOREIGN KEY (tenant_id, current_generation_id)
        REFERENCES retrieval.code_index_generations (tenant_id, generation_id)
        ON DELETE RESTRICT
);

CREATE TABLE retrieval.code_generation_files (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    path text NOT NULL CHECK (length(path) > 0),
    blob_digest char(64) NOT NULL CHECK (blob_digest ~ '^[a-f0-9]{64}$'),
    language text,
    byte_size bigint NOT NULL CHECK (byte_size >= 0),
    excluded boolean NOT NULL,
    exclusion_reason text,
    PRIMARY KEY (tenant_id, generation_id, path),
    FOREIGN KEY (tenant_id, generation_id)
        REFERENCES retrieval.code_index_generations (tenant_id, generation_id)
        ON DELETE RESTRICT,
    CHECK (excluded = (exclusion_reason IS NOT NULL))
);

CREATE TABLE retrieval.code_blob_analyses (
    tenant_id text NOT NULL,
    blob_digest char(64) NOT NULL CHECK (blob_digest ~ '^[a-f0-9]{64}$'),
    source_path text NOT NULL CHECK (length(source_path) > 0),
    analyzer_policy_digest char(64) NOT NULL
        CHECK (analyzer_policy_digest ~ '^[a-f0-9]{64}$'),
    analysis jsonb NOT NULL CHECK (jsonb_typeof(analysis) = 'object'),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, blob_digest, source_path, analyzer_policy_digest)
);

CREATE TABLE retrieval.code_chunks (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    chunk_id text NOT NULL CHECK (chunk_id ~ '^chunk_v1_[a-f0-9]{64}$'),
    path text NOT NULL,
    structural_path text[] NOT NULL CHECK (cardinality(structural_path) >= 1),
    start_line integer NOT NULL CHECK (start_line >= 1),
    end_line integer NOT NULL CHECK (end_line >= start_line),
    content_digest char(64) NOT NULL CHECK (content_digest ~ '^[a-f0-9]{64}$'),
    text text NOT NULL CHECK (length(text) > 0),
    PRIMARY KEY (tenant_id, generation_id, chunk_id),
    FOREIGN KEY (tenant_id, generation_id, path)
        REFERENCES retrieval.code_generation_files (tenant_id, generation_id, path)
        ON DELETE RESTRICT
);

CREATE INDEX retrieval_code_chunks_lexical_idx
    ON retrieval.code_chunks USING gin (to_tsvector('simple', text));

CREATE TABLE retrieval.code_symbols (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    symbol_id text NOT NULL CHECK (symbol_id ~ '^symbol_v1_[a-f0-9]{64}$'),
    language text NOT NULL,
    qualified_name text NOT NULL,
    symbol_kind text NOT NULL,
    path text NOT NULL,
    start_line integer NOT NULL CHECK (start_line >= 1),
    end_line integer NOT NULL CHECK (end_line >= start_line),
    PRIMARY KEY (tenant_id, generation_id, symbol_id),
    FOREIGN KEY (tenant_id, generation_id, path)
        REFERENCES retrieval.code_generation_files (tenant_id, generation_id, path)
        ON DELETE RESTRICT
);

CREATE INDEX retrieval_code_symbols_exact_idx
    ON retrieval.code_symbols (tenant_id, generation_id, qualified_name);

CREATE TABLE retrieval.code_edges (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    edge_id text NOT NULL CHECK (edge_id ~ '^edge_v1_[a-f0-9]{64}$'),
    source_kind text NOT NULL,
    source_key text NOT NULL,
    relationship text NOT NULL,
    target_kind text,
    target_key text,
    unresolved_target_locator text,
    authority text NOT NULL,
    producer text NOT NULL,
    producer_version text NOT NULL,
    PRIMARY KEY (tenant_id, generation_id, edge_id),
    FOREIGN KEY (tenant_id, generation_id)
        REFERENCES retrieval.code_index_generations (tenant_id, generation_id)
        ON DELETE RESTRICT,
    CHECK ((target_key IS NULL) <> (unresolved_target_locator IS NULL)),
    CHECK ((target_key IS NULL) = (target_kind IS NULL))
);

CREATE INDEX retrieval_code_edges_source_idx
    ON retrieval.code_edges (tenant_id, generation_id, source_kind, source_key, relationship);

CREATE INDEX retrieval_code_edges_target_idx
    ON retrieval.code_edges (tenant_id, generation_id, target_kind, target_key, relationship)
    WHERE target_key IS NOT NULL;

COMMENT ON TABLE retrieval.code_index_generations IS
    'Rebuildable exact-commit code graph generations; never canonical Evidence or State';
COMMENT ON TABLE retrieval.code_repository_heads IS
    'Access-hideable pointer to the sole queryable code generation per Repository';
COMMENT ON TABLE retrieval.code_blob_analyses IS
    'Tenant-scoped reusable structural analyses keyed by content, path and analyzer policy';

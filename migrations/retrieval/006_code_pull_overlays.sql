CREATE TABLE retrieval.code_pull_overlays (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL CHECK (length(btrim(source_instance_id)) > 0),
    connector_installation_id text NOT NULL CHECK (length(btrim(connector_installation_id)) > 0),
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    provider_repository_id bigint NOT NULL CHECK (provider_repository_id >= 1),
    pull_number bigint NOT NULL CHECK (pull_number >= 1),
    provider_pull_request_id bigint NOT NULL CHECK (provider_pull_request_id >= 1),
    base_generation_id text NOT NULL CHECK (base_generation_id ~ '^gix_v1_[a-f0-9]{64}$'),
    base_commit_sha char(40) NOT NULL CHECK (base_commit_sha ~ '^[a-f0-9]{40}$'),
    head_generation_id text NOT NULL CHECK (head_generation_id ~ '^gix_v1_[a-f0-9]{64}$'),
    head_commit_sha char(40) NOT NULL CHECK (head_commit_sha ~ '^[a-f0-9]{40}$'),
    evidence_ids text[] NOT NULL CHECK (cardinality(evidence_ids) BETWEEN 1 AND 8),
    changed_paths text[] NOT NULL CHECK (cardinality(changed_paths) BETWEEN 1 AND 3000),
    relationship_digest char(64) NOT NULL CHECK (relationship_digest ~ '^[a-f0-9]{64}$'),
    capture_digest char(64) NOT NULL CHECK (capture_digest ~ '^[a-f0-9]{64}$'),
    active boolean NOT NULL,
    created_at timestamptz NOT NULL,
    retired_at timestamptz,
    PRIMARY KEY (tenant_id, head_generation_id),
    FOREIGN KEY (tenant_id, base_generation_id)
        REFERENCES retrieval.code_index_generations (tenant_id, generation_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, head_generation_id)
        REFERENCES retrieval.code_index_generations (tenant_id, generation_id) ON DELETE RESTRICT,
    CHECK (base_generation_id <> head_generation_id),
    CHECK (active = (retired_at IS NULL))
);

CREATE UNIQUE INDEX retrieval_one_active_code_pull_overlay_idx
    ON retrieval.code_pull_overlays (
        tenant_id, source_instance_id, provider_repository_id, pull_number
    ) WHERE active;

CREATE INDEX retrieval_code_pull_overlay_head_idx
    ON retrieval.code_pull_overlays (tenant_id, head_generation_id) WHERE active;

COMMENT ON TABLE retrieval.code_pull_overlays IS
    'Immutable authority binding from one open PR to exact retained base and ready head graphs';

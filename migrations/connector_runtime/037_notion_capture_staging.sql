-- Exact accepted provider bytes until verified immutable raw custody is committed.
-- Separate from shared attempts so unrelated connector runtimes cannot read Notion bodies.
CREATE TABLE connector_runtime.notion_capture_staging (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL,
    capture_id text NOT NULL,
    page_digest text NOT NULL CHECK (page_digest ~ '^[a-f0-9]{64}$'),
    response_body bytea NOT NULL CHECK (octet_length(response_body) <= 67108864),
    PRIMARY KEY (tenant_id, source_instance_id, connector_installation_id,
                 installation_generation, capture_id),
    FOREIGN KEY (tenant_id, source_instance_id, connector_installation_id,
                 installation_generation, capture_id)
      REFERENCES connector_runtime.raw_capture_attempts
        (tenant_id, source_instance_id, connector_installation_id,
         installation_generation, capture_id),
    CHECK (encode(sha256(response_body), 'hex') = page_digest)
);
COMMENT ON TABLE connector_runtime.notion_capture_staging IS
    'Notion accepted original bytes; atomically prepared, retained through failures, removed only with verified custody receipt';

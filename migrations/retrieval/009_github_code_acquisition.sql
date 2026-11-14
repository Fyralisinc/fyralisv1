CREATE TABLE retrieval.github_code_acquisitions (
    tenant_id text NOT NULL,
    acquisition_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation > 0),
    repository_id bigint NOT NULL CHECK (repository_id > 0),
    pull_number bigint NOT NULL DEFAULT 0 CHECK (pull_number >= 0),
    status text NOT NULL CHECK (status IN ('acquiring','captured','enqueued','failed','superseded')),
    metadata jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(metadata)='object'),
    index_job_id text,
    failure_code text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    next_eligible_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, acquisition_id)
);
CREATE UNIQUE INDEX github_code_acquisition_active_idx
    ON retrieval.github_code_acquisitions
    (tenant_id,source_instance_id,repository_id,pull_number)
    WHERE status IN ('acquiring','captured');
CREATE TABLE retrieval.github_code_requests (
    tenant_id text NOT NULL,
    acquisition_id text NOT NULL,
    request_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('repository','branch','pull','open_pulls','pull_files','tree','blob','verify_pull')),
    path text NOT NULL,
    query jsonb NOT NULL DEFAULT '{}',
    context jsonb NOT NULL DEFAULT '{}',
    object_key text,
    content_digest text,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id,acquisition_id,request_id),
    FOREIGN KEY (tenant_id,acquisition_id)
        REFERENCES retrieval.github_code_acquisitions (tenant_id,acquisition_id),
    CHECK ((object_key IS NULL AND content_digest IS NULL AND completed_at IS NULL)
        OR (object_key ~ '^raw/v3/[a-f0-9]{64}$'
            AND content_digest ~ '^[a-f0-9]{64}$' AND completed_at IS NOT NULL))
);
CREATE TABLE retrieval.github_code_files (
    tenant_id text NOT NULL,
    acquisition_id text NOT NULL,
    path text NOT NULL,
    blob_sha text NOT NULL CHECK (blob_sha ~ '^[a-f0-9]{40}$'),
    byte_size bigint NOT NULL CHECK (byte_size >= 0),
    PRIMARY KEY (tenant_id,acquisition_id,path),
    FOREIGN KEY (tenant_id,acquisition_id)
        REFERENCES retrieval.github_code_acquisitions (tenant_id,acquisition_id)
);
CREATE INDEX github_code_request_pending_idx ON retrieval.github_code_requests
    (tenant_id,acquisition_id,kind,request_id) WHERE completed_at IS NULL;
COMMENT ON TABLE retrieval.github_code_acquisitions IS
    'Restartable native code acquisition; source bytes stay in immutable raw/code custody';

CREATE TABLE tool_execution.artifact_qualifications (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    qualification_id text NOT NULL,
    resource_id text NOT NULL,
    payload_json text NOT NULL,
    lifecycle_revision bigint NOT NULL DEFAULT 1 CHECK (lifecycle_revision > 0),
    active boolean NOT NULL DEFAULT false,
    PRIMARY KEY (tenant_id, principal_id, qualification_id)
);

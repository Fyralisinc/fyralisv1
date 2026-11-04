CREATE TABLE tool_execution.work (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    work_id text NOT NULL,
    intent_json text NOT NULL,
    frame_json text NOT NULL,
    version bigint NOT NULL DEFAULT 1,
    fence bigint NOT NULL DEFAULT 0,
    lease_until timestamptz,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, work_id)
);
CREATE TABLE tool_execution.work_events (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    work_id text NOT NULL,
    version bigint NOT NULL,
    event text NOT NULL,
    frame_json text NOT NULL,
    happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, work_id, version),
    FOREIGN KEY (tenant_id, principal_id, work_id)
      REFERENCES tool_execution.work(tenant_id, principal_id, work_id)
);
CREATE TABLE tool_execution.work_commands (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    work_id text NOT NULL,
    command_id text NOT NULL,
    intent_json text NOT NULL,
    result_json text NOT NULL,
    PRIMARY KEY (tenant_id,principal_id,work_id,command_id),
    FOREIGN KEY (tenant_id,principal_id,work_id)
      REFERENCES tool_execution.work(tenant_id,principal_id,work_id)
);

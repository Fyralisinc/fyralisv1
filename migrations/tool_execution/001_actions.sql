-- External-effect history is operational, distinct from semantic knowledge.
CREATE SCHEMA IF NOT EXISTS tool_execution;
CREATE TABLE tool_execution.actions (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    intent_json text NOT NULL,
    authority_json text NOT NULL,
    dispatch_authority_json text,
    corrects_command_id text,
    status text NOT NULL CHECK (status IN
      ('prepared','submitted','confirmed','failed','uncertain','cancelled_before_dispatch')),
    output_json text,
    acknowledgment_json text,
    failure_code text,
    version bigint NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, command_id),
    CHECK ((status = 'confirmed') = (output_json IS NOT NULL))
);
CREATE TABLE tool_execution.action_events (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    version bigint NOT NULL,
    status text NOT NULL,
    happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, command_id, version),
    FOREIGN KEY (tenant_id, principal_id, command_id)
      REFERENCES tool_execution.actions (tenant_id, principal_id, command_id)
);

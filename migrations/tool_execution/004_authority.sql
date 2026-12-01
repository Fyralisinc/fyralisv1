CREATE TABLE tool_execution.connections (
  tenant_id text NOT NULL, connection_id text NOT NULL, payload_json text NOT NULL,
  PRIMARY KEY(tenant_id,connection_id)
);
CREATE TABLE tool_execution.grants (
  tenant_id text NOT NULL, principal_id text NOT NULL, tool_id text NOT NULL,
  tool_version bigint NOT NULL, payload_json text NOT NULL,
  PRIMARY KEY(tenant_id,principal_id,tool_id,tool_version)
);
CREATE TABLE tool_execution.authority_events (
  sequence bigserial PRIMARY KEY, tenant_id text NOT NULL, issuer_id text NOT NULL,
  kind text NOT NULL, payload_json text NOT NULL,
  happened_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

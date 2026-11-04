-- These are execution bindings to Learning-owned definitions, not another ability library.
CREATE TABLE tool_execution.capability_bindings (
  tenant_id text NOT NULL,
  principal_id text NOT NULL,
  capability_id text NOT NULL,
  capability_version bigint NOT NULL,
  binding_version bigint NOT NULL,
  payload_json text NOT NULL,
  retired boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(tenant_id,principal_id,capability_id,capability_version,binding_version)
);

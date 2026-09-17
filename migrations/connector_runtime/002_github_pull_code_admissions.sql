CREATE TABLE connector_runtime.github_pull_code_admission_decisions (
    tenant_id text NOT NULL CHECK (length(tenant_id) > 0),
    admission_id text NOT NULL
        CHECK (admission_id ~ '^gpca_v1_[a-f0-9]{64}$'),
    decision_generation bigint NOT NULL CHECK (decision_generation >= 1),
    active boolean NOT NULL,
    decision_json bytea NOT NULL
        CHECK (octet_length(decision_json) BETWEEN 1 AND 1000000),
    decision_digest text NOT NULL
        CHECK (decision_digest ~ '^[a-f0-9]{64}$'),
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, admission_id, decision_generation)
);

CREATE FUNCTION connector_runtime.reject_github_pull_code_admission_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'GitHub pull-code admission history is append-only';
END;
$$;

CREATE TRIGGER github_pull_code_admission_append_only
BEFORE UPDATE OR DELETE ON connector_runtime.github_pull_code_admission_decisions
FOR EACH ROW
EXECUTE FUNCTION connector_runtime.reject_github_pull_code_admission_mutation();

COMMENT ON TABLE connector_runtime.github_pull_code_admission_decisions IS
    'Append-only exact custody-to-code-generation admission and revocation decisions';

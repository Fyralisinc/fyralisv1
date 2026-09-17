ALTER TABLE connector_runtime.github_pull_code_admission_decisions
    ADD COLUMN command_id text
        CHECK (command_id ~ '^gpcc_v1_[a-f0-9]{64}$'),
    ADD COLUMN governance_json bytea
        CHECK (octet_length(governance_json) BETWEEN 1 AND 1000000),
    ADD COLUMN governance_digest text
        CHECK (governance_digest ~ '^[a-f0-9]{64}$'),
    ADD CONSTRAINT github_pull_code_admission_governance_complete
        CHECK (
            (command_id IS NULL AND governance_json IS NULL AND governance_digest IS NULL)
            OR
            (command_id IS NOT NULL AND governance_json IS NOT NULL AND governance_digest IS NOT NULL)
        );

CREATE UNIQUE INDEX github_pull_code_admission_command_identity
    ON connector_runtime.github_pull_code_admission_decisions (tenant_id, command_id)
    WHERE command_id IS NOT NULL;

COMMENT ON COLUMN connector_runtime.github_pull_code_admission_decisions.command_id IS
    'Deterministic trusted-actor admission command identity; null only for pre-governance history';

COMMENT ON COLUMN connector_runtime.github_pull_code_admission_decisions.governance_json IS
    'Canonical command, trusted authority snapshot, and resulting decision; null only for pre-governance history';

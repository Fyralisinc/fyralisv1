-- Host-issued operational admission, separate from semantic company knowledge.
-- Issuance precedes work submission so a lost response recovers the same allowance.
CREATE TABLE tool_execution.work_admissions (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    admission_id text NOT NULL,
    command_id text NOT NULL,
    instruction_digest text NOT NULL CHECK (instruction_digest ~ '^[a-f0-9]{64}$'),
    policy_id text NOT NULL,
    policy_version bigint NOT NULL CHECK (policy_version > 0),
    kind text NOT NULL CHECK (kind IN ('execute','build_tool','learn_demonstration','maintain_outcome')),
    request_json text NOT NULL,
    references_json text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, admission_id),
    UNIQUE (tenant_id, principal_id, command_id)
);

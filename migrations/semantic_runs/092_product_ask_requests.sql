-- Product request recovery; facts and provider attempts keep their existing ledgers.
CREATE TABLE semantic_runs.product_ask_requests (
    tenant_id text NOT NULL,
    request_id text NOT NULL CHECK (length(request_id) BETWEEN 1 AND 200),
    principal_digest char(64) NOT NULL,
    body_digest char(64) NOT NULL,
    question_request jsonb NOT NULL,
    state_entry_version_id text,
    status text NOT NULL CHECK (status IN ('pending','running','completed','failed','cancelled')),
    answer jsonb,
    release_receipt jsonb,
    error_code text,
    elapsed_ms double precision,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,request_id),
    CHECK ((status='completed') = (answer IS NOT NULL))
);

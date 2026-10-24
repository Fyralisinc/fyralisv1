-- Operational response custody and an atomic event-to-work handoff. No subscriptions start here.
CREATE TABLE tool_execution.external_expectations (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    work_id text NOT NULL,
    expectation_id text NOT NULL,
    connection_id text NOT NULL,
    conversation_id text NOT NULL,
    thread_id text NOT NULL,
    native_request_id text NOT NULL,
    payload_json text NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','consumed','closed')),
    consumed_event_id text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, expectation_id),
    FOREIGN KEY (tenant_id, principal_id, work_id)
      REFERENCES tool_execution.work(tenant_id, principal_id, work_id)
);
CREATE INDEX external_expectation_matching ON tool_execution.external_expectations
    (tenant_id, principal_id, connection_id, conversation_id, thread_id, native_request_id)
    WHERE status = 'open';

CREATE TABLE tool_execution.provider_event_inbox (
    tenant_id text NOT NULL,
    connection_id text NOT NULL,
    native_event_id text NOT NULL,
    principal_id text NOT NULL,
    payload_json text NOT NULL,
    status text NOT NULL DEFAULT 'pending'
      CHECK (status IN ('pending','ambiguous','ignored','delivered')),
    work_id text,
    expectation_id text,
    delivered_version bigint,
    received_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, connection_id, native_event_id)
);

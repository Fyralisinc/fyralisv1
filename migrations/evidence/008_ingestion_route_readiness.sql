ALTER TABLE evidence.route_outbox
    ADD COLUMN route_readiness_policy text;

ALTER TABLE evidence.route_outbox
    ADD CONSTRAINT evidence_route_outbox_readiness_policy_check
    CHECK (
        route_readiness_policy IS NULL
        OR route_readiness_policy = 'source_ingestion_v1'
    );

CREATE INDEX evidence_route_outbox_ingestion_readiness_idx
    ON evidence.route_outbox (tenant_id, route_readiness_policy, status, created_at)
    WHERE route_readiness_policy IS NOT NULL;

COMMENT ON COLUMN evidence.route_outbox.route_readiness_policy IS
    'Trusted coordinator-owned claim fence; NULL preserves existing route behavior';

CREATE TABLE evidence.route_readiness (
    tenant_id text NOT NULL,
    route_event_id text NOT NULL,
    readiness_policy text NOT NULL CHECK (readiness_policy = 'source_ingestion_v1'),
    current_decision text CHECK (current_decision = 'READY_FOR_THINK'),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, route_event_id),
    FOREIGN KEY (tenant_id, route_event_id)
        REFERENCES evidence.route_outbox (tenant_id, event_id) ON DELETE RESTRICT
);

COMMENT ON TABLE evidence.route_readiness IS
    'Evidence-owned fail-closed route decision projection; Phase 2 creates no READY decision';

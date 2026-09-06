CREATE SCHEMA ingestion;

CREATE TABLE ingestion.command_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL,
    command_basis jsonb NOT NULL,
    command_basis_digest char(64) NOT NULL,
    candidate_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    append_disposition text NOT NULL,
    semantic_route text NOT NULL,
    route_event_id text,
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, route_event_id)
        REFERENCES evidence.route_outbox (tenant_id, event_id) ON DELETE RESTRICT,
    CHECK (
        (semantic_route = 'none' AND route_event_id IS NULL)
        OR
        (semantic_route IN ('assimilate', 'reconcile') AND route_event_id IS NOT NULL)
    )
);

CREATE TABLE ingestion.grounding_readiness_work (
    tenant_id text NOT NULL,
    grounding_work_id text NOT NULL,
    evidence_id text NOT NULL,
    candidate_digest char(64) NOT NULL,
    route_event_id text NOT NULL,
    primary_object_claim jsonb NOT NULL,
    captured_project_reference text NOT NULL,
    arrival_access_assertion jsonb NOT NULL,
    source_grounding_policy_version text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    source_descriptor_version bigint NOT NULL CHECK (source_descriptor_version >= 1),
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    source_authority_version bigint NOT NULL CHECK (source_authority_version >= 1),
    current_state text NOT NULL CHECK (
        current_state IN (
            'PENDING_GROUNDING',
            'GROUNDING_IN_PROGRESS',
            'RETRYABLE_FAILURE',
            'GROUNDING_PASS_COMPLETE',
            'GROUNDING_COMPLETE_PENDING_AUTHORIZATION',
            'IDENTITY_PARKED',
            'ACCESS_PARKED',
            'QUARANTINED',
            'READY_FOR_THINK'
        )
    ),
    recovery_pointer text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, grounding_work_id),
    UNIQUE (tenant_id, route_event_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, route_event_id)
        REFERENCES evidence.route_outbox (tenant_id, event_id) ON DELETE RESTRICT
);

CREATE TABLE ingestion.normalized_delivery_receipts (
    tenant_id text NOT NULL,
    cluster_id text NOT NULL,
    stream_name text NOT NULL,
    partition_id bigint NOT NULL CHECK (partition_id >= 0),
    offset_id bigint NOT NULL CHECK (offset_id >= 0),
    normalized_envelope_version bigint CHECK (normalized_envelope_version >= 1),
    normalized_wire_digest char(64) NOT NULL,
    raw_lineage jsonb NOT NULL,
    producer_versions jsonb,
    command_id text,
    evidence_id text,
    candidate_digest char(64),
    outcome text NOT NULL CHECK (
        outcome IN (
            'EVIDENCE_STORED_PENDING_GROUNDING',
            'NO_ROUTE_COMPLETE',
            'QUARANTINED'
        )
    ),
    append_disposition text,
    route_event_id text,
    grounding_work_id text,
    quarantine_reason text,
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, cluster_id, stream_name, partition_id, offset_id),
    UNIQUE (cluster_id, stream_name, partition_id, offset_id),
    FOREIGN KEY (tenant_id, command_id)
        REFERENCES ingestion.command_receipts (tenant_id, command_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, route_event_id)
        REFERENCES evidence.route_outbox (tenant_id, event_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, grounding_work_id)
        REFERENCES ingestion.grounding_readiness_work
            (tenant_id, grounding_work_id) ON DELETE RESTRICT,
    CHECK (
        (outcome = 'NO_ROUTE_COMPLETE'
            AND normalized_envelope_version IS NOT NULL
            AND producer_versions IS NOT NULL
            AND command_id IS NOT NULL AND evidence_id IS NOT NULL
            AND candidate_digest IS NOT NULL AND append_disposition IS NOT NULL
            AND route_event_id IS NULL AND grounding_work_id IS NULL
            AND quarantine_reason IS NULL)
        OR
        (outcome = 'EVIDENCE_STORED_PENDING_GROUNDING'
            AND normalized_envelope_version IS NOT NULL
            AND producer_versions IS NOT NULL
            AND command_id IS NOT NULL AND evidence_id IS NOT NULL
            AND candidate_digest IS NOT NULL AND append_disposition IS NOT NULL
            AND route_event_id IS NOT NULL AND grounding_work_id IS NOT NULL
            AND quarantine_reason IS NULL)
        OR
        (outcome = 'QUARANTINED'
            AND route_event_id IS NULL AND grounding_work_id IS NULL
            AND append_disposition IS NULL AND quarantine_reason IS NOT NULL)
    )
);

COMMENT ON TABLE ingestion.normalized_delivery_receipts IS
    'Immutable normalized-delivery custody outcomes; semantic readiness advances separately';

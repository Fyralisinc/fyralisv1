CREATE TABLE evidence.source_descriptors (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    descriptor_version bigint NOT NULL CHECK (descriptor_version >= 1),
    source_type text NOT NULL CHECK (length(source_type) > 0),
    semantic_role text NOT NULL CHECK (length(semantic_role) > 0),
    authority_notes text NOT NULL CHECK (length(authority_notes) > 0),
    freshness_notes text NOT NULL CHECK (length(freshness_notes) > 0),
    revision_capability text NOT NULL CHECK (
        revision_capability IN (
            'full_snapshot_total_order',
            'patch_predecessor_chain',
            'immutable_event'
        )
    ),
    payload_digest char(64) NOT NULL,
    registered_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, descriptor_version)
);

CREATE TABLE evidence.tenant_sequences (
    tenant_id text PRIMARY KEY,
    last_evidence_sequence bigint NOT NULL CHECK (last_evidence_sequence >= 0)
);

CREATE TABLE evidence.source_items (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    source_item_key text NOT NULL,
    revision_capability text NOT NULL CHECK (
        revision_capability IN (
            'full_snapshot_total_order',
            'patch_predecessor_chain',
            'immutable_event'
        )
    ),
    current_head_evidence_id text,
    current_head_revision_key text,
    current_head_revision_order bigint,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, source_item_key),
    CHECK (
        (current_head_evidence_id IS NULL AND current_head_revision_key IS NULL)
        OR
        (current_head_evidence_id IS NOT NULL AND current_head_revision_key IS NOT NULL)
    )
);

CREATE TABLE evidence.items (
    tenant_id text NOT NULL,
    evidence_id text NOT NULL,
    evidence_sequence bigint NOT NULL CHECK (evidence_sequence >= 1),
    source_instance_id text NOT NULL,
    source_descriptor_version bigint NOT NULL CHECK (source_descriptor_version >= 1),
    source_item_key text NOT NULL,
    revision_key text NOT NULL,
    predecessor_revision_key text,
    revision_order bigint CHECK (revision_order >= 0),
    evidence_kind text NOT NULL CHECK (
        evidence_kind IN ('message', 'document', 'ticket', 'event')
    ),
    content text NOT NULL CHECK (length(btrim(content)) > 0),
    source_created_at timestamptz,
    source_updated_at timestamptz,
    author_locator text,
    source_locator text NOT NULL CHECK (length(source_locator) > 0),
    access_compartments text[] NOT NULL DEFAULT '{}',
    attributes jsonb NOT NULL DEFAULT '[]'::jsonb,
    stable_payload_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    historical_no_semantic_route boolean NOT NULL,
    PRIMARY KEY (tenant_id, evidence_id),
    UNIQUE (tenant_id, evidence_sequence),
    UNIQUE (tenant_id, source_instance_id, source_item_key, revision_key),
    FOREIGN KEY (tenant_id, source_instance_id, source_descriptor_version)
        REFERENCES evidence.source_descriptors
            (tenant_id, source_instance_id, descriptor_version)
        ON DELETE RESTRICT
);

CREATE INDEX evidence_items_source_item_idx
    ON evidence.items (tenant_id, source_instance_id, source_item_key, evidence_sequence);

ALTER TABLE evidence.source_items
    ADD CONSTRAINT evidence_source_items_head_fk
    FOREIGN KEY (tenant_id, current_head_evidence_id)
    REFERENCES evidence.items (tenant_id, evidence_id)
    ON DELETE RESTRICT;

CREATE TABLE evidence.revision_anomalies (
    tenant_id text NOT NULL,
    evidence_id text NOT NULL,
    anomaly_kind text NOT NULL CHECK (anomaly_kind IN ('revision_gap', 'revision_conflict')),
    head_evidence_id text,
    detail text NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, evidence_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.append_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    evidence_id text NOT NULL,
    disposition text NOT NULL CHECK (
        disposition IN (
            'inserted_initial',
            'inserted_head_advance',
            'inserted_historical',
            'inserted_revision_gap',
            'inserted_revision_conflict',
            'duplicate'
        )
    ),
    semantic_route text NOT NULL CHECK (
        semantic_route IN ('assimilate', 'reconcile', 'none')
    ),
    old_head_evidence_id text,
    new_head_evidence_id text,
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.route_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    evidence_id text NOT NULL,
    semantic_route text NOT NULL CHECK (semantic_route IN ('assimilate', 'reconcile')),
    old_head_evidence_id text,
    new_head_evidence_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('pending', 'processing', 'published')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at timestamptz NOT NULL,
    lease_until timestamptz,
    claimed_by text,
    published_at timestamptz,
    PRIMARY KEY (tenant_id, event_id),
    UNIQUE (tenant_id, evidence_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'processing' AND lease_until IS NOT NULL AND claimed_by IS NOT NULL)
        OR
        (status <> 'processing' AND lease_until IS NULL AND claimed_by IS NULL)
    ),
    CHECK (
        (status = 'published' AND published_at IS NOT NULL)
        OR
        (status <> 'published' AND published_at IS NULL)
    )
);

CREATE INDEX evidence_route_outbox_claim_idx
    ON evidence.route_outbox (tenant_id, status, lease_until, created_at);

COMMENT ON TABLE evidence.items IS 'Immutable canonical Evidence ledger';
COMMENT ON TABLE evidence.route_outbox IS
    'Exclusive assimilation or reconciliation routes committed with Evidence';

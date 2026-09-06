CREATE TABLE objects.object_alias_decisions (
    tenant_id text NOT NULL,
    alias_decision_id text NOT NULL CHECK (length(alias_decision_id) > 0),
    alias_id text NOT NULL,
    object_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('approved', 'rejected', 'superseded')),
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 1),
    evidence_id text,
    provenance_id text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, alias_decision_id),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, alias_id)
        REFERENCES objects.object_aliases (tenant_id, alias_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    CHECK ((evidence_id IS NULL) = (provenance_id IS NULL))
);

INSERT INTO objects.object_alias_decisions (
    tenant_id, alias_decision_id, alias_id, object_id, status,
    object_registry_version, command_id, decided_at
)
SELECT tenant_id, 'legacy:' || alias_id, alias_id, object_id, 'approved',
       created_registry_version, 'legacy-alias:' || alias_id, created_at
FROM objects.object_aliases;

CREATE INDEX object_alias_decisions_history_idx
    ON objects.object_alias_decisions
        (tenant_id, alias_id, object_registry_version DESC, alias_decision_id DESC);

CREATE VIEW objects.current_object_aliases AS
SELECT alias.*
FROM objects.object_aliases AS alias
JOIN LATERAL (
    SELECT decision.status
    FROM objects.object_alias_decisions AS decision
    WHERE decision.tenant_id = alias.tenant_id
      AND decision.alias_id = alias.alias_id
    ORDER BY decision.object_registry_version DESC, decision.alias_decision_id DESC
    LIMIT 1
) AS current_decision ON current_decision.status = 'approved';

ALTER TABLE objects.object_source_refs
    DROP CONSTRAINT object_source_refs_tenant_id_source_instance_id_reference_n_key,
    ADD COLUMN valid_from timestamptz,
    ADD COLUMN valid_to timestamptz,
    ADD COLUMN retired_registry_version bigint,
    ADD COLUMN evidence_id text,
    ADD COLUMN provenance_id text,
    ADD CHECK (valid_from IS NULL OR valid_to IS NULL OR valid_to > valid_from),
    ADD CHECK (retired_registry_version IS NULL OR retired_registry_version >= 1),
    ADD CHECK ((evidence_id IS NULL) = (provenance_id IS NULL)),
    ADD FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT;

CREATE UNIQUE INDEX object_source_refs_current_identity_idx
    ON objects.object_source_refs (
        tenant_id, source_instance_id, reference_namespace, reference_value
    )
    WHERE retired_registry_version IS NULL;

CREATE INDEX object_source_refs_temporal_identity_idx
    ON objects.object_source_refs (
        tenant_id, source_instance_id, reference_namespace, reference_value,
        valid_from, valid_to, created_registry_version
    );

CREATE TABLE objects.object_canonical_name_decisions (
    tenant_id text NOT NULL,
    canonical_name_decision_id text NOT NULL CHECK (length(canonical_name_decision_id) > 0),
    object_id text NOT NULL,
    canonical_name text NOT NULL CHECK (length(btrim(canonical_name)) > 0),
    normalized_name text NOT NULL CHECK (length(normalized_name) > 0),
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 1),
    evidence_id text,
    provenance_id text,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, canonical_name_decision_id),
    UNIQUE (tenant_id, object_id, object_registry_version),
    UNIQUE (tenant_id, command_id),
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    CHECK ((evidence_id IS NULL) = (provenance_id IS NULL))
);

INSERT INTO objects.object_canonical_name_decisions (
    tenant_id, canonical_name_decision_id, object_id, canonical_name, normalized_name,
    object_registry_version, command_id, decided_at
)
SELECT tenant_id, 'legacy:' || object_id, object_id, canonical_name, normalized_name,
       created_registry_version, 'legacy-name:' || object_id, created_at
FROM objects.objects;

CREATE INDEX object_canonical_name_history_idx
    ON objects.object_canonical_name_decisions
        (tenant_id, object_id, object_registry_version, canonical_name_decision_id);

ALTER TABLE objects.object_command_receipts
    DROP CONSTRAINT object_command_receipts_command_kind_check,
    ADD CONSTRAINT object_command_receipts_command_kind_check CHECK (
        command_kind IN (
            'register', 'add_alias', 'add_source_reference', 'bind_evidence', 'merge_objects',
            'set_alias_status', 'reassign_source_reference', 'set_canonical_name'
        )
    );

ALTER TABLE objects.object_outbox
    DROP CONSTRAINT object_outbox_event_kind_check,
    ADD CONSTRAINT object_outbox_event_kind_check CHECK (
        event_kind IN (
            'object_registered', 'alias_added', 'source_reference_added',
            'alias_status_changed', 'source_reference_reassigned',
            'canonical_name_changed', 'binding_decided', 'binding_corrected', 'object_merged'
        )
    );

COMMENT ON TABLE objects.object_alias_decisions IS
    'Append-only canonical alias status history; only the latest approved status resolves';
COMMENT ON COLUMN objects.object_source_refs.valid_from IS
    'Optional source-proven effective time; NULL means unbounded before';
COMMENT ON COLUMN objects.object_source_refs.valid_to IS
    'Optional exclusive source-proven effective time; NULL means unbounded after';
COMMENT ON COLUMN objects.object_source_refs.retired_registry_version IS
    'Registry cutoff at which this assignment stopped being the default current assignment';
COMMENT ON TABLE objects.object_canonical_name_decisions IS
    'Append-only canonical-name provenance history; objects.objects holds the current projection';

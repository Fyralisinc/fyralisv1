CREATE TABLE objects.registry_versions (
    tenant_id text PRIMARY KEY,
    last_object_version bigint NOT NULL CHECK (last_object_version >= 0)
);

CREATE TABLE objects.binding_sequences (
    tenant_id text PRIMARY KEY,
    last_binding_sequence bigint NOT NULL CHECK (last_binding_sequence >= 0)
);

CREATE TABLE objects.objects (
    tenant_id text NOT NULL,
    object_id text NOT NULL,
    object_kind text NOT NULL CHECK (
        object_kind IN ('person', 'organization', 'project', 'system', 'document', 'other')
    ),
    canonical_name text NOT NULL CHECK (length(btrim(canonical_name)) > 0),
    normalized_name text NOT NULL CHECK (length(normalized_name) > 0),
    object_version bigint NOT NULL CHECK (object_version >= 1),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, object_id)
);

CREATE INDEX objects_normalized_name_idx
    ON objects.objects (tenant_id, normalized_name);

CREATE TABLE objects.object_aliases (
    tenant_id text NOT NULL,
    alias_id text NOT NULL,
    object_id text NOT NULL,
    alias text NOT NULL CHECK (length(btrim(alias)) > 0),
    normalized_alias text NOT NULL CHECK (length(normalized_alias) > 0),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, alias_id),
    UNIQUE (tenant_id, object_id, normalized_alias),
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT
);

CREATE INDEX object_aliases_resolution_idx
    ON objects.object_aliases (tenant_id, normalized_alias);

CREATE TABLE objects.object_source_refs (
    tenant_id text NOT NULL,
    source_reference_id text NOT NULL,
    object_id text NOT NULL,
    source_instance_id text NOT NULL,
    reference_namespace text NOT NULL CHECK (length(reference_namespace) > 0),
    reference_value text NOT NULL CHECK (length(reference_value) > 0),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_reference_id),
    UNIQUE (
        tenant_id,
        source_instance_id,
        reference_namespace,
        reference_value
    ),
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT
);

CREATE TABLE objects.evidence_binding_decisions (
    tenant_id text NOT NULL,
    binding_id text NOT NULL,
    evidence_id text NOT NULL,
    mention_text text NOT NULL CHECK (length(btrim(mention_text)) > 0),
    mention_start integer NOT NULL CHECK (mention_start >= 0),
    mention_end integer NOT NULL CHECK (mention_end > mention_start),
    resolution_kind text NOT NULL CHECK (
        resolution_kind IN ('resolved', 'ambiguous', 'unresolved')
    ),
    resolver_version text NOT NULL CHECK (length(resolver_version) > 0),
    binding_sequence bigint NOT NULL CHECK (binding_sequence >= 1),
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 0),
    supersedes_binding_id text,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, binding_id),
    UNIQUE (tenant_id, binding_sequence),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, supersedes_binding_id)
        REFERENCES objects.evidence_binding_decisions (tenant_id, binding_id)
        ON DELETE RESTRICT
);

CREATE TABLE objects.evidence_binding_objects (
    tenant_id text NOT NULL,
    binding_id text NOT NULL,
    object_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    PRIMARY KEY (tenant_id, binding_id, object_id),
    UNIQUE (tenant_id, binding_id, ordinal),
    FOREIGN KEY (tenant_id, binding_id)
        REFERENCES objects.evidence_binding_decisions (tenant_id, binding_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT
);

CREATE TABLE objects.current_evidence_bindings (
    tenant_id text NOT NULL,
    evidence_id text NOT NULL,
    mention_start integer NOT NULL,
    mention_end integer NOT NULL,
    binding_id text NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, evidence_id, mention_start, mention_end),
    UNIQUE (tenant_id, binding_id),
    FOREIGN KEY (tenant_id, binding_id)
        REFERENCES objects.evidence_binding_decisions (tenant_id, binding_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE TABLE objects.object_command_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    command_kind text NOT NULL CHECK (
        command_kind IN ('register', 'add_alias', 'add_source_reference', 'bind_evidence')
    ),
    request_digest char(64) NOT NULL,
    result_json jsonb NOT NULL,
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id)
);

CREATE TABLE objects.object_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    event_kind text NOT NULL CHECK (
        event_kind IN (
            'object_registered',
            'alias_added',
            'source_reference_added',
            'binding_decided',
            'binding_corrected'
        )
    ),
    object_id text,
    binding_id text,
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 0),
    binding_sequence bigint NOT NULL CHECK (binding_sequence >= 0),
    status text NOT NULL CHECK (status IN ('pending', 'processing', 'published')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at timestamptz NOT NULL,
    lease_until timestamptz,
    claimed_by text,
    published_at timestamptz,
    PRIMARY KEY (tenant_id, event_id),
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, binding_id)
        REFERENCES objects.evidence_binding_decisions (tenant_id, binding_id)
        ON DELETE RESTRICT,
    CHECK (
        (
            event_kind IN ('binding_decided', 'binding_corrected')
            AND binding_id IS NOT NULL
        )
        OR
        (
            event_kind NOT IN ('binding_decided', 'binding_corrected')
            AND object_id IS NOT NULL
        )
    ),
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

CREATE INDEX object_outbox_claim_idx
    ON objects.object_outbox (tenant_id, status, lease_until, created_at);

COMMENT ON TABLE objects.evidence_binding_decisions IS
    'Append-only identity decisions; current selection is stored separately';

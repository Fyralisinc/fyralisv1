CREATE TABLE evidence.document_catalog_versions (
    tenant_id text PRIMARY KEY,
    last_catalog_version bigint NOT NULL CHECK (last_catalog_version >= 0)
);

CREATE TABLE evidence.document_revisions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL CHECK (length(document_key) > 0),
    revision_key text NOT NULL CHECK (length(revision_key) > 0),
    predecessor_revision_key text,
    revision_order bigint CHECK (revision_order >= 0),
    title text NOT NULL CHECK (length(title) > 0),
    source_locator text NOT NULL CHECK (length(source_locator) > 0),
    mime_type text NOT NULL CHECK (length(mime_type) > 0),
    source_created_at timestamptz,
    source_updated_at timestamptz,
    author_locator text,
    raw_content_digest char(64) NOT NULL,
    normalized_content_digest char(64) NOT NULL,
    normalizer_policy_id text NOT NULL CHECK (length(normalizer_policy_id) > 0),
    normalizer_policy_digest char(64) NOT NULL,
    manifest_digest char(64) NOT NULL,
    section_count integer NOT NULL CHECK (section_count >= 0),
    normalized_character_count bigint NOT NULL CHECK (normalized_character_count >= 0),
    is_deleted boolean NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, document_key, revision_key)
);

CREATE TABLE evidence.document_revision_sections (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    section_key text NOT NULL CHECK (length(section_key) > 0),
    ordinal integer NOT NULL CHECK (ordinal >= 1),
    parent_section_key text,
    heading_path text[] NOT NULL DEFAULT '{}',
    heading_text text NOT NULL DEFAULT '',
    section_kind text NOT NULL CHECK (section_kind IN ('text', 'table', 'code')),
    evidence_id text NOT NULL,
    content_digest char(64) NOT NULL,
    native_block_ids text[] NOT NULL DEFAULT '{}',
    source_locator text NOT NULL CHECK (length(source_locator) > 0),
    alignment text NOT NULL CHECK (
        alignment IN (
            'native_exact',
            'digest_exact',
            'deterministic_structural',
            'new',
            'ambiguous_new'
        )
    ),
    change_kind text NOT NULL CHECK (
        change_kind IN ('unchanged', 'moved', 'added', 'changed')
    ),
    PRIMARY KEY (tenant_id, source_instance_id, document_key, revision_key, section_key),
    UNIQUE (tenant_id, source_instance_id, document_key, revision_key, ordinal),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key)
        REFERENCES evidence.document_revisions
            (tenant_id, source_instance_id, document_key, revision_key)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.document_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    current_revision_key text NOT NULL,
    generation bigint NOT NULL CHECK (generation >= 1),
    catalog_version bigint NOT NULL CHECK (catalog_version >= 1),
    entitlement_version bigint NOT NULL CHECK (entitlement_version >= 1),
    is_active boolean NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, document_key),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, current_revision_key)
        REFERENCES evidence.document_revisions
            (tenant_id, source_instance_id, document_key, revision_key)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.document_head_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    generation bigint NOT NULL CHECK (generation >= 1),
    catalog_version bigint NOT NULL CHECK (catalog_version >= 1),
    revision_key text NOT NULL,
    is_active boolean NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, document_key, generation),
    UNIQUE (tenant_id, catalog_version),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key)
        REFERENCES evidence.document_revisions
            (tenant_id, source_instance_id, document_key, revision_key)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.document_ingest_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    manifest_digest char(64) NOT NULL,
    generation bigint NOT NULL CHECK (generation >= 1),
    catalog_version bigint NOT NULL CHECK (catalog_version >= 1),
    entitlement_version bigint NOT NULL CHECK (entitlement_version >= 1),
    section_count integer NOT NULL CHECK (section_count >= 0),
    inserted_evidence_ids text[] NOT NULL DEFAULT '{}',
    unchanged_sections integer NOT NULL CHECK (unchanged_sections >= 0),
    moved_sections integer NOT NULL CHECK (moved_sections >= 0),
    added_sections integer NOT NULL CHECK (added_sections >= 0),
    changed_sections integer NOT NULL CHECK (changed_sections >= 0),
    removed_sections integer NOT NULL CHECK (removed_sections >= 0),
    route_event_id text,
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key)
        REFERENCES evidence.document_revisions
            (tenant_id, source_instance_id, document_key, revision_key)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.document_route_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    generation bigint NOT NULL CHECK (generation >= 1),
    manifest_digest char(64) NOT NULL,
    entitlement_version bigint NOT NULL CHECK (entitlement_version >= 1),
    status text NOT NULL CHECK (status IN ('pending', 'processing', 'published')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at timestamptz NOT NULL,
    lease_until timestamptz,
    claimed_by text,
    published_at timestamptz,
    PRIMARY KEY (tenant_id, event_id),
    UNIQUE (tenant_id, source_instance_id, document_key, generation),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key)
        REFERENCES evidence.document_revisions
            (tenant_id, source_instance_id, document_key, revision_key)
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

CREATE TABLE evidence.document_route_members (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 1),
    change_kind text NOT NULL CHECK (change_kind IN ('added', 'changed', 'removed')),
    section_key text NOT NULL CHECK (length(section_key) > 0),
    old_evidence_id text,
    new_evidence_id text,
    PRIMARY KEY (tenant_id, event_id, ordinal),
    UNIQUE (tenant_id, event_id, section_key),
    FOREIGN KEY (tenant_id, event_id)
        REFERENCES evidence.document_route_outbox (tenant_id, event_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, old_evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, new_evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    CHECK (
        (change_kind = 'added' AND old_evidence_id IS NULL AND new_evidence_id IS NOT NULL)
        OR
        (change_kind = 'changed' AND old_evidence_id IS NOT NULL AND new_evidence_id IS NOT NULL)
        OR
        (change_kind = 'removed' AND old_evidence_id IS NOT NULL AND new_evidence_id IS NULL)
    )
);

COMMENT ON TABLE evidence.document_revisions IS
    'Immutable complete document revision manifests owned by Evidence';
COMMENT ON TABLE evidence.document_route_outbox IS
    'One semantic route per atomically activated document revision';

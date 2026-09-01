CREATE TABLE objects.object_merges (
    tenant_id text NOT NULL,
    merge_id text NOT NULL CHECK (length(merge_id) > 0),
    source_object_id text NOT NULL,
    target_object_id text NOT NULL,
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 1),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, merge_id),
    UNIQUE (tenant_id, source_object_id),
    FOREIGN KEY (tenant_id, source_object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, target_object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    CHECK (source_object_id <> target_object_id)
);

ALTER TABLE objects.object_command_receipts
    DROP CONSTRAINT object_command_receipts_command_kind_check,
    ADD CONSTRAINT object_command_receipts_command_kind_check CHECK (
        command_kind IN (
            'register', 'add_alias', 'add_source_reference', 'bind_evidence', 'merge_objects'
        )
    );

ALTER TABLE objects.object_outbox
    ADD COLUMN merge_id text,
    ADD FOREIGN KEY (tenant_id, merge_id)
        REFERENCES objects.object_merges (tenant_id, merge_id)
        ON DELETE RESTRICT,
    DROP CONSTRAINT object_outbox_event_kind_check,
    ADD CONSTRAINT object_outbox_event_kind_check CHECK (
        event_kind IN (
            'object_registered',
            'alias_added',
            'source_reference_added',
            'binding_decided',
            'binding_corrected',
            'object_merged'
        )
    ),
    ADD CHECK (
        (event_kind = 'object_merged' AND merge_id IS NOT NULL)
        OR (event_kind <> 'object_merged' AND merge_id IS NULL)
    );

CREATE INDEX object_merges_target_idx
    ON objects.object_merges (tenant_id, target_object_id, source_object_id);

COMMENT ON TABLE objects.object_merges IS
    'Append-only identity lineage; primitive Objects and historical bindings are never rewritten';

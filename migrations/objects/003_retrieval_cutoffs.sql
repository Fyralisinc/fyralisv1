ALTER TABLE objects.objects
    ADD COLUMN created_registry_version bigint;

UPDATE objects.objects AS object
SET created_registry_version = COALESCE(
    (
        SELECT min(event.object_registry_version)
        FROM objects.object_outbox AS event
        WHERE event.tenant_id = object.tenant_id
          AND event.object_id = object.object_id
          AND event.event_kind = 'object_registered'
    ),
    object.object_version
);

ALTER TABLE objects.objects
    ALTER COLUMN created_registry_version SET NOT NULL,
    ADD CHECK (created_registry_version >= 1);

ALTER TABLE objects.object_aliases
    ADD COLUMN created_registry_version bigint;

UPDATE objects.object_aliases AS alias
SET created_registry_version = object.object_version
FROM objects.objects AS object
WHERE object.tenant_id = alias.tenant_id
  AND object.object_id = alias.object_id;

ALTER TABLE objects.object_aliases
    ALTER COLUMN created_registry_version SET NOT NULL,
    ADD CHECK (created_registry_version >= 1);

ALTER TABLE objects.object_source_refs
    ADD COLUMN created_registry_version bigint;

UPDATE objects.object_source_refs AS reference
SET created_registry_version = object.object_version
FROM objects.objects AS object
WHERE object.tenant_id = reference.tenant_id
  AND object.object_id = reference.object_id;

ALTER TABLE objects.object_source_refs
    ALTER COLUMN created_registry_version SET NOT NULL,
    ADD CHECK (created_registry_version >= 1);

CREATE INDEX objects_created_cutoff_idx
    ON objects.objects (tenant_id, created_registry_version, object_id);

COMMENT ON COLUMN objects.objects.created_registry_version IS
    'Identity-definition cutoff at which this Object first became visible';

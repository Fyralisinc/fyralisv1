DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM objects.object_aliases AS alias
        WHERE NOT EXISTS (
            SELECT 1
            FROM objects.object_outbox AS event
            JOIN objects.object_command_receipts AS receipt
              ON receipt.tenant_id = event.tenant_id
             AND receipt.command_kind = 'add_alias'
             AND receipt.result_json ->> 'event_id' = event.event_id
            WHERE event.tenant_id = alias.tenant_id
              AND event.object_id = alias.object_id
              AND event.event_kind = 'alias_added'
              AND EXISTS (
                  SELECT 1
                  FROM jsonb_array_elements_text(
                      receipt.result_json -> 'object' -> 'aliases'
                  ) AS returned_alias(value)
                  WHERE returned_alias.value = alias.alias
              )
        )
    ) THEN
        RAISE EXCEPTION
            'cannot reconstruct an Object alias historical cutoff from durable events';
    END IF;

    -- A coarse clock may give several source-reference commands the same timestamp. Preserve
    -- already-versioned rows when every stored version is a matching durable event and no two
    -- references claim one event. Only a single matching event is safe to reconstruct blindly.
    IF EXISTS (
        SELECT 1
        FROM objects.object_source_refs AS reference
        WHERE (
            SELECT count(DISTINCT event.object_registry_version)
            FROM objects.object_outbox AS event
            WHERE event.tenant_id = reference.tenant_id
              AND event.object_id = reference.object_id
              AND event.event_kind IN ('object_registered', 'source_reference_added')
              AND event.created_at = reference.created_at
        ) = 0
    ) OR EXISTS (
        SELECT 1
        FROM objects.object_source_refs AS reference
        WHERE (
            SELECT count(DISTINCT event.object_registry_version)
            FROM objects.object_outbox AS event
            WHERE event.tenant_id = reference.tenant_id
              AND event.object_id = reference.object_id
              AND event.event_kind IN ('object_registered', 'source_reference_added')
              AND event.created_at = reference.created_at
        ) > 1
          AND NOT EXISTS (
              SELECT 1
              FROM objects.object_outbox AS event
              WHERE event.tenant_id = reference.tenant_id
                AND event.object_id = reference.object_id
                AND event.event_kind IN ('object_registered', 'source_reference_added')
                AND event.created_at = reference.created_at
                AND event.object_registry_version = reference.created_registry_version
          )
    ) OR EXISTS (
        SELECT 1
        FROM objects.object_source_refs AS reference
        GROUP BY reference.tenant_id, reference.object_id, reference.created_at
        HAVING count(*) > 1
           AND count(DISTINCT reference.created_registry_version) <> count(*)
    ) THEN
        RAISE EXCEPTION
            'cannot reconstruct an Object source-reference historical cutoff from durable events';
    END IF;
END
$$;

WITH reconstructed AS (
    SELECT alias.tenant_id, alias.alias_id,
           min(event.object_registry_version) AS object_registry_version
    FROM objects.object_aliases AS alias
    JOIN objects.object_outbox AS event
      ON event.tenant_id = alias.tenant_id
     AND event.object_id = alias.object_id
     AND event.event_kind = 'alias_added'
    JOIN objects.object_command_receipts AS receipt
      ON receipt.tenant_id = event.tenant_id
     AND receipt.command_kind = 'add_alias'
     AND receipt.result_json ->> 'event_id' = event.event_id
    WHERE EXISTS (
        SELECT 1
        FROM jsonb_array_elements_text(
            receipt.result_json -> 'object' -> 'aliases'
        ) AS returned_alias(value)
        WHERE returned_alias.value = alias.alias
    )
    GROUP BY alias.tenant_id, alias.alias_id
)
UPDATE objects.object_aliases AS alias
SET created_registry_version = reconstructed.object_registry_version
FROM reconstructed
WHERE reconstructed.tenant_id = alias.tenant_id
  AND reconstructed.alias_id = alias.alias_id;

WITH uniquely_reconstructed AS (
    SELECT reference.tenant_id, reference.source_reference_id,
           min(event.object_registry_version) AS object_registry_version
    FROM objects.object_source_refs AS reference
    JOIN objects.object_outbox AS event
      ON event.tenant_id = reference.tenant_id
     AND event.object_id = reference.object_id
     AND event.event_kind IN ('object_registered', 'source_reference_added')
     AND event.created_at = reference.created_at
    GROUP BY reference.tenant_id, reference.source_reference_id
    HAVING count(DISTINCT event.object_registry_version) = 1
)
UPDATE objects.object_source_refs AS reference
SET created_registry_version = reconstructed.object_registry_version
FROM uniquely_reconstructed AS reconstructed
WHERE reconstructed.tenant_id = reference.tenant_id
  AND reconstructed.source_reference_id = reference.source_reference_id;

COMMENT ON COLUMN objects.object_aliases.created_registry_version IS
    'Durable event version at which this alias first became visible';

COMMENT ON COLUMN objects.object_source_refs.created_registry_version IS
    'Durable event version at which this source reference first became visible';

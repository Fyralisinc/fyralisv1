-- Allow audited collection decisions while preserving installation-wide pause/resume.
-- Resource and lane are always supplied together; cursor reset stays resource-scoped.
ALTER TABLE connector_runtime.ingestion_operator_events
    DROP CONSTRAINT IF EXISTS ingestion_operator_resource_check;
ALTER TABLE connector_runtime.ingestion_operator_events
    ADD CONSTRAINT ingestion_operator_resource_check CHECK (
        (event_kind IN ('pause', 'resume') AND (
            (resource_id IS NULL AND lane IS NULL)
            OR (resource_id IS NOT NULL AND lane IS NOT NULL)
        ))
        OR (event_kind = 'cursor_reset' AND resource_id IS NOT NULL AND lane IS NOT NULL)
    );

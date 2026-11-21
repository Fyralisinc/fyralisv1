-- F1: source-owned metadata from the existing fully normalized custodied folder control.
CREATE TABLE connector_runtime.figma_folder_inventory_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    folder_id text NOT NULL,
    capture_id text NOT NULL CHECK (capture_id ~ '^[a-f0-9]{32}$'),
    authority_digest text NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    raw_digest text NOT NULL CHECK (raw_digest ~ '^[a-f0-9]{64}$'),
    control_digest text NOT NULL CHECK (control_digest ~ '^[a-f0-9]{64}$'),
    cursor_version bigint NOT NULL CHECK (cursor_version >= 0),
    file_keys text[] NOT NULL,
    PRIMARY KEY (tenant_id,source_instance_id,connector_installation_id,
                 installation_generation,folder_id),
    FOREIGN KEY (tenant_id,source_instance_id,connector_installation_id,
                 installation_generation,capture_id)
        REFERENCES connector_runtime.raw_capture_attempts
            (tenant_id,source_instance_id,connector_installation_id,
             installation_generation,capture_id)
);
ALTER TABLE connector_runtime.figma_folder_inventory_heads ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.figma_folder_inventory_heads FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON connector_runtime.figma_folder_inventory_heads
    USING (tenant_id = current_setting('fyralis.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));

-- Add source-specific membership to the existing native current-read/publication guard.
-- File removal is fenced as soon as a newer inventory capture is complete, before projector ticks.
DO $migration$
DECLARE
    definition text;
    marker text := '    SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads';
    replacement text := $body$    IF work.source_type = 'figma' THEN
    IF NOT (
        lifecycle.snapshot->'selected_scope_ids' ?
            ('file:' || (work.primary_object_claim->>'reference_value'))
        OR EXISTS (
            SELECT 1 FROM connector_runtime.figma_folder_inventory_heads inventory
            WHERE inventory.tenant_id=requested_tenant
              AND inventory.source_instance_id=work.source_instance_id
              AND inventory.connector_installation_id=work.connector_installation_id
              AND inventory.installation_generation=runtime.installation_generation
              AND inventory.authority_digest=runtime.authority_digest
              AND lifecycle.snapshot->'selected_scope_ids' ? ('project:' || inventory.folder_id)
              AND work.primary_object_claim->>'reference_value' = ANY(inventory.file_keys)
              AND EXISTS (
                  SELECT 1 FROM connector_runtime.raw_capture_attempts attempt
                  WHERE attempt.tenant_id=inventory.tenant_id
                    AND attempt.source_instance_id=inventory.source_instance_id
                    AND attempt.connector_installation_id=inventory.connector_installation_id
                    AND attempt.installation_generation=inventory.installation_generation
                    AND attempt.resource_id=inventory.folder_id AND attempt.lane='live'
                    AND attempt.capture_id=inventory.capture_id
                    AND attempt.page_digest=inventory.raw_digest
                    AND attempt.cursor_version_before=inventory.cursor_version
                    AND attempt.status='complete' AND attempt.cycle_complete
                    AND attempt.receipt_payload IS NOT NULL
                    AND NOT EXISTS (
                        SELECT 1 FROM connector_runtime.raw_capture_attempts newer
                        WHERE newer.tenant_id=attempt.tenant_id
                          AND newer.source_instance_id=attempt.source_instance_id
                          AND newer.connector_installation_id=attempt.connector_installation_id
                          AND newer.installation_generation=attempt.installation_generation
                          AND newer.resource_id=attempt.resource_id AND newer.lane=attempt.lane
                          AND newer.status='complete' AND newer.cycle_complete
                          AND newer.cursor_version_before>attempt.cursor_version_before
                    )
              )
        )
    ) THEN RETURN false; END IF;
    END IF;
    SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads$body$;
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure
    ) INTO definition;
    IF (length(definition)-length(replace(definition,marker,''))) / length(marker) <> 1 THEN
        RAISE EXCEPTION 'Figma folder guard requires frozen native primary authority boundary';
    END IF;
    EXECUTE replace(definition,marker,replacement);
END
$migration$;

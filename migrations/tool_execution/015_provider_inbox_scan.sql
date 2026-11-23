-- Preserve fair scan progress without changing the receipt or its authorization.
ALTER TABLE tool_execution.provider_event_inbox ADD COLUMN last_scanned_at timestamptz;

CREATE INDEX provider_event_inbox_scan_order ON tool_execution.provider_event_inbox
    (tenant_id, principal_id, (COALESCE(last_scanned_at, received_at)), connection_id, native_event_id)
    WHERE status IN ('pending','ambiguous');

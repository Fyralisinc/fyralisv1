ALTER TABLE connector_runtime.google_drive_lifecycle_actions
    ADD COLUMN result_payload jsonb;

ALTER TABLE connector_runtime.google_drive_lifecycle_actions
    ADD CONSTRAINT google_drive_lifecycle_actions_result_payload_check CHECK (
        result_payload IS NULL
        OR (action_state = 'COMPLETE' AND jsonb_typeof(result_payload) = 'object')
    );

ALTER TABLE connector_runtime.google_drive_lifecycle_action_attempts
    ADD COLUMN result_payload jsonb;

ALTER TABLE connector_runtime.google_drive_lifecycle_action_attempts
    ADD CONSTRAINT google_drive_lifecycle_attempts_result_payload_check CHECK (
        result_payload IS NULL
        OR (attempt_state = 'COMPLETE' AND jsonb_typeof(result_payload) = 'object')
    );

COMMENT ON COLUMN connector_runtime.google_drive_lifecycle_actions.result_payload IS
    'Exact typed action receipt whose canonical digest equals result_digest; null only for legacy digest-only local completions';

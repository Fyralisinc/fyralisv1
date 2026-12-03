-- Retain an acquired SAP page's content-free session cleanup condition through recovery.
-- Existing sources and historical attempts remain NULL; no alternate state owner is added.
ALTER TABLE connector_runtime.raw_capture_attempts
    ADD COLUMN IF NOT EXISTS provider_condition text
        CHECK (provider_condition IS NULL OR provider_condition='sap_session_cleanup_required');

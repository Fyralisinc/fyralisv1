-- Fabricated ERP qualification only: reserve each provider I/O before leaving native fencing.
-- Successful cursor CAS or explicit authorized synthetic correction resets this bounded counter.
ALTER TABLE connector_runtime.ingestion_resources
    ADD COLUMN IF NOT EXISTS provider_attempts_for_cursor integer NOT NULL DEFAULT 0
        CHECK (provider_attempts_for_cursor BETWEEN 0 AND 3);

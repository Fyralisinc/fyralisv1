-- Only transport scheduling and immutable delivery receipts; Work remains the state owner.
ALTER TABLE connector_runtime.whatsapp_product_questions
    ADD COLUMN IF NOT EXISTS workspace_outcome_polled_at timestamptz;
CREATE TABLE IF NOT EXISTS connector_runtime.whatsapp_workspace_outcomes (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    event_id text NOT NULL CHECK (event_id ~ '^[a-f0-9]{64}$'),
    delivery_key text NOT NULL CHECK (delivery_key ~ '^[a-f0-9]{64}$'),
    reply_id text NOT NULL CHECK (reply_id ~ '^[a-f0-9]{64}$'),
    reply_payload jsonb NOT NULL,
    reply_topic text,
    reply_partition integer CHECK (reply_partition IS NULL OR reply_partition >= 0),
    reply_offset bigint CHECK (reply_offset IS NULL OR reply_offset >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz,
    suppressed_at timestamptz,
    suppression_reason text,
    CHECK ((suppressed_at IS NULL) = (suppression_reason IS NULL)),
    CHECK (suppressed_at IS NULL OR published_at IS NULL),
    PRIMARY KEY (tenant_id, installation_id, installation_generation, reply_id),
    UNIQUE (tenant_id, installation_id, installation_generation, delivery_key),
    FOREIGN KEY (tenant_id, installation_id, installation_generation, event_id)
      REFERENCES connector_runtime.whatsapp_product_questions
        (tenant_id, installation_id, installation_generation, event_id),
    CHECK ((published_at IS NULL AND reply_topic IS NULL
            AND reply_partition IS NULL AND reply_offset IS NULL)
        OR (published_at IS NOT NULL AND reply_topic='fyralis.v1.control.whatsapp'
            AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL))
);
ALTER TABLE connector_runtime.whatsapp_workspace_outcomes ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_workspace_outcomes FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='connector_runtime'
        AND tablename='whatsapp_workspace_outcomes' AND policyname='tenant_isolation') THEN
        CREATE POLICY tenant_isolation ON connector_runtime.whatsapp_workspace_outcomes
          USING (tenant_id = current_setting('fyralis.tenant_id', true))
          WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));
    END IF;
END $$;

-- The existing one-response-per-event law remains exact for legacy controls.
-- Native Work outcomes are separately versioned notifications of that same event.
ALTER TABLE connector_runtime.whatsapp_gateway_ack_deliveries
    DROP CONSTRAINT IF EXISTS whatsapp_gateway_ack_deliveri_tenant_id_installation_id_ins_key;
CREATE UNIQUE INDEX IF NOT EXISTS whatsapp_gateway_legacy_control_event_idx
    ON connector_runtime.whatsapp_gateway_ack_deliveries
        (tenant_id,installation_id,installation_generation,event_id)
    WHERE COALESCE(acknowledgement_payload->>'schema_version','')
        <> 'whatsapp-gateway-work-outcome-v1';
CREATE UNIQUE INDEX IF NOT EXISTS whatsapp_gateway_native_outcome_version_idx
    ON connector_runtime.whatsapp_gateway_ack_deliveries
        (tenant_id,installation_id,installation_generation,event_id,
         (acknowledgement_payload->>'work_id'),(acknowledgement_payload->>'work_version'))
    WHERE acknowledgement_payload->>'schema_version'='whatsapp-gateway-work-outcome-v1';

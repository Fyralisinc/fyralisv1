ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD COLUMN intake_only boolean NOT NULL DEFAULT false,
  DROP CONSTRAINT whatsapp_media_jobs_state_v2_check,
  DROP CONSTRAINT whatsapp_media_jobs_interpretation_v2_check,
  DROP CONSTRAINT whatsapp_media_jobs_evidence_v2_check,
  DROP CONSTRAINT whatsapp_media_jobs_reply_v2_check,
  ADD CONSTRAINT whatsapp_media_jobs_state_v3_check CHECK (state IN (
    'received','captured','interpreting','interpreted','published','ask_submitted',
    'reply_prepared','reply_published','terminal_failed','intake_complete','intake_failed'
  )),
  ADD CONSTRAINT whatsapp_media_jobs_interpretation_v3_check CHECK (
    state NOT IN (
      'interpreted','published','ask_submitted','reply_prepared','reply_published','intake_complete'
    ) OR (
      occurrence IS NOT NULL AND occurrence_digest IS NOT NULL AND interpretation IS NOT NULL
      AND interpretation_digest IS NOT NULL AND interpretation_profile_digest IS NOT NULL
      AND usage_json IS NOT NULL
    )
  ),
  ADD CONSTRAINT whatsapp_media_jobs_evidence_v3_check CHECK (
    state NOT IN ('published','ask_submitted','reply_prepared','reply_published','intake_complete')
    OR jsonb_array_length(evidence_ids) > 0
  ),
  ADD CONSTRAINT whatsapp_media_jobs_reply_v3_check CHECK (
    (state IN (
      'received','captured','interpreting','interpreted','published','ask_submitted',
      'intake_complete','intake_failed'
    ) AND reply_payload IS NULL AND reply_topic IS NULL
      AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state IN ('reply_prepared','terminal_failed') AND reply_payload IS NOT NULL
      AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state = 'reply_published' AND reply_payload IS NOT NULL
      AND reply_topic = 'fyralis.v1.control.whatsapp'
      AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
  ),
  ADD CONSTRAINT whatsapp_media_jobs_intake_only_v1_check CHECK (
    (intake_only AND command_disposition = 'non_command' AND product_ask_request_id IS NULL
      AND state NOT IN ('ask_submitted','reply_prepared','reply_published','terminal_failed'))
    OR (NOT intake_only AND state NOT IN ('intake_complete','intake_failed'))
  );

CREATE TABLE connector_runtime.whatsapp_intake_reviews (
  tenant_id text NOT NULL,
  installation_id text NOT NULL,
  installation_generation bigint NOT NULL,
  event_id text NOT NULL,
  revision bigint NOT NULL CHECK (revision > 0),
  invoice_key text NOT NULL CHECK (invoice_key ~ '^[a-f0-9]{64}$'),
  evidence_id text NOT NULL,
  reviewer_id text NOT NULL,
  reviewed_at timestamptz NOT NULL,
  source_locator text NOT NULL,
  object_digest text NOT NULL CHECK (object_digest ~ '^[a-f0-9]{64}$'),
  observed_value text NOT NULL,
  value text NOT NULL CHECK (length(btrim(value)) BETWEEN 1 AND 16000),
  PRIMARY KEY (tenant_id,installation_id,installation_generation,event_id,revision),
  FOREIGN KEY (tenant_id,installation_id,installation_generation,event_id)
    REFERENCES connector_runtime.whatsapp_media_jobs
      (tenant_id,installation_id,installation_generation,event_id)
);

ALTER TABLE connector_runtime.whatsapp_intake_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_intake_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY whatsapp_intake_reviews_tenant_isolation
ON connector_runtime.whatsapp_intake_reviews
USING (tenant_id = current_setting('fyralis.tenant_id', true))
WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));

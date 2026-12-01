ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD COLUMN command_disposition text NOT NULL DEFAULT 'non_command',
  ADD COLUMN question text,
  ADD COLUMN product_ask_request_id text,
  ADD COLUMN ask_body_digest text;

DO $$
DECLARE constraint_name text;
BEGIN
  FOR constraint_name IN
    SELECT con.conname
    FROM pg_constraint con
    JOIN pg_class rel ON rel.oid = con.conrelid
    JOIN pg_namespace ns ON ns.oid = rel.relnamespace
    WHERE ns.nspname = 'connector_runtime'
      AND rel.relname = 'whatsapp_media_jobs'
      AND con.contype = 'c'
      AND pg_get_constraintdef(con.oid) LIKE '%state%'
  LOOP
    EXECUTE format(
      'ALTER TABLE connector_runtime.whatsapp_media_jobs DROP CONSTRAINT %I',
      constraint_name
    );
  END LOOP;
END $$;

ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_state_v2_check CHECK (state IN (
    'received','captured','interpreting','interpreted','published','ask_submitted',
    'reply_prepared','reply_published','terminal_failed'
  )),
  ADD CONSTRAINT whatsapp_media_jobs_command_v1_check CHECK (
    command_disposition IN ('non_command','usage','oversized','question')
    AND ((command_disposition = 'question') = (question IS NOT NULL))
  ),
  ADD CONSTRAINT whatsapp_media_jobs_ask_link_v1_check CHECK (
    (product_ask_request_id IS NULL) = (ask_body_digest IS NULL)
    AND (product_ask_request_id IS NULL OR (
      command_disposition = 'question'
      AND product_ask_request_id = 'whatsapp-ask:' || event_id
      AND ask_body_digest ~ '^[a-f0-9]{64}$'
    ))
    AND (state <> 'ask_submitted' OR product_ask_request_id IS NOT NULL)
  ),
  ADD CONSTRAINT whatsapp_media_jobs_received_v2_check CHECK (state <> 'received' OR (
    occurrence IS NULL AND occurrence_digest IS NULL AND interpretation IS NULL
    AND interpretation_digest IS NULL AND interpretation_profile_digest IS NULL
    AND usage_json IS NULL AND evidence_ids = '[]'::jsonb
  )),
  ADD CONSTRAINT whatsapp_media_jobs_captured_v2_check CHECK (
    state NOT IN ('captured','interpreting') OR (
      occurrence IS NOT NULL AND occurrence_digest IS NOT NULL AND interpretation IS NULL
      AND interpretation_digest IS NULL AND interpretation_profile_digest IS NULL
      AND usage_json IS NULL AND evidence_ids = '[]'::jsonb
    )
  ),
  ADD CONSTRAINT whatsapp_media_jobs_interpreting_v2_check CHECK (
    state <> 'interpreting' OR provider_usage_may_have_occurred
  ),
  ADD CONSTRAINT whatsapp_media_jobs_interpretation_v2_check CHECK (
    state NOT IN (
      'interpreted','published','ask_submitted','reply_prepared','reply_published'
    ) OR (
      occurrence IS NOT NULL AND occurrence_digest IS NOT NULL AND interpretation IS NOT NULL
      AND interpretation_digest IS NOT NULL AND interpretation_profile_digest IS NOT NULL
      AND usage_json IS NOT NULL
    )
  ),
  ADD CONSTRAINT whatsapp_media_jobs_evidence_v2_check CHECK (
    state NOT IN ('published','ask_submitted','reply_prepared','reply_published')
    OR jsonb_array_length(evidence_ids) > 0
  ),
  ADD CONSTRAINT whatsapp_media_jobs_reply_v2_check CHECK (
    (state IN ('received','captured','interpreting','interpreted','published','ask_submitted')
      AND reply_payload IS NULL AND reply_topic IS NULL
      AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state IN ('reply_prepared','terminal_failed') AND reply_payload IS NOT NULL
      AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state = 'reply_published' AND reply_payload IS NOT NULL
      AND reply_topic = 'fyralis.v1.control.whatsapp'
      AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
  );

CREATE TABLE connector_runtime.whatsapp_media_allowance_grants (
  tenant_id text NOT NULL,
  installation_id text NOT NULL,
  installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
  grant_id text NOT NULL CHECK (grant_id ~ '^[a-f0-9]{64}$'),
  visual_call_increment integer NOT NULL CHECK (visual_call_increment >= 1),
  previous_maximum_visual_calls integer NOT NULL CHECK (previous_maximum_visual_calls >= 1),
  new_maximum_visual_calls integer NOT NULL CHECK (new_maximum_visual_calls >= 1),
  granted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (tenant_id,installation_id,installation_generation,grant_id),
  CHECK (new_maximum_visual_calls = previous_maximum_visual_calls + visual_call_increment),
  FOREIGN KEY (tenant_id,installation_id,installation_generation)
    REFERENCES connector_runtime.whatsapp_media_allowances
      (tenant_id,installation_id,installation_generation)
);

ALTER TABLE connector_runtime.whatsapp_media_allowance_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_media_allowance_grants FORCE ROW LEVEL SECURITY;
CREATE POLICY whatsapp_media_allowance_grants_tenant_isolation
ON connector_runtime.whatsapp_media_allowance_grants
USING (tenant_id = current_setting('fyralis.tenant_id', true))
WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));

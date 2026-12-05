-- Reconcile the independently shipped intake-only and intelligent-reply constraints.
-- Historical migrations remain unchanged. Reapplying this convergence is safe.
ALTER TABLE connector_runtime.whatsapp_media_jobs
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_state_v2_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_state_v3_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_state_v4_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_interpretation_v3_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_interpretation_v4_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_evidence_v2_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_evidence_v3_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_evidence_v4_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_reply_v2_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_reply_v3_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_reply_v4_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_intake_only_v1_check,
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_intake_only_v2_check;

ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_state_v4_check CHECK (state IN (
    'received','captured','interpreting','interpreted','published','ask_submitted',
    'reply_prepared','reply_published','terminal_failed','terminal_reply_published',
    'intake_complete','intake_failed'
  )),
  ADD CONSTRAINT whatsapp_media_jobs_interpretation_v4_check CHECK (
    state NOT IN (
      'interpreted','published','ask_submitted','reply_prepared','reply_published','intake_complete'
    ) OR (
      occurrence IS NOT NULL AND occurrence_digest IS NOT NULL AND interpretation IS NOT NULL
      AND interpretation_digest IS NOT NULL AND interpretation_profile_digest IS NOT NULL
      AND usage_json IS NOT NULL
    )
  ),
  ADD CONSTRAINT whatsapp_media_jobs_evidence_v4_check CHECK (
    state NOT IN ('published','ask_submitted','reply_prepared','reply_published','intake_complete')
    OR jsonb_array_length(evidence_ids) > 0 OR voice_question
  ),
  ADD CONSTRAINT whatsapp_media_jobs_reply_v4_check CHECK (
    (state IN (
      'received','captured','interpreting','interpreted','published','ask_submitted',
      'intake_complete','intake_failed'
    ) AND reply_payload IS NULL AND reply_topic IS NULL
      AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state IN ('reply_prepared','terminal_failed') AND reply_payload IS NOT NULL
      AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state IN ('reply_published','terminal_reply_published') AND reply_payload IS NOT NULL
      AND reply_topic = 'fyralis.v1.control.whatsapp'
      AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
  ),
  ADD CONSTRAINT whatsapp_media_jobs_intake_only_v2_check CHECK (
    (intake_only AND NOT voice_question AND command_disposition = 'non_command'
      AND product_ask_request_id IS NULL
      AND state NOT IN (
        'ask_submitted','reply_prepared','reply_published','terminal_failed','terminal_reply_published'
      ))
    OR (NOT intake_only AND state NOT IN ('intake_complete','intake_failed'))
  );

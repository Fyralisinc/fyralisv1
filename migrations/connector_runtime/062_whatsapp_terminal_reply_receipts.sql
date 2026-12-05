-- Failed pre-Evidence jobs have durable delivery receipts without pretending to be successful reads.
ALTER TABLE connector_runtime.whatsapp_media_jobs
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_state_v2_check;
ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_state_v2_check CHECK (state IN (
    'received','captured','interpreting','interpreted','published','ask_submitted',
    'reply_prepared','reply_published','terminal_failed','terminal_reply_published'
  ));
ALTER TABLE connector_runtime.whatsapp_media_jobs
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_reply_v2_check;
ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_reply_v2_check CHECK (
    (state IN ('received','captured','interpreting','interpreted','published','ask_submitted')
      AND reply_payload IS NULL AND reply_topic IS NULL
      AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state IN ('reply_prepared','terminal_failed') AND reply_payload IS NOT NULL
      AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
    OR (state IN ('reply_published','terminal_reply_published') AND reply_payload IS NOT NULL
      AND reply_topic = 'fyralis.v1.control.whatsapp'
      AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
  );
ALTER TABLE connector_runtime.whatsapp_media_jobs
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_terminal_receipt_check;
ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_terminal_receipt_check CHECK (
    state <> 'terminal_reply_published' OR (
      failure_category IS NOT NULL AND
      COALESCE(reply_payload->>'reply_kind' IN ('unavailable','unsupported'),false)
    )
  );
-- Voice failures retain their request link through terminal publication too.
ALTER TABLE connector_runtime.whatsapp_media_jobs
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_voice_question_check;
ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_voice_question_check CHECK (
    NOT voice_question OR (
      command_disposition = 'question' AND question IS NOT NULL
      AND product_ask_request_id IS NOT NULL AND jsonb_array_length(evidence_ids) = 0
      AND state IN ('ask_submitted','reply_prepared','reply_published','terminal_failed','terminal_reply_published')
    )
  );

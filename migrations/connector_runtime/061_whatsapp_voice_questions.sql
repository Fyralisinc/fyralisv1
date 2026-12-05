-- Voice requests retain custody/interpretation without publishing the query as Evidence.
ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD COLUMN IF NOT EXISTS voice_question boolean NOT NULL DEFAULT false;
ALTER TABLE connector_runtime.whatsapp_media_jobs
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_evidence_v2_check;
ALTER TABLE connector_runtime.whatsapp_media_jobs
  DROP CONSTRAINT IF EXISTS whatsapp_media_jobs_voice_question_check;
ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_voice_question_check CHECK (
    NOT voice_question OR (
      command_disposition = 'question' AND question IS NOT NULL
      AND product_ask_request_id IS NOT NULL AND jsonb_array_length(evidence_ids) = 0
      AND state IN ('ask_submitted','reply_prepared','reply_published','terminal_failed')
    )
  );
ALTER TABLE connector_runtime.whatsapp_media_jobs
  ADD CONSTRAINT whatsapp_media_jobs_evidence_v2_check CHECK (
    state NOT IN ('published','ask_submitted','reply_prepared','reply_published')
    OR jsonb_array_length(evidence_ids) > 0 OR voice_question
  );

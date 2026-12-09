-- Transport context points to native Ask/action receipts; it does not mirror workspace state.
ALTER TABLE connector_runtime.whatsapp_product_questions
    ADD COLUMN IF NOT EXISTS workspace_context jsonb,
    ADD COLUMN IF NOT EXISTS workspace_outcome jsonb,
    ADD COLUMN IF NOT EXISTS suppression_reason text,
    ADD COLUMN IF NOT EXISTS authority_cutoff_at timestamptz,
    ADD COLUMN IF NOT EXISTS reply_published_at timestamptz;

ALTER TABLE connector_runtime.whatsapp_product_questions
    DROP CONSTRAINT IF EXISTS whatsapp_product_questions_status_check,
    DROP CONSTRAINT IF EXISTS whatsapp_product_questions_check2,
    ADD CONSTRAINT whatsapp_product_questions_status_check CHECK (status IN (
        'received','ask_submitted','reply_prepared','reply_published','terminal_failed','terminal_suppressed'
    )),
    ADD CONSTRAINT whatsapp_product_questions_check2 CHECK (
        (status IN ('received','ask_submitted') AND reply_payload IS NULL
            AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
        OR (status IN ('reply_prepared','terminal_failed','terminal_suppressed') AND reply_payload IS NOT NULL
            AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
        OR (status = 'reply_published' AND reply_payload IS NOT NULL
            AND reply_topic = 'fyralis.v1.control.whatsapp'
            AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
    );

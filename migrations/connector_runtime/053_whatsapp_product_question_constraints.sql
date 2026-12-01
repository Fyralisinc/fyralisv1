-- Preserve the historically applied 052 migration and correct its constraints forward.
ALTER TABLE connector_runtime.whatsapp_product_questions
    DROP CONSTRAINT whatsapp_product_questions_tenant_id_installation_id_inst_fkey1,
    DROP CONSTRAINT whatsapp_product_questions_status_check,
    DROP CONSTRAINT whatsapp_product_questions_check2,
    ADD CONSTRAINT whatsapp_product_questions_product_ask_request_id_check
        CHECK (length(product_ask_request_id) BETWEEN 1 AND 160),
    ADD CONSTRAINT whatsapp_product_questions_status_check CHECK (status IN (
        'received','ask_submitted','reply_prepared','reply_published','terminal_failed'
    )),
    ADD CONSTRAINT whatsapp_product_questions_check2 CHECK (
        (status IN ('received','ask_submitted') AND reply_payload IS NULL
            AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
        OR (status IN ('reply_prepared','terminal_failed') AND reply_payload IS NOT NULL
            AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
        OR (status = 'reply_published' AND reply_payload IS NOT NULL
            AND reply_topic = 'fyralis.v1.control.whatsapp'
            AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
    );

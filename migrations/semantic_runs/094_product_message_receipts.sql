-- Native operation receipts stay with the existing recoverable request.
ALTER TABLE semantic_runs.product_ask_requests ADD COLUMN message_receipt jsonb;
-- Persist an authorised answer before appending a human report. Recovery can reuse that
-- exact release after a host loss, without interpreting or generating the message again.
ALTER TABLE semantic_runs.product_ask_requests DROP CONSTRAINT product_ask_requests_check;
ALTER TABLE semantic_runs.product_ask_requests ADD CONSTRAINT product_ask_requests_answer_status
    CHECK ((status <> 'completed' OR answer IS NOT NULL)
       AND (answer IS NULL OR status IN ('running','completed','cancelled','failed')));

-- Native read/navigation/proposal turns retain their issued request, not cached company prose.
ALTER TABLE semantic_runs.product_ask_requests ADD COLUMN control_request jsonb;
ALTER TABLE semantic_runs.product_ask_requests DROP CONSTRAINT product_ask_requests_answer_status;
ALTER TABLE semantic_runs.product_ask_requests ADD CONSTRAINT product_ask_requests_answer_status
    CHECK ((status <> 'completed' OR answer IS NOT NULL OR control_request IS NOT NULL)
       AND (answer IS NULL OR status IN ('running','completed','cancelled','failed')));

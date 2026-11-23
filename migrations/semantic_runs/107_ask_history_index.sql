CREATE INDEX product_ask_owner_goal_history ON semantic_runs.product_ask_requests
    (tenant_id,principal_digest,(question_request->>'goal_id'),created_at DESC,request_id DESC)
    WHERE status='completed';

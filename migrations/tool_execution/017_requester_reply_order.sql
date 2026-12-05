CREATE INDEX work_requester_reply_order
    ON tool_execution.work_events (tenant_id, principal_id, happened_at DESC, work_id, version DESC)
    WHERE event = 'reply';

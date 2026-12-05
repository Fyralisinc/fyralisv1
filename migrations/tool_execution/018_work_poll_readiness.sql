ALTER TABLE tool_execution.work ADD COLUMN poll_due_at timestamptz;

CREATE FUNCTION tool_execution.work_poll_due() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.poll_due_at := CASE WHEN NEW.frame_json::jsonb->>'status' = 'waiting' THEN
        LEAST((NEW.frame_json::jsonb#>>'{wait,expires_at}')::timestamptz,
              (NEW.frame_json::jsonb#>>'{request,deadline}')::timestamptz)
    END;
    RETURN NEW;
END;
$$;

CREATE TRIGGER work_poll_due
    BEFORE INSERT OR UPDATE OF frame_json ON tool_execution.work
    FOR EACH ROW EXECUTE FUNCTION tool_execution.work_poll_due();

UPDATE tool_execution.work SET poll_due_at =
    LEAST((frame_json::jsonb#>>'{wait,expires_at}')::timestamptz,
          (frame_json::jsonb#>>'{request,deadline}')::timestamptz)
    WHERE frame_json::jsonb->>'status' = 'waiting';

CREATE INDEX work_ready_order ON tool_execution.work (updated_at, tenant_id, principal_id, work_id)
    WHERE frame_json::jsonb->>'status' IN ('queued','running');

CREATE INDEX work_due_order ON tool_execution.work (poll_due_at, updated_at, tenant_id, principal_id, work_id)
    WHERE poll_due_at IS NOT NULL;

CREATE INDEX work_condition_order ON tool_execution.work (updated_at, tenant_id, principal_id, work_id)
    WHERE frame_json::jsonb->>'status' IN ('queued','running','waiting')
      AND (frame_json::jsonb#>>'{request,maintenance,format_version}'='2'
           OR frame_json::jsonb#>>'{wait,native_decision_id}' IS NOT NULL
           OR frame_json::jsonb#>>'{wait,reason}'='external_event'
           OR frame_json::jsonb ? 'deferred_waits');

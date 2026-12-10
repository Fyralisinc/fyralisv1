-- Preserve each question's audience restriction across configuration changes/restarts.
ALTER TABLE tool_execution.staff_questions
    ADD COLUMN IF NOT EXISTS required_compartments text[] NOT NULL DEFAULT '{}';

DROP POLICY IF EXISTS fyralis_staff_question_access ON tool_execution.staff_questions;
CREATE POLICY fyralis_staff_question_access ON tool_execution.staff_questions
    AS RESTRICTIVE
    USING (
        COALESCE(NULLIF(current_setting('fyralis.staff_compartments', true), ''), '[]')::jsonb
            @> to_jsonb(required_compartments)
    )
    WITH CHECK (
        COALESCE(NULLIF(current_setting('fyralis.staff_compartments', true), ''), '[]')::jsonb
            @> to_jsonb(required_compartments)
    );

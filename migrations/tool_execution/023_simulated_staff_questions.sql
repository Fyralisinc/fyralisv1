CREATE TABLE tool_execution.staff_questions (
    tenant_id text NOT NULL,
    question_id text NOT NULL,
    owner_id text NOT NULL,
    recipient text NOT NULL,
    case_id text NOT NULL,
    question text NOT NULL,
    sent_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, question_id)
);
CREATE INDEX staff_questions_recipient ON tool_execution.staff_questions (tenant_id, recipient, sent_at);
CREATE TABLE tool_execution.staff_question_replies (
    tenant_id text NOT NULL,
    question_id text NOT NULL,
    actor text NOT NULL,
    message_id text NOT NULL,
    text text NOT NULL,
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ordinal bigint GENERATED ALWAYS AS IDENTITY,
    PRIMARY KEY (tenant_id, actor, message_id),
    FOREIGN KEY (tenant_id, question_id) REFERENCES tool_execution.staff_questions (tenant_id, question_id)
);
CREATE INDEX staff_question_timeline ON tool_execution.staff_question_replies (tenant_id, question_id, ordinal);
ALTER TABLE tool_execution.staff_questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_questions FORCE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_question_replies ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_question_replies FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.staff_questions
    USING (tenant_id = current_setting('fyralis.tenant_id', true)
           AND current_setting('fyralis.principal_id', true) IN (owner_id, recipient))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true)
                AND owner_id = current_setting('fyralis.principal_id', true));
CREATE POLICY fyralis_tenant_isolation ON tool_execution.staff_question_replies
    USING (EXISTS (
        SELECT 1 FROM tool_execution.staff_questions q
        WHERE q.tenant_id = staff_question_replies.tenant_id
          AND q.question_id = staff_question_replies.question_id
    ))
    WITH CHECK (actor = current_setting('fyralis.principal_id', true) AND EXISTS (
        SELECT 1 FROM tool_execution.staff_questions q
        WHERE q.tenant_id = staff_question_replies.tenant_id
          AND q.question_id = staff_question_replies.question_id
          AND q.recipient = staff_question_replies.actor
    ));

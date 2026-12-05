ALTER TABLE tool_execution.staff_questions
    ADD COLUMN channel text NOT NULL DEFAULT 'simulated_whatsapp'
    CHECK (channel IN ('simulated_whatsapp', 'web'));
ALTER TABLE tool_execution.staff_question_replies
    ADD COLUMN channel text NOT NULL DEFAULT 'simulated_whatsapp';

ALTER TABLE tool_execution.staff_question_replies
    DROP CONSTRAINT staff_question_replies_tenant_id_question_id_fkey,
    DROP CONSTRAINT staff_question_replies_pkey,
    ADD PRIMARY KEY (tenant_id, channel, actor, message_id);
ALTER TABLE tool_execution.staff_questions
    DROP CONSTRAINT staff_questions_pkey,
    ADD PRIMARY KEY (tenant_id, channel, question_id);
ALTER TABLE tool_execution.staff_question_replies
    ADD FOREIGN KEY (tenant_id, channel, question_id)
    REFERENCES tool_execution.staff_questions (tenant_id, channel, question_id);

DROP INDEX tool_execution.staff_questions_recipient;
CREATE INDEX staff_questions_recipient ON tool_execution.staff_questions
    (tenant_id, channel, recipient, sent_at);
DROP INDEX tool_execution.staff_question_timeline;
CREATE INDEX staff_question_timeline ON tool_execution.staff_question_replies
    (tenant_id, channel, question_id, ordinal);

ALTER POLICY fyralis_tenant_isolation ON tool_execution.staff_questions
    USING (tenant_id = current_setting('fyralis.tenant_id', true)
           AND channel = COALESCE(NULLIF(current_setting('fyralis.staff_channel', true), ''),
                                  'simulated_whatsapp')
           AND current_setting('fyralis.principal_id', true) IN (owner_id, recipient))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true)
                AND channel = COALESCE(NULLIF(current_setting('fyralis.staff_channel', true), ''),
                                       'simulated_whatsapp')
                AND owner_id = current_setting('fyralis.principal_id', true));
ALTER POLICY fyralis_tenant_isolation ON tool_execution.staff_question_replies
    USING (EXISTS (
        SELECT 1 FROM tool_execution.staff_questions q
        WHERE q.tenant_id = staff_question_replies.tenant_id
          AND q.channel = staff_question_replies.channel
          AND q.question_id = staff_question_replies.question_id
    ))
    WITH CHECK (actor = current_setting('fyralis.principal_id', true) AND EXISTS (
        SELECT 1 FROM tool_execution.staff_questions q
        WHERE q.tenant_id = staff_question_replies.tenant_id
          AND q.channel = staff_question_replies.channel
          AND q.question_id = staff_question_replies.question_id
          AND q.recipient = staff_question_replies.actor
    ));

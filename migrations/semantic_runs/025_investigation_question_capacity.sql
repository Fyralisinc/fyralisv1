ALTER TABLE semantic_runs.investigations
    DROP CONSTRAINT investigations_question_check,
    ADD CONSTRAINT investigations_question_check CHECK (
        length(btrim(question)) BETWEEN 1 AND 1000
    );

COMMENT ON COLUMN semantic_runs.investigations.question IS
    'Stable unresolved question, limited to 1000 characters; analysis and resolution need remain separate';

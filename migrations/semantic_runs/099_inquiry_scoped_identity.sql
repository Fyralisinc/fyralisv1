-- A question label can describe independent provider/resource resolution needs.
-- Current writers serialize tenant openings and compare question/access/focus/need
-- before insertion; preserve every existing inquiry and admission receipt.
DROP INDEX semantic_runs.semantic_investigations_open_question;
CREATE INDEX semantic_investigations_open_question
    ON semantic_runs.investigations (tenant_id, normalized_question, access_compartments)
    WHERE status = 'open';

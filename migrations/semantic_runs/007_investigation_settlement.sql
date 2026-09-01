ALTER TABLE semantic_runs.investigations
    ADD COLUMN close_durability text CHECK (
        close_durability IN ('local_only', 'reusable_structure')
    ),
    ADD COLUMN represented_by_proposition_id text;

ALTER TABLE semantic_runs.investigations
    ADD CONSTRAINT semantic_investigations_settlement_status CHECK (
        status = 'resolved'
        OR (close_durability IS NULL AND represented_by_proposition_id IS NULL)
    ),
    ADD CONSTRAINT semantic_investigations_settlement_representation CHECK (
        represented_by_proposition_id IS NULL
        OR close_durability = 'reusable_structure'
    ),
    ADD CONSTRAINT semantic_investigations_represented_proposition_fk
        FOREIGN KEY (tenant_id, represented_by_proposition_id)
        REFERENCES memory.propositions (tenant_id, proposition_id)
        ON DELETE RESTRICT;

COMMENT ON COLUMN semantic_runs.investigations.close_durability IS
    'Trusted resolution classification; null on historical resolution rows';
COMMENT ON COLUMN semantic_runs.investigations.represented_by_proposition_id IS
    'Optional current Proposition representing a reusable resolved structure';

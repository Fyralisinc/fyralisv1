CREATE INDEX memory_propositions_meaning_fts_idx
    ON memory.propositions
    USING gin (to_tsvector('simple', meaning));

CREATE INDEX memory_proposition_links_successor_idx
    ON memory.proposition_links (
        tenant_id, successor_id, created_semantic_version, predecessor_id
    );

CREATE INDEX memory_proposition_retirements_cutoff_idx
    ON memory.proposition_retirements (
        tenant_id, retired_semantic_version, proposition_id
    );

COMMENT ON INDEX memory.memory_propositions_meaning_fts_idx IS
    'Canonical Proposition lexical candidate path; authorization and snapshot predicates remain mandatory';

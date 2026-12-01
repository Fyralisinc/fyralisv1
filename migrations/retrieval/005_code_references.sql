CREATE TABLE retrieval.code_references (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    reference_id text NOT NULL CHECK (reference_id ~ '^reference_v1_[a-f0-9]{64}$'),
    path text NOT NULL CHECK (length(path) > 0),
    start_line integer NOT NULL CHECK (start_line >= 1),
    start_character integer NOT NULL CHECK (start_character >= 0),
    end_line integer NOT NULL CHECK (end_line >= start_line),
    end_character integer NOT NULL CHECK (end_character >= 0),
    position_encoding text NOT NULL CHECK (position_encoding = 'utf16_code_unit'),
    symbol_locator text NOT NULL CHECK (length(symbol_locator) > 0),
    source_kind text NOT NULL,
    source_key text NOT NULL,
    target_kind text,
    target_key text,
    unresolved_target_locator text,
    authority text NOT NULL CHECK (authority = 'scip_exact'),
    producer text NOT NULL,
    producer_version text NOT NULL,
    PRIMARY KEY (tenant_id, generation_id, reference_id),
    FOREIGN KEY (tenant_id, generation_id, path)
        REFERENCES retrieval.code_generation_files (tenant_id, generation_id, path)
        ON DELETE RESTRICT,
    CHECK ((target_key IS NULL) <> (unresolved_target_locator IS NULL)),
    CHECK ((target_key IS NULL) = (target_kind IS NULL)),
    CHECK (
        end_line > start_line
        OR end_character >= start_character
    )
);

CREATE INDEX retrieval_code_references_target_idx
    ON retrieval.code_references (
        tenant_id, generation_id, target_kind, target_key, path, start_line
    )
    WHERE target_key IS NOT NULL;

COMMENT ON TABLE retrieval.code_references IS
    'Pinned-SCIP exact-generation navigation occurrences; rebuildable and never canonical State';

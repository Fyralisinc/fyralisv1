CREATE TABLE memory.tenant_versions (
    tenant_id text PRIMARY KEY,
    last_semantic_version bigint NOT NULL CHECK (last_semantic_version >= 0)
);

CREATE TABLE memory.propositions (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    meaning text NOT NULL CHECK (length(btrim(meaning)) > 0),
    normalized_meaning text NOT NULL CHECK (length(normalized_meaning) > 0),
    access_compartments text[] NOT NULL DEFAULT '{}',
    proposition_version bigint NOT NULL CHECK (proposition_version >= 1),
    created_by_run text NOT NULL CHECK (length(created_by_run) > 0),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, proposition_id)
);

CREATE INDEX memory_propositions_meaning_idx
    ON memory.propositions (tenant_id, normalized_meaning);

CREATE TABLE memory.proposition_objects (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    object_id text NOT NULL,
    PRIMARY KEY (tenant_id, proposition_id, object_id),
    FOREIGN KEY (tenant_id, proposition_id)
        REFERENCES memory.propositions (tenant_id, proposition_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT
);

CREATE INDEX memory_proposition_objects_object_idx
    ON memory.proposition_objects (tenant_id, object_id, proposition_id);

CREATE TABLE memory.proposition_evidence (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    evidence_id text NOT NULL,
    role text NOT NULL CHECK (role IN ('basis', 'corroborates')),
    linked_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, proposition_id, evidence_id),
    FOREIGN KEY (tenant_id, proposition_id)
        REFERENCES memory.propositions (tenant_id, proposition_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE INDEX memory_proposition_evidence_evidence_idx
    ON memory.proposition_evidence (tenant_id, evidence_id, proposition_id);

CREATE TABLE memory.proposition_links (
    tenant_id text NOT NULL,
    predecessor_id text NOT NULL,
    successor_id text NOT NULL,
    link_kind text NOT NULL CHECK (link_kind = 'supersedes'),
    created_by_run text NOT NULL CHECK (length(created_by_run) > 0),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, predecessor_id),
    UNIQUE (tenant_id, successor_id),
    FOREIGN KEY (tenant_id, predecessor_id)
        REFERENCES memory.propositions (tenant_id, proposition_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, successor_id)
        REFERENCES memory.propositions (tenant_id, proposition_id)
        ON DELETE RESTRICT,
    CHECK (predecessor_id <> successor_id)
);

CREATE TABLE memory.proposition_retirements (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    reason text NOT NULL CHECK (length(btrim(reason)) > 0),
    retired_by_run text NOT NULL CHECK (length(retired_by_run) > 0),
    retired_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, proposition_id),
    FOREIGN KEY (tenant_id, proposition_id)
        REFERENCES memory.propositions (tenant_id, proposition_id)
        ON DELETE RESTRICT
);

CREATE TABLE memory.proposition_retirement_evidence (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    evidence_id text NOT NULL,
    PRIMARY KEY (tenant_id, proposition_id, evidence_id),
    FOREIGN KEY (tenant_id, proposition_id)
        REFERENCES memory.proposition_retirements (tenant_id, proposition_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE TABLE memory.memory_commits (
    tenant_id text NOT NULL,
    commit_id text NOT NULL,
    semantic_run_id text NOT NULL CHECK (length(semantic_run_id) > 0),
    request_digest char(64) NOT NULL,
    batch_digest char(64) NOT NULL,
    semantic_version bigint NOT NULL CHECK (semantic_version >= 1),
    created_proposition_ids text[] NOT NULL DEFAULT '{}',
    affected_proposition_ids text[] NOT NULL DEFAULT '{}',
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, commit_id),
    UNIQUE (tenant_id, semantic_run_id),
    UNIQUE (tenant_id, semantic_version)
);

CREATE TABLE memory.memory_commit_actions (
    tenant_id text NOT NULL,
    commit_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    edit_kind text NOT NULL CHECK (edit_kind IN ('remember', 'support', 'replace', 'retire')),
    target_proposition_id text,
    created_proposition_id text,
    PRIMARY KEY (tenant_id, commit_id, ordinal),
    FOREIGN KEY (tenant_id, commit_id)
        REFERENCES memory.memory_commits (tenant_id, commit_id)
        ON DELETE RESTRICT
);

CREATE TABLE memory.memory_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    commit_id text NOT NULL,
    semantic_version bigint NOT NULL CHECK (semantic_version >= 1),
    status text NOT NULL CHECK (status IN ('pending', 'processing', 'published')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at timestamptz NOT NULL,
    lease_until timestamptz,
    claimed_by text,
    published_at timestamptz,
    PRIMARY KEY (tenant_id, event_id),
    UNIQUE (tenant_id, commit_id),
    FOREIGN KEY (tenant_id, commit_id)
        REFERENCES memory.memory_commits (tenant_id, commit_id)
        ON DELETE RESTRICT,
    CHECK (
        (status = 'processing' AND lease_until IS NOT NULL AND claimed_by IS NOT NULL)
        OR
        (status <> 'processing' AND lease_until IS NULL AND claimed_by IS NULL)
    ),
    CHECK (
        (status = 'published' AND published_at IS NOT NULL)
        OR
        (status <> 'published' AND published_at IS NULL)
    )
);

CREATE INDEX memory_outbox_claim_idx
    ON memory.memory_outbox (tenant_id, status, lease_until, created_at);

COMMENT ON TABLE memory.propositions IS
    'Immutable natural-language meanings; lifecycle currentness is derived from links and retirements';
COMMENT ON TABLE memory.memory_commits IS
    'One canonical atomic effect per logical semantic run';

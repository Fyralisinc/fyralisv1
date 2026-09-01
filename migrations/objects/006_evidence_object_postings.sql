CREATE TABLE objects.evidence_object_postings (
    tenant_id text NOT NULL,
    object_id text NOT NULL,
    evidence_id text NOT NULL,
    evidence_sequence bigint NOT NULL CHECK (evidence_sequence >= 1),
    mention_start integer NOT NULL CHECK (mention_start >= 0),
    mention_end integer NOT NULL CHECK (mention_end > mention_start),
    binding_id text NOT NULL,
    valid_from_binding_sequence bigint NOT NULL CHECK (valid_from_binding_sequence >= 1),
    valid_until_binding_sequence bigint,
    PRIMARY KEY (tenant_id, binding_id, object_id),
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, binding_id)
        REFERENCES objects.evidence_binding_decisions (tenant_id, binding_id)
        ON DELETE RESTRICT,
    CHECK (
        valid_until_binding_sequence IS NULL
        OR valid_until_binding_sequence > valid_from_binding_sequence
    )
);

CREATE INDEX evidence_object_postings_object_recent_idx
    ON objects.evidence_object_postings (
        tenant_id,
        object_id,
        evidence_sequence DESC,
        evidence_id,
        valid_from_binding_sequence,
        valid_until_binding_sequence
    );

CREATE INDEX evidence_object_postings_evidence_snapshot_idx
    ON objects.evidence_object_postings (
        tenant_id,
        evidence_id,
        valid_from_binding_sequence,
        valid_until_binding_sequence,
        object_id
    );

CREATE INDEX evidence_binding_decisions_evidence_snapshot_idx
    ON objects.evidence_binding_decisions (
        tenant_id,
        evidence_id,
        mention_start,
        mention_end,
        binding_sequence DESC,
        binding_id
    );

WITH versioned AS (
    SELECT decision.tenant_id,
           decision.binding_id,
           decision.evidence_id,
           decision.mention_start,
           decision.mention_end,
           decision.resolution_kind,
           decision.binding_sequence,
           lead(decision.binding_sequence) OVER (
               PARTITION BY decision.tenant_id,
                            decision.evidence_id,
                            decision.mention_start,
                            decision.mention_end
               ORDER BY decision.binding_sequence, decision.binding_id
           ) AS next_binding_sequence
    FROM objects.evidence_binding_decisions AS decision
)
INSERT INTO objects.evidence_object_postings (
    tenant_id,
    object_id,
    evidence_id,
    evidence_sequence,
    mention_start,
    mention_end,
    binding_id,
    valid_from_binding_sequence,
    valid_until_binding_sequence
)
SELECT versioned.tenant_id,
       binding.object_id,
       versioned.evidence_id,
       evidence.evidence_sequence,
       versioned.mention_start,
       versioned.mention_end,
       versioned.binding_id,
       versioned.binding_sequence,
       versioned.next_binding_sequence
FROM versioned
JOIN objects.evidence_binding_objects AS binding
  ON binding.tenant_id = versioned.tenant_id
 AND binding.binding_id = versioned.binding_id
JOIN evidence.items AS evidence
  ON evidence.tenant_id = versioned.tenant_id
 AND evidence.evidence_id = versioned.evidence_id
WHERE versioned.resolution_kind = 'resolved';

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM objects.evidence_object_postings AS posting
        JOIN objects.evidence_binding_decisions AS decision
          ON decision.tenant_id = posting.tenant_id
         AND decision.binding_id = posting.binding_id
        JOIN objects.evidence_binding_objects AS binding
          ON binding.tenant_id = posting.tenant_id
         AND binding.binding_id = posting.binding_id
         AND binding.object_id = posting.object_id
        JOIN evidence.items AS evidence
          ON evidence.tenant_id = posting.tenant_id
         AND evidence.evidence_id = posting.evidence_id
        WHERE decision.evidence_id <> posting.evidence_id
           OR decision.mention_start <> posting.mention_start
           OR decision.mention_end <> posting.mention_end
           OR decision.binding_sequence <> posting.valid_from_binding_sequence
           OR decision.resolution_kind <> 'resolved'
           OR evidence.evidence_sequence <> posting.evidence_sequence
    ) THEN
        RAISE EXCEPTION 'Object-to-Evidence posting backfill disagrees with canonical binding data';
    END IF;
END
$$;

COMMENT ON TABLE objects.evidence_object_postings IS
    'Rebuildable temporal Object-to-Evidence candidate index; canonical Evidence and binding decisions remain authoritative';

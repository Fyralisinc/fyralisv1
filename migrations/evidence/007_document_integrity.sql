WITH RECURSIVE revision_chain AS (
    SELECT
        revision.tenant_id,
        revision.source_instance_id,
        revision.document_key,
        revision.revision_key,
        revision.revision_order,
        0::bigint AS inferred_order
    FROM evidence.document_revisions AS revision
    WHERE revision.predecessor_revision_key IS NULL
    UNION ALL
    SELECT
        child.tenant_id,
        child.source_instance_id,
        child.document_key,
        child.revision_key,
        child.revision_order,
        parent.inferred_order + 1
    FROM revision_chain AS parent
    JOIN evidence.document_revisions AS child
      ON child.tenant_id = parent.tenant_id
     AND child.source_instance_id = parent.source_instance_id
     AND child.document_key = parent.document_key
     AND child.predecessor_revision_key = parent.revision_key
),
document_stats AS (
    SELECT
        revision.tenant_id,
        revision.source_instance_id,
        revision.document_key,
        count(*) AS revision_count,
        count(chain.revision_key) AS reached_count,
        count(DISTINCT chain.inferred_order) AS distinct_order_count,
        count(DISTINCT revision.revision_order - chain.inferred_order)
            FILTER (WHERE revision.revision_order IS NOT NULL) AS offset_count,
        COALESCE(
            min(revision.revision_order - chain.inferred_order)
                FILTER (WHERE revision.revision_order IS NOT NULL),
            0
        ) AS inferred_offset
    FROM evidence.document_revisions AS revision
    LEFT JOIN revision_chain AS chain
      ON chain.tenant_id = revision.tenant_id
     AND chain.source_instance_id = revision.source_instance_id
     AND chain.document_key = revision.document_key
     AND chain.revision_key = revision.revision_key
    GROUP BY revision.tenant_id, revision.source_instance_id, revision.document_key
),
reconstructable AS (
    SELECT *
    FROM document_stats
    WHERE reached_count = revision_count
      AND distinct_order_count = revision_count
      AND offset_count <= 1
      AND inferred_offset >= 0
)
UPDATE evidence.document_revisions AS revision
SET revision_order = chain.inferred_order + reconstructable.inferred_offset
FROM revision_chain AS chain
JOIN reconstructable
  ON reconstructable.tenant_id = chain.tenant_id
 AND reconstructable.source_instance_id = chain.source_instance_id
 AND reconstructable.document_key = chain.document_key
WHERE revision.tenant_id = chain.tenant_id
  AND revision.source_instance_id = chain.source_instance_id
  AND revision.document_key = chain.document_key
  AND revision.revision_key = chain.revision_key
  AND revision.revision_order IS NULL;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM evidence.document_revisions
        WHERE revision_order IS NULL
    ) THEN
        RAISE EXCEPTION
            'cannot enforce total document revision order: legacy revision graph is ambiguous';
    END IF;
END
$$;

ALTER TABLE evidence.document_revisions
    ALTER COLUMN revision_order SET NOT NULL;

ALTER TABLE evidence.document_revisions
    ADD CONSTRAINT evidence_document_revision_order_unique
    UNIQUE (tenant_id, source_instance_id, document_key, revision_order);

ALTER TABLE evidence.document_entitlement_heads
    ADD COLUMN last_observed_at timestamptz;

UPDATE evidence.document_entitlement_heads AS head
SET last_observed_at = transition.observed_at
FROM evidence.document_entitlement_transitions AS transition
WHERE transition.tenant_id = head.tenant_id
  AND transition.source_instance_id = head.source_instance_id
  AND transition.document_key = head.document_key
  AND transition.entitlement_version = head.entitlement_version;

ALTER TABLE evidence.document_entitlement_heads
    ALTER COLUMN last_observed_at SET NOT NULL;

COMMENT ON COLUMN evidence.document_entitlement_heads.last_observed_at IS
    'Latest accepted source ACL observation; advances even when effective entitlement is unchanged';

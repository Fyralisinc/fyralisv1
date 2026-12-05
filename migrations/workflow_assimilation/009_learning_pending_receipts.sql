-- Match the legacy scheduler's exact membership once, while both ledgers are stable.
LOCK TABLE workflow_assimilation.jobs, workflow_assimilation.batches,
    workflow_assimilation.batch_members, semantic_runs.background_learning_jobs
    IN SHARE ROW EXCLUSIVE MODE;

CREATE TABLE workflow_assimilation.learning_pending_receipts (
    tenant_id text NOT NULL,
    principal_digest char(64) NOT NULL,
    receipt_id text NOT NULL,
    PRIMARY KEY (tenant_id, receipt_id)
);
CREATE INDEX learning_pending_receipts_scope
    ON workflow_assimilation.learning_pending_receipts (tenant_id, principal_digest, receipt_id);

-- The workflow digest identifies the complete PrincipalContext, which determines access scope.
WITH completed AS (
    SELECT tenant_id, principal_digest, 'batch:' || batch_id AS receipt_id
    FROM workflow_assimilation.batches WHERE status='complete'
    UNION ALL
    SELECT job.tenant_id, job.principal_digest, 'single:' || job.event_id
    FROM workflow_assimilation.jobs AS job WHERE job.status='complete'
    AND NOT EXISTS (
        SELECT 1 FROM workflow_assimilation.batch_members AS member
        WHERE member.tenant_id=job.tenant_id AND member.event_id=job.event_id
    )
), claimed AS (
    SELECT tenant_id, principal_digest, unnest(batch_ids) AS receipt_id
    FROM semantic_runs.background_learning_jobs
)
INSERT INTO workflow_assimilation.learning_pending_receipts (tenant_id, principal_digest, receipt_id)
SELECT completed.tenant_id, completed.principal_digest, completed.receipt_id
FROM completed
WHERE NOT EXISTS (
    SELECT 1 FROM claimed
    WHERE claimed.tenant_id=completed.tenant_id
      AND claimed.principal_digest=completed.principal_digest
      AND claimed.receipt_id=completed.receipt_id
);

-- Explicit recovery can reopen an older job after a newer job has completed.
CREATE INDEX background_learning_scheduler_order ON semantic_runs.background_learning_jobs (
    tenant_id, access_scope_digest, principal_digest, (status='running') DESC,
    through_batch_count DESC
);

CREATE FUNCTION workflow_assimilation.track_learning_receipt()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    receipt text;
    eligible boolean := NEW.status='complete';
BEGIN
    IF TG_OP='UPDATE' THEN
        IF NEW.status=OLD.status OR (NEW.status<>'complete' AND OLD.status<>'complete') THEN
            RETURN NEW;
        END IF;
    ELSIF NOT eligible THEN
        RETURN NEW;
    END IF;

    IF TG_TABLE_NAME='jobs' THEN
        receipt := 'single:' || NEW.event_id;
        -- Completion and batch membership for this event must see one another.
        PERFORM pg_advisory_xact_lock(hashtextextended(
            jsonb_build_array('learning-single',NEW.tenant_id,NEW.event_id)::text,0
        ));
        eligible := eligible AND NOT EXISTS (
            SELECT 1 FROM workflow_assimilation.batch_members AS member
            WHERE member.tenant_id=NEW.tenant_id AND member.event_id=NEW.event_id
        );
    ELSE
        receipt := 'batch:' || NEW.batch_id;
    END IF;

    IF eligible THEN
        INSERT INTO workflow_assimilation.learning_pending_receipts
            (tenant_id, principal_digest, receipt_id)
        VALUES (NEW.tenant_id, NEW.principal_digest, receipt)
        ON CONFLICT DO NOTHING;
    ELSE
        DELETE FROM workflow_assimilation.learning_pending_receipts
        WHERE tenant_id=NEW.tenant_id AND receipt_id=receipt;
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION workflow_assimilation.remove_grouped_learning_receipt()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended(
        jsonb_build_array('learning-single',NEW.tenant_id,NEW.event_id)::text,0
    ));
    DELETE FROM workflow_assimilation.learning_pending_receipts
    WHERE tenant_id=NEW.tenant_id AND receipt_id='single:' || NEW.event_id;
    RETURN NEW;
END;
$$;

CREATE TRIGGER learning_batch_completion
    AFTER INSERT OR UPDATE OF status ON workflow_assimilation.batches
    FOR EACH ROW EXECUTE FUNCTION workflow_assimilation.track_learning_receipt();
CREATE TRIGGER learning_single_completion
    AFTER INSERT OR UPDATE OF status ON workflow_assimilation.jobs
    FOR EACH ROW EXECUTE FUNCTION workflow_assimilation.track_learning_receipt();
CREATE TRIGGER learning_single_grouped
    AFTER INSERT ON workflow_assimilation.batch_members
    FOR EACH ROW EXECUTE FUNCTION workflow_assimilation.remove_grouped_learning_receipt();

ALTER TABLE ingestion.grounding_readiness_work
    ADD COLUMN attempt_number integer NOT NULL DEFAULT 0 CHECK (attempt_number >= 0),
    ADD COLUMN lease_owner text,
    ADD COLUMN lease_expires_at timestamptz,
    ADD COLUMN updated_at timestamptz;

UPDATE ingestion.grounding_readiness_work
SET current_state = CASE
        WHEN current_state = 'GROUNDING_IN_PROGRESS' THEN 'RETRYABLE_FAILURE'
        ELSE current_state
    END,
    updated_at = created_at
WHERE updated_at IS NULL;

ALTER TABLE ingestion.grounding_readiness_work
    ALTER COLUMN updated_at SET NOT NULL,
    ADD CONSTRAINT grounding_readiness_work_lease_shape CHECK (
        (current_state = 'GROUNDING_IN_PROGRESS'
            AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
        OR
        (current_state <> 'GROUNDING_IN_PROGRESS'
            AND lease_owner IS NULL AND lease_expires_at IS NULL)
    );

CREATE INDEX grounding_readiness_work_claim_idx
    ON ingestion.grounding_readiness_work (
        current_state,
        lease_expires_at,
        created_at,
        tenant_id,
        grounding_work_id
    );

CREATE TABLE ingestion.grounding_attempts (
    tenant_id text NOT NULL,
    grounding_work_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    worker_id text NOT NULL CHECK (length(btrim(worker_id)) > 0),
    extractor_version text NOT NULL CHECK (length(btrim(extractor_version)) > 0),
    resolver_version text NOT NULL CHECK (length(btrim(resolver_version)) > 0),
    source_grounding_policy_version text NOT NULL
        CHECK (length(btrim(source_grounding_policy_version)) > 0),
    object_registry_version bigint NOT NULL CHECK (object_registry_version >= 0),
    decision text CHECK (
        decision IN (
            'GROUNDING_COMPLETE_PENDING_AUTHORIZATION',
            'IDENTITY_PARKED',
            'QUARANTINED',
            'RETRYABLE_FAILURE'
        )
    ),
    resolved_count integer NOT NULL DEFAULT 0 CHECK (resolved_count >= 0),
    ambiguous_count integer NOT NULL DEFAULT 0 CHECK (ambiguous_count >= 0),
    unresolved_count integer NOT NULL DEFAULT 0 CHECK (unresolved_count >= 0),
    no_candidate_count integer NOT NULL DEFAULT 0 CHECK (no_candidate_count >= 0),
    failure_reason text,
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, grounding_work_id, attempt_number),
    FOREIGN KEY (tenant_id, grounding_work_id)
        REFERENCES ingestion.grounding_readiness_work (tenant_id, grounding_work_id)
        ON DELETE RESTRICT,
    CHECK (
        (decision IS NULL AND completed_at IS NULL AND failure_reason IS NULL)
        OR
        (decision IS NOT NULL AND completed_at IS NOT NULL)
    )
);

CREATE TABLE ingestion.grounding_reference_decisions (
    tenant_id text NOT NULL,
    grounding_work_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    reference_role text NOT NULL CHECK (reference_role IN ('primary', 'actor')),
    relationship text NOT NULL CHECK (length(btrim(relationship)) > 0),
    expected_object_kind text NOT NULL CHECK (length(btrim(expected_object_kind)) > 0),
    source_instance_id text NOT NULL,
    reference_namespace text NOT NULL CHECK (length(btrim(reference_namespace)) > 0),
    reference_value text NOT NULL CHECK (length(btrim(reference_value)) > 0),
    resolution_kind text NOT NULL CHECK (
        resolution_kind IN ('resolved', 'ambiguous', 'unresolved')
    ),
    object_id text,
    resolver_version text NOT NULL CHECK (length(btrim(resolver_version)) > 0),
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, grounding_work_id, attempt_number, reference_role),
    FOREIGN KEY (tenant_id, grounding_work_id, attempt_number)
        REFERENCES ingestion.grounding_attempts
            (tenant_id, grounding_work_id, attempt_number)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    CHECK (
        (resolution_kind = 'resolved' AND object_id IS NOT NULL)
        OR
        (resolution_kind <> 'resolved' AND object_id IS NULL)
    )
);

CREATE TABLE ingestion.grounding_literal_decisions (
    tenant_id text NOT NULL,
    grounding_work_id text NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    mention_start integer NOT NULL CHECK (mention_start >= 0),
    mention_end integer NOT NULL CHECK (mention_end > mention_start),
    mention_text text NOT NULL CHECK (length(btrim(mention_text)) > 0),
    resolution_kind text NOT NULL CHECK (
        resolution_kind IN ('resolved', 'ambiguous', 'unresolved')
    ),
    candidate_object_ids text[] NOT NULL,
    binding_id text,
    extractor_version text NOT NULL CHECK (length(btrim(extractor_version)) > 0),
    resolver_version text NOT NULL CHECK (length(btrim(resolver_version)) > 0),
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id,
        grounding_work_id,
        attempt_number,
        mention_start,
        mention_end
    ),
    FOREIGN KEY (tenant_id, grounding_work_id, attempt_number)
        REFERENCES ingestion.grounding_attempts
            (tenant_id, grounding_work_id, attempt_number)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, binding_id)
        REFERENCES objects.evidence_binding_decisions (tenant_id, binding_id)
        ON DELETE RESTRICT,
    CHECK (
        (resolution_kind = 'resolved'
            AND cardinality(candidate_object_ids) = 1 AND binding_id IS NOT NULL)
        OR
        (resolution_kind = 'ambiguous'
            AND cardinality(candidate_object_ids) >= 2 AND binding_id IS NOT NULL)
        OR
        (resolution_kind = 'unresolved'
            AND cardinality(candidate_object_ids) = 0 AND binding_id IS NOT NULL)
    )
);

CREATE TABLE ingestion.grounding_redrives (
    tenant_id text NOT NULL,
    grounding_work_id text NOT NULL,
    redrive_sequence integer NOT NULL CHECK (redrive_sequence >= 1),
    previous_state text NOT NULL,
    requested_by text NOT NULL CHECK (length(btrim(requested_by)) > 0),
    reason text NOT NULL CHECK (length(btrim(reason)) > 0),
    requested_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, grounding_work_id, redrive_sequence),
    FOREIGN KEY (tenant_id, grounding_work_id)
        REFERENCES ingestion.grounding_readiness_work (tenant_id, grounding_work_id)
        ON DELETE RESTRICT
);

COMMENT ON TABLE ingestion.grounding_attempts IS
    'Durable exact-grounding pass receipts; authorization and Think readiness are separate';
COMMENT ON TABLE ingestion.grounding_reference_decisions IS
    'Typed source-reference outcomes; primary metadata claims are not literal text bindings';

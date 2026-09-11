CREATE TABLE objects.identity_invalidations (
 tenant_id text NOT NULL, command_id text NOT NULL, request_digest text NOT NULL,
 affected_evidence_ids text[] NOT NULL,
 PRIMARY KEY (tenant_id, command_id)
);

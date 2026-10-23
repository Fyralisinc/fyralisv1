-- Derived review receipts and connections. Goal versions and Gap assessments remain authoritative.
CREATE TABLE semantic_runs.goal_review_scopes (
 tenant_id text NOT NULL,
 principal_digest text NOT NULL,
 after_goal_id text NOT NULL DEFAULT '',
 evidence_sequence bigint NOT NULL DEFAULT 0,
 next_due_at timestamptz NOT NULL,
 pending_review_id text,
 PRIMARY KEY (tenant_id, principal_digest)
);
CREATE TABLE semantic_runs.goal_reviews (
 tenant_id text NOT NULL,
 principal_digest text NOT NULL,
 review_id text NOT NULL,
 command_id text NOT NULL,
 status text NOT NULL CHECK (status IN ('running','submitted','completed','failed')),
 material jsonb NOT NULL,
 result jsonb,
 failure text,
 created_at timestamptz NOT NULL,
 completed_at timestamptz,
 PRIMARY KEY (tenant_id,review_id),
 UNIQUE (tenant_id,principal_digest,command_id)
);
CREATE TABLE semantic_runs.goal_connections (
 tenant_id text NOT NULL,
 principal_digest text NOT NULL,
 connection_id text NOT NULL,
 goal_id text NOT NULL,
 goal_version_id text NOT NULL,
 review_id text NOT NULL,
 record jsonb NOT NULL,
 created_at timestamptz NOT NULL,
 PRIMARY KEY (tenant_id,principal_digest,connection_id),
 FOREIGN KEY (tenant_id,goal_version_id) REFERENCES semantic_runs.goal_versions(tenant_id,version_id),
 FOREIGN KEY (tenant_id,review_id) REFERENCES semantic_runs.goal_reviews(tenant_id,review_id)
);
CREATE INDEX goal_connections_goal_idx ON semantic_runs.goal_connections
 (tenant_id,principal_digest,goal_id,created_at DESC);

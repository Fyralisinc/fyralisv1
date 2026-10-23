-- Source-reviewed personal understanding. Canonical Person tags remain in Goal versions.
CREATE TABLE semantic_runs.person_goal_views (
 tenant_id text NOT NULL,
 scope_digest text NOT NULL,
 person_id text NOT NULL,
 view_id text NOT NULL,
 command_id text NOT NULL,
 status text NOT NULL CHECK (status IN ('running','submitted','completed','failed')),
 material jsonb NOT NULL,
 result jsonb,
 record jsonb,
 failure text,
 created_at timestamptz NOT NULL,
 completed_at timestamptz,
 PRIMARY KEY (tenant_id,view_id),
 UNIQUE (tenant_id,scope_digest,person_id,command_id)
);
CREATE INDEX person_goal_views_read_idx ON semantic_runs.person_goal_views
 (tenant_id,scope_digest,person_id,created_at DESC);

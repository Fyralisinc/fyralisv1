CREATE TABLE semantic_runs.human_requests (
 tenant_id text NOT NULL, question_id text NOT NULL, investigation_id text NOT NULL,
 learning_run_id text NOT NULL, recipient_object_id text NOT NULL,
 frontier jsonb NOT NULL, seed_request jsonb NOT NULL, question_text text NOT NULL,
 state text NOT NULL CHECK(state IN ('open','snoozed','declined','answered','superseded')),
 next_eligible_at timestamptz NOT NULL, created_at timestamptz NOT NULL,
 revision bigint NOT NULL DEFAULT 1,
 PRIMARY KEY(tenant_id,question_id)
);
CREATE UNIQUE INDEX human_requests_active ON semantic_runs.human_requests
 (tenant_id,investigation_id,recipient_object_id) WHERE state IN ('open','snoozed');
CREATE INDEX human_requests_inbox ON semantic_runs.human_requests
 (tenant_id,recipient_object_id,next_eligible_at);
CREATE TABLE semantic_runs.human_request_events (
 tenant_id text NOT NULL, principal_id text NOT NULL, command_id text NOT NULL,
 question_id text, payload_digest text NOT NULL, action text NOT NULL,
 payload jsonb NOT NULL, evidence_id text,
 processing_state text NOT NULL DEFAULT 'none' CHECK(processing_state IN ('none','pending','blocked','complete')),
 result jsonb, created_at timestamptz NOT NULL,
 PRIMARY KEY(tenant_id,principal_id,command_id),
 FOREIGN KEY(tenant_id,question_id) REFERENCES semantic_runs.human_requests(tenant_id,question_id)
);
CREATE INDEX human_answers_pending ON semantic_runs.human_request_events(tenant_id,created_at)
 WHERE processing_state='pending';

DO $install$
DECLARE name text;
BEGIN
 FOR name IN SELECT unnest(ARRAY['human_requests','human_request_events']) LOOP
  EXECUTE format('CREATE TRIGGER canonical_read_revision_insert AFTER INSERT ON semantic_runs.%I REFERENCING NEW TABLE AS changed_rows FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('CREATE TRIGGER canonical_read_revision_update AFTER UPDATE ON semantic_runs.%I REFERENCING OLD TABLE AS previous_rows NEW TABLE AS changed_rows FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('CREATE TRIGGER canonical_read_revision_delete AFTER DELETE ON semantic_runs.%I REFERENCING OLD TABLE AS previous_rows FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('CREATE TRIGGER canonical_read_revision_truncate AFTER TRUNCATE ON semantic_runs.%I FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_insert',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_update',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_delete',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_truncate',name);
 END LOOP;
END
$install$;

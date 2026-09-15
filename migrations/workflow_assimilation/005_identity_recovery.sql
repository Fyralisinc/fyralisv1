ALTER TABLE workflow_assimilation.shared_identity_sessions
    ADD COLUMN recovery_json jsonb NOT NULL DEFAULT '{}';

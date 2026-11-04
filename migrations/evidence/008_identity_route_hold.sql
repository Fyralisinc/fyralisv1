-- An identity-ingestion command owns the hold for its routed Evidence.
ALTER TABLE evidence.route_outbox ADD COLUMN identity_command_id text;
ALTER TABLE evidence.route_outbox ADD COLUMN identity_ready boolean NOT NULL DEFAULT true;
ALTER TABLE evidence.route_outbox ADD CHECK (identity_ready OR identity_command_id IS NOT NULL);

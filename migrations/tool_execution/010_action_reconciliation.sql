-- Keep terminal readback evidence with the existing action and its immutable transition.
ALTER TABLE tool_execution.actions ADD COLUMN reconciliation_json text;
ALTER TABLE tool_execution.action_events ADD COLUMN reconciliation_json text;

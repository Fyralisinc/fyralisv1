-- Coverage is derived from scopes, targets and admission, not semantic terminal alone.
CREATE TRIGGER gap_reconciliation_scope
 AFTER INSERT OR UPDATE OF status ON workflow_reconciliation.scopes
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_reconciliation_target
 AFTER INSERT OR UPDATE OF status ON workflow_reconciliation.targets
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_reconciliation_admission
 AFTER INSERT OR UPDATE OF status ON workflow_reconciliation.admissions
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();

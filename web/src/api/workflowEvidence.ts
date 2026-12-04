interface EvidenceSnapshot {
  kind: string;
  subscriptionId: string;
  snapshotId: string;
}

export type WorkflowEvidenceScope = EvidenceSnapshot &
  (
    | { caseId: string; metricId?: never; recordId?: never }
    | { caseId?: never; metricId: string; recordId: string }
  );

export function workflowEvidencePath(
  scope: WorkflowEvidenceScope,
  evidenceId: string,
) {
  const part = encodeURIComponent;
  const base = `/work/staff-cases/workspace/${part(scope.kind)}`;
  const selection =
    scope.caseId !== undefined
      ? `cases/${part(scope.caseId)}`
      : `metrics/${part(scope.metricId)}/records/${part(scope.recordId)}/understanding`;
  const query = new URLSearchParams({
    subscription_id: scope.subscriptionId,
    snapshot_id: scope.snapshotId,
  });
  return `${base}/${selection}/evidence/${part(evidenceId)}?${query}`;
}

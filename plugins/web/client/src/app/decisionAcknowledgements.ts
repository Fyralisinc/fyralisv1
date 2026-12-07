import type { GapRead, GoalSummary } from "../model";

/** Presentation of a durable committed choice made after the displayed assessment. */
export interface DecisionAcknowledgement {
  decisionId: string;
  goalId: string;
  goalVersionId: string;
  assessmentId: string;
  question: string;
  choice: string;
}

export function decisionsAfterAssessment(
  receipts: DecisionAcknowledgement[],
  goal: GoalSummary,
  gap?: GapRead,
) {
  if (
    !gap?.assessment_id ||
    gap.goal_version_id !== goal.version_id ||
    goal.status !== "active"
  )
    return [];
  return receipts.filter(
    (receipt) =>
      receipt.goalId === goal.goal_id &&
      receipt.goalVersionId === goal.version_id &&
      receipt.assessmentId === gap.assessment_id,
  );
}

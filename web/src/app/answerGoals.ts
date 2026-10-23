import type { GapRead, GoalSummary } from "../model";

export interface AnswerGoalRecord {
  goal: GoalSummary;
  gap?: GapRead;
}

// Navigation by exact shared Evidence identity, not a claim that a paragraph names
// a goal or that two goals have the same blocker. Callers supply readable records.
export function goalsUsingEvidence(
  evidenceIds: string[],
  records: AnswerGoalRecord[],
) {
  const ids = new Set(evidenceIds);
  if (!ids.size) return [];
  return [
    ...new Map(records.map((record) => [record.goal.goal_id, record])).values(),
  ].filter(({ goal, gap }) => {
    const assessment =
      gap?.assessment_id &&
      gap.goal_version_id === goal.version_id &&
      gap.freshness !== "unavailable"
        ? gap
        : undefined;
    const sources = [
      ...(goal.source_evidence_ids ?? []),
      ...(assessment?.brief?.evidence_ids ?? []),
      ...(assessment?.answer?.segments.flatMap((segment) =>
        segment.citations.map((citation) => citation.evidence_id),
      ) ?? []),
      ...(assessment?.conditions.flatMap((condition) => [
        ...condition.evidence_ids,
        ...(condition.interventions?.flatMap(
          (intervention) => intervention.evidence_ids,
        ) ?? []),
      ]) ?? []),
    ];
    return sources.some((source) => ids.has(source));
  });
}

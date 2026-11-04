import type {
  GapRead,
  GoalSummary,
  GraphSnapshot,
  WaitingItem,
} from "../model";
import { goalAssessmentUpdate } from "./goalPresentation";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";

// Group only recorded, active relationships whose two endpoints are available.
// An unlinked goal is not classified as strategic; it remains visible.
export function goalStructure(goals: GoalSummary[], graph?: GraphSnapshot) {
  const ids = new Set(goals.map((goal) => goal.goal_id));
  const relations = (graph?.relations ?? []).filter(
    (link) =>
      link.status === "active" &&
      ["required_for", "contributes_to"].includes(link.relation_type) &&
      ids.has(link.parent_goal_id) &&
      ids.has(link.child_goal_id),
  );
  const children = new Map<string, string[]>();
  for (const link of relations) {
    children.set(link.parent_goal_id, [
      ...new Set([
        ...(children.get(link.parent_goal_id) ?? []),
        link.child_goal_id,
      ]),
    ]);
  }
  const descendants = (id: string): Set<string> => {
    const result = new Set<string>();
    const pending = [...(children.get(id) ?? [])];
    while (pending.length) {
      const child = pending.pop()!;
      if (child === id || result.has(child)) continue;
      result.add(child);
      pending.push(...(children.get(child) ?? []));
    }
    return result;
  };
  const childIds = new Set(relations.map((link) => link.child_goal_id));
  return { relations, children, descendants, childIds };
}

export function goalDecisions(
  goalId: string,
  goals: GoalSummary[],
  graph: GraphSnapshot | undefined,
  waiting: WaitingItem[],
) {
  const family = goalStructure(goals, graph).descendants(goalId);
  family.add(goalId);
  return waiting.filter((item) =>
    item.blocking_goal_ids.some((id) => family.has(id)),
  );
}

export function savedGoalCondition(
  goal: GoalSummary,
  gap?: GapRead,
  decisions: DecisionAcknowledgement[] = [],
) {
  if (goal.status === "closed")
    return goal.close_reason === "achieved"
      ? "Achieved"
      : goal.superseded_by_goal_id
        ? "Consolidated"
        : "Closed";
  const update = goalAssessmentUpdate(goal, gap);
  if (update) return update.label;
  if (gap?.goal_version_id !== goal.version_id || !gap.assessment_id)
    return "Progress unknown";
  if (
    gap.freshness !== "current" ||
    decisionsAfterAssessment(decisions, goal, gap).length
  )
    return "Earlier assessment";
  if (gap.conditions.some((condition) => condition.status === "blocked"))
    return "Blocked";
  if (gap.conditions.some((condition) => condition.status === "unsatisfied"))
    return "Work remaining";
  if (
    gap.conditions.length &&
    gap.conditions.every((condition) => condition.status === "satisfied")
  )
    return "Conditions met";
  return "Progress uncertain";
}

// Attention filters describe current saved checks, never inferred urgency.
export function currentGoalConditions(
  goal: GoalSummary,
  gap?: GapRead,
  decisions: DecisionAcknowledgement[] = [],
) {
  return goal.status === "active" &&
    gap?.assessment_id &&
    gap.goal_version_id === goal.version_id &&
    gap.freshness === "current" &&
    !decisionsAfterAssessment(decisions, goal, gap).length
    ? gap.conditions
    : [];
}

export function allGoalChecksMet(goal: GoalSummary, gap?: GapRead) {
  const checks = currentGoalConditions(goal, gap);
  return (
    checks.length > 0 && checks.every((check) => check.status === "satisfied")
  );
}

// The same saved actor/condition boundary applies to discovery, reading and preparation.
export function personalInterventions(
  goal: GoalSummary,
  gap: GapRead | undefined,
  personId?: string,
) {
  return currentGoalConditions(goal, gap).flatMap((condition) =>
    condition.status === "satisfied"
      ? []
      : (condition.interventions ?? []).flatMap((item, interventionIndex) =>
          personId && item.person_id === personId
            ? [
                {
                  ...item,
                  conditionId: condition.condition_id,
                  label: condition.label,
                  interventionIndex,
                },
              ]
            : [],
        ),
  );
}

import type {
  CompanyProjection,
  GapRead,
  GoalIntervention,
  GoalSummary,
  PersonalGoalCard,
  PersonalGoals,
  WaitingItem,
} from "../model";
import { currentGoalConditions, personalInterventions } from "./goalStructure";

export type GoalAttentionTarget =
  | { kind: "decision"; id: string }
  | {
      kind: "condition";
      id: string;
      goalVersionId: string;
      assessmentId: string;
      requestKey?: string;
    }
  | { kind: "next"; goalVersionId: string; assessmentId: string };

export interface GoalAttentionIntent {
  goalId: string;
  target: GoalAttentionTarget;
  request: number;
}

export interface HomeGoal {
  goal: GoalSummary;
  gap: GapRead;
  scope: "personal" | "company";
  relationship: string;
  relationshipSources: string[];
  priority?: PersonalGoalCard;
  interventions: (GoalIntervention & {
    conditionId: string;
    interventionIndex: number;
  })[];
  next?: { text: string; reason: string; sources: string[]; personal: boolean };
  checks: GapRead["conditions"];
  kind: "blocked" | "verification" | "next" | "remaining";
}

export interface HomeAgendaEntry {
  goal: GoalSummary;
  action?: HomeGoal;
  requests: WaitingItem[];
}

/** Group by an explicit goal link; never infer that a request resolves another action. */
export function homeAgenda(
  actions: HomeGoal[],
  requests: WaitingItem[],
  goals: GoalSummary[],
) {
  const entries: HomeAgendaEntry[] = actions.map((action) => ({
    goal: action.goal,
    action,
    requests: [],
  }));
  const unlinked: WaitingItem[] = [];
  for (const request of requests) {
    const existing = entries.find((entry) =>
      request.blocking_goal_ids.includes(entry.goal.goal_id),
    );
    if (existing) existing.requests.push(request);
    else {
      const goal = goals.find((candidate) =>
        request.blocking_goal_ids.includes(candidate.goal_id),
      );
      if (goal) entries.push({ goal, requests: [request] });
      else unlinked.push(request);
    }
  }
  return { entries, unlinked };
}

export function homeAttention(
  personal?: PersonalGoals,
  company?: CompanyProjection,
): HomeGoal[] {
  const linked = personal?.core?.items ?? [];
  const personalMode = linked.length > 0;
  const records = personalMode
    ? linked
    : (company?.goal_gaps ?? []).flatMap(({ goal_id, gap }) => {
        const goal = company?.goal_index.goals.find(
          (item) => item.goal_id === goal_id,
        );
        return goal ? [{ goal, gap, relevance: [], latest_next: null }] : [];
      });
  const result: HomeGoal[] = [];
  for (const item of records) {
    const { goal, gap } = item;
    const interventions = personalMode
      ? personalInterventions(goal, gap, personal?.person_id)
      : [];
    if (
      goal.status !== "active" ||
      (goal.standing !== "declared" && !interventions.length) ||
      !gap.assessment_id ||
      gap.goal_version_id !== goal.version_id ||
      gap.freshness !== "current"
    )
      continue;
    const priority =
      personalMode &&
      personal?.view?.freshness === "current" &&
      personal.view.person_id === personal.person_id
        ? personal.view.cards.find(
            (card) =>
              card.goal_id === goal.goal_id &&
              card.goal_version_id === goal.version_id &&
              card.person_id === personal.person_id,
          )
        : undefined;
    const checks = currentGoalConditions(goal, gap)
      .filter((check) => check.status !== "satisfied")
      .filter(
        (check) =>
          !interventions.length ||
          interventions.some((i) => i.conditionId === check.condition_id),
      )
      .sort(
        (a, b) =>
          Number(b.status === "blocked") - Number(a.status === "blocked"),
      );
    const run = item.latest_next;
    const recommendation =
      run?.status === "completed" &&
      run.freshness === "current" &&
      run.goal_id === goal.goal_id &&
      run.goal_version_id === goal.version_id &&
      run.gap_assessment_id === gap.assessment_id &&
      !run.acceptance
        ? run.answer?.goal_next?.recommendation
        : undefined;
    // A completed recommendation is shown as guidance; commitment stays in the native review.
    const next =
      !run?.acceptance && priority?.next_move && priority.next_support.length
        ? {
            text: priority.next_move,
            reason: priority.next_reason,
            sources: priority.next_support.map((source) => source.evidence_id),
            personal: true,
          }
        : recommendation
          ? {
              text:
                recommendation.type === "question"
                  ? recommendation.question
                  : recommendation.type === "action"
                    ? recommendation.statement
                    : recommendation.desired_state,
              reason: recommendation.rationale,
              sources: [],
              personal: false,
            }
          : undefined;
    if (!checks.length && !next) continue;
    // A relationship or a missing company fact does not make this person's next move.
    if (personalMode && !interventions.length && !next?.personal) continue;
    const reason = item.relevance;
    const relationship =
      (interventions.length
        ? "Your involvement is supported by the saved assessment"
        : priority?.relationship) ||
      (reason.some((r) => r.kind === "owner")
        ? "You own this goal"
        : reason.some((r) => r.kind === "participant")
          ? "You’re linked to this goal"
          : reason.some((r) => r.kind === "dependency")
            ? "Supports a goal you’re involved in"
            : reason.length
              ? "Connected to a goal you’re involved in"
              : "Company context · your involvement is not established");
    result.push({
      goal,
      gap,
      scope: personalMode ? "personal" : "company",
      checks,
      priority,
      interventions,
      next: interventions.length ? undefined : next,
      relationship,
      relationshipSources:
        (interventions.length
          ? interventions.flatMap((i) => i.evidence_ids)
          : priority?.relationship_support.map(
              (source) => source.evidence_id,
            )) ??
        goal.source_evidence_ids ??
        [],
      kind: checks.some((check) => check.status === "blocked")
        ? "blocked"
        : next
          ? "next"
          : checks.some((check) => check.status === "unknown")
            ? "verification"
            : "remaining",
    });
  }
  // Preserve a saved personal ordering. Without one, only group recorded blockers first.
  return result.sort(
    (a, b) =>
      Number(b.interventions.length > 0) - Number(a.interventions.length > 0) ||
      (a.interventions.length && b.interventions.length
        ? 0
        : (a.priority?.rank ?? Infinity) - (b.priority?.rank ?? Infinity) ||
          Number(b.kind === "blocked") - Number(a.kind === "blocked")),
  );
}

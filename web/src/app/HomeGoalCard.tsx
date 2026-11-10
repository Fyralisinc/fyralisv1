import { useId } from "react";
import { ForwardIcon } from "./GoalVisuals";
import type { HomeAgendaEntry, GoalAttentionTarget } from "./homeAttention";
import type { GapRead } from "../model";
import { goalTitle } from "./goalPresentation";
import { replyRequestKey } from "./goalReplies";

export function HomeGoalCard({
  entry,
  assessmentBeforeDecision = false,
  overviewGap,
  consequence,
  onOpenGoal,
}: {
  entry: HomeAgendaEntry;
  assessmentBeforeDecision?: boolean;
  overviewGap?: GapRead;
  consequence?: string;
  onOpenGoal: (id: string, target?: GoalAttentionTarget) => void;
}) {
  const descriptionId = useId();
  const item = entry.action;
  const gap =
    item?.gap ??
    (overviewGap?.freshness === "current" &&
    overviewGap.goal_version_id === entry.goal.version_id
      ? overviewGap
      : undefined);
  const title = goalTitle(entry.goal, gap);
  const firstRequest = entry.requests[0];
  const interventions = (item?.checks ?? []).flatMap((check) =>
    item!.interventions.filter((i) => i.conditionId === check.condition_id),
  );
  const firstIntervention = interventions[0];
  const next = item?.next && !assessmentBeforeDecision ? item.next : undefined;
  const requestCount = entry.requests.length + interventions.length;
  const reason =
    firstRequest?.title ??
    firstIntervention?.action ??
    next?.text ??
    item?.checks[0]?.summary ??
    "See the current goal";
  const effect =
    firstRequest?.why ?? consequence ?? firstIntervention?.intended_effect;
  const target: GoalAttentionTarget | undefined = firstRequest
    ? { kind: "decision", id: firstRequest.item_id }
    : item?.gap.assessment_id && firstIntervention
      ? {
          kind: "condition",
          id: firstIntervention.conditionId,
          requestKey: replyRequestKey(
            firstIntervention.conditionId,
            firstIntervention.interventionIndex,
          ),
          goalVersionId: entry.goal.version_id,
          assessmentId: item.gap.assessment_id,
        }
      : item?.gap.assessment_id && next
        ? {
            kind: "next",
            goalVersionId: entry.goal.version_id,
            assessmentId: item.gap.assessment_id,
          }
        : item?.gap.assessment_id && item.checks[0]
          ? {
              kind: "condition",
              id: item.checks[0].condition_id,
              goalVersionId: entry.goal.version_id,
              assessmentId: item.gap.assessment_id,
            }
          : undefined;
  return (
    <article
      className="home-action-card home-attention-goal"
      aria-label={title}
    >
      <button
        className="home-goal-entry"
        data-home-goal-entry
        aria-label={`Open goal: ${title}`}
        aria-describedby={[
          descriptionId,
          effect && effect !== reason ? `${descriptionId}-effect` : undefined,
          requestCount > 1 ? `${descriptionId}-count` : undefined,
          entry.goal.standing !== "declared"
            ? `${descriptionId}-standing`
            : undefined,
        ]
          .filter(Boolean)
          .join(" ")}
        onClick={() => onOpenGoal(entry.goal.goal_id, target)}
      >
        <span className="home-goal-open">
          Open goal <ForwardIcon />
        </span>
        <span className="home-goal-entry-copy">
          <strong>{title}</strong>
        </span>
      </button>
      <div className="home-goal-description">
        <span className="home-attention-reason" id={descriptionId}>
          {reason}
        </span>
        {effect && effect !== reason && (
          <span
            className="home-attention-effect"
            id={`${descriptionId}-effect`}
          >
            {effect}
          </span>
        )}
        {requestCount > 1 && (
          <small id={`${descriptionId}-count`}>{requestCount} requests</small>
        )}
        {entry.goal.standing !== "declared" && (
          <small id={`${descriptionId}-standing`}>Proposed goal</small>
        )}
      </div>
    </article>
  );
}

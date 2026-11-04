import type { HomeAgendaEntry } from "./homeAttention";
import type { GapRead } from "../model";
import { goalTitle } from "./goalPresentation";
import { useGoalReplyReader } from "./GoalDrafts";
import { replyRequestKey } from "./goalReplies";

export function HomeGoalCard({
  entry,
  onOpenDecision,
  assessmentBeforeDecision = false,
  overviewGap,
  onOpenGoal,
  onFollowUp,
}: {
  entry: HomeAgendaEntry;
  onOpenDecision: (id: string) => void;
  assessmentBeforeDecision?: boolean;
  overviewGap?: GapRead;
  onOpenGoal: (id: string) => void;
  onFollowUp: (conditionId: string, interventionIndex?: number) => void;
}) {
  const item = entry.action;
  const replies = useGoalReplyReader();
  const gap =
    item?.gap ??
    (overviewGap?.freshness === "current" &&
    overviewGap.goal_version_id === entry.goal.version_id
      ? overviewGap
      : undefined);
  const title = goalTitle(entry.goal, gap);
  const interventions = (item?.checks ?? []).flatMap((check) =>
    item!.interventions.filter((i) => i.conditionId === check.condition_id),
  );
  const firstRequest = entry.requests[0];
  const firstIntervention = firstRequest ? undefined : interventions[0];
  const remainingInterventions = firstRequest
    ? interventions
    : interventions.slice(1);
  const otherRequests = entry.requests.slice(1);
  const showNext = item?.next && !assessmentBeforeDecision;
  const otherCount =
    otherRequests.length +
    remainingInterventions.length +
    Number(Boolean(firstRequest && showNext));
  const reviewRequest = (request: HomeAgendaEntry["requests"][number]) => (
    <button
      className="home-request-action"
      key={request.item_id}
      aria-label={`Review decision: ${request.title}`}
      onClick={() => onOpenDecision(request.item_id)}
    >
      <span>{request.title}</span>
      <span aria-hidden="true">→</span>
    </button>
  );
  const reviewIntervention = (intervention: (typeof interventions)[number]) => {
    const saved = replies(
      entry.goal,
      gap,
      replyRequestKey(intervention.conditionId, intervention.interventionIndex),
    ).complete;
    const label = saved
      ? "Review saved reply"
      : intervention.kind === "confirm"
        ? "Review confirmation"
        : "Review details";
    return (
      <button
        className="home-request-action"
        key={`${intervention.conditionId}:${intervention.interventionIndex}`}
        aria-label={`${label}: ${intervention.action}`}
        onClick={() =>
          onFollowUp(intervention.conditionId, intervention.interventionIndex)
        }
      >
        <span>{saved ? "Review saved reply" : intervention.action}</span>
        <span aria-hidden="true">→</span>
      </button>
    );
  };
  return (
    <article className="home-action-card" aria-label={title}>
      <div className="home-primary-step">
        <h2>
          {firstRequest ? (
            reviewRequest(firstRequest)
          ) : firstIntervention ? (
            reviewIntervention(firstIntervention)
          ) : (
            <button
              className="home-request-action"
              onClick={() => onOpenGoal(entry.goal.goal_id)}
            >
              <span>{showNext ? item!.next!.text : "Review this goal"}</span>
              <span aria-hidden="true">→</span>
            </button>
          )}
        </h2>
        <button
          className="home-request-goal"
          aria-label={`Open ${title}`}
          onClick={() => onOpenGoal(entry.goal.goal_id)}
        >
          {title}
        </button>
        {entry.goal.standing !== "declared" && (
          <small>Inferred goal · not an adopted commitment</small>
        )}
      </div>
      {otherCount > 0 && (
        <details className="home-related-items">
          <summary>
            {firstRequest && showNext ? "More for this goal" : "Other requests"}{" "}
            · {otherCount}
          </summary>
          {otherRequests.map(reviewRequest)}
          {remainingInterventions.map(reviewIntervention)}
          {firstRequest && showNext && (
            <button
              className="home-request-action"
              aria-label={`Review next move: ${item!.next!.text}`}
              onClick={() => onOpenGoal(entry.goal.goal_id)}
            >
              <span>{item!.next!.text}</span>
              <span aria-hidden="true">→</span>
            </button>
          )}
        </details>
      )}
    </article>
  );
}

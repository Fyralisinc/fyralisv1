import { useId } from "react";
import { RequestIcon, ReviewDecisionButton } from "./RequestActions";
import { ForwardIcon } from "./GoalVisuals";
import {
  type HomeAgendaEntry,
  type GoalAttentionTarget,
} from "./homeAttention";
import type { GapRead } from "../model";
import { goalTitle } from "./goalPresentation";
import { replyRequestKey } from "./goalReplies";
import type { SourceContext } from "./SourceReading";

export function HomeGoalCard({
  entry,
  featured = false,
  assessmentBeforeDecision = false,
  canRecordDecision = true,
  overviewGap,
  onOpenGoal,
  onOpenDecision,
  onOpenEvidence,
}: {
  entry: HomeAgendaEntry;
  featured?: boolean;
  assessmentBeforeDecision?: boolean;
  canRecordDecision?: boolean;
  overviewGap?: GapRead;
  onOpenGoal: (id: string, target?: GoalAttentionTarget) => void;
  onOpenDecision?: (id: string) => void;
  onOpenEvidence?: (id: string, context?: SourceContext) => void;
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
  const decisionAction = firstRequest
    ? `${canRecordDecision ? "Review" : "View"} ${firstRequest.type}`
    : undefined;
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
  const effect = firstRequest
    ? firstRequest.why
    : firstIntervention
      ? firstIntervention.intended_effect
      : next?.reason;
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
  const current =
    !assessmentBeforeDecision &&
    gap?.freshness === "current" &&
    gap.goal_version_id === entry.goal.version_id &&
    !!gap.assessment_id &&
    entry.goal.status === "active";
  const supportedRequest =
    !firstRequest && current ? firstIntervention : undefined;
  const involvement = firstRequest?.why ?? supportedRequest?.reason;
  const { goal_id: goalId } = entry.goal;
  const met = current
    ? gap.conditions.find((check) => check.status === "satisfied")
    : undefined;
  const summary = met?.summary?.trim();
  const supporting = met
    ? summary && summary.length <= 120
      ? summary
      : met.label
    : involvement;
  const visibleSupporting =
    supporting && supporting !== title && supporting !== reason
      ? supporting
      : undefined;
  const sources = [...new Set(supportedRequest?.evidence_ids)];
  const consequence = effect && effect !== reason ? effect : undefined;
  const describedBy = [
    reason !== title && descriptionId,
    consequence && `${descriptionId}-effect`,
    requestCount > 1 && `${descriptionId}-count`,
    entry.goal.standing !== "declared" && `${descriptionId}-standing`,
  ]
    .filter(Boolean)
    .join(" ");
  const goalEntry = (
    <button
      className="brief-goal-link"
      type="button"
      data-home-goal-entry
      aria-label={`Open goal: ${title}`}
      aria-describedby={describedBy || undefined}
      onClick={() => onOpenGoal(goalId, target)}
    >
      <span>{title}</span>
      <ForwardIcon />
    </button>
  );
  const review = firstRequest && onOpenDecision && (
    <ReviewDecisionButton
      aria-label={`${decisionAction}: ${firstRequest.title}`}
      aria-describedby={
        [
          consequence && `${descriptionId}-effect`,
          !canRecordDecision && `${descriptionId}-access`,
        ]
          .filter(Boolean)
          .join(" ") || undefined
      }
      onClick={(event) => {
        event.currentTarget.focus({ preventScroll: true });
        onOpenDecision(firstRequest.item_id);
      }}
    >
      {decisionAction}
    </ReviewDecisionButton>
  );
  const qualifiers = (
    <div className="request-qualifiers">
      {requestCount > 1 && (
        <small id={`${descriptionId}-count`}>{requestCount} requests</small>
      )}
      {firstRequest && !canRecordDecision && (
        <small id={`${descriptionId}-access`}>
          Recording a choice is unavailable here.
        </small>
      )}
      {entry.goal.standing !== "declared" && (
        <small id={`${descriptionId}-standing`}>Proposed goal</small>
      )}
      {consequence && !(featured && consequence === visibleSupporting) && (
        <span hidden id={`${descriptionId}-effect`}>
          {consequence}
        </span>
      )}
    </div>
  );
  if (featured)
    return (
      <article className="home-brief-reading" aria-label={title}>
        {title !== reason && goalEntry}
        <h1 className="brief-request-title" id={descriptionId}>
          {title === reason ? goalEntry : reason}
        </h1>
        {qualifiers}
        {visibleSupporting && (
          <p
            className="brief-supporting-fact"
            id={
              consequence === visibleSupporting
                ? `${descriptionId}-effect`
                : undefined
            }
          >
            {visibleSupporting}
          </p>
        )}
        <div className="brief-evidence-actions">
          {review}
          {onOpenEvidence &&
            sources.map((id, index) => (
              <button
                key={id}
                type="button"
                className="brief-original"
                onClick={() =>
                  onOpenEvidence(id, {
                    claim: involvement,
                    title:
                      gap?.answer?.segments
                        .flatMap((segment) => segment.citations)
                        .find((c) => c.evidence_id === id)?.document_title ??
                      undefined,
                  })
                }
              >
                <RequestIcon kind="source" />
                {sources.length === 1
                  ? "Read original update"
                  : `Read source ${index + 1}`}
              </button>
            ))}
        </div>
      </article>
    );
  return (
    <article
      className="goal-request-row"
      aria-label={title}
      data-separate-actions={Boolean(review) || undefined}
    >
      <div className="request-row-copy">
        {goalEntry}
        {reason !== title && <p id={descriptionId}>{reason}</p>}
        {qualifiers}
      </div>
      {review}
    </article>
  );
}

import { useState } from "react";
import type { HomeAgendaEntry } from "./homeAttention";
import type { GapRead, GoalSummary } from "../model";
import { GoalInterventionDetails } from "./GoalInterventionDetails";
import { goalTitle } from "./goalPresentation";
import { useGoalReplyReader } from "./GoalDrafts";
import { replyRequestKey } from "./goalReplies";

export function HomeGoalCard({
  entry,
  onOpenDecision,
  assessmentBeforeDecision = false,
  overviewGap,
  supportedGoals = [],
  onOpenGoal,
  onOpenSource,
  onFollowUp,
}: {
  entry: HomeAgendaEntry;
  onOpenDecision: (id: string) => void;
  assessmentBeforeDecision?: boolean;
  overviewGap?: GapRead;
  supportedGoals?: GoalSummary[];
  onOpenGoal: (id: string) => void;
  onOpenSource: (id: string) => void;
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
  const [expanded, setExpanded] = useState<string>();
  const title = goalTitle(entry.goal, gap);
  const inputSaved =
    !entry.requests.length &&
    Boolean(item?.interventions.length) &&
    item!.interventions.every(
      (i) =>
        replies(
          entry.goal,
          gap,
          replyRequestKey(i.conditionId, i.interventionIndex),
        ).complete,
    );
  const confirmed = (gap?.conditions ?? []).filter(
    (check) => check.status === "satisfied",
  ).length;
  const blocked = (gap?.conditions ?? []).filter(
    (check) => check.status === "blocked",
  ).length;
  const unknown = (gap?.conditions ?? []).filter(
    (check) => check.status === "unknown",
  ).length;
  const firstRequest = entry.requests[0];
  // This is presentation ordering, not authority or semantic deduplication.
  // Every distinct request remains available in the related-items disclosure.
  const orderedInterventions = (item?.checks ?? []).flatMap((check) =>
    item!.interventions.filter((i) => i.conditionId === check.condition_id),
  );
  const primaryIntervention = firstRequest
    ? undefined
    : orderedInterventions[0];
  const otherRequests = firstRequest ? entry.requests.slice(1) : entry.requests;
  const otherChecks = (item?.checks ?? []).filter(
    (check) =>
      check.condition_id !== primaryIntervention?.conditionId ||
      item!.interventions.filter((i) => i.conditionId === check.condition_id)
        .length > 1,
  );
  const hasOtherNext = Boolean(
    firstRequest && item?.next && !assessmentBeforeDecision,
  );
  const otherItemCount =
    otherRequests.length +
    otherChecks.reduce(
      (count, check) =>
        count +
        Math.max(
          1,
          item!.interventions.filter(
            (i) =>
              i.conditionId === check.condition_id && i !== primaryIntervention,
          ).length,
        ),
      0,
    ) +
    Number(hasOtherNext);
  const hasOtherItems = otherItemCount > 0;
  const reviewRequest = (request: HomeAgendaEntry["requests"][number]) => (
    <div className="home-goal-request" key={request.item_id}>
      <strong className="home-request-title">{request.title}</strong>
      <p>{request.why}</p>
      <button
        className="home-request-action"
        aria-label={`Review decision: ${request.title}`}
        onClick={() => onOpenDecision(request.item_id)}
      >
        Review decision <span aria-hidden="true">→</span>
      </button>
    </div>
  );
  return (
    <article className="home-action-card" aria-label={title}>
      <div className="home-goal-overview">
        <div className="home-action-type">
          <span
            data-kind={
              inputSaved
                ? "recorded"
                : firstRequest
                  ? "decision"
                  : assessmentBeforeDecision
                    ? "recorded"
                    : item?.kind
            }
          >
            {inputSaved
              ? "Reply saved"
              : firstRequest
                ? "Decision needed"
                : assessmentBeforeDecision
                  ? "Decision recorded"
                  : item?.kind === "blocked"
                    ? "Blocked"
                    : item?.kind === "verification"
                      ? "Needs confirmation"
                      : item?.kind === "next"
                        ? "Next step"
                        : "Work remaining"}
          </span>
          {item?.priority && (
            <span>Saved priority · {item.priority.priority}</span>
          )}
        </div>
        <h3>
          <button
            onClick={() => onOpenGoal(entry.goal.goal_id)}
            aria-label={`Open ${title}`}
          >
            <span>{title}</span>
            <small>View goal →</small>
          </button>
        </h3>
        {gap && (
          <p className="home-card-progress">
            {confirmed} of {gap.conditions.length} checks met
            {assessmentBeforeDecision ? " · before your decision" : ""}
            {!assessmentBeforeDecision && blocked > 0
              ? ` · ${blocked} blocked`
              : !assessmentBeforeDecision && unknown > 0
                ? ` · ${unknown} unconfirmed`
                : ""}
          </p>
        )}
        {entry.goal.standing !== "declared" && (
          <small>Inferred goal · not an adopted commitment</small>
        )}
        {supportedGoals.length > 0 && (
          <details className="home-supported-goals">
            <summary>
              Supports {supportedGoals.length}{" "}
              {supportedGoals.length === 1 ? "other goal" : "other goals"}
            </summary>
            <p>
              Recorded connections. Each goal keeps its own requests and checks.
            </p>
            {supportedGoals.map((goal) => (
              <button
                key={goal.goal_id}
                onClick={() => onOpenGoal(goal.goal_id)}
                aria-label={`Open supported goal ${goalTitle(goal)}`}
              >
                {goalTitle(goal)} <span aria-hidden="true">→</span>
              </button>
            ))}
          </details>
        )}
      </div>
      <div className="home-goal-involvement">
        <div className="home-primary-step">
          {firstRequest ? (
            reviewRequest(firstRequest)
          ) : primaryIntervention ? (
            <GoalInterventionDetails
              compact
              intervention={primaryIntervention}
              replySaved={
                replies(
                  entry.goal,
                  gap,
                  replyRequestKey(
                    primaryIntervention.conditionId,
                    primaryIntervention.interventionIndex,
                  ),
                ).complete
              }
              onOpenSource={onOpenSource}
              onPrepare={() =>
                onFollowUp(
                  primaryIntervention.conditionId,
                  primaryIntervention.interventionIndex,
                )
              }
            />
          ) : item?.next && !assessmentBeforeDecision ? (
            <div className="home-action-next">
              <p>{item.next.text}</p>
              {!item.next.personal && (
                <small>
                  A saved suggestion; its owner is not established here.
                </small>
              )}
              <button
                className="home-request-action"
                onClick={() => onOpenGoal(entry.goal.goal_id)}
              >
                Review next move <span aria-hidden="true">→</span>
              </button>
            </div>
          ) : (
            <>
              <p className="home-action-position">{item?.relationship}</p>
              <button
                className="home-request-action"
                onClick={() => onOpenGoal(entry.goal.goal_id)}
              >
                Review goal <span aria-hidden="true">→</span>
              </button>
            </>
          )}
        </div>
        {hasOtherItems && (
          <details className="home-related-items">
            <summary>Other requests & checks · {otherItemCount}</summary>
            {otherRequests.map(reviewRequest)}
            {hasOtherNext && item?.next && (
              <div className="home-action-next">
                <strong>Saved next move</strong>
                <p>{item.next.text}</p>
                {!item.next.personal && (
                  <small>
                    A saved suggestion; its owner is not established here.
                  </small>
                )}
                <button
                  className="home-request-action"
                  onClick={() => onOpenGoal(entry.goal.goal_id)}
                >
                  Review next move <span aria-hidden="true">→</span>
                </button>
              </div>
            )}
            <ul className="home-check-list" aria-label={`Checks for ${title}`}>
              {otherChecks.map((check) => {
                const open = expanded === check.condition_id;
                const interventions = item!.interventions.filter(
                  (i) =>
                    i.conditionId === check.condition_id &&
                    i !== primaryIntervention,
                );
                return (
                  <li key={check.condition_id} data-status={check.status}>
                    {interventions.length === 0 && (
                      <div className="home-check-row">
                        <button
                          className="home-check-toggle"
                          aria-expanded={open}
                          aria-controls={`home-check-${check.condition_id}`}
                          aria-label={`Details for ${check.label}`}
                          onClick={() =>
                            setExpanded(open ? undefined : check.condition_id)
                          }
                        >
                          <span aria-hidden="true">{open ? "−" : "+"}</span>
                          <span>
                            <strong>{check.label}</strong>
                            <small>
                              {check.status === "blocked"
                                ? "Blocked"
                                : check.status === "unknown"
                                  ? "Unconfirmed"
                                  : "Work remaining"}
                            </small>
                          </span>
                        </button>
                      </div>
                    )}
                    {interventions.map((intervention) => (
                      <GoalInterventionDetails
                        compact
                        key={intervention.interventionIndex}
                        intervention={intervention}
                        replySaved={
                          replies(
                            entry.goal,
                            gap,
                            replyRequestKey(
                              check.condition_id,
                              intervention.interventionIndex,
                            ),
                          ).complete
                        }
                        onOpenSource={onOpenSource}
                        onPrepare={() =>
                          onFollowUp(
                            check.condition_id,
                            intervention.interventionIndex,
                          )
                        }
                      />
                    ))}
                    {open && (
                      <div
                        className="home-check-context"
                        id={`home-check-${check.condition_id}`}
                      >
                        <p>{check.summary}</p>
                        {check.status === "unknown" && (
                          <small>
                            Missing confirmation does not establish a blocker.
                          </small>
                        )}
                        <div>
                          {[...new Set(check.evidence_ids)].map((id, index) => (
                            <button key={id} onClick={() => onOpenSource(id)}>
                              Read source
                              {check.evidence_ids.length > 1
                                ? ` ${index + 1}`
                                : ""}{" "}
                              ↗
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </details>
        )}
      </div>
    </article>
  );
}

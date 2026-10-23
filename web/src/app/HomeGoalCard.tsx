import { useEffect, useRef, useState } from "react";
import type { HomeAgendaEntry } from "./homeAttention";
import type { GapRead } from "../model";
import { GoalInterventionDetails } from "./GoalInterventionDetails";
import { goalTitle } from "./goalPresentation";
import { useGoalReplyReader } from "./GoalDrafts";
import { replyRequestKey } from "./goalReplies";

export function HomeGoalCard({
  entry,
  onOpenDecision,
  assessmentBeforeDecision = false,
  overviewGap,
  onOpenGoal,
  onOpenSource,
  onFollowUp,
}: {
  entry: HomeAgendaEntry;
  onOpenDecision: (id: string) => void;
  assessmentBeforeDecision?: boolean;
  overviewGap?: GapRead;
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
  const [visible, setVisible] = useState(2);
  const [expanded, setExpanded] = useState<string>();
  const listRef = useRef<HTMLUListElement>(null);
  const expandedFrom = useRef<number | undefined>(undefined);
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
  useEffect(() => {
    if (expandedFrom.current === undefined) return;
    listRef.current
      ?.querySelectorAll<HTMLButtonElement>(".home-check-toggle")
      [expandedFrom.current]?.focus();
    expandedFrom.current = undefined;
  }, [visible]);
  return (
    <article className="home-action-card" aria-label={title}>
      <div className="home-goal-overview">
        <div className="home-action-type">
          <span
            data-kind={
              inputSaved
                ? "recorded"
                : entry.requests.length
                  ? "decision"
                  : assessmentBeforeDecision
                    ? "recorded"
                    : item?.kind
            }
          >
            {inputSaved
              ? "Reply saved"
              : entry.requests.length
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
      </div>
      <div className="home-goal-involvement">
        {entry.requests.map((request) => (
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
        ))}
        {item?.scope === "company" && (
          <p className="home-action-position">{item.relationship}</p>
        )}
        {item?.scope === "personal" && item.checks.length > 0 && (
          <>
            <ul
              className="home-check-list"
              aria-label={`Checks for ${title}`}
              ref={listRef}
            >
              {item.checks.slice(0, visible).map((check) => {
                const open = expanded === check.condition_id;
                const interventions = item.interventions.filter(
                  (i) => i.conditionId === check.condition_id,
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
            {item.checks.length > visible && (
              <button
                className="home-check-more"
                onClick={() => {
                  expandedFrom.current = visible;
                  setVisible(item.checks.length);
                }}
              >
                Show {item.checks.length - visible} more checks
              </button>
            )}
          </>
        )}
        {item?.next && !assessmentBeforeDecision && (
          <div className="home-action-next">
            <strong>
              {item.next.personal ? "Suggested for you" : "Saved next move"}
            </strong>
            <p>{item.next.text}</p>
            {!item.next.personal && (
              <small>
                A suggestion for this goal; who takes it forward is not
                established here.
              </small>
            )}
            <div className="home-action-buttons">
              <button onClick={() => onOpenGoal(entry.goal.goal_id)}>
                Review next move →
              </button>
            </div>
          </div>
        )}
      </div>
    </article>
  );
}

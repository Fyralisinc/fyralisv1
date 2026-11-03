import { useEffect, useRef, useState } from "react";
import type { GoalSummary, WaitingItem } from "../model";
import { goalTitle } from "./goalPresentation";

/** Independent requests remain actionable even when goal context is unavailable. */
export function DecisionRequests({
  items,
  loading = false,
  failed = false,
  onRetry,
  onOpen,
  goals = [],
  onOpenGoal,
  showHeading = true,
}: {
  items: WaitingItem[];
  loading?: boolean;
  failed?: boolean;
  onRetry?: () => void;
  onOpen: (id: string) => void;
  goals?: GoalSummary[];
  onOpenGoal?: (id: string) => void;
  showHeading?: boolean;
}) {
  const [visible, setVisible] = useState(3);
  const RequestHeading = showHeading ? "h3" : "h2";
  const regionRef = useRef<HTMLElement>(null);
  const retryRequested = useRef(false);
  const expandedFrom = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!retryRequested.current || failed || loading) return;
    retryRequested.current = false;
    if (document.activeElement === document.body)
      regionRef.current?.focus({ preventScroll: true });
  }, [failed, loading]);
  useEffect(() => {
    if (expandedFrom.current === undefined) return;
    regionRef.current
      ?.querySelectorAll<HTMLButtonElement>("[data-request-review]")
      [expandedFrom.current]?.focus();
    expandedFrom.current = undefined;
  }, [visible]);
  return (
    <section
      className="decision-requests"
      aria-label="Decisions requested from you"
      ref={regionRef}
      tabIndex={-1}
    >
      {failed ? (
        <p role="alert">
          Decision requests couldn’t be loaded.{" "}
          {onRetry && (
            <button
              onClick={() => {
                retryRequested.current = true;
                onRetry();
              }}
            >
              Try again
            </button>
          )}
        </p>
      ) : loading ? (
        <p role="status">Reading recorded decision requests…</p>
      ) : items.length ? (
        <>
          {showHeading && (
            <h2>
              Needs your decision <span>{items.length}</span>
            </h2>
          )}
          <div className="decision-request-list">
            {items.slice(0, visible).map((item) => (
              <article key={item.item_id}>
                <div>
                  <RequestHeading className="decision-request-title">
                    {item.title}
                  </RequestHeading>
                  <p>{item.why}</p>
                  {item.required_input &&
                    item.required_input !==
                      "Choose a path after reviewing the constraints." && (
                      <p className="decision-required">
                        <strong>Your input:</strong> {item.required_input}
                      </p>
                    )}
                  <div className="decision-request-goals">
                    {goals
                      .filter((goal) =>
                        item.blocking_goal_ids.includes(goal.goal_id),
                      )
                      .map((goal) =>
                        onOpenGoal ? (
                          <button
                            key={goal.goal_id}
                            onClick={() => onOpenGoal(goal.goal_id)}
                            aria-label={`Open linked goal ${goalTitle(goal)}`}
                          >
                            Waiting on this · {goalTitle(goal)} ↗
                          </button>
                        ) : (
                          <span key={goal.goal_id}>
                            Waiting on this · {goalTitle(goal)}
                          </span>
                        ),
                      )}
                  </div>
                </div>
                <button
                  data-request-review
                  onClick={() => onOpen(item.item_id)}
                >
                  Review {item.type} →
                </button>
              </article>
            ))}
          </div>
          {items.length > visible && (
            <button
              onClick={() => {
                expandedFrom.current = visible;
                setVisible((count) => count + 3);
              }}
            >
              Show more requests ({items.length - visible})
            </button>
          )}
        </>
      ) : (
        <p>No decisions are recorded as waiting on you.</p>
      )}
    </section>
  );
}

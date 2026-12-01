import { useEffect, useId, useRef, useState } from "react";
import { decisionTitle } from "./ExactDecisionReview";
import { ForwardIcon } from "./GoalVisuals";
import type { WaitingItem } from "../model";

/** Independent requests remain actionable even when goal context is unavailable. */
export function DecisionRequests({
  items,
  loading = false,
  failed = false,
  canRecordDecision = true,
  onRetry,
  onOpen,
}: {
  items: WaitingItem[];
  loading?: boolean;
  failed?: boolean;
  canRecordDecision?: boolean;
  onRetry?: () => void;
  onOpen: (id: string) => void;
}) {
  const [visible, setVisible] = useState(3);
  const accessId = useId();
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
          <h2>
            Other requests <span>{items.length}</span>
          </h2>
          {!canRecordDecision && (
            <p className="home-coverage" id={accessId}>
              Recording a choice is unavailable here.
            </p>
          )}
          <div className="decision-request-list">
            {items.slice(0, visible).map((item) => (
              <article key={item.item_id}>
                <button
                  className="home-unlinked-request"
                  data-request-review
                  aria-label={`${canRecordDecision ? "Open" : "View"} ${item.type}: ${decisionTitle(item.title)}`}
                  aria-describedby={canRecordDecision ? undefined : accessId}
                  onClick={(event) => {
                    event.currentTarget.focus({ preventScroll: true });
                    onOpen(item.item_id);
                  }}
                >
                  <span>
                    <strong>{decisionTitle(item.title)}</strong>
                    <small>
                      {item.blocking_goal_ids.length
                        ? "Related goal unavailable"
                        : "Not linked to a goal"}
                    </small>
                  </span>
                  <ForwardIcon />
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

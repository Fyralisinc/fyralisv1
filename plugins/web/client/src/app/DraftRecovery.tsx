import { useRef, useState } from "react";
import { ProductIcon } from "./ProductIcon";
import type { DraftRecovery as Recovery } from "./goalReplies";
import { useDraftRecovery } from "./GoalDrafts";
import { useDialogFocus } from "./useDialogFocus";
import "../design/draft-recovery.css";

export function DraftRecovery({
  onClose,
  onOpenGoal,
  onResumeGoal,
  onResumeConversation,
  onResumeAssignment,
  onResumeWork,
  onResumeWorkHub,
  onResumeRequest,
  onResumeWorkflow,
  onResumeFollowUp,
}: {
  onClose: () => void;
  onOpenGoal: (id: string) => void;
  onResumeGoal?: (id?: string) => void;
  onResumeConversation?: (draft: Recovery) => void;
  onResumeAssignment?: () => void;
  onResumeWork?: (workId: string) => void;
  onResumeWorkHub?: () => void;
  onResumeRequest?: () => void;
  onResumeWorkflow?: (draft: Recovery) => void;
  onResumeFollowUp?: (draft: Recovery) => void;
}) {
  const drafts = useDraftRecovery();
  const ref = useRef<HTMLElement>(null);
  const [discarding, setDiscarding] = useState<string>();
  const [message, setMessage] = useState("");
  useDialogFocus(ref, true, onClose);
  return (
    <div className="draft-recovery-backdrop">
      <section
        className="draft-recovery"
        role="dialog"
        aria-modal="true"
        aria-label="Unsent writing"
        ref={ref}
        tabIndex={-1}
      >
        <header role="presentation">
          <div>
            <h2>Your unsent writing</h2>
            <p>
              Kept in this session, even if the original request has changed.
              Review the current work before reusing it.
            </p>
          </div>
          <button aria-label="Close unsent writing" onClick={onClose}>
            <ProductIcon name="close" />
          </button>
        </header>
        <p role="status">{message}</p>
        {!drafts.entries.length && (
          <p>All drafts have been copied or discarded. You can leave safely.</p>
        )}
        {drafts.entries.map(([key, entry]) => {
          const draft = entry.recovery!;
          return (
            <article key={key}>
              <h3>{draft.title}</h3>
              <details className="draft-exact-text">
                <summary>
                  {draft.content.length > 140
                    ? draft.content.slice(0, 140) + "…"
                    : draft.content}
                </summary>
                <textarea
                  aria-label={`Saved writing: ${draft.title}`}
                  value={draft.content}
                  readOnly
                />
              </details>
              <div className="draft-recovery-actions">
                <button
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(draft.content);
                      drafts.copied(key, draft.content);
                      setMessage("Draft copied. Nothing was sent.");
                    } catch {
                      setMessage(
                        "Could not copy. Your writing is still here; select it to copy manually or try again.",
                      );
                    }
                  }}
                >
                  Copy draft
                </button>
                {(draft.resume === "ask" ||
                  draft.resume === "goal-conversation") &&
                  onResumeConversation && (
                    <button
                      className="primary"
                      onClick={() => {
                        drafts.openConversation(draft);
                        onClose();
                        onResumeConversation(draft);
                      }}
                    >
                      Resume conversation
                    </button>
                  )}
                {draft.resume === "assignment" && onResumeAssignment && (
                  <button
                    className="primary"
                    onClick={() => {
                      onClose();
                      onResumeAssignment();
                    }}
                  >
                    Resume assignment
                  </button>
                )}
                {(draft.resume === "goal-edit" ||
                  draft.resume === "goal-create") &&
                  onResumeGoal && (
                    <button
                      onClick={() => {
                        onClose();
                        onResumeGoal(draft.goalId);
                      }}
                    >
                      Resume goal draft
                    </button>
                  )}
                {draft.resume === "follow-up" &&
                  draft.goalId &&
                  onResumeFollowUp && (
                    <button
                      className="primary"
                      onClick={() => {
                        onClose();
                        onResumeFollowUp(draft);
                      }}
                    >
                      Resume follow-up
                    </button>
                  )}
                {draft.resume === "work-hub" && onResumeWorkHub && (
                  <button
                    className="primary"
                    onClick={() => {
                      onClose();
                      onResumeWorkHub();
                    }}
                  >
                    Resume Work writing
                  </button>
                )}
                {draft.resume === "request" && onResumeRequest && (
                  <button
                    className="primary"
                    onClick={() => {
                      onClose();
                      onResumeRequest();
                    }}
                  >
                    Resume delivery request
                  </button>
                )}
                {draft.resume === "work" && draft.workId && onResumeWork && (
                  <button
                    className="primary"
                    onClick={() => {
                      onClose();
                      onResumeWork(draft.workId!);
                    }}
                  >
                    Resume work reply
                  </button>
                )}
                {draft.resume === "workflow" &&
                  draft.conversationId &&
                  onResumeWorkflow && (
                    <button
                      className="primary"
                      onClick={() => {
                        onClose();
                        onResumeWorkflow(draft);
                      }}
                    >
                      Resume method correction
                    </button>
                  )}
                {draft.goalId && (
                  <button
                    onClick={() => {
                      onClose();
                      onOpenGoal(draft.goalId!);
                    }}
                  >
                    View current goal
                  </button>
                )}
                <button onClick={() => setDiscarding(key)}>
                  Discard draft
                </button>
              </div>
              {discarding === key && (
                <div className="draft-discard-confirmation">
                  <p>
                    Discard this unsent writing? Saved company records stay
                    unchanged.
                  </p>
                  <button onClick={() => setDiscarding(undefined)}>
                    Keep draft
                  </button>
                  <button
                    onClick={async () => {
                      try {
                        await drafts.discard(key);
                        setDiscarding(undefined);
                        setMessage("Draft discarded.");
                      } catch {
                        setMessage(
                          "Couldn’t discard the saved draft. Your writing is still here; try again.",
                        );
                      }
                    }}
                  >
                    Confirm discard
                  </button>
                </div>
              )}
            </article>
          );
        })}
        <button className="draft-recovery-done" onClick={onClose}>
          Done
        </button>
      </section>
    </div>
  );
}

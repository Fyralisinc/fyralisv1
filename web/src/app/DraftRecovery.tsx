import { useRef, useState } from "react";
import { useDraftRecovery } from "./GoalDrafts";
import { useDialogFocus } from "./useDialogFocus";
import "../design/draft-recovery.css";

export function DraftRecovery({
  onClose,
  onOpenGoal,
  onResumeGoal,
}: {
  onClose: () => void;
  onOpenGoal: (id: string) => void;
  onResumeGoal?: (id?: string) => void;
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
        <header>
          <div>
            <h2>Your unsent writing</h2>
            <p>
              Kept in this session, even if the original request has changed.
              Review the current goal before reusing it.
            </p>
          </div>
          <button aria-label="Close unsent writing" onClick={onClose}>
            ×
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
              <textarea
                aria-label={`Saved writing: ${draft.title}`}
                value={draft.content}
                readOnly
              />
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
                {draft.resume && onResumeGoal && (
                  <button
                    onClick={() => {
                      onClose();
                      onResumeGoal(draft.goalId);
                    }}
                  >
                    Resume goal draft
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
                    onClick={() => {
                      drafts.discard(key);
                      setDiscarding(undefined);
                      setMessage("Draft discarded.");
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

import { useEffect, useRef } from "react";
import { ApiError } from "../api/client";
import type { GapRead, GoalSummary } from "../model";
import { useGoalDraft, useDraftRecovery } from "./GoalDrafts";
import { useGoalFeedback } from "./useProductData";
import type { SourceContext } from "./SourceReading";

// Keep the original command kind for exact replay of existing writing.
// New reports use the native update default; their text supplies the meaning.
type Kind = "update" | "correction";
type Writing = {
  open: boolean;
  text: string;
  kind: Kind;
  commandId: string;
  version: string;
  context: string;
  pending?: boolean;
  failure?: number;
  saved?: {
    evidenceId: string;
    text: string;
    kind: Kind;
    assessmentId?: string | null;
  };
};
export function RequirementUpdate({
  goal,
  assessmentId,
  condition,
  allowed,
  primary,
  onOpenEvidence,
  onReview,
  draftKey,
  orphaned = false,
}: {
  goal: GoalSummary;
  assessmentId?: string | null;
  condition: GapRead["conditions"][number];
  allowed: boolean;
  primary: boolean;
  onOpenEvidence: (id: string, context?: SourceContext) => void;
  onReview: () => void;
  draftKey?: string;
  orphaned?: boolean;
}) {
  const context = JSON.stringify({
    goal_id: goal.goal_id,
    goal_version_id: goal.version_id,
    assessment_id: assessmentId,
    ...(orphaned
      ? {}
      : { condition_id: condition.condition_id, requirement: condition.label }),
  });
  const [writing, setWriting] = useGoalDraft<Writing>(
    draftKey ?? `requirement-update:${goal.goal_id}:${condition.condition_id}`,
    {
      open: false,
      text: "",
      kind: "update",
      commandId: crypto.randomUUID(),
      version: goal.version_id,
      context,
    },
    (value) =>
      Boolean(value.text.trim()) &&
      !(value.saved?.text === value.text && value.saved.kind === value.kind),
    (value) => ({
      title: `Requirement update · ${condition.label}`,
      goalId: goal.goal_id,
      conditionId: condition.condition_id,
      versionId: value.version,
      content: value.text,
    }),
  );
  const mutation = useGoalFeedback();
  const busy = Boolean(writing.pending || mutation.isPending);
  const input = useRef<HTMLTextAreaElement>(null),
    trigger = useRef<HTMLButtonElement>(null),
    form = useRef<HTMLFormElement>(null);
  const saved =
    writing.saved?.text === writing.text &&
    writing.saved?.kind === writing.kind;
  const conflict = writing.failure === 409;
  useEffect(() => {
    if (
      writing.open &&
      !input.current?.closest("[hidden],.workspace-hidden") &&
      !document.activeElement?.closest('.ask-conversation,[role="dialog"]')
    )
      input.current?.focus({ preventScroll: true });
  }, [writing.open]);
  const close = () => {
    setWriting((s) => ({ ...s, open: false }));
    requestAnimationFrame(() =>
      trigger.current?.focus({ preventScroll: true }),
    );
  };
  if (!allowed && !writing.text && !writing.open && !writing.saved) return null;
  const edit = (change: Partial<Writing>) => {
    mutation.reset();
    setWriting((s) => ({
      ...s,
      ...change,
      failure: undefined,
      commandId: crypto.randomUUID(),
      ...(!s.text ? { version: goal.version_id, context } : {}),
    }));
  };
  const submit = async () => {
    if (
      !allowed ||
      busy ||
      !writing.text.trim() ||
      writing.text.length > 20000 ||
      saved
    )
      return;
    const sent = writing;
    setWriting((s) => ({ ...s, pending: true, failure: undefined }));
    try {
      const result = await mutation.mutateAsync({
        kind: "feedback",
        feedbackKind: sent.kind,
        text: sent.text,
        commandId: sent.commandId,
        goalId: goal.goal_id,
        goalVersionId: sent.version,
        context: sent.context,
      });
      if (
        !result ||
        typeof result !== "object" ||
        !("evidence_id" in result) ||
        typeof result.evidence_id !== "string" ||
        !("status" in result) ||
        result.status !== "saved_for_processing"
      )
        throw new Error("The update receipt was not confirmed.");
      const evidenceId = result.evidence_id;
      const restoreFocus = Boolean(
        form.current &&
        !form.current.closest("[hidden],.workspace-hidden") &&
        (form.current.contains(document.activeElement) ||
          document.activeElement === document.body),
      );
      setWriting((s) =>
        s.commandId === sent.commandId
          ? {
              ...s,
              open: false,
              pending: false,
              failure: undefined,
              saved: {
                evidenceId,
                text: sent.text,
                kind: sent.kind,
                assessmentId,
              },
            }
          : s,
      );
      if (restoreFocus)
        requestAnimationFrame(() =>
          trigger.current?.focus({ preventScroll: true }),
        );
    } catch (error) {
      setWriting((s) =>
        s.commandId === sent.commandId
          ? {
              ...s,
              pending: false,
              failure: error instanceof ApiError ? error.status : 0,
            }
          : s,
      );
    }
  };
  return (
    <section
      className="requirement-update"
      aria-label={`Update ${condition.label}`}
    >
      {saved && writing.saved && (
        <div className="requirement-update-receipt" role="status">
          <strong>Update saved</strong>
          <p>{writing.text}</p>
          <small>
            {assessmentId === writing.saved.assessmentId
              ? "Saved to company context. Goal progress hasn’t been reassessed yet."
              : "Saved to company context. A newer assessment is available."}
          </small>
          <button
            type="button"
            onClick={() =>
              onOpenEvidence(writing.saved!.evidenceId, {
                title: "Your update",
                humanReport: true,
              })
            }
          >
            Read saved update
          </button>
        </div>
      )}
      <button
        ref={trigger}
        type="button"
        hidden={writing.open}
        className={primary && !saved ? "brief-primary" : "brief-secondary"}
        onClick={() => {
          mutation.reset();
          setWriting((s) => ({
            ...s,
            open: true,
            ...(!s.text ? { version: goal.version_id, context } : {}),
          }));
        }}
      >
        {saved
          ? "Edit your update"
          : orphaned
            ? "Continue your update"
            : "Update or correct this requirement"}
      </button>
      {writing.open && (
        <form
          ref={form}
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.stopPropagation();
              close();
            }
          }}
        >
          {orphaned && (
            <p className="requirement-recovery-note">
              The goal changed and this requirement is no longer in its current
              assessment. Review the goal, then save your writing as an update
              to the goal.
            </p>
          )}
          <label>
            Your update or correction
            <textarea
              ref={input}
              value={writing.text}
              disabled={busy}
              placeholder="Share what changed, or what should be corrected."
              onChange={(event) => edit({ text: event.target.value })}
            />
          </label>
          <p className="brief-scope-note">
            Saves to company context. Progress changes after reassessment.
          </p>
          {!allowed && (
            <p role="alert">
              Saving updates isn’t available with your current access. Your
              writing is kept here.
            </p>
          )}
          {writing.text.length > 20000 && (
            <p role="alert">
              Keep the update under 20,000 characters. Your full writing is
              still here.
            </p>
          )}
          {writing.failure !== undefined && (
            <p role="alert">
              {conflict
                ? "This goal changed. Your writing is kept. Review the latest requirement before saving."
                : "Your update couldn’t be saved. Your writing is kept; you can try again."}
              {conflict &&
                (writing.version === goal.version_id ? (
                  <button type="button" onClick={onReview}>
                    Reload latest goal
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      setWriting((s) => ({
                        ...s,
                        version: goal.version_id,
                        context: orphaned
                          ? JSON.stringify({
                              ...JSON.parse(context),
                              quoted_original_context: s.context,
                            })
                          : context,
                        commandId: crypto.randomUUID(),
                        failure: undefined,
                      }));
                      mutation.reset();
                      requestAnimationFrame(() =>
                        input.current?.focus({ preventScroll: true }),
                      );
                    }}
                  >
                    Use latest version
                  </button>
                ))}
            </p>
          )}
          <div className="requirement-update-actions">
            <button
              className="brief-primary"
              type="submit"
              disabled={
                !allowed ||
                busy ||
                !writing.text.trim() ||
                writing.text.length > 20000 ||
                saved ||
                conflict
              }
            >
              {busy ? "Saving…" : "Save update"}
            </button>
            <button type="button" onClick={close}>
              Close update
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

/** Keep unfinished writing reachable even when its original check disappears. */
export function RequirementRecovery({
  goal,
  conditions,
  allowed,
  onOpenEvidence,
  onReview,
}: {
  goal: GoalSummary;
  conditions: GapRead["conditions"];
  allowed: boolean;
  onOpenEvidence: (id: string, context?: SourceContext) => void;
  onReview: () => void;
}) {
  const { allEntries } = useDraftRecovery();
  const prefix = `requirement-update:${goal.goal_id}:`;
  const current = new Set(
    conditions.map((condition) => condition.condition_id),
  );
  const orphaned = allEntries.filter(
    ([key, entry]) =>
      key.startsWith(prefix) &&
      !current.has(key.slice(prefix.length)) &&
      Boolean((entry.value as Writing)?.text),
  );
  if (!orphaned.length) return null;
  return (
    <section
      className="goal-unfinished-update"
      aria-label="Continue your update"
    >
      <h2>Your unfinished update</h2>
      {orphaned.map(([key, entry]) => (
        <RequirementUpdate
          key={key}
          draftKey={key}
          orphaned
          goal={goal}
          allowed={allowed}
          primary
          onOpenEvidence={onOpenEvidence}
          onReview={onReview}
          condition={{
            condition_id: key.slice(prefix.length),
            label:
              entry.recovery?.title.replace(/^Requirement update · /, "") ??
              "Earlier requirement",
            summary: "",
            status: "unknown",
            evidence_ids: [],
          }}
        />
      ))}
    </section>
  );
}

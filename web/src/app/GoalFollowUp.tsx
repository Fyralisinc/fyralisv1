import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { GapRead, GoalSummary } from "../model";
import { useGoalDraft, useWritingPersistence } from "./GoalDrafts";
import { briefDate, goalTitle, recordExcerpt } from "./goalPresentation";
import { useEvidence } from "./useProductData";
import { replyRequestKey } from "./goalReplies";
import { personalInterventions } from "./goalStructure";
import { FactualClarifications } from "./GoalFeedback";
import { useDialogFocus } from "./useDialogFocus";
import "../design/follow-up.css";
import { ProductIcon } from "./ProductIcon";
import { ReadingArrow } from "./ReadingArrow";

export interface FollowUpRequest {
  conditionId: string;
  interventionIndex?: number;
  resume?: boolean;
}

// Draft a question from saved evidence; never infer a recipient or send a message.
export function GoalFollowUp({
  goal,
  gap,
  personId,
  request,
  onOpenSource,
  onClose,
  onOpenGoal,
  onRefresh = () => {},
  suspended = false,
  onPrepareWork,
}: {
  goal: GoalSummary;
  gap: GapRead;
  personId?: string;
  request?: FollowUpRequest;
  onOpenSource?: (id: string) => void;
  onClose: () => void;
  onOpenGoal?: () => void;
  onRefresh?: () => void;
  suspended?: boolean;
  onPrepareWork?: (request: { outcome: string; context: string }) => void;
}) {
  const panelRef = useRef<HTMLElement>(null);
  const messageRef = useRef<HTMLTextAreaElement>(null);
  const originalOpener = useRef(document.activeElement as HTMLElement | null);
  const closeReview = () => {
    onClose();
    requestAnimationFrame(() => {
      const opener = originalOpener.current;
      if (
        document.activeElement === document.body &&
        opener?.isConnected &&
        !opener.closest("[hidden], [inert], .workspace-hidden")
      )
        opener.focus({ preventScroll: true });
    });
  };
  useDialogFocus(panelRef, !suspended, closeReview);
  const [draft, setDraft] = useGoalDraft(
    `follow-up:${personId ?? "company"}:${goal.goal_id}:${goal.version_id}:${gap.assessment_id}`,
    {
      conditionId: "",
      interventionIndex: undefined as number | undefined,
      recipient: "",
      copiedRecipient: "",
      materialRequest: false,
      edits: {} as Record<string, string>,
      copies: {} as Record<string, string>,
    },
    (value) =>
      (Boolean(value.recipient.trim()) &&
        value.recipient !== value.copiedRecipient) ||
      Object.entries(value.edits).some(
        ([key, text]) => Boolean(text.trim()) && value.copies[key] !== text,
      ),
    (value) => ({
      title: `Message · ${goalTitle(goal, gap)}`,
      resume: "follow-up" as const,
      versionId: goal.version_id,
      assessmentId: gap.assessment_id ?? undefined,
      conditionId: value.conditionId || request?.conditionId,
      interventionIndex: value.interventionIndex,
      goalId: goal.goal_id,
      content: [
        value.recipient.trim() ? `Recipient: ${value.recipient}` : "",
        ...Object.values(value.edits),
      ]
        .filter(Boolean)
        .join("\n\n"),
    }),
  );
  const persistence = useWritingPersistence(
    `follow-up:${personId ?? "company"}:${goal.goal_id}:${goal.version_id}:${gap.assessment_id}`,
  );
  const { conditionId, interventionIndex, recipient, edits, copies } = draft;
  const [failed, setFailed] = useState(false);
  const draftingCheck = Boolean(
    request && request.interventionIndex === undefined,
  );
  const [draftOpen, setDraftOpen] = useState(
    () =>
      draftingCheck ||
      Boolean(draft.recipient.trim()) ||
      Object.values(draft.edits).some((text) => text.trim()),
  );
  useEffect(() => {
    if (
      !suspended &&
      draftOpen &&
      (draft.materialRequest || draftingCheck || request?.resume)
    )
      messageRef.current?.focus();
  }, [
    draftOpen,
    draft.materialRequest,
    draftingCheck,
    suspended,
    request?.resume,
  ]);
  const conditions = gap.conditions.filter(
    (item) => item.status !== "satisfied",
  );
  const condition =
    conditions.find((item) => item.condition_id === conditionId) ??
    conditions[0];
  const interventions = personalInterventions(goal, gap, personId);
  const intervention = interventions.find(
    (item) =>
      item.conditionId === condition?.condition_id &&
      item.interventionIndex === interventionIndex,
  );
  const draftKey = `${condition?.condition_id}:${intervention?.interventionIndex ?? "check"}:${personId ?? "company"}`;
  useEffect(() => {
    if (!request) return;
    setDraft((current) => ({
      ...current,
      conditionId: request.conditionId,
      interventionIndex: request.interventionIndex,
    }));
    setFailed(false);
  }, [request]);
  if (!condition) return null;
  const text =
    edits[draftKey] ??
    [
      recipient.trim() ? `Hi ${recipient.trim()},` : undefined,
      intervention
        ? `Could you help with this next step?\n\n${intervention.action}`
        : `Quick check on “${goalTitle(goal, gap)}”: what’s the latest on ${condition.label}?`,
      intervention
        ? `For “${goalTitle(goal, gap)}”. ${intervention.intended_effect}`
        : "What’s the next step, and is there anything I can help unblock?",
    ]
      .filter(Boolean)
      .join("\n\n");
  const copied = copies[draftKey] === text;
  const materialText = () =>
    [
      recipient.trim() ? `Hi ${recipient.trim()},` : undefined,
      "Could you help with this next step?",
      `“${intervention?.action ?? condition.label}”`,
      `This is for “${goalTitle(goal, gap)}”.`,
    ]
      .filter(Boolean)
      .join("\n\n");
  const directQuestion =
    intervention?.kind === "confirm" &&
    gap.inquiry_admission?.status === "admitted" &&
    gap.inquiry_admission.questions.length > 0;
  const heading = directQuestion
    ? "Record confirmation"
    : intervention?.kind === "confirm"
      ? "Review confirmation"
      : intervention
        ? "Review details"
        : "Draft follow-up";
  const factualReply = onOpenSource ? (
    <FactualClarifications
      goal={goal}
      gap={gap}
      onRefresh={onRefresh}
      onOpenEvidence={onOpenSource}
      focused={directQuestion}
      requestKey={
        directQuestion && intervention
          ? replyRequestKey(
              intervention.conditionId,
              intervention.interventionIndex,
            )
          : undefined
      }
    />
  ) : null;
  const sourceContext = (
    <section className="follow-up-material" aria-label="Context for this step">
      <h3>
        {draftingCheck
          ? `Saved context${gap.assessed_at ? ` · ${briefDate(gap.assessed_at)}` : ""}`
          : directQuestion
            ? "Why you’re being asked"
            : "Source context"}
      </h3>
      {directQuestion && intervention && <p>{intervention.reason}</p>}
      {onOpenSource &&
        [...new Set(intervention?.evidence_ids ?? condition.evidence_ids)].map(
          (id, index) => (
            <RequestSource
              key={id}
              evidenceId={id}
              index={index}
              inline={!draftingCheck && !directQuestion && index === 0}
              onOpen={onOpenSource}
            />
          ),
        )}
      <details className="follow-up-context">
        <summary>More context</summary>
        <p>{condition.summary}</p>
        {intervention && <p>{intervention.intended_effect}</p>}
      </details>
    </section>
  );
  return createPortal(
    <div className="follow-up-backdrop" hidden={suspended} inert={suspended}>
      <section
        className="follow-up-dialog"
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={heading}
        tabIndex={-1}
      >
        <header role="presentation">
          <div>
            <small>{goalTitle(goal, gap)}</small>
            <h2>{heading}</h2>
          </div>
          <button aria-label="Close follow-up" onClick={closeReview}>
            <ProductIcon name="close" />
          </button>
        </header>
        <div className="brief-follow-up">
          {intervention && !directQuestion && (
            <div className="follow-up-task">
              <strong>{intervention.action}</strong>
              <p>{intervention.reason}</p>
            </div>
          )}
          {directQuestion && factualReply}
          {intervention?.kind === "act" && (
            <div className="follow-up-material-recovery">
              <p>
                Prepare a message for the person you want to involve. Review it
                before sharing.
              </p>
              <button
                className="brief-primary"
                onClick={() => {
                  setDraft((current) => ({
                    ...current,
                    materialRequest: true,
                    edits: {
                      ...current.edits,
                      [draftKey]: current.edits[draftKey] ?? materialText(),
                    },
                  }));
                  setDraftOpen(true);
                }}
              >
                Prepare follow-up
              </button>
              {onPrepareWork && (
                <button
                  onClick={() => {
                    closeReview();
                    onPrepareWork({
                      outcome: intervention.action,
                      context: [
                        condition.summary,
                        intervention.intended_effect,
                      ].join("\n\n"),
                    });
                  }}
                >
                  Prepare work request
                </button>
              )}
            </div>
          )}
          {!draftingCheck && sourceContext}

          {!directQuestion && !draftingCheck && factualReply}
          <details
            open={draftOpen}
            onToggle={(event) => setDraftOpen(event.currentTarget.open)}
            className="follow-up-message"
          >
            <summary>
              {edits[draftKey]?.trim()
                ? "Your message draft"
                : "Draft a message"}
            </summary>
            <p>Edit this request for the person you want to contact.</p>
            <label>
              Follow-up message
              <textarea
                ref={messageRef}
                aria-label="Follow-up message"
                rows={5}
                value={text}
                onChange={(event) => {
                  setDraft({
                    ...draft,
                    edits: { ...edits, [draftKey]: event.target.value },
                  });
                  setFailed(false);
                }}
              />
            </label>
            <div className="follow-up-details">
              {!draftingCheck && (
                <details className="follow-up-context">
                  <summary>
                    Saved context
                    {gap.assessed_at ? ` · ${briefDate(gap.assessed_at)}` : ""}
                  </summary>
                  {intervention && (
                    <p>
                      <strong>Why you:</strong> {intervention.reason}
                    </p>
                  )}
                  <p>{condition.summary}</p>
                  {intervention && <p>{intervention.priority_reason}</p>}
                  <small>
                    {intervention
                      ? "This is the saved basis for the suggested move."
                      : "This is the saved assessment. The message asks for the latest position."}
                  </small>
                </details>
              )}
              <details className="follow-up-options">
                <summary>Change check or add a name</summary>
                <label>
                  What to check
                  <select
                    aria-label="What to check"
                    value={condition?.condition_id}
                    onChange={(event) => {
                      setDraft({
                        ...draft,
                        conditionId: event.target.value,
                        interventionIndex: undefined,
                      });
                      setFailed(false);
                    }}
                  >
                    {conditions.map((item) => (
                      <option key={item.condition_id} value={item.condition_id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
                {interventions.filter(
                  (item) => item.conditionId === condition.condition_id,
                ).length > 0 && (
                  <label>
                    Message basis
                    <select
                      aria-label="Message basis"
                      value={interventionIndex ?? "check"}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          interventionIndex:
                            event.target.value === "check"
                              ? undefined
                              : Number(event.target.value),
                        })
                      }
                    >
                      <option value="check">
                        Ask for the latest on this check
                      </option>
                      {interventions
                        .filter(
                          (item) => item.conditionId === condition.condition_id,
                        )
                        .map((item) => (
                          <option
                            key={item.interventionIndex}
                            value={item.interventionIndex}
                          >
                            {item.action}
                          </option>
                        ))}
                    </select>
                  </label>
                )}
                <label>
                  Name (optional)
                  <input
                    aria-label="Who would you like to ask?"
                    value={recipient}
                    placeholder="Add a greeting, if helpful"
                    onChange={(event) => {
                      setDraft({ ...draft, recipient: event.target.value });
                      setFailed(false);
                    }}
                  />
                </label>
              </details>
            </div>
          </details>
          {draftingCheck && sourceContext}
          {onOpenGoal && (
            <button
              className="follow-up-goal"
              aria-label="Open goal context →"
              onClick={onOpenGoal}
            >
              Open goal context <ProductIcon name="forward" size={16} />
            </button>
          )}
        </div>
        <footer role="presentation">
          <div className="follow-up-actions">
            {draftOpen && (
              <button
                className="brief-primary"
                disabled={!text.trim()}
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(text);
                    setDraft((current) => ({
                      ...current,
                      copiedRecipient: current.recipient,
                      copies: { ...current.copies, [draftKey]: text },
                    }));
                    setFailed(false);
                  } catch {
                    setFailed(true);
                  }
                }}
              >
                {copied ? "Copied" : "Copy follow-up"}
              </button>
            )}
            <button onClick={closeReview}>Done</button>
          </div>
          <p role="status">
            {copied
              ? "Copied. Share it in your usual channel; delivery and replies aren’t tracked here."
              : failed
                ? "Copy did not work. Select the message and copy it manually."
                : draftOpen
                  ? persistence.saved
                    ? "Saved privately. You can return to this draft later. Nothing is sent."
                    : "Your writing is kept here. Nothing is sent."
                  : "Review the evidence or share what you know. Nothing is sent to anyone."}
          </p>
          {persistence.status?.state === "saving" && (
            <p role="status">Saving private draft…</p>
          )}
          {persistence.status?.state === "failed" && (
            <p role="alert">
              Your draft hasn’t saved yet. Keep this page open or copy it before
              leaving.{" "}
              <button onClick={() => persistence.retry()}>Retry save</button>
            </p>
          )}
          {persistence.status?.state === "conflict" && (
            <section
              className="follow-up-draft-conflict"
              aria-label="Review saved draft"
            >
              <p>
                Another tab saved a different draft. Your writing is still here.
              </p>
              <details>
                <summary>Read the other saved draft</summary>
                <p>
                  {persistence.status.other?.recovery?.content ??
                    "The saved draft was cleared."}
                </p>
              </details>
              <button onClick={() => persistence.retry(true)}>
                Replace saved draft with my writing
              </button>
            </section>
          )}
        </footer>
      </section>
    </div>,
    document.querySelector(".app-shell") ?? document.body,
  );
}

function RequestSource({
  evidenceId,
  index,
  inline,
  onOpen,
}: {
  evidenceId: string;
  index: number;
  inline: boolean;
  onOpen: (id: string) => void;
}) {
  const source = useEvidence(inline ? evidenceId : undefined);
  return (
    <div className="request-source">
      {inline && source.isLoading && (
        <p role="status">Reading the original update…</p>
      )}
      {inline && source.isError && (
        <p role="alert">
          The source couldn’t be read.{" "}
          <button onClick={() => void source.refetch()}>Retry source</button>
        </p>
      )}
      {inline && source.data && (
        <>
          <blockquote>{recordExcerpt(source.data.content, 1200)}</blockquote>
          <small>
            {briefDate(
              source.data.source_created_at ?? source.data.recorded_at,
            )}
          </small>
        </>
      )}
      <button
        aria-label={`Read original update ${index + 1} ↗`}
        onClick={() => onOpen(evidenceId)}
      >
        Read original update {index + 1} <ReadingArrow />
      </button>
    </div>
  );
}

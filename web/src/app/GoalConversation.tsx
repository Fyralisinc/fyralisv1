import { ProductIcon } from "./ProductIcon";
import { createPortal } from "react-dom";
import {
  useEffect,
  useLayoutEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ApiError,
  api,
  currentSessionVersion,
  pendingAskRequest,
} from "../api/client";
import type { AskResponse, GapRead, GoalSummary } from "../model";
import { ConversationReceipt } from "./ConversationReceipt";
import { CitedAnswer } from "./CitedAnswer";
import { conversationContext } from "./answerContext";
import { AnswerProgress } from "./AnswerProgress";
import { useGoalDraft } from "./GoalDrafts";
import { briefDate, goalTitle } from "./goalPresentation";
import { questionWithContext, type ReadingContext } from "./readingContext";
import { fixture, useAsk } from "./useProductData";
import { ForwardIcon } from "./GoalVisuals";
import "../design/goal-conversation.css";

export type GoalConversationDock = {
  host: HTMLElement | null;
  open: boolean;
  present: boolean;
  close: () => void;
};

type Turn = {
  id: string;
  question: string;
  answer?: AskResponse;
  error?: string;
  pending?: boolean;
  startedAt?: number;
};

const assessmentText = (text: string) => text.replace(/\s+/g, " ").trim();

export function GoalConversation({
  goal,
  gap,
  canAsk,
  selection,
  dock,
  onConversationChange,
  onOpenEvidence,
  onRefresh,
  onOpenWork,
  assessmentTools,
  goalRecord,
}: {
  goal: GoalSummary;
  gap?: GapRead;
  canAsk: boolean;
  selection?: { id: string; text: string };
  dock?: GoalConversationDock;
  onConversationChange?: (available: boolean) => void;
  onOpenEvidence: (id: string) => void;
  onRefresh: () => void;
  onOpenWork?: (id: string) => void;
  assessmentTools?: ReactNode;
  goalRecord?: ReactNode;
}) {
  const scope = `goal-reading:${goal.goal_id}:${goal.version_id}`;
  const id = useId();
  const [open, setOpen] = useGoalDraft(`${scope}:open`, false);
  const [assessmentOpen, setAssessmentOpen] = useGoalDraft(
    `${scope}:assessment-open`,
    false,
  );
  const [resumeWriting, setResumeWriting] = useGoalDraft(
    `${scope}:resume`,
    false,
  );
  useLayoutEffect(() => {
    if (dock?.open) {
      input.current?.focus();
      setResumeWriting(false);
    }
  }, [dock?.open, dock?.host, resumeWriting]);
  const [turns, setTurns] = useGoalDraft<Turn[]>(`${scope}:turns`, []);
  const [draft, setDraft, markSafe] = useGoalDraft(
    `${scope}:draft`,
    "",
    (value) => Boolean(value.trim()),
    (value) => ({
      title: `Conversation · ${goalTitle(goal, gap)}`,
      resume: "goal-conversation" as const,
      versionId: goal.version_id,
      goalId: goal.goal_id,
      content: value,
    }),
  );
  const [quote, setQuote] = useGoalDraft<string | undefined>(
    `${scope}:quote`,
    undefined,
  );
  const [stopError, setStopError] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const latestTurn = useRef<HTMLElement>(null);
  const recovered = useRef(false);
  const inFlight = useRef(false);
  const historyRequest = useRef(0);
  const [historyState, setHistoryState] = useState<
    "unread" | "loading" | "ready" | "failed"
  >(fixture() ? "ready" : "unread");
  const [historyIds, setHistoryIds] = useState<string[]>([]);
  const [historyCursor, setHistoryCursor] = useState<string | null>(null);
  const [historyUnavailable, setHistoryUnavailable] = useState(false);
  const ask = useAsk(scope);
  const conversationActive = open || Boolean(dock?.open);
  const answerBusy = ask.isPending || turns.some((turn) => turn.pending);
  const historyBusy =
    conversationActive && ["unread", "loading"].includes(historyState);
  const busy = answerBusy || historyBusy;
  const available = Boolean(
    draft.trim() || quote || turns.length || pendingAskRequest(scope),
  );
  useEffect(() => {
    onConversationChange?.(available);
  }, [available, onConversationChange]);

  const historyVisible = gap?.freshness !== "unavailable";
  const explanationSegments = historyVisible
    ? gap?.answer?.segments?.filter((segment) => segment.text.trim())
    : undefined;
  const explanationFallback =
    historyVisible && gap?.text?.trim() ? gap.text : undefined;
  const hasExplanation = Boolean(
    gap?.assessment_id && (explanationSegments?.length || explanationFallback),
  );
  const additionalExplanation =
    explanationSegments?.length &&
    explanationFallback &&
    !explanationSegments.some(
      (segment) =>
        assessmentText(segment.text) === assessmentText(explanationFallback),
    ) &&
    assessmentText(
      explanationSegments.map((segment) => segment.text).join("\n"),
    ) !== assessmentText(explanationFallback)
      ? explanationFallback
      : undefined;
  const previous =
    historyVisible && ["ready", "failed"].includes(historyState)
      ? turns.filter((turn) => turn.answer).slice(-2)
      : [];
  const context: ReadingContext = {
    text: conversationContext(
      previous,
      quote ??
        (!previous.length
          ? `Goal overview: ${(historyVisible ? gap?.brief?.position : undefined) ?? goal.desired_state}`
          : undefined),
    ),
    label: quote
      ? "Selected passage about this goal"
      : "Conversation about this goal",
    goalId: goal.goal_id,
    goalVersionId: goal.version_id,
  };
  const readHistory = async (reset = false) => {
    const request = ++historyRequest.current;
    const session = currentSessionVersion();
    const current = () =>
      request === historyRequest.current && session === currentSessionVersion();
    setHistoryState("loading");
    if (reset) setTurns((all) => all.filter((turn) => !turn.answer));
    try {
      let ids = reset ? [] : historyIds;
      let cursor = reset ? null : historyCursor;
      if (reset || !ids.length) {
        const page = await api.goalConversationHistory(
          goal.goal_id,
          goal.version_id,
          cursor,
        );
        if (!current()) return;
        ids = page.request_ids;
        cursor = page.next_cursor;
      }
      // Discover IDs cheaply; authorize only a small visible page of full replies.
      const selected = ids.slice(0, 8);
      const replies = await Promise.allSettled(
        selected.map((id) => api.resumeAsk(id, scope)),
      );
      if (!current()) return;
      const restored: Turn[] = replies
        .flatMap((reply) =>
          reply.status === "fulfilled"
            ? [
                {
                  id: reply.value.conversation_id,
                  question: reply.value.query.split("\n\nReading context (")[0],
                  answer: reply.value,
                  pending: false,
                },
              ]
            : [],
        )
        .reverse();
      setTurns((all) => {
        const known = new Set(
          all.flatMap((turn) =>
            turn.answer ? [turn.answer.conversation_id] : [],
          ),
        );
        const pending = pendingAskRequest(scope);
        return [
          ...restored.filter(
            (turn) =>
              !known.has(turn.id) &&
              !(turn.id === pending && all.some((item) => item.pending)),
          ),
          ...all,
        ];
      });
      setHistoryIds(ids.slice(selected.length));
      setHistoryCursor(cursor);
      setHistoryUnavailable(
        (previous) =>
          (reset ? false : previous) ||
          replies.some((reply) => reply.status === "rejected"),
      );
      setHistoryState("ready");
      if (restored.length) setOpen(true);
    } catch {
      if (current()) setHistoryState("failed");
    }
  };
  useLayoutEffect(() => {
    if (!conversationActive) {
      if (historyState === "loading") setHistoryState("unread");
      return;
    }
    if (historyState === "unread") void readHistory(true);
    return () => {
      historyRequest.current += 1;
    };
  }, [scope, conversationActive]);
  const limit = Math.max(1, 4000 - questionWithContext("", context).length);
  const send = async (question: string, resumeId?: string) => {
    if (
      !canAsk ||
      inFlight.current ||
      (!resumeId && (busy || !question.trim() || question.length > limit))
    )
      return;
    inFlight.current = true;
    setOpen(true);
    setStopError(false);
    const turnId = resumeId
      ? (turns.find((turn) => turn.pending || turn.error)?.id ?? resumeId)
      : crypto.randomUUID();
    setTurns((all) =>
      all.some((turn) => turn.id === turnId)
        ? all.map((turn) =>
            turn.id === turnId
              ? {
                  ...turn,
                  pending: true,
                  error: undefined,
                  startedAt: turn.startedAt ?? Date.now(),
                }
              : turn,
          )
        : [
            ...all,
            {
              id: turnId,
              question: question.trim(),
              pending: true,
              startedAt: Date.now(),
            },
          ],
    );
    if (!resumeId) {
      setDraft("");
      markSafe();
    }
    try {
      const answer = await ask.mutateAsync({
        question: question.trim(),
        goalId: goal.goal_id,
        context,
        goalVersionId: goal.version_id,
        resumeId,
      });
      setTurns((all) => {
        const completed = {
          id: turnId,
          question:
            question.trim() || answer.query.split("\n\nReading context (")[0],
          answer,
          pending: false,
        };
        const index = all.findIndex(
          (turn) =>
            turn.id === turnId ||
            turn.answer?.conversation_id === answer.conversation_id,
        );
        return index < 0
          ? [...all, completed]
          : all.flatMap((turn, i) =>
              i === index
                ? [completed]
                : turn.id === turnId ||
                    turn.answer?.conversation_id === answer.conversation_id
                  ? []
                  : [turn],
            );
      });
    } catch (error) {
      const message =
        error instanceof ApiError && error.code === "ask_cancelled"
          ? "Stopped. You can ask again."
          : error instanceof ApiError && [401, 403].includes(error.status)
            ? "This answer is no longer accessible. Review the current goal before trying again."
            : "The answer couldn’t be completed. Your question is still here.";
      setTurns((all) =>
        all.map((turn) =>
          turn.id === turnId
            ? { ...turn, pending: false, error: message }
            : turn,
        ),
      );
    } finally {
      inFlight.current = false;
    }
  };
  useEffect(() => {
    if (recovered.current || !canAsk || ask.isPending) return;
    recovered.current = true;
    const resumeId = pendingAskRequest(scope);
    if (resumeId) {
      setOpen(true);
      void send(
        turns.find((turn) => turn.pending || turn.error)?.question ?? "",
        resumeId,
      );
    }
  }, [canAsk, ask.isPending]);
  useLayoutEffect(() => {
    if (!selection) return;
    setQuote(selection.text);
    setOpen(true);
    requestAnimationFrame(() => {
      input.current?.focus({ preventScroll: true });
      input.current?.form?.scrollIntoView({
        block: "nearest",
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "auto"
          : "smooth",
      });
    });
  }, [selection?.id]);
  const historyStatus = (
    <>
      {historyBusy && <p role="status">Reading saved conversation…</p>}
      {historyState === "failed" && (
        <div role="alert">
          <p>
            Earlier replies couldn’t be loaded. Your new question is still
            available.
          </p>
          <button type="button" onClick={() => void readHistory(true)}>
            Retry saved conversation
          </button>
        </div>
      )}
      {historyUnavailable && (
        <p className="brief-scope-note">
          Some earlier replies are not currently available.
        </p>
      )}
      {historyUnavailable && historyState !== "failed" && (
        <button type="button" onClick={() => void readHistory(true)}>
          Retry saved conversation
        </button>
      )}
    </>
  );
  return (
    <div className="goal-reading">
      {(hasExplanation || assessmentTools) && (
        <details
          className="goal-assessment-details"
          open={assessmentOpen}
          onToggle={(event) => setAssessmentOpen(event.currentTarget.open)}
        >
          <summary>
            How we know
            <ForwardIcon down />
          </summary>
          <section aria-label="Full saved assessment">
            {hasExplanation && (
              <CitedAnswer
                segments={explanationSegments}
                fallback={explanationFallback}
                onOpenEvidence={onOpenEvidence}
              />
            )}
            {hasExplanation && additionalExplanation && (
              <CitedAnswer
                fallback={additionalExplanation}
                onOpenEvidence={onOpenEvidence}
              />
            )}
            {assessmentTools}
          </section>
          {goalRecord}
        </details>
      )}
      {turns.length > 0 && (
        <button
          className="brief-explain"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen((value) => !value)}
        >
          <span>{open ? "Show less" : "Read conversation"}</span>
          <ForwardIcon down />
        </button>
      )}
      <section
        id={id}
        hidden={
          !open ||
          (!turns.length &&
            !historyBusy &&
            !historyUnavailable &&
            historyState !== "failed")
        }
        className="goal-conversation"
        aria-label="Conversation about this goal"
      >
        {open && (
          <>
            {!dock?.open && historyStatus}
            {gap?.freshness === "unavailable" ? (
              <p>
                The earlier explanation is no longer available. New questions
                will check the records you can currently access.
              </p>
            ) : null}
            {turns.map((turn) => (
              <article
                key={turn.id}
                ref={turn.id === turns.at(-1)?.id ? latestTurn : undefined}
                tabIndex={-1}
                className="goal-conversation-turn"
                aria-label={turn.question || "Recovered question"}
              >
                <p className="goal-conversation-question">{turn.question}</p>
                {turn.pending ? (
                  <AnswerProgress startedAt={turn.startedAt} />
                ) : turn.answer &&
                  historyVisible &&
                  ["ready", "failed"].includes(historyState) ? (
                  <>
                    {turn.answer.answer_as_of && (
                      <small className="brief-scope-note">
                        Answered using records available{" "}
                        {briefDate(turn.answer.answer_as_of)}.
                      </small>
                    )}
                    {turn.answer.matched_question && (
                      <p className="brief-scope-note">
                        Recorded answer to: {turn.answer.matched_question}
                      </p>
                    )}
                    <CitedAnswer
                      summary={turn.answer.summary_segment}
                      segments={turn.answer.segments}
                      fallback={turn.answer.answer}
                      onOpenEvidence={onOpenEvidence}
                    />
                    <ConversationReceipt
                      answer={turn.answer}
                      onOpenWork={onOpenWork}
                      goal={goal}
                      gap={gap}
                      onOpenEvidence={onOpenEvidence}
                      onRefresh={onRefresh}
                    />
                    {turn.answer.coverage_statement && (
                      <details className="brief-scope-note">
                        <summary>Answer scope</summary>
                        <p>{turn.answer.coverage_statement}</p>
                      </details>
                    )}
                  </>
                ) : turn.answer?.message_receipt?.report ? (
                  <ConversationReceipt
                    answer={turn.answer}
                    onOpenWork={onOpenWork}
                    showActions={false}
                    showNavigation={false}
                    goal={goal}
                    gap={gap}
                    onOpenEvidence={onOpenEvidence}
                    onRefresh={onRefresh}
                  />
                ) : null}
                {turn.error && (
                  <div role="alert">
                    <p>{turn.error}</p>
                    <button
                      type="button"
                      disabled={busy || !canAsk}
                      onClick={() =>
                        void send(
                          turn.question,
                          pendingAskRequest(scope) ?? undefined,
                        )
                      }
                    >
                      Try again
                    </button>
                  </div>
                )}
              </article>
            ))}
            {(historyIds.length > 0 || historyCursor) &&
              historyState === "ready" && (
                <button
                  type="button"
                  disabled={historyBusy}
                  onClick={() => void readHistory()}
                >
                  Load earlier replies
                </button>
              )}
          </>
        )}
      </section>
      {dock?.host &&
        dock.present &&
        createPortal(
          <>
            {historyStatus}
            {!turns.length && (
              <div
                className="goal-conversation-prompts"
                role="group"
                aria-label="Explore this goal"
              >
                {[
                  "Explain simply",
                  "What’s still uncertain?",
                  "What needs to happen next?",
                ].map((question) => (
                  <button
                    key={question}
                    disabled={!canAsk || busy}
                    onClick={() => void send(question)}
                  >
                    {question}
                  </button>
                ))}
              </div>
            )}
            <form
              className="goal-conversation-composer ask-panel goal-dock-composer"
              onSubmit={(event) => {
                event.preventDefault();
                void send(draft);
              }}
            >
              <button
                type="button"
                className="close"
                aria-label="Close Ask Fyralis"
                onClick={dock?.close}
              >
                <ProductIcon name="close" size={18} />
              </button>
              <p className="ask-scope">Ask Fyralis · {goalTitle(goal, gap)}</p>
              {quote && (
                <div className="goal-conversation-quote">
                  <div>
                    <small>About this passage</small>
                    <button
                      type="button"
                      aria-label="Remove selected passage"
                      onClick={() => setQuote(undefined)}
                    >
                      <ProductIcon name="close" size={18} />
                    </button>
                  </div>
                  <blockquote>{quote}</blockquote>
                </div>
              )}
              <div className="goal-conversation-input">
                <textarea
                  ref={input}
                  aria-label="Ask Fyralis"
                  aria-describedby={`${id}-composer-hint`}
                  rows={1}
                  placeholder="Ask, share what changed, or correct something…"
                  value={draft}
                  disabled={!canAsk}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (
                      event.key === "Enter" &&
                      !event.shiftKey &&
                      !event.nativeEvent.isComposing
                    ) {
                      event.preventDefault();
                      if (!busy) void send(draft);
                    }
                  }}
                />
                <button
                  type="submit"
                  className="goal-conversation-send"
                  aria-label="Send follow-up"
                  disabled={
                    !canAsk || busy || !draft.trim() || draft.length > limit
                  }
                >
                  <span>Send</span>
                  <svg
                    width="16"
                    height="16"
                    viewBox="0 0 20 20"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    aria-hidden="true"
                  >
                    <path d="M10 15V5m-4 4 4-4 4 4" />
                  </svg>
                </button>
              </div>
              {draft.length > limit - 200 && (
                <p
                  className="message-length"
                  role={draft.length > limit ? "alert" : undefined}
                >
                  {draft.length > limit
                    ? `Your writing is intact. Shorten this message by ${draft.length - limit} characters${quote ? ", or remove the selected passage" : ""}.`
                    : `${limit - draft.length} characters remaining with this context.`}
                </p>
              )}
              {turns.length > 0 && (
                <div className="goal-dock-reply" role="status">
                  <span>
                    {busy
                      ? "Checking company records…"
                      : turns.at(-1)?.error
                        ? "Reply interrupted"
                        : "Your reply is ready"}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(true);
                      requestAnimationFrame(() => {
                        latestTurn.current?.focus({ preventScroll: true });
                        latestTurn.current?.scrollIntoView({
                          block: "start",
                          behavior: window.matchMedia?.(
                            "(prefers-reduced-motion: reduce)",
                          ).matches
                            ? "auto"
                            : "smooth",
                        });
                      });
                    }}
                  >
                    {busy
                      ? "View conversation"
                      : turns.at(-1)?.error
                        ? "Review interrupted reply"
                        : "Read reply"}
                  </button>
                </div>
              )}
              <div className="goal-conversation-footer">
                {busy ? (
                  <button
                    type="button"
                    onClick={() =>
                      void api.cancelAsk(scope).catch(() => setStopError(true))
                    }
                  >
                    Stop answering
                  </button>
                ) : (
                  <span>Answers use your company’s records.</span>
                )}
                <span id={`${id}-composer-hint`}>
                  Enter to send · Shift + Enter for a new line
                </span>
              </div>
              {!canAsk && (
                <p role="status">
                  Questions are unavailable in this workspace. You can still
                  read the saved explanation and sources.
                </p>
              )}
              {stopError && (
                <p role="alert">
                  The request to stop didn’t reach Fyralis. You can try again.
                </p>
              )}
            </form>
          </>,
          dock.host,
        )}
    </div>
  );
}

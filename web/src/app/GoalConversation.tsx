import { useEffect, useLayoutEffect, useId, useRef, useState } from "react";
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
import "../design/goal-conversation.css";

type Turn = {
  id: string;
  question: string;
  answer?: AskResponse;
  error?: string;
  pending?: boolean;
  startedAt?: number;
};

export function GoalConversation({
  goal,
  gap,
  canAsk,
  selection,
  onOpenEvidence,
  onRefresh,
}: {
  goal: GoalSummary;
  gap?: GapRead;
  canAsk: boolean;
  selection?: { id: string; text: string };
  onOpenEvidence: (id: string) => void;
  onRefresh: () => void;
}) {
  const scope = `goal-reading:${goal.goal_id}:${goal.version_id}`;
  const id = useId();
  const [open, setOpen] = useGoalDraft(`${scope}:open`, false);
  const [resumeWriting, setResumeWriting] = useGoalDraft(
    `${scope}:resume`,
    false,
  );
  useLayoutEffect(() => {
    if (open && resumeWriting) {
      input.current?.focus();
      setResumeWriting(false);
    }
  }, [open, resumeWriting]);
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
  const answerBusy = ask.isPending || turns.some((turn) => turn.pending);
  const historyBusy = open && ["unread", "loading"].includes(historyState);
  const busy = answerBusy || historyBusy;
  const historyVisible = gap?.freshness !== "unavailable";
  const previous =
    historyVisible && historyState === "ready"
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
    } catch {
      if (current()) setHistoryState("failed");
    }
  };
  useEffect(() => {
    if (!open) {
      if (historyState === "loading") setHistoryState("unread");
      return;
    }
    if (historyState === "unread") void readHistory(true);
    return () => {
      historyRequest.current += 1;
    };
  }, [scope, open]);
  const limit = Math.max(1, 4000 - questionWithContext("", context).length);
  const send = async (question: string, resumeId?: string) => {
    if (
      !canAsk ||
      inFlight.current ||
      (!resumeId && (busy || !question.trim() || question.length > limit))
    )
      return;
    inFlight.current = true;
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
  return (
    <div className="goal-reading">
      <button
        className="brief-explain"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((value) => !value)}
      >
        {open
          ? "Show less ↑"
          : gap?.assessment_id
            ? "✦ Explain more"
            : "✦ Ask about this goal"}
        {!open && busy ? " · Answering…" : ""}
      </button>
      <section
        id={id}
        hidden={!open}
        className="goal-conversation"
        aria-label="Conversation about this goal"
      >
        {open && (
          <>
            <div className="goal-conversation-context">
              <small>
                {gap?.freshness === "stale"
                  ? "Earlier assessment"
                  : "More context"}
                {gap?.assessed_at ? ` · ${briefDate(gap.assessed_at)}` : ""}
              </small>
              {historyVisible && gap?.assessment_id ? (
                <CitedAnswer
                  segments={gap.answer?.segments?.filter(
                    (segment) =>
                      segment.text.trim() !== gap.brief?.position?.trim(),
                  )}
                  fallback={
                    gap.text === gap.brief?.position ? undefined : gap.text
                  }
                  onOpenEvidence={onOpenEvidence}
                />
              ) : (
                <p>
                  {gap?.freshness === "unavailable"
                    ? "The earlier explanation is no longer available. New questions will check the records you can currently access."
                    : "A fuller assessment hasn’t been recorded yet. Ask what you’d like to understand about this goal."}
                </p>
              )}
            </div>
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
              <div className="brief-scope-note">
                <p>Some earlier replies are not currently available.</p>
                <button
                  type="button"
                  disabled={historyBusy}
                  onClick={() => void readHistory(true)}
                >
                  Retry saved conversation
                </button>
              </div>
            )}
            {(historyIds.length > 0 || historyCursor) && (
              <button
                type="button"
                disabled={historyBusy}
                onClick={() => void readHistory()}
              >
                Load earlier replies
              </button>
            )}
            {turns.map((turn) => (
              <article
                key={turn.id}
                className="goal-conversation-turn"
                aria-label={turn.question || "Recovered question"}
              >
                <p className="goal-conversation-question">{turn.question}</p>
                {turn.pending ? (
                  <AnswerProgress startedAt={turn.startedAt} />
                ) : turn.answer && historyVisible ? (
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
            <>
              {!turns.length && (
                <div
                  className="goal-conversation-prompts"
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
                className="goal-conversation-composer"
                onSubmit={(event) => {
                  event.preventDefault();
                  void send(draft);
                }}
              >
                {quote && (
                  <div className="goal-conversation-quote">
                    <div>
                      <small>About this passage</small>
                      <button
                        type="button"
                        aria-label="Remove selected passage"
                        onClick={() => setQuote(undefined)}
                      >
                        ×
                      </button>
                    </div>
                    <blockquote>{quote}</blockquote>
                  </div>
                )}
                <div className="goal-conversation-input">
                  <textarea
                    ref={input}
                    aria-label="Follow up about this goal"
                    rows={2}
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
                    ↑
                  </button>
                </div>
                {draft.length > limit - 200 && (
                  <p
                    className="message-length"
                    role={draft.length > limit ? "alert" : undefined}
                  >
                    {draft.length > limit
                      ? `Your writing is intact. Shorten this message by ${draft.length - limit} characters, or remove the selected passage.`
                      : `${limit - draft.length} characters remaining with this context.`}
                  </p>
                )}
                <div className="goal-conversation-footer">
                  {answerBusy ? (
                    <button
                      type="button"
                      onClick={() =>
                        void api
                          .cancelAsk(scope)
                          .catch(() => setStopError(true))
                      }
                    >
                      Stop answering
                    </button>
                  ) : (
                    <span>Answers use your company’s records.</span>
                  )}
                  <span>Enter to send · Shift + Enter for a new line</span>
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
            </>
          </>
        )}
      </section>
    </div>
  );
}

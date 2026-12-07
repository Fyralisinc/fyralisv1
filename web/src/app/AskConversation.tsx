import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  api,
  ApiError,
  currentSessionVersion,
  pendingAskRequest,
  type AskThreadSummary,
  type AskThreadView,
  type WorkspaceAskScope,
} from "../api/client";
import type { AskResponse } from "../model";
import type { WorkflowProjection } from "../api/workflows";
import { analyticsApi } from "../api/analytics";
import { analyticsRowReferences } from "./analyticsViews";
import { ArtifactDownload } from "./ArtifactDownload";
import { AnswerSources, CitedAnswer } from "./CitedAnswer";
import { ConversationReceipt } from "./ConversationReceipt";
import { useGoalDraft } from "./GoalDrafts";
import { advanceSubmittedWorkflow, useFocus } from "./useProductData";
import { ReadingArrow } from "./ReadingArrow";
import { ProductIcon, FyralisMark } from "./ProductIcon";
import type { SourceContext } from "./SourceReading";
import { StaffCaseAskPreview } from "./StaffCaseActivation";
import { questionWithContext, type ReadingContext } from "./readingContext";
import "../design/ask-conversation.css";

function artifactCitationContext(
  message: AskResponse,
  id: string,
  context?: SourceContext,
): SourceContext | undefined {
  const hasArtifact = [
    ...(message.segments ?? []),
    ...(message.summary_segment ? [message.summary_segment] : []),
  ].some(({ citations }) =>
    citations.some(
      (citation) =>
        citation.evidence_id === id &&
        citation.source_locator?.startsWith("workspace-artifact:"),
    ),
  );
  return hasArtifact
    ? { ...context, askRequestId: message.conversation_id }
    : context;
}

export type ConversationEntry = {
  key: string;
  goalId?: string;
  goalVersionId?: string;
  title: string;
  context?: ReadingContext;
  workspace?: WorkspaceAskScope;
  question?: string;
  displayQuestion?: string;
  threadId?: string;
  focusRequestId?: string;
  history?: boolean;
  autoSend?: boolean;
  savedAnswer?: AskResponse;
  savedRequestId?: string;
  returnLabel?: string;
  recoveredDraft?: { text: string; context?: ReadingContext };
  localThread?: boolean;
  composeOnly?: boolean;
};

// A closing composer can still be saving when the same tab reopens its thread.
const pendingDraftSaves = new Map<string, Promise<boolean>>();
const draftSaveKey = (session: number, threadId: string) =>
  `${session}:${threadId}`;

type OpenEvidence = (
  id: string,
  context?: SourceContext,
  workspace?: WorkspaceAskScope,
) => void;

function sameWorkspace(left?: WorkspaceAskScope, right?: WorkspaceAskScope) {
  return (
    left?.subscription_id === right?.subscription_id &&
    left?.case_id === right?.case_id
  );
}

function contextIdentity(context?: ReadingContext | null) {
  return context
    ? JSON.stringify(
        Object.fromEntries(
          Object.entries(context)
            .filter(([, value]) => value != null)
            .sort(([a], [b]) => a.localeCompare(b)),
        ),
      )
    : "null";
}

function AnalyticsAnswerSource({
  answer,
}: {
  answer: NonNullable<AskResponse["analytics_answer"]>;
}) {
  const { context, data, original, sheet } = answer;
  if (context.revision === undefined) return null;
  const revision = context.revision;
  const rows = answer.referenced_rows ?? analyticsRowReferences(data);
  return (
    <div className="conversation-note">
      <ArtifactDownload
        file={original}
        load={(signal) =>
          analyticsApi.original(context.domain, revision, signal)
        }
      >
        Download the original ERP export
      </ArtifactDownload>
      <p>
        Revision {revision}
        {sheet && <> · Sheet {sheet}</>}
        {rows.length > 0 && <> · ERP rows {rows.join(", ")}</>}
      </p>
    </div>
  );
}

function ThreadReceipt({
  answer,
  onOpenGoal,
  onRefresh,
  ...props
}: Omit<Parameters<typeof ConversationReceipt>[0], "goal" | "gap"> & {
  onOpenGoal: (id: string) => void;
}) {
  const retryGoal = answer.message_receipt?.report?.retry?.goal_id;
  const current = useFocus(retryGoal);
  return (
    <ConversationReceipt
      {...props}
      answer={answer}
      goal={current.data?.goal}
      gap={current.data?.gap}
      onRefresh={() => {
        if (
          retryGoal &&
          answer.message_receipt?.report?.status === "needs_review"
        )
          onOpenGoal(retryGoal);
        else onRefresh();
      }}
    />
  );
}

function bookmark(id?: string, reply?: string) {
  const url = new URL(window.location.href);
  url.searchParams.delete("ask");
  if (id) url.searchParams.set("thread", id);
  else url.searchParams.delete("thread");
  if (id && reply) url.searchParams.set("reply", reply);
  else url.searchParams.delete("reply");
  window.history.replaceState(
    window.history.state,
    "",
    url.pathname + url.search + url.hash,
  );
}

export function AskConversation({
  entry,
  onClose,
  onOpenEvidence,
  onRefresh,
  onOpenGoal,
  onOpenWork,
  goalTitle,
  onSelectThread,
  canAsk = true,
  resumeWorkflow,
  onWorkflowResumeHandled,
  onReply,
  relatedGoals,
  onConversationStarted,
  recentConversation,
  onOpenHistory,
  onHistoryThreadOpen,
  onBookmarkAcceptedThread,
  onOpenNewConversation,
  onRemoveWorkspaceScope,
  allowNewConversation = true,
}: {
  entry: ConversationEntry;
  onClose: () => void;
  onOpenEvidence: OpenEvidence;
  onRefresh: () => void;
  onOpenGoal: (goalId: string, threadId: string) => void;
  onOpenWork?: (id: string) => void;
  goalTitle: (id: string) => string;
  onSelectThread?: (
    id: string,
    goalId?: string,
    persisted?: boolean,
    workspace?: WorkspaceAskScope,
  ) => void;
  canAsk?: boolean;
  resumeWorkflow?: {
    conversationId: string;
    workflowId: string;
    request?: number;
  };
  onWorkflowResumeHandled?: (request: number) => void;
  onReply?: (answer: AskResponse, threadId: string) => void;
  relatedGoals?: (ids: string[], threadId: string) => ReactNode;
  onConversationStarted?: () => void;
  recentConversation?: { threadId?: string; title: string; open: () => void };
  onOpenHistory?: () => void;
  onHistoryThreadOpen?: (id: string, focusRequestId?: string) => void;
  onBookmarkAcceptedThread?: (id: string) => void;
  onOpenNewConversation?: () => void;
  onRemoveWorkspaceScope?: () => void;
  allowNewConversation?: boolean;
}) {
  const [threads, setThreads] = useState<AskThreadSummary[]>([]);
  const [listLoading, setListLoading] = useState(false);
  const [olderAnswers, setOlderAnswers] = useState<
    { request_id: string; title: string; updated_at: string }[]
  >([]);
  const [olderCursor, setOlderCursor] = useState<string | null>(null);
  const [history, setHistory] = useState(Boolean(entry.history));
  const [cursor, setCursor] = useState<string | null>(null);
  const [threadId, setThreadId] = useState(entry.threadId);
  const [goalId, setGoalId] = useState(entry.goalId);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState<AskThreadView>();
  const [focusedReply, setFocusedReply] = useState<string>();
  const contextTitle =
    view?.workspace_scope && !entry.workspace
      ? (view.workspace_label ?? "Selected workspace")
      : entry.title === "Back to your work"
        ? loaded
          ? goalId
            ? goalTitle(goalId)
            : "Your company"
          : "Back to your work"
        : entry.title;
  const recentThread = recentConversation?.threadId
    ? threads.find((thread) => thread.thread_id === recentConversation.threadId)
    : undefined;
  const recentTitle =
    recentThread?.title ||
    (recentConversation?.title !== contextTitle
      ? recentConversation?.title
      : undefined);
  const [fresh, setFresh] = useState(false);
  const epoch = useRef(0);
  const mounted = useRef(true);
  const selectedThread = useRef(threadId);
  selectedThread.current = threadId;
  const historyHeading = useRef<HTMLHeadingElement>(null);
  const loadThread = async (id: string, focusRequestId?: string) => {
    const generation = ++epoch.current;
    const sessionVersion = currentSessionVersion();
    const current = () =>
      generation === epoch.current &&
      sessionVersion === currentSessionVersion();
    setError("");
    setLoaded(false);
    setThreadId(id);
    setHistory(false);
    try {
      let next = await (entry.composeOnly
        ? api.askDraft(id)
        : api.askThread(id));
      if (!next.messages.length && entry.savedAnswer)
        next.messages = [
          await api.readAskReply(entry.savedAnswer.conversation_id),
        ];
      while (
        current() &&
        focusRequestId &&
        next.earlier_cursor &&
        !next.messages.some(
          (message) => message.conversation_id === focusRequestId,
        )
      ) {
        const earlier = await api.askThread(id, next.earlier_cursor);
        next = {
          ...next,
          messages: [...earlier.messages, ...next.messages],
          earlier_cursor: earlier.earlier_cursor,
        };
      }
      if (!current()) return;
      const focus = next.messages.some(
        (message) => message.conversation_id === focusRequestId,
      )
        ? focusRequestId
        : undefined;
      if (focusRequestId && !focus)
        setError(
          "The linked reply is no longer available in this conversation.",
        );
      setFocusedReply(focus);
      setGoalId(next.goal_id ?? undefined);
      setView(next);
      setLoaded(true);
      if (!entry.composeOnly) bookmark(id, focus);
      onSelectThread?.(
        id,
        next.goal_id ?? undefined,
        true,
        next.workspace_scope,
      );
    } catch {
      if (current()) {
        if (entry.localThread && entry.savedAnswer) {
          try {
            const original = await api.readAskReply(
              entry.savedAnswer.conversation_id,
            );
            if (generation !== epoch.current) return;
            setView({
              thread_id: id,
              goal_id: entry.goalId ?? null,
              title: original.query,
              updated_at: "",
              draft: entry.recoveredDraft?.text ?? "",
              draft_context: entry.recoveredDraft?.context,
              draft_revision: 0,
              messages: [original],
            });
            setLoaded(true);
            return;
          } catch {
            /* Retain only private writing when the native answer is unavailable. */
          }
        }
        if (entry.recoveredDraft)
          setView({
            thread_id: id,
            goal_id: entry.goalId ?? null,
            title: "",
            updated_at: "",
            draft: entry.recoveredDraft.text,
            draft_context: entry.recoveredDraft.context,
            draft_revision: 0,
            messages: [],
          });
        setError(
          "This conversation could not be opened. Your writing is preserved.",
        );
        setLoaded(true);
      }
    }
  };
  const list = async (more = false, moreOlder = false) => {
    setError("");
    setListLoading(true);
    try {
      const result = await api.askThreads(
        goalId,
        more ? (cursor ?? undefined) : undefined,
        moreOlder ? (olderCursor ?? undefined) : undefined,
      );
      if (!mounted.current) return [];
      setThreads((current) =>
        more ? [...current, ...result.threads] : result.threads,
      );
      setCursor(result.next_cursor);
      setOlderAnswers((current) =>
        moreOlder
          ? [...current, ...(result.older_answers ?? [])]
          : (result.older_answers ?? []),
      );
      setOlderCursor(result.older_next_cursor ?? null);
      return result.threads;
    } catch {
      setError("Conversations could not be loaded. Try again.");
      return [];
    } finally {
      if (mounted.current) setListLoading(false);
    }
  };
  const newThread = (resetEntry = false) => {
    setFresh(resetEntry);
    ++epoch.current;
    const id = crypto.randomUUID();
    setThreadId(id);
    setHistory(false);
    setLoaded(true);
    setError("");
    setFocusedReply(undefined);
    setView({
      thread_id: id,
      goal_id: goalId ?? null,
      title: "",
      updated_at: "",
      draft: "",
      draft_revision: 0,
      messages: [],
      workspace_scope: entry.workspace,
    });
    onSelectThread?.(id, goalId, false, entry.workspace);
    bookmark();
  };
  useEffect(() => {
    mounted.current = true;
    let active = true;
    if (entry.savedRequestId) {
      void api
        .readAskReply(entry.savedRequestId)
        .then(async (answer) => {
          if (!active) return;
          if (answer.thread_id) {
            await loadThread(answer.thread_id, answer.conversation_id);
            return;
          }
          const id = crypto.randomUUID();
          setThreadId(id);
          setView({
            thread_id: id,
            goal_id: answer.goal_id,
            title: answer.query,
            origin_request_id: answer.conversation_id,
            updated_at: "",
            draft: "",
            draft_revision: 0,
            messages: [answer],
          });
          setGoalId(answer.goal_id ?? undefined);
          setLoaded(true);
          onSelectThread?.(id, answer.goal_id ?? undefined);
        })
        .catch(() => {
          if (active) {
            setError(
              "This saved conversation could not be opened. Try again from Home.",
            );
            setLoaded(true);
          }
        });
      return () => {
        active = false;
        mounted.current = false;
        ++epoch.current;
      };
    }
    if (entry.savedAnswer && !entry.threadId) {
      const id = crypto.randomUUID();
      setThreadId(id);
      setView({
        thread_id: id,
        goal_id: entry.savedAnswer.goal_id ?? null,
        title: entry.savedAnswer.query.slice(0, 140),
        updated_at: "",
        draft: "",
        draft_revision: 0,
        messages: [entry.savedAnswer],
      });
      setLoaded(true);
      onSelectThread?.(id, entry.savedAnswer.goal_id ?? undefined);
      return () => {
        mounted.current = false;
        ++epoch.current;
      };
    }
    if (entry.threadId) {
      const id = entry.threadId;
      const open = async () => {
        const pending = pendingDraftSaves.get(
          draftSaveKey(currentSessionVersion(), id),
        );
        const saved = pending ? await pending : false;
        if (!active) return;
        if (
          !saved &&
          entry.localThread &&
          !entry.savedAnswer &&
          !pendingAskRequest(`thread:${id}`)
        ) {
          setView({
            thread_id: id,
            goal_id: entry.goalId ?? null,
            title: "",
            updated_at: "",
            draft: entry.recoveredDraft?.text ?? "",
            draft_context: entry.recoveredDraft?.context,
            draft_revision: 0,
            messages: [],
            workspace_scope: entry.workspace,
          });
          setLoaded(true);
        } else {
          await loadThread(id, entry.focusRequestId);
        }
      };
      void open();
      return () => {
        active = false;
        mounted.current = false;
        ++epoch.current;
      };
    }
    void list().then((rows) => {
      if (!active) return;
      const recent = rows.find((row) =>
        sameWorkspace(row.workspace_scope, entry.workspace),
      );
      if (entry.history) {
        setHistory(true);
        setLoaded(true);
      } else if (!entry.context?.analytics && recent)
        void loadThread(recent.thread_id);
      else newThread();
    });
    return () => {
      active = false;
      mounted.current = false;
      ++epoch.current;
    };
  }, []);
  useEffect(() => {
    if (history) historyHeading.current?.focus();
  }, [history]);
  const openHistory = () => {
    if (onOpenHistory) onOpenHistory();
    else {
      onConversationStarted?.();
      setHistory(true);
      void list();
    }
  };
  return (
    <main
      className={`ask-conversation${entry.composeOnly ? " is-composing" : ""}${entry.goalId ? " is-goal" : ""}`}
      role={entry.composeOnly ? "region" : undefined}
      aria-label={
        entry.composeOnly ? "Ask Fyralis" : "Ask Fyralis conversation"
      }
    >
      <div className="conversation-content">
        {entry.composeOnly && (
          <header className="conversation-inline-header">
            <div>
              <FyralisMark size={18} />
              <strong>Ask Fyralis</strong>
              <span>
                {goalId || entry.workspace || view?.workspace_scope
                  ? `About ${contextTitle}`
                  : "About your company"}
              </span>
            </div>
            <button
              className="conversation-inline-history"
              onClick={openHistory}
            >
              Conversations
            </button>
            <button aria-label="Close Ask Fyralis" onClick={onClose}>
              <ProductIcon name="close" />
            </button>
          </header>
        )}
        <header className="conversation-header" hidden={entry.composeOnly}>
          <button
            className="goal-back"
            aria-label={`← ${entry.returnLabel ?? contextTitle}`}
            onClick={onClose}
          >
            <ReadingArrow direction="back" />{" "}
            {entry.returnLabel ?? contextTitle}
          </button>
          {entry.returnLabel && (
            <span className="conversation-note">{contextTitle}</span>
          )}
          <div className="conversation-tools">
            <button
              aria-current={history ? "page" : undefined}
              onClick={openHistory}
            >
              Conversations
            </button>
            {allowNewConversation && (
              <button
                onClick={onOpenNewConversation ?? (() => newThread(true))}
              >
                New conversation
              </button>
            )}
          </div>
        </header>
        {error && (
          <p role="alert" className="conversation-error">
            {error}{" "}
            <button
              onClick={() =>
                threadId && !history
                  ? void loadThread(threadId, entry.focusRequestId)
                  : void list()
              }
            >
              Try again
            </button>
          </p>
        )}
        {history ? (
          <section className="conversation-history">
            <h1 tabIndex={-1} ref={historyHeading}>
              Conversations
            </h1>
            <p className="conversation-note">
              {goalId ? `About ${contextTitle}` : "About your company"}
            </p>
            {recentConversation && (
              <button
                type="button"
                className="conversation-history-row"
                onClick={recentConversation.open}
                aria-label="Continue conversation"
                aria-describedby={
                  recentTitle ? "recent-conversation-title" : undefined
                }
              >
                <strong>Continue conversation</strong>
                {recentTitle && (
                  <span id="recent-conversation-title">{recentTitle}</span>
                )}
              </button>
            )}
            {listLoading && <p role="status">Loading conversations…</p>}
            {!recentConversation &&
              !threads.length &&
              !olderAnswers.length &&
              loaded &&
              !listLoading &&
              !error && <p>Your conversations will be saved here.</p>}
            {threads
              .filter(
                (thread) => thread.thread_id !== recentConversation?.threadId,
              )
              .map((thread) => (
                <button
                  key={thread.thread_id}
                  className="conversation-history-row"
                  onClick={() =>
                    onHistoryThreadOpen
                      ? onHistoryThreadOpen(thread.thread_id)
                      : void loadThread(thread.thread_id)
                  }
                >
                  <strong>{thread.title || "Unfinished conversation"}</strong>
                  <span>
                    {thread.has_draft ? "Draft · " : ""}
                    {new Date(thread.updated_at).toLocaleDateString(undefined, {
                      month: "short",
                      day: "numeric",
                    })}
                  </span>
                </button>
              ))}
            {cursor && (
              <button onClick={() => void list(true)}>
                More conversations
              </button>
            )}
            {olderAnswers.length > 0 && (
              <>
                <h2>Older saved answers</h2>
                {olderAnswers.map((answer) => (
                  <button
                    key={answer.request_id}
                    className="conversation-history-row"
                    onClick={async () => {
                      setError("");
                      try {
                        const reply = await api.readAskReply(answer.request_id);
                        const id = crypto.randomUUID();
                        setThreadId(id);
                        setView({
                          thread_id: id,
                          goal_id: reply.goal_id ?? null,
                          title: answer.title,
                          updated_at: answer.updated_at,
                          draft: "",
                          draft_revision: 0,
                          messages: [reply],
                        });
                        setHistory(false);
                        setLoaded(true);
                        bookmark();
                      } catch {
                        setError(
                          "This saved answer is unavailable under current access.",
                        );
                      }
                    }}
                  >
                    <strong>{answer.title}</strong>
                    <span>
                      {new Date(answer.updated_at).toLocaleDateString(
                        undefined,
                        {
                          month: "short",
                          day: "numeric",
                        },
                      )}
                    </span>
                  </button>
                ))}
                {olderCursor && (
                  <button onClick={() => void list(false, true)}>
                    More saved answers
                  </button>
                )}
              </>
            )}
          </section>
        ) : !loaded ? (
          <p role="status" className="conversation-loading">
            {entry.composeOnly
              ? "Opening your draft…"
              : "Opening your conversation…"}
          </p>
        ) : (
          view && (
            <ConversationThread
              key={view.thread_id}
              view={view}
              entry={{
                ...entry,
                focusRequestId: focusedReply,
                title: contextTitle,
                goalId,
                ...(fresh
                  ? { context: undefined, question: undefined, autoSend: false }
                  : {}),
              }}
              onSaved={() => {
                if (selectedThread.current === view.thread_id)
                  onSelectThread?.(
                    view.thread_id,
                    view.goal_id ?? undefined,
                    true,
                    view.workspace_scope,
                  );
                if (mounted.current && !entry.composeOnly) void list();
              }}
              onOpenEvidence={onOpenEvidence}
              onRefresh={onRefresh}
              onOpenGoal={onOpenGoal}
              onOpenWork={onOpenWork}
              goalTitle={goalTitle}
              canAsk={canAsk}
              resumeWorkflow={resumeWorkflow}
              onWorkflowResumeHandled={onWorkflowResumeHandled}
              onReply={onReply}
              relatedGoals={relatedGoals}
              onNewThread={() => newThread()}
              onBegin={() => onConversationStarted?.()}
              onBookmarkAcceptedThread={onBookmarkAcceptedThread ?? bookmark}
              onRemoveWorkspaceScope={onRemoveWorkspaceScope}
            />
          )
        )}
      </div>
    </main>
  );
}

function ConversationThread({
  view,
  entry,
  onSaved,
  onOpenEvidence,
  onRefresh,
  onOpenGoal,
  onOpenWork,
  goalTitle,
  canAsk,
  resumeWorkflow,
  onWorkflowResumeHandled,
  onReply,
  relatedGoals,
  onNewThread,
  onBegin,
  onBookmarkAcceptedThread,
  onRemoveWorkspaceScope,
}: {
  view: AskThreadView;
  entry: ConversationEntry;
  onSaved: () => void;
  onOpenEvidence: OpenEvidence;
  onRefresh: () => void;
  onOpenGoal: (id: string, thread: string) => void;
  onOpenWork?: (id: string) => void;
  goalTitle: (id: string) => string;
  canAsk: boolean;
  resumeWorkflow?: {
    conversationId: string;
    workflowId: string;
    request?: number;
  };
  onWorkflowResumeHandled?: (request: number) => void;
  onReply?: (answer: AskResponse, threadId: string) => void;
  relatedGoals?: (ids: string[], threadId: string) => ReactNode;
  onNewThread: () => void;
  onBegin: () => void;
  onBookmarkAcceptedThread: (id: string) => void;
  onRemoveWorkspaceScope?: () => void;
}) {
  const scope = `thread:${view.thread_id}`;
  const launchMatches =
    entry.workspace &&
    (!view.workspace_scope ||
      sameWorkspace(entry.workspace, view.workspace_scope));
  const workspaceRef = useRef(
    launchMatches ? entry.workspace : view.workspace_scope,
  );
  const [workspaceExpired, setWorkspaceExpired] = useState(
    Boolean(
      view.workspace_scope_expired &&
      workspaceRef.current?.snapshot_id === view.workspace_scope?.snapshot_id,
    ),
  );
  const [refreshingWorkspace, setRefreshingWorkspace] = useState(false);
  const [workspaceRefreshError, setWorkspaceRefreshError] = useState("");
  const [draft, setDraft, markSafe, unsaved, draftGeneration, replaceDraft] =
    useGoalDraft(
      `${scope}:draft`,
      view.draft || (!entry.autoSend ? entry.question : undefined) || "",
      Boolean,
      (text) => ({
        title: `Ask · ${entry.title}`,
        resume: "ask",
        threadId: view.thread_id,
        goalId: entry.goalId,
        workspace: workspaceRef.current,
        content: text,
      }),
    );
  const [
    draftContext,
    setDraftContext,
    markContextSafe,
    contextUnsaved,
    contextGeneration,
    replaceContext,
  ] = useGoalDraft<ReadingContext | undefined>(
    `${scope}:context`,
    view.draft_context ?? (!entry.autoSend ? entry.context : undefined),
    (value) => Boolean(value?.text),
    (value) => ({
      title: `Selected context · ${entry.title}`,
      resume: "ask",
      threadId: view.thread_id,
      goalId: entry.goalId,
      workspace: workspaceRef.current,
      content: value?.text ?? "",
    }),
  );
  const messageLimit = Math.max(
    1,
    4000 - questionWithContext("", draftContext).length,
  );
  const [incomingContext, setIncomingContext] = useState<ReadingContext>();
  useEffect(() => {
    if (!entry.context || entry.autoSend) return;
    if (
      draftContext &&
      contextIdentity(draftContext) !== contextIdentity(entry.context)
    )
      setIncomingContext(entry.context);
    else if (
      contextIdentity(view.draft_context) !== contextIdentity(entry.context)
    )
      setDraftContext(entry.context);
  }, []);
  const [messages, setMessages] = useState(view.messages);
  const visibleInvoiceReview = useRef<WorkflowProjection | undefined>(
    undefined,
  );
  const currentInvoiceTurn = messages
    .filter(
      (message) =>
        message.invoice_workflow_text && message.message_receipt?.workflow,
    )
    .at(-1);
  const [historyLoading, setHistoryLoading] = useState(false);
  useEffect(() => {
    if (entry.composeOnly || !view.latest_request_id) return;
    let active = true;
    setHistoryLoading(true);
    void api
      .askThread(view.thread_id)
      .then((next) => {
        if (!active) return;
        setMessages((all) => [
          ...new Map(
            [...next.messages, ...all].map((message) => [
              message.conversation_id,
              message,
            ]),
          ).values(),
        ]);
        setEarlierCursor(next.earlier_cursor);
      })
      .catch(() => {
        if (active) setEarlierError(true);
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    return () => {
      active = false;
    };
  }, [entry.composeOnly]);
  const [earlierCursor, setEarlierCursor] = useState(view.earlier_cursor);
  const [earlierError, setEarlierError] = useState(false);
  const [pending, setPending] = useState<string>();
  const [stagedExplanation, setStagedExplanation] = useState<string>();
  const [failed, setFailed] = useState<{
    text: string;
    id?: string;
    reason?: string;
  }>();
  const [saveState, setSaveState] = useState<"saved" | "saving" | "failed">(
    "saved",
  );
  const [saveTick, setSaveTick] = useState(0);
  const [conflict, setConflict] = useState<AskThreadView>();
  const [newReply, setNewReply] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [stopNotice, setStopNotice] = useState("");
  const refreshWorkspace = async () => {
    setRefreshingWorkspace(true);
    setWorkspaceRefreshError("");
    const version = currentSessionVersion();
    try {
      const current = await api.refreshAskWorkspace(view.thread_id);
      if (!alive.current || version !== currentSessionVersion()) return;
      workspaceRef.current = current;
      setWorkspaceExpired(false);
      setFailed(undefined);
      input.current?.focus({ preventScroll: true });
    } catch (error) {
      if (!alive.current || version !== currentSessionVersion()) return;
      setWorkspaceRefreshError(
        error instanceof ApiError && error.status === 403
          ? "This workspace or case is unavailable under your current access."
          : "Open the selected workspace to check whether current data is available.",
      );
    } finally {
      if (alive.current) setRefreshingWorkspace(false);
    }
  };
  const input = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const fit = () => {
      const node = input.current;
      if (node) {
        node.style.height = "auto";
        node.style.height = `${Math.min(node.scrollHeight, 160)}px`;
      }
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [draft]);
  const transcript = useRef<HTMLDivElement>(null);
  const [reading, setReading] = useGoalDraft<{
    top: number;
    end: boolean;
    anchor?: string;
    offset?: number;
  }>(`${scope}:reading`, {
    top: 0,
    end:
      view.messages.length === 0 ||
      view.messages.at(-1)?.message_receipt?.workflow?.phase === "needs_input",
  });
  const requestedPlace = entry.focusRequestId
    ? { top: 0, end: false, anchor: entry.focusRequestId }
    : reading;
  const readingPlace = useRef(requestedPlace);
  const followEnd = useRef(requestedPlace.end);
  const [readingReady, setReadingReady] = useState(
    Boolean(entry.composeOnly) ||
      !requestedPlace.anchor ||
      view.messages.some(
        (message) => message.conversation_id === requestedPlace.anchor,
      ),
  );
  useEffect(() => () => setReading(readingPlace.current), []);
  useEffect(() => {
    if (readingReady) return;
    let active = true;
    void (async () => {
      let cursor = view.earlier_cursor;
      let earlier = view.messages;
      try {
        while (
          cursor &&
          !earlier.some((message) => message.conversation_id === reading.anchor)
        ) {
          const page = await api.askThread(view.thread_id, cursor);
          earlier = [...page.messages, ...earlier];
          cursor = page.earlier_cursor;
        }
        if (active) {
          setMessages(earlier);
          setEarlierCursor(cursor);
        }
      } catch {
        if (active) setEarlierError(true);
      } finally {
        if (active) setReadingReady(true);
      }
    })();
    return () => {
      active = false;
    };
  }, []);
  useLayoutEffect(() => {
    const node = transcript.current;
    if (!node || !readingReady) return;
    const place = readingPlace.current;
    const anchor = [
      ...node.querySelectorAll<HTMLElement>("[data-message-id]"),
    ].find((row) => row.dataset.messageId === place.anchor);
    node.scrollTop = place.end
      ? node.scrollHeight
      : anchor
        ? node.scrollTop +
          anchor.getBoundingClientRect().top -
          node.getBoundingClientRect().top -
          (place.offset ?? 0)
        : place.top;
    if (anchor && entry.focusRequestId === place.anchor)
      anchor.focus({ preventScroll: true });
  }, [readingReady]);
  const revision = useRef(view.draft_revision);
  const latest = useRef(draft);
  latest.current = draft;
  const persisted = useRef(view.draft);
  const saving = useRef(false);
  const alive = useRef(true);
  const session = useRef(currentSessionVersion());
  const latestContext = useRef(draftContext);
  latestContext.current = draftContext;
  const persistedContext = useRef(contextIdentity(view.draft_context));
  const autoSent = useRef(false);
  useEffect(() => {
    alive.current = true;
    if (entry.composeOnly || !view.messages.length)
      input.current?.focus({ preventScroll: true });
    else if (!entry.focusRequestId)
      transcript.current?.focus({ preventScroll: true });
    return () => {
      alive.current = false;
    };
  }, []);
  const persist = async (): Promise<boolean> => {
    saving.current = true;
    const text = latest.current;
    const savedContext = latestContext.current;
    const contextJson = contextIdentity(savedContext);
    if (alive.current) setSaveState("saving");
    try {
      const result = await api.saveAskDraft(
        view.thread_id,
        entry.goalId,
        text,
        revision.current,
        savedContext,
        entry.savedAnswer?.conversation_id ??
          view.origin_request_id ??
          undefined,
        workspaceRef.current,
      );
      revision.current = result.draft_revision;
      persisted.current = text;
      persistedContext.current = contextJson;
      if (contextIdentity(latestContext.current) === contextJson)
        markContextSafe();
      if (latest.current === text) markSafe();
      onSaved();
      if (alive.current) {
        setSaveState("saved");
      }
    } catch (error) {
      if (alive.current) {
        setSaveState("failed");
        if (error instanceof ApiError && error.code === "draft_changed") {
          try {
            const other = await (entry.composeOnly
              ? api.askDraft(view.thread_id)
              : api.askThread(view.thread_id));
            if (
              other.draft === text &&
              contextIdentity(other.draft_context) === contextJson
            ) {
              revision.current = other.draft_revision;
              persisted.current = text;
              persistedContext.current = contextJson;
              if (latest.current === text) markSafe();
              if (contextIdentity(latestContext.current) === contextJson)
                markContextSafe();
              setSaveState("saved");
              setConflict(undefined);
              onSaved();
            } else setConflict(other);
          } catch {
            /* Keep this writing protected. */
          }
        }
      }
    } finally {
      saving.current = false;
      if (
        (persisted.current !== latest.current ||
          persistedContext.current !==
            contextIdentity(latestContext.current)) &&
        persisted.current === text &&
        persistedContext.current === contextJson
      ) {
        if (alive.current) setSaveTick((n) => n + 1);
        else await save();
      }
    }
    return revision.current > view.draft_revision;
  };
  const save = (): Promise<boolean> => {
    if (
      saving.current ||
      (persisted.current === latest.current &&
        persistedContext.current === contextIdentity(latestContext.current)) ||
      session.current !== currentSessionVersion()
    )
      return Promise.resolve(false);
    const key = draftSaveKey(session.current, view.thread_id);
    const pending = persist();
    pendingDraftSaves.set(key, pending);
    void pending.finally(() => {
      if (pendingDraftSaves.get(key) === pending) pendingDraftSaves.delete(key);
    });
    return pending;
  };
  useEffect(() => {
    if (
      draft === persisted.current &&
      persistedContext.current === contextIdentity(draftContext)
    )
      return;
    const timer = window.setTimeout(() => void save(), 450);
    return () => {
      window.clearTimeout(timer);
    };
  }, [draft, draftContext, saveTick]);
  useEffect(
    () => () => {
      void save();
    },
    [],
  );
  const moveToEnd = () => {
    const node = transcript.current;
    if (node) {
      node.scrollTop = node.scrollHeight;
      readingPlace.current = { top: node.scrollTop, end: true };
      followEnd.current = true;
    }
    setNewReply(false);
  };
  const lastReply = messages.at(-1);
  const replyRevision = `${lastReply?.conversation_id}:${lastReply?.status}:${lastReply?.saved_reply_unavailable}`;
  useLayoutEffect(() => {
    const node = transcript.current;
    const last = node?.lastElementChild;
    if (!node || !last || entry.composeOnly || !window.ResizeObserver) return;
    const observer = new ResizeObserver(() => {
      if (followEnd.current) node.scrollTop = node.scrollHeight;
    });
    observer.observe(last);
    return () => observer.disconnect();
  }, [replyRevision, pending, entry.composeOnly]);
  const seenReply = useRef(replyRevision);
  useEffect(() => {
    if (!readingReady) {
      seenReply.current = replyRevision;
      return;
    }
    if (seenReply.current === replyRevision && !pending) return;
    seenReply.current = replyRevision;
    if (followEnd.current) moveToEnd();
    else setNewReply(true);
  }, [replyRevision, pending, readingReady]);
  useEffect(() => {
    let active = true;
    const refresh = (event: Event) => {
      if (
        (event as CustomEvent<{ threadId: string }>).detail?.threadId !==
        view.thread_id
      )
        return;
      void api
        .askThread(view.thread_id)
        .then((current) => {
          if (active && session.current === currentSessionVersion())
            setMessages((all) => [
              ...new Map(
                [...all, ...current.messages].map((message) => [
                  message.conversation_id,
                  message,
                ]),
              ).values(),
            ]);
        })
        .catch(() => {
          /* Keep the current reading position and private writing. */
        });
    };
    window.addEventListener("fyralis:ask-thread-updated", refresh);
    return () => {
      active = false;
      window.removeEventListener("fyralis:ask-thread-updated", refresh);
    };
  }, [view.thread_id]);
  useEffect(() => {
    if (
      !messages.some(
        (message) =>
          message.status === "pending" || message.status === "running",
      )
    )
      return;
    let active = true;
    const timer = window.setTimeout(async () => {
      try {
        const current = await api.askThread(view.thread_id);
        if (active && session.current === currentSessionVersion())
          setMessages((all) => {
            const updates = new Map(
              current.messages.map((message) => [
                message.conversation_id,
                message,
              ]),
            );
            return all.map(
              (message) => updates.get(message.conversation_id) ?? message,
            );
          });
      } catch {
        /* Reading status never resumes inference; explicit recovery stays available. */
      }
    }, 2500);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [messages]);
  const send = async (
    text: string,
    resumeId?: string,
    explicitContext?: ReadingContext,
    preserveDraft = false,
  ) => {
    if (
      !canAsk ||
      pending ||
      (!resumeId &&
        ((entry.composeOnly &&
          ["pending", "running"].includes(view.latest_request_status ?? "")) ||
          messages.some(
            (message) =>
              message.status === "pending" || message.status === "running",
          ))) ||
      (!resumeId && workspaceExpired) ||
      (!preserveDraft && text.length > messageLimit) ||
      !text.trim() ||
      session.current !== currentSessionVersion()
    )
      return;
    onBegin();
    input.current?.focus({ preventScroll: true });
    followEnd.current = true;
    readingPlace.current = { ...readingPlace.current, end: true };
    setPending(text);
    setFailed(undefined);
    setStopNotice("");
    const version = currentSessionVersion();
    const selectedContext = preserveDraft ? explicitContext : draftContext;
    const previousMessage = messages.at(-1);
    const followUpDomain = previousMessage?.follow_up?.domain;
    const visibleReview = visibleInvoiceReview.current;
    const receivedReview = currentInvoiceTurn?.message_receipt?.workflow;
    const invoiceReview =
      visibleReview &&
      receivedReview &&
      visibleReview.authoring_id === receivedReview.authoring_id &&
      visibleReview.revision >= receivedReview.revision
        ? visibleReview
        : receivedReview;
    const invoiceBasis =
      !selectedContext && invoiceReview
        ? {
            authoring_id: invoiceReview.authoring_id,
            revision: invoiceReview.revision,
            review_digest: invoiceReview.review_digest ?? null,
          }
        : undefined;
    const submittedDraftGeneration = draftGeneration;
    const submittedContextGeneration = contextGeneration;
    const clearAcceptedDraft = () => {
      if (preserveDraft || resumeId) return;
      replaceDraft(submittedDraftGeneration, "");
      replaceContext(submittedContextGeneration, undefined);
    };
    try {
      const answer = resumeId
        ? await api.resumeAsk(resumeId, scope)
        : await api
            .ask(
              questionWithContext(text, selectedContext),
              entry.goalId,
              preserveDraft && entry.autoSend ? "quick_answer" : "auto",
              {
                thread_id: view.thread_id,
                workspace_scope: workspaceRef.current,
                parent_request_id:
                  messages.at(-1)?.conversation_id ?? view.latest_request_id,
                message_text:
                  preserveDraft && entry.autoSend
                    ? (entry.displayQuestion ?? text)
                    : text,
                message_context: selectedContext?.text.slice(0, 2200),
                invoice_context:
                  selectedContext?.invoice ??
                  messages.at(-1)?.invoice_answer?.context,
                invoice_workflow_basis: invoiceBasis,
                analytics_context:
                  selectedContext?.analytics ??
                  (!selectedContext && !entry.goalId
                    ? (previousMessage?.analytics_answer?.context ??
                      (followUpDomain ? { domain: followUpDomain } : undefined))
                    : undefined),
                goal_version_id: entry.goalVersionId,
              },
              scope,
              () => {
                if (version !== currentSessionVersion()) return;
                clearAcceptedDraft();
                onSaved();
                if (alive.current) {
                  onBookmarkAcceptedThread(view.thread_id);
                  if (
                    document.activeElement === document.body ||
                    document.activeElement?.closest(".conversation-composer")
                  )
                    input.current?.focus({ preventScroll: true });
                }
              },
            )
            .then((submitted) => advanceSubmittedWorkflow(submitted, version));
      if (version !== currentSessionVersion()) return;
      clearAcceptedDraft();
      onReply?.(answer, view.thread_id);
      if (!alive.current)
        window.dispatchEvent(
          new CustomEvent("fyralis:ask-thread-updated", {
            detail: { threadId: view.thread_id },
          }),
        );
      if (alive.current) {
        setMessages((all) =>
          all.some((m) => m.conversation_id === answer.conversation_id)
            ? all.map((message) =>
                message.conversation_id === answer.conversation_id
                  ? answer
                  : message,
              )
            : [...all, answer],
        );

        onBookmarkAcceptedThread(view.thread_id);
        onSaved();
      }
    } catch (error) {
      if (version === currentSessionVersion() && alive.current) {
        if (
          error instanceof ApiError &&
          error.code === "workspace_scope_expired"
        ) {
          setWorkspaceExpired(true);
          return;
        }
        if (error instanceof ApiError && error.code === "ask_cancelled") {
          setFailed(undefined);
          setStopNotice("Reply stopped. Your writing is preserved.");
          return;
        }
        const pendingId = pendingAskRequest(scope) ?? undefined;
        setFailed({
          text,
          id: pendingId,
          reason:
            error instanceof ApiError && error.code === "ask_cancelled"
              ? "Reply stopped. Your writing is preserved."
              : resumeId && error instanceof ApiError && error.status === 404
                ? "Your question wasn’t received. Your writing is still here; send it when you’re ready."
                : pendingId
                  ? "The connection was interrupted. We couldn’t confirm your question was received. Your writing is preserved; check before sending again."
                  : error instanceof ApiError &&
                      [
                        "conversation_changed",
                        "conversation_context_limit",
                        "invoice_question_not_supported",
                        "workspace_scope_changed",
                      ].includes(error.code)
                    ? error.message
                    : "The reply could not be completed. Your writing is preserved.",
        });
        try {
          const current = await api.askThread(view.thread_id);
          if (alive.current) {
            setMessages(current.messages);
            const confirmed = current.messages.find(
              (message) => message.conversation_id === pendingId,
            );
            if (confirmed) {
              clearAcceptedDraft();
              if (confirmed.status === "completed") {
                setFailed(undefined);
                onReply?.(confirmed, view.thread_id);
              }
            }
          }
        } catch {
          /* Original writing stays available. */
        }
      }
    } finally {
      if (alive.current) setPending(undefined);
    }
  };
  const stop = async (requestId?: string) => {
    const id = requestId ?? pendingAskRequest(scope);
    if (!id || stopping || !canAsk) return;
    setStopping(true);
    setStopNotice("");
    const version = currentSessionVersion();
    try {
      const cancelled = await api.cancelAsk(scope, id);
      const result =
        workspaceRef.current && cancelled?.status === "cancelled"
          ? cancelled
          : await api.readAskReply(id);
      if (!alive.current || version !== currentSessionVersion()) return;
      setMessages((all) => [
        ...all.filter((message) => message.conversation_id !== id),
        result,
      ]);
      if (result.status === "cancelled") {
        setFailed(undefined);
        setStopNotice("Reply stopped. Nothing else was started.");
      } else setStopNotice("The reply finished before it could be stopped.");
    } catch {
      if (alive.current && version === currentSessionVersion())
        setStopNotice(
          "Couldn’t confirm a stop. Your writing is still here; check the reply before sending again.",
        );
    } finally {
      if (alive.current) setStopping(false);
    }
  };
  useEffect(() => {
    if (entry.autoSend && entry.question && !autoSent.current) {
      autoSent.current = true;
      if (
        messages.some(
          (message) =>
            message.status === "pending" || message.status === "running",
        )
      )
        setStagedExplanation(entry.question);
      else void send(entry.question, undefined, entry.context, true);
    }
  }, []);
  return (
    <>
      {messages.length > 0 && (
        <h1 className="sr-only">Conversation with Fyralis</h1>
      )}
      <div
        className="conversation-transcript"
        hidden={entry.composeOnly}
        ref={transcript}
        tabIndex={-1}
        role="region"
        aria-label="Conversation messages"
        onScroll={() => {
          const node = transcript.current;
          if (node) {
            followEnd.current =
              node.scrollHeight - node.scrollTop - node.clientHeight < 80;
            const top = node.getBoundingClientRect().top;
            const anchor = [
              ...node.querySelectorAll<HTMLElement>("[data-message-id]"),
            ].find((row) => row.getBoundingClientRect().bottom > top);
            readingPlace.current = {
              top: node.scrollTop,
              end: followEnd.current,
              anchor: anchor?.dataset.messageId,
              offset: anchor
                ? anchor.getBoundingClientRect().top - top
                : undefined,
            };
          }
        }}
      >
        {!readingReady && <p role="status">Returning to your place…</p>}
        {historyLoading && <p role="status">Loading earlier messages…</p>}
        {earlierCursor && (
          <button
            onClick={async () => {
              try {
                const oldHeight = transcript.current?.scrollHeight ?? 0;
                const earlier = await api.askThread(
                  view.thread_id,
                  earlierCursor,
                );
                followEnd.current = false;
                setMessages((all) => [...earlier.messages, ...all]);
                setEarlierCursor(earlier.earlier_cursor);
                setEarlierError(false);
                requestAnimationFrame(() => {
                  if (transcript.current)
                    transcript.current.scrollTop +=
                      transcript.current.scrollHeight - oldHeight;
                });
              } catch {
                setEarlierError(true);
              }
            }}
          >
            Earlier messages
          </button>
        )}
        {earlierError && (
          <p role="alert">Earlier messages could not be loaded. Try again.</p>
        )}
        {!messages.length &&
          !pending &&
          !failed &&
          !earlierError &&
          !historyLoading && (
            <div className="conversation-empty">
              <h1>What would help you move forward?</h1>
              <p>
                {entry.goalId
                  ? `Ask about ${entry.title}, or think through what to do next.`
                  : "Bring a question, a concern, or something you want to think through."}
              </p>
            </div>
          )}
        {messages.map((message) => (
          <article
            className="conversation-turn"
            key={message.conversation_id}
            data-message-id={message.conversation_id}
            tabIndex={-1}
          >
            <p className="conversation-question">{message.query}</p>
            {(message.answer_as_of || message.requested_at) && (
              <p className="conversation-date">
                {message.answer_as_of ? "As of " : "Asked "}
                <time dateTime={message.answer_as_of ?? message.requested_at}>
                  {new Date(
                    (message.answer_as_of ?? message.requested_at)!,
                  ).toLocaleString(undefined, {
                    month: "short",
                    day: "numeric",
                    year: "numeric",
                    hour: "numeric",
                    minute: "2-digit",
                  })}
                </time>
              </p>
            )}
            {message.saved_reply_unavailable ? (
              <p role="status">
                This saved reply is unavailable under current access. Your
                question is preserved.
              </p>
            ) : message.status === "pending" || message.status === "running" ? (
              <p role="status">
                This reply is still pending.{" "}
                <button
                  onClick={() =>
                    void send(message.query, message.conversation_id)
                  }
                >
                  Check reply
                </button>
                {canAsk && (
                  <button
                    type="button"
                    disabled={stopping}
                    onClick={() => void stop(message.conversation_id)}
                  >
                    {stopping ? "Stopping…" : "Stop reply"}
                  </button>
                )}
              </p>
            ) : message.status === "failed" ||
              message.status === "cancelled" ? (
              <p role="status">
                {message.status === "cancelled"
                  ? "Reply stopped."
                  : "This reply could not be completed."}{" "}
                Your question is saved.
                {message.status === "failed" &&
                  message === messages.at(-1) &&
                  canAsk &&
                  !failed &&
                  !pending &&
                  !draft &&
                  !draftContext && (
                    <>
                      {" "}
                      <button
                        type="button"
                        onClick={() => {
                          setDraft(message.query);
                          input.current?.focus({ preventScroll: true });
                        }}
                      >
                        Use question again
                      </button>
                    </>
                  )}
              </p>
            ) : (
              <>
                <div className="conversation-answer">
                  <CitedAnswer
                    showSources={false}
                    segments={message.segments}
                    summary={message.summary_segment}
                    fallback={message.answer}
                    onOpenEvidence={(id, context) =>
                      onOpenEvidence(
                        id,
                        artifactCitationContext(message, id, context),
                      )
                    }
                  />
                </div>
                <AnswerSources
                  answer={message}
                  onOpenEvidence={(id, context) =>
                    onOpenEvidence(
                      id,
                      artifactCitationContext(message, id, context),
                    )
                  }
                />
                {message.invoice_answer && (
                  <div className="conversation-note">
                    <ArtifactDownload file={message.invoice_answer.source}>
                      Download the original ERP export
                    </ArtifactDownload>
                    <p>
                      {message.invoice_answer.sheet && (
                        <>Sheet {message.invoice_answer.sheet} · </>
                      )}
                      Rows{" "}
                      {Array.from(
                        new Set(
                          message.invoice_answer.rows.map((entry) => entry.row),
                        ),
                      ).join(", ")}
                    </p>
                  </div>
                )}
                {message.analytics_answer && (
                  <AnalyticsAnswerSource answer={message.analytics_answer} />
                )}
                {message.workspace_sources?.map((source) => {
                  const workflowEvidence =
                    source.kind && source.scope?.case_id
                      ? {
                          kind: source.kind,
                          caseId: source.scope.case_id,
                          subscriptionId: source.scope.subscription_id,
                          snapshotId: source.scope.snapshot_id,
                        }
                      : undefined;
                  return (
                    <button
                      type="button"
                      className="conversation-note"
                      key={`${source.evidence_id}:${source.revision}:${source.scope?.case_id ?? ""}`}
                      onClick={() =>
                        onOpenEvidence(
                          source.evidence_id,
                          workflowEvidence ? { workflowEvidence } : undefined,
                          message.workspace_scope,
                        )
                      }
                    >
                      Open {source.artifact_id ?? "original source"} · Revision{" "}
                      {source.revision}
                      {source.rows?.length
                        ? ` · Rows ${source.rows.join(", ")}`
                        : ""}
                    </button>
                  );
                })}
                {onOpenWork &&
                  message.workspace_work_ids?.map((id) => (
                    <button
                      type="button"
                      className="conversation-note"
                      key={id}
                      onClick={() => onOpenWork(id)}
                    >
                      Open related Work
                    </button>
                  ))}
                {message.staff_case_preview && (
                  <StaffCaseAskPreview
                    key={message.staff_case_preview.token}
                    review={message.staff_case_preview}
                    canActivate={canAsk}
                  />
                )}
                <ThreadReceipt
                  onOpenWork={onOpenWork}
                  answer={message}
                  showNavigation={false}
                  workflowResumeRequest={
                    resumeWorkflow?.conversationId === message.conversation_id
                      ? resumeWorkflow.request
                      : undefined
                  }
                  onWorkflowResumeHandled={onWorkflowResumeHandled}
                  onOpenEvidence={onOpenEvidence}
                  onRefresh={onRefresh}
                  onOpenGoal={(id) => onOpenGoal(id, view.thread_id)}
                  showInvoiceWorkflow={message === currentInvoiceTurn}
                  onInvoiceWorkflowChange={
                    message === currentInvoiceTurn
                      ? (workflow) => {
                          visibleInvoiceReview.current = workflow;
                        }
                      : undefined
                  }
                />
                {message.current_view && (
                  <p className="conversation-note">
                    Current saved view · refreshed when opened
                  </p>
                )}
                {message.visual_result?.type === "goal_attention" && (
                  <div className="conversation-goals">
                    {!message.visual_result.goal_ids.length && (
                      <p>No goals were returned in this saved view.</p>
                    )}
                    {message.visual_result.goal_ids.map((id) => (
                      <button
                        key={id}
                        onClick={() => onOpenGoal(id, view.thread_id)}
                      >
                        Open goal:{" "}
                        {message.visual_result?.type === "goal_attention"
                          ? (message.visual_result.goals?.find(
                              (g) => g.goal_id === id,
                            )?.title ?? goalTitle(id))
                          : goalTitle(id)}
                      </button>
                    ))}
                  </div>
                )}
                {message.visual_result?.type === "model_diff" && (
                  <div className="conversation-goals">
                    {!message.visual_result.changes.length && (
                      <p>No changes were returned in this saved view.</p>
                    )}
                    {message.visual_result.changes.map((change) => (
                      <button
                        key={change.change_id}
                        onClick={() =>
                          onOpenGoal(change.goal_id, view.thread_id)
                        }
                      >
                        {change.summary}
                      </button>
                    ))}
                  </div>
                )}
                {message.visual_result?.type === "goal_focus" && (
                  <button
                    onClick={() =>
                      onOpenGoal(
                        message.visual_result!.type === "goal_focus"
                          ? message.visual_result!.goal_id
                          : "",
                        view.thread_id,
                      )
                    }
                  >
                    Open this goal
                  </button>
                )}
                {!message.goal_id &&
                  relatedGoals?.(
                    [
                      ...new Set([
                        ...(message.segments?.flatMap((segment) =>
                          segment.citations.map((c) => c.evidence_id),
                        ) ?? []),
                        ...(message.summary_segment?.citations.map(
                          (c) => c.evidence_id,
                        ) ?? []),
                      ]),
                    ],
                    view.thread_id,
                  )}
                {message.goal_id && message.goal_id !== entry.goalId && (
                  <button
                    className="conversation-goal-link"
                    aria-label={`Open goal: ${goalTitle(message.goal_id)}`}
                    onClick={() => onOpenGoal(message.goal_id!, view.thread_id)}
                  >
                    Open goal: {goalTitle(message.goal_id)}
                  </button>
                )}
              </>
            )}
          </article>
        ))}
        {pending &&
          !messages.some(
            (message) =>
              message.query === pending &&
              (message.status === "pending" || message.status === "running"),
          ) && (
            <article className="conversation-turn">
              <p className="conversation-question">
                {entry.autoSend && pending === entry.question
                  ? (entry.displayQuestion ?? pending)
                  : pending}
              </p>
              <p role="status">Reading the relevant context…</p>
              <button
                type="button"
                disabled={stopping}
                onClick={() => void stop()}
              >
                {stopping ? "Stopping…" : "Stop reply"}
              </button>
            </article>
          )}
        {failed && (
          <div role="alert" className="conversation-error">
            {!messages.some((message) => message.query === failed.text) && (
              <p>{failed.text}</p>
            )}
            <p>{failed.reason}</p>
            <button onClick={() => void send(failed.text, failed.id)}>
              {failed.id ? "Check saved reply" : "Try reply again"}
            </button>
          </div>
        )}
      </div>
      {newReply && (
        <button className="conversation-new-reply" onClick={moveToEnd}>
          Read new reply <ReadingArrow direction="down" />
        </button>
      )}
      <form
        className="conversation-composer"
        onSubmit={(event) => {
          event.preventDefault();
          void send(draft);
        }}
      >
        {stopNotice && (
          <p role="status" className="conversation-note">
            {stopNotice}
          </p>
        )}
        {workspaceRef.current && onRemoveWorkspaceScope && (
          <div className="conversation-selection">
            <span>{entry.title}</span>
            <button type="button" onClick={onRemoveWorkspaceScope}>
              Remove workspace scope
            </button>
          </div>
        )}
        {workspaceExpired && (
          <p className="conversation-note" role="status">
            The selected workspace changed. Refresh the sources before
            continuing.{" "}
            <button
              type="button"
              onClick={() => void refreshWorkspace()}
              disabled={refreshingWorkspace}
            >
              {refreshingWorkspace
                ? "Refreshing…"
                : "Refresh workspace context"}
            </button>
          </p>
        )}
        {workspaceRefreshError && (
          <p className="conversation-note" role="alert">
            {workspaceRefreshError}
          </p>
        )}
        {entry.composeOnly &&
          ["pending", "running"].includes(view.latest_request_status ?? "") && (
            <p className="conversation-note" role="status">
              A reply is already in progress.{" "}
              <button type="button" onClick={onBegin}>
                Open conversation
              </button>
            </p>
          )}
        {stagedExplanation && (
          <div className="conversation-selection" role="status">
            <p>
              A reply is already underway. Your explanation is ready when it
              finishes.
            </p>
            <button
              type="button"
              disabled={
                !canAsk ||
                Boolean(pending) ||
                messages.some(
                  (message) =>
                    message.status === "pending" ||
                    message.status === "running",
                )
              }
              onClick={() => {
                setStagedExplanation(undefined);
                void send(stagedExplanation, undefined, entry.context, true);
              }}
            >
              Explain this
            </button>
          </div>
        )}
        {incomingContext && (
          <div className="conversation-error" role="status">
            <p>
              Your draft already includes another passage. Keep it, or start a
              separate conversation about the new passage.
            </p>
            <button type="button" onClick={() => setIncomingContext(undefined)}>
              Keep current draft
            </button>
            <button type="button" onClick={onNewThread}>
              Ask about new passage separately
            </button>
          </div>
        )}
        {!canAsk && (
          <p role="status">
            New replies are unavailable here. You can revisit conversations and
            keep writing.
          </p>
        )}
        {conflict && (
          <section
            className="conversation-error"
            aria-label="Review saved writing"
          >
            <p>
              Another tab saved a different draft. Your writing is still in the
              composer.
            </p>
            <details>
              <summary>Read the other saved draft</summary>
              <p>{conflict.draft}</p>
            </details>
            <button
              type="button"
              onClick={() => {
                revision.current = conflict.draft_revision;
                setConflict(undefined);
                void save();
              }}
            >
              Replace saved draft with my writing
            </button>
          </section>
        )}
        {draftContext && (
          <details className="conversation-selection">
            <summary>{draftContext.label}</summary>
            <p>{draftContext.text}</p>
            <button type="button" onClick={() => setDraftContext(undefined)}>
              Remove selected context
            </button>
          </details>
        )}
        <label htmlFor={`input-${view.thread_id}`} className="sr-only">
          Ask Fyralis
        </label>
        <textarea
          id={`input-${view.thread_id}`}
          ref={input}
          value={draft}
          rows={2}
          placeholder={messages.length ? "Ask a follow-up…" : "Ask Fyralis…"}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (
              event.key === "Enter" &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault();
              void send(draft);
            }
          }}
        />
        {draft.length > messageLimit && (
          <p role="alert">
            Shorten this message by {draft.length - messageLimit} characters
            {draftContext ? ", or remove the selected context" : ""}. Your
            writing is intact.
          </p>
        )}
        <div className="conversation-composer-actions">
          <span className="conversation-save" role="status">
            {saveState === "failed" && (draft || draftContext) ? (
              <>
                Writing hasn’t saved.{" "}
                <button type="button" onClick={() => void save()}>
                  Retry save
                </button>
              </>
            ) : saveState === "saving" ? (
              "Saving draft…"
            ) : unsaved || contextUnsaved ? (
              "Unsaved writing"
            ) : draft ? (
              "Draft saved"
            ) : (
              ""
            )}
          </span>
          <button
            className="primary"
            type="submit"
            disabled={
              !canAsk ||
              workspaceExpired ||
              draft.length > messageLimit ||
              !draft.trim() ||
              Boolean(pending) ||
              Boolean(
                entry.composeOnly &&
                ["pending", "running"].includes(
                  view.latest_request_status ?? "",
                ),
              ) ||
              messages.some(
                (m) => m.status === "pending" || m.status === "running",
              )
            }
            aria-label="Send to Fyralis"
          >
            Send <ProductIcon name="send" size={16} />
          </button>
        </div>
      </form>
    </>
  );
}

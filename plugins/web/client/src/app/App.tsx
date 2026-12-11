import { MediaOriginal } from "./MediaOriginal";
import { ArtifactDownload } from "./ArtifactDownload";
import { HumanQuestions } from "./HumanQuestions";
import { AskConversation, type ConversationEntry } from "./AskConversation";
import { privateWritingIdentity, sessionIdentity } from "../api/session";
import { HomeReplyHandoff, HomeWorkAttention } from "./HomeWorkAttention";
import { WorkHub } from "./WorkHub";
import { StaffCases } from "./StaffCases";
import { StaffQuestions } from "./StaffQuestions";
import { CommitmentQueue } from "./CommitmentQueue";
import { InvoicePilot } from "./InvoicePilot";
import { AnalyticsWorkspace } from "./AnalyticsWorkspace";
import {
  canOpenWorkspaceEntry,
  ShauryaNavigation,
  ShauryaWorkflowDirectory,
  useShauryaIndex,
} from "./ShauryaNavigation";
import { WorkflowWorkspace } from "./WorkflowWorkspace";
import { ShauryaInbox, useWorkspaceAttention } from "./ShauryaInbox";
import { MorningBrief } from "./MorningBrief";
import { BusinessUnderstanding } from "./BusinessUnderstanding";
import { StaffPresetSetup } from "./StaffPresetSetup";
import { isAssignment } from "./WorkAssignment";
import { CapabilityRequests, type PreparedRequest } from "./CapabilityRequests";
import { RuntimeSettingsDialog } from "./RuntimeSettings";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type {
  AskResponse,
  DecisionOption,
  DelegationVersion,
  GoalCondition,
  GoalFocus,
  GoalSummary,
  ScenarioVersion,
  WorkFrame,
  ProductSession,
} from "../model";
import {
  bindDecisionHistoryScope,
  decisionAtLocation,
  resetIdentityNavigation,
  setWorkspaceSourceParams,
  useUI,
  workspaceHref,
  workspaceSourceParams,
  workspaceWorkflowTitle,
  type ProductSection,
  type WorkspaceLocation,
  type WorkspaceWorkflow,
} from "../state/ui";
import { workflowWorkspaceKind } from "../api/workflowWorkspace";
import {
  ApiError,
  api,
  pendingAskRequest,
  savedAskRequest,
  clearSavedAskRequest,
  activateBrowserSession,
  cancelBrowserLogin,
  type WorkspaceAskScope,
} from "../api/client";
import {
  useCommitDecision,
  useAcceptNext,
  useAsk,
  useCompany,
  useDecision,
  useEvidence,
  useDelegations,
  useFocus,
  useLogin,
  useLogout,
  useMarkNotificationRead,
  useOutcomes,
  useProductEvents,
  usePersonalGoals,
  useResolveNext,
  useRefreshBrief,
  useScenarios,
  useSession,
  useSessionGuard,
  useSetGoalPinned,
  useTransitionDelegation,
  useTransitionScenario,
  useWaiting,
  useOperation,
  useScenarioComparison,
} from "./useProductData";
import { useDialogFocus } from "./useDialogFocus";
import { GoalHome } from "./GoalHome";
import { ForwardIcon } from "./GoalVisuals";
import { PersonalGoalHome, personalCompany } from "./PersonalGoalHome";
import { GoalConnections } from "./GoalConnections";
import {
  GoalDraftProvider,
  useGoalDraft,
  useUnsavedGoalDrafts,
  useDraftRecovery,
  useWritingPersistence,
} from "./GoalDrafts";
import { DraftRecovery } from "./DraftRecovery";
import {
  assignmentDraftKey,
  assignmentDraftRecovery,
  type DraftRecovery as PrivateDraftRecovery,
} from "./goalReplies";
import { GoalBrief } from "./GoalBrief";
import type { GoalExplainRequest } from "./GoalExplainButton";
import { ProductIcon, FyralisMark } from "./ProductIcon";
import { homeAttention, type GoalAttentionIntent } from "./homeAttention";
import {
  FactualClarifications,
  GoalOutcomes,
  GoalContext,
  GoalEditor,
} from "./GoalFeedback";
import { GoalUpdates } from "./GoalUpdates";
import { ConversationReceipt } from "./ConversationReceipt";
import {
  SourceReading,
  matchingSourcePassages,
  SourceFinder,
  sourceReading,
  workflowOriginal,
  type SourceContext,
} from "./SourceReading";
import { AnswerSources, CitedAnswer } from "./CitedAnswer";
import { conversationContext } from "./answerContext";
import {
  questionWithContext,
  selectedPassage,
  type ReadingContext,
} from "./readingContext";
import { AnswerProgress } from "./AnswerProgress";
import "../design/ask-reading.css";
import "../design/digestible.css";
import "../design/ask-dock.css";
import "../design/priority-surfaces.css";
import { ExactDecisionReview, readExactDecision } from "./ExactDecisionReview";
import { AnswerGoalLinks } from "./AnswerGoalLinks";
import { goalsUsingEvidence, type AnswerGoalRecord } from "./answerGoals";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";
import { goalDecisions } from "./goalStructure";
import { briefDate, goalTitle, recordExcerpt } from "./goalPresentation";
import { fixture } from "./useProductData";

const conditionFor = (
  goal: GoalSummary,
  _reviewIds: Set<string>,
): GoalCondition =>
  goal.presentation_condition ??
  (goal.status === "closed" && goal.close_reason === "achieved"
    ? "achieved"
    : "unknown");

const creationLabel = (goal: GoalSummary) =>
  goal.creation_method === "automatically_extracted"
    ? "Automatically extracted"
    : "Added explicitly";

type SourceOrigin = {
  id: string;
  context?: SourceContext;
  query: string;
  scrollTop: number;
  section: string;
  goalId?: string;
  protectedReview: boolean;
  utility?: ReturnType<typeof useUI.getState>["utility"];
};

function conversationAtLocation(
  workspace = false,
): ConversationEntry | undefined {
  const params = new URLSearchParams(window.location.search);
  const id = params.get("thread");
  if (id)
    return {
      key: id,
      threadId: id,
      focusRequestId: params.get("reply") ?? undefined,
      title: "Back to your work",
    };
  if (
    workspace &&
    params.get("view") === "ask" &&
    params.get("mode") === "history" &&
    !params.has("panel")
  )
    return { key: "workspace-history", title: "Your company", history: true };
}

function threadScopeKey(goalId?: string, workspace?: WorkspaceAskScope) {
  if (workspace)
    return JSON.stringify([workspace.subscription_id, workspace.case_id]);
  return goalId ?? "company";
}

function sourceContextAtLocation(
  params: URLSearchParams,
): SourceContext | undefined {
  const workflow = workflowWorkspaceKind.safeParse(
    params.get("sourceWorkflow"),
  );
  const subscriptionId = params.get("sourceSubscription");
  const snapshotId = params.get("sourceSnapshot");
  if (!workflow.success || !subscriptionId || !snapshotId) {
    const askRequestId = params.get("sourceAskRequest");
    return askRequestId ? { askRequestId } : undefined;
  }
  const base = { kind: workflow.data, subscriptionId, snapshotId };
  if (params.get("sourceCoverage") === "1")
    return { workflowEvidence: { ...base, coverage: true } };
  const caseId = params.get("sourceCase");
  if (caseId) return { workflowEvidence: { ...base, caseId } };
  const metricId = params.get("sourceMetric");
  const recordId = params.get("sourceRecord");
  if (metricId && recordId)
    return { workflowEvidence: { ...base, metricId, recordId } };
}

export function App() {
  useSessionGuard();
  const session = useSession();
  const [owner, setOwner] = useState<string | null>(null);
  const nextOwner = session.isSuccess
    ? privateWritingIdentity(session.data)
    : null;
  if (nextOwner && nextOwner !== owner) {
    if (owner) {
      const url = new URL(window.location.href);
      url.searchParams.delete("thread");
      url.searchParams.delete("ask");
      window.history.replaceState({}, "", url.pathname + url.search + url.hash);
    }
    setOwner(nextOwner);
  }
  useEffect(() => {
    const reset = () => setOwner(null);
    window.addEventListener("fyralis:signed-out", reset);
    return () => window.removeEventListener("fyralis:signed-out", reset);
  }, []);
  return (
    <GoalDraftProvider
      key={owner ?? "signed-out"}
      owner={owner ?? undefined}
      scope={session.isSuccess ? sessionIdentity(session.data) : null}
      persistAssignment={
        session.isSuccess &&
        session.data.operations?.shaurya_workspace === true &&
        session.data.operations.shaurya_workflow_home === true &&
        session.data.operations.work === true &&
        session.data.operations.ask === true
      }
    >
      <SessionGate previousIdentity={owner} />
    </GoalDraftProvider>
  );
}

function SessionGate({
  previousIdentity,
}: {
  previousIdentity: string | null;
}) {
  const session = useSession();
  const client = useQueryClient();
  const writing = useUnsavedGoalDrafts();
  const [pendingIdentity, setPendingIdentity] = useState<ProductSession | null>(
    null,
  );
  const [cancelError, setCancelError] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const pendingHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (pendingIdentity) pendingHeading.current?.focus();
  }, [pendingIdentity]);
  const accept = (next: ProductSession) => {
    if (previousIdentity && privateWritingIdentity(next) !== previousIdentity)
      resetIdentityNavigation();
    activateBrowserSession(next);
    client.setQueryData(["session"], next);
  };
  const login = useLogin((next) => {
    if (
      writing &&
      previousIdentity &&
      privateWritingIdentity(next) !== previousIdentity
    )
      setPendingIdentity(next);
    else {
      accept(next);
    }
  });
  const [operatorSecret, setOperatorSecret] = useState("");
  if (pendingIdentity)
    return (
      <main className="session-screen">
        <div className="session-unavailable session-switch">
          <h1 ref={pendingHeading} tabIndex={-1}>
            Sign in as another person?
          </h1>
          <p>
            Your unsent writing belongs to the previous person. Continuing
            discards that writing from this page.
          </p>
          <button
            className="primary"
            disabled={cancelling}
            onClick={() => {
              accept(pendingIdentity);
            }}
          >
            Discard writing and continue
          </button>
          <button
            className="session-cancel"
            disabled={cancelling}
            onClick={() => {
              setCancelError(false);
              setCancelling(true);
              void cancelBrowserLogin(pendingIdentity)
                .then(() => {
                  setPendingIdentity(null);
                  void client.resetQueries({
                    queryKey: ["session"],
                    exact: true,
                  });
                })
                .catch(() => setCancelError(true))
                .finally(() => setCancelling(false));
            }}
          >
            Cancel sign-in
          </button>
          {cancelError && (
            <p role="alert">Could not cancel sign-in. Try again.</p>
          )}
        </div>
      </main>
    );
  if (session.isLoading)
    return (
      <div className="session-screen">
        <p>Opening Fyralis…</p>
      </div>
    );
  if (
    session.isError &&
    (!(session.error instanceof ApiError) || session.error.status !== 401)
  )
    return (
      <main className="session-screen">
        <div className="session-unavailable">
          <span className="brand-mark">
            <FyralisMark />
          </span>
          <h1>Fyralis is temporarily unavailable</h1>
          <p>The protected browser session could not be reached.</p>
          <button className="primary" onClick={() => session.refetch()}>
            Retry
          </button>
        </div>
      </main>
    );
  if (session.isError)
    return (
      <main className="session-screen">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            login.mutate(operatorSecret, {
              onSuccess: () => setOperatorSecret(""),
            });
          }}
        >
          <span className="brand-mark">
            <FyralisMark />
          </span>
          <h1>Open Fyralis</h1>
          <p>
            Enter your individual access secret to open your protected
            workspace.
            {writing &&
              " Sign in as the same person to recover your unsent writing on this page."}
          </p>
          <input
            autoFocus
            type="password"
            autoComplete="current-password"
            aria-label="Operator access secret"
            aria-invalid={login.isError || undefined}
            aria-describedby={login.isError ? "access-secret-error" : undefined}
            value={operatorSecret}
            onChange={(event) => setOperatorSecret(event.target.value)}
          />
          <button
            className="primary"
            disabled={!operatorSecret || login.isPending}
          >
            {login.isPending ? "Opening…" : "Continue"}
          </button>
          {login.isError && (
            <p className="local-error" id="access-secret-error" role="alert">
              The access secret was not accepted.
            </p>
          )}
        </form>
      </main>
    );
  return <ProductApp />;
}

function ProductApp() {
  const visibleThread = useRef<
    | {
        entryKey: string;
        id: string;
        goalId?: string;
        workspace?: WorkspaceAskScope;
      }
    | undefined
  >(undefined);
  const sourceConversation = useRef<
    { sourceId: string; threadId?: string; goalId?: string } | undefined
  >(undefined);
  const replyThreads = useRef(
    new Map<string, { threadId: string; goalId?: string; title: string }>(),
  );
  const activeThreads = useRef(new Map<string, string>());
  const localThreads = useRef(new Set<string>());
  const adoptedAnswers = useRef(new Set<string>());
  const [conversationReturn, setConversationReturn] =
    useState<ConversationEntry>();
  const session = useSession();
  const shaurya =
    session.isSuccess && session.data.operations?.shaurya_workspace === true;
  const workflowHome =
    shaurya && session.data.operations?.shaurya_workflow_home === true;
  const morningBrief =
    shaurya && session.data.operations?.shaurya_morning_brief === true;
  const workspaceIdentity = session.data ? sessionIdentity(session.data) : "";
  // Restore open decision overlays only for this mounted signed identity.
  const decisionHistoryScope = useMemo(
    () => crypto.randomUUID(),
    [workspaceIdentity],
  );
  useLayoutEffect(
    () =>
      shaurya ? bindDecisionHistoryScope(decisionHistoryScope) : undefined,
    [shaurya, decisionHistoryScope],
  );
  const decisionFromHistory = decisionAtLocation(decisionHistoryScope);
  const [conversationEntry, setConversationEntry] = useState(() =>
    conversationAtLocation(shaurya),
  );
  const activeEntryKey = useRef(conversationEntry?.key);
  activeEntryKey.current = conversationEntry?.key;
  const conversationOpener = useRef<HTMLElement | null>(null);
  const removeThreadBookmark = () => {
    const url = new URL(window.location.href);
    url.searchParams.delete("thread");
    url.searchParams.delete("reply");
    if (shaurya) url.searchParams.delete("mode");
    window.history.replaceState({}, "", url.pathname + url.search + url.hash);
  };
  const bookmarkAcceptedWorkspaceThread = (id: string) => {
    const url = new URL(window.location.href);
    if (url.searchParams.get("thread") === id) return;
    for (const key of ["ask", "reply", "mode"]) url.searchParams.delete(key);
    url.searchParams.set("thread", id);
    window.history.pushState({ shauryaThread: true }, "", url);
  };
  const openConversation = (
    entry: Omit<ConversationEntry, "key">,
    opener?: HTMLElement,
  ) => {
    if (entry.savedAnswer)
      adoptedAnswers.current.add(entry.savedAnswer.conversation_id);
    if (
      conversationEntry?.autoSend &&
      entry.autoSend &&
      conversationEntry.goalId === entry.goalId &&
      conversationEntry.question === entry.question
    )
      return;
    deferReply.current = true;
    conversationOpener.current =
      opener ?? (document.activeElement as HTMLElement);
    const id =
      entry.threadId ??
      (entry.history ||
      entry.savedAnswer ||
      entry.context?.invoice ||
      entry.context?.analytics
        ? undefined
        : activeThreads.current.get(
            threadScopeKey(entry.goalId, entry.workspace),
          ));
    const localThread = Boolean(id && localThreads.current.has(id));
    const writing = localThread
      ? privateWriting.entries.find(
          ([key, draft]) =>
            key.endsWith(":draft") && draft.recovery?.threadId === id,
        )
      : undefined;
    const context = localThread
      ? privateWriting.entries.find(
          ([key, draft]) =>
            key.endsWith(":context") && draft.recovery?.threadId === id,
        )
      : undefined;
    setConversationEntry({
      ...entry,
      threadId: id,
      localThread,
      recoveredDraft:
        entry.recoveredDraft ??
        (localThread
          ? {
              text: writing ? String(writing[1].value) : "",
              context: context?.[1].value as ReadingContext | undefined,
            }
          : undefined),
      key: crypto.randomUUID(),
    });
  };
  const rememberConversation = (threadId?: string) => {
    if (!conversationEntry || conversationEntry.composeOnly) return;
    const active =
      visibleThread.current?.entryKey === conversationEntry.key
        ? visibleThread.current
        : undefined;
    const id = threadId ?? active?.id ?? conversationEntry.threadId;
    if (conversationEntry.history && !id) return;
    const writing = privateWriting.entries.find(
      ([key, entry]) =>
        key.endsWith(":draft") && entry.recovery?.threadId === id,
    );
    const context = privateWriting.entries.find(
      ([key, entry]) =>
        key.endsWith(":context") && entry.recovery?.threadId === id,
    );
    setConversationReturn({
      ...conversationEntry,
      threadId: id,
      goalId: active?.goalId ?? conversationEntry.goalId,
      workspace: active?.workspace ?? conversationEntry.workspace,
      autoSend: false,
      question: undefined,
      history: false,
      recoveredDraft: {
        text: writing ? String(writing[1].value) : "",
        context: context?.[1].value as ReadingContext | undefined,
      },
    });
  };
  const closeConversation = () => {
    const origin = sourceAskOrigin.current;
    if (
      origin &&
      conversationEntry?.returnLabel === "Back to source" &&
      conversationEntry.context?.evidenceId === origin.id &&
      origin.section === ui.section &&
      origin.goalId === ui.selectedGoalId
    ) {
      sourceRestore.current = origin.scrollTop;
      setSourceQuery(origin.query);
      setSourceContext(origin.context);
      setSourceId(origin.id);
      return;
    }
    rememberConversation();
    if (shaurya && window.history.state?.shauryaThread) {
      window.history.back();
      return;
    }
    removeThreadBookmark();
    setConversationEntry(undefined);
  };
  useLayoutEffect(() => {
    if (conversationEntry) return;
    const restore = () => {
      if (window.getSelection()?.isCollapsed === false) return;
      if (useUI.getState().selectedDecisionId) return;
      if (
        document.activeElement &&
        document.activeElement !== document.body &&
        !document.activeElement.closest(".ask-conversation")
      )
        return;
      const review = document.activeElement?.closest(
        '[role="dialog"][aria-modal="true"]',
      );
      if (review && !review.closest("[hidden],.workspace-hidden")) return;
      const opener = conversationOpener.current;
      const target =
        opener &&
        opener !== document.body &&
        opener.isConnected &&
        !opener.closest("[hidden],.workspace-hidden")
          ? opener
          : [...document.querySelectorAll<HTMLElement>(".ask-launcher")].find(
              (node) => !node.closest("[hidden],.workspace-hidden"),
            );
      target?.focus({ preventScroll: true });
    };
    restore();
    const frame = requestAnimationFrame(restore);
    return () => cancelAnimationFrame(frame);
  }, [conversationEntry]);
  const queryClient = useQueryClient();
  useProductEvents();
  const route = useUI();
  const workspaceRoute =
    route.section === "ask" ||
    route.section === "workflow" ||
    route.section === "alerts" ||
    route.section === "understanding";
  const params = new URLSearchParams(window.location.search);
  const defaultWorkspace =
    route.section === "home" &&
    !route.utility &&
    !route.inspectorOpen &&
    !["view", "goal", "home", "work", "ask"].some((key) => params.has(key));
  const briefRoute =
    route.section === "brief" ||
    (morningBrief &&
      (params.get("view") === "morning-brief" ||
        (defaultWorkspace &&
          !["thread", "reply", "approval"].some((key) => params.has(key)) &&
          (!params.has("source") || Boolean(decisionFromHistory)))));
  const ui = briefRoute
    ? { ...route, section: "brief" as const }
    : !shaurya && workspaceRoute
      ? { ...route, section: "home" as const }
      : route;
  const returnToBrief =
    morningBrief &&
    ui.section === "workflow" &&
    window.history.state?.fromMorningBrief === true;
  const askLanding =
    shaurya &&
    !ui.utility &&
    !ui.inspectorOpen &&
    (ui.section === "ask" || (!briefRoute && defaultWorkspace));
  const initialSavedAnswer = useRef({
    id: savedAskRequest(),
    section: ui.section,
    goalId: ui.selectedGoalId,
    homeFilter: ui.homeFilter,
  });
  const unsavedDrafts = useUnsavedGoalDrafts();
  const privateWriting = useDraftRecovery();
  const privateWritingCount = useRef(privateWriting.entries.length);
  privateWritingCount.current = privateWriting.entries.length;
  const [followUpResume, setFollowUpResume] = useState<
    PrivateDraftRecovery & { request: number }
  >();
  const followUpResumeSequence = useRef(0);
  const [unsavedRequests, setUnsavedRequests] = useState(false);
  const [privateWorkResume, setPrivateWorkResume] = useState(0);
  const [privateRequestResume, setPrivateRequestResume] = useState(0);
  const [operationalAttentionCount, setOperationalAttentionCount] = useState(0);
  const [attentionRequest, setAttentionRequest] = useState<{
    providerId: string;
    requestId: string;
    request: number;
  }>();
  const attentionRequestSequence = useRef(0);
  const [preparedRequest, setPreparedRequest] = useState<PreparedRequest>();
  const preparedRequestSequence = useRef(0);
  const [confirmSignOut, setConfirmSignOut] = useState(false);
  const [showDrafts, setShowDrafts] = useState(false);
  const [showRuntimeSettings, setShowRuntimeSettings] = useState(false);
  const [homeGoalAttention, setHomeGoalAttention] =
    useState<GoalAttentionIntent>();
  const homeNavigationSequence = useRef(0);
  useEffect(() => {
    if (
      homeGoalAttention &&
      (!ui.inspectorOpen || ui.selectedGoalId !== homeGoalAttention.goalId)
    )
      setHomeGoalAttention(undefined);
  }, [ui.selectedGoalId, ui.inspectorOpen]);
  const signOutRef = useRef<HTMLDivElement>(null);
  useDialogFocus(signOutRef, confirmSignOut, () => setConfirmSignOut(false));
  const identity = useRef<{
    actor?: string | null;
    company?: string;
    person?: string;
  }>({});
  const writes = useOperation("company_write");
  const canAsk = useOperation("ask");
  const canReadUnderstanding = useOperation("understanding");
  const canUseModelAsk = canAsk && !workflowHome;
  const canRefresh = useOperation("assessment_refresh");
  const canNext = useOperation("next_resolve");
  const canAcceptNext = useOperation("next_accept");
  const canDecision = useOperation("decision_commit");
  const canRoute = useOperation("route_transition");
  const canDelegation = useOperation("delegation_transition");
  const canCreate = useOperation("goal_create");
  const canRevise = useOperation("goal_revise");
  const canBrowseWork = useOperation("work_read");
  const canTrackCommitments = useOperation("commitment_tracking");
  const canRunWork = useOperation("work");
  const canUseStaffInbox =
    session.isSuccess &&
    session.data.operations?.simulated_staff_questions === true;
  const canUseWebStaffInbox =
    session.data?.operations?.web_staff_questions === true;
  const canReviewStaffCases =
    session.isSuccess &&
    session.data.operations?.staff_case_subscriptions === true;
  const staffIdentity =
    session.data?.session_context ?? session.data?.actor_object_id ?? "";
  const workspaceIndex = useShauryaIndex(shaurya, workspaceIdentity);
  const workspaceAttention = useWorkspaceAttention(workspaceIdentity, shaurya);
  const workspaceIndexData = workspaceIndex.isSuccess
    ? workspaceIndex.data
    : undefined;
  const workflowIndexEntry = workspaceIndexData?.workflows.find(
    ({ kind }) => kind === ui.workflow,
  );
  const canOpenWork =
    canRunWork ||
    canBrowseWork ||
    canTrackCommitments ||
    canUseStaffInbox ||
    canUseWebStaffInbox ||
    canReviewStaffCases;
  const [goalEditor, setGoalEditor] = useState<"new" | "edit">();
  const [catalogSearch, setCatalogSearch] = useState(
    new URLSearchParams(window.location.search).get("search") ?? "",
  );
  const [catalogPinned, setCatalogPinned] = useState(
    new URLSearchParams(window.location.search).get("filter") === "pinned",
  );
  const [companyContextRequested, setCompanyContextRequested] = useState(false);
  const company = useCompany(
    fixture() ||
      (companyContextRequested && ui.inspectorOpen) ||
      ui.utility === "notifications" ||
      (ui.section === "goals" && !ui.selectedGoalId),
    ui.section === "goals" ? catalogSearch : "",
    ui.section === "goals" && catalogPinned,
    ui.section === "goals",
  );
  const waiting = useWaiting();
  useEffect(() => {
    if (
      !canDecision ||
      ui.homeFilter !== "decisions" ||
      !waiting.isSuccess ||
      !waiting.data
    )
      return;
    const url = new URL(window.location.href);
    const id = url.searchParams.get("approval");
    if (!id) return;
    url.searchParams.delete("approval");
    window.history.replaceState(window.history.state, "", url);
    if (waiting.data.some((item) => item.item_id === id))
      useUI.getState().openDecision(id);
  }, [canDecision, ui.homeFilter, waiting.isSuccess, waiting.data]);
  const updates = useCompany(ui.utility === "notifications");
  const focus = useFocus(ui.selectedGoalId);
  const outcomes = useOutcomes(ui.selectedGoalId);
  const [lastOpened, setLastOpened] = useState<GoalFocus>();
  useEffect(() => {
    if (focus.isError) {
      setLastOpened((previous) =>
        previous?.goal.goal_id === ui.selectedGoalId ? undefined : previous,
      );
    } else if (focus.data && focus.data.goal.goal_id === ui.selectedGoalId) {
      setLastOpened(focus.data);
    }
  }, [focus.data, focus.isError, ui.selectedGoalId]);
  const resolveNext = useResolveNext();
  const refreshBrief = useRefreshBrief();
  const acceptNext = useAcceptNext();
  const decision = useDecision(ui.selectedDecisionId);
  const exactApproval = readExactDecision(decision.data);
  const decisionQuestion = exactApproval?.title ?? decision.data?.question;
  const decisionOptions = decision.data?.options ?? [];
  const approvalOptions = exactApproval
    ? [
        ...decisionOptions.filter((option) => option.option_id !== "approve"),
        ...decisionOptions.filter((option) => option.option_id === "approve"),
      ]
    : decisionOptions;
  const [sourceId, setSourceId] = useState<string | undefined>(() =>
    shaurya ? params.get("source") || undefined : undefined,
  );
  const [sourceContext, setSourceContext] = useState(() =>
    shaurya ? sourceContextAtLocation(params) : undefined,
  );
  const [sourceQuery, setSourceQuery] = useState("");
  const sourceAskOrigin = useRef<SourceOrigin | undefined>(undefined);
  const sourceRestore = useRef<number | undefined>(undefined);
  const openSource = (id: string, context?: SourceContext) => {
    if (shaurya) {
      const url = new URL(window.location.href);
      if (
        briefRoute &&
        context?.workflowEvidence &&
        !url.searchParams.has("view")
      )
        url.searchParams.set("view", "morning-brief");
      setWorkspaceSourceParams(
        url,
        id,
        context?.workflowEvidence,
        context?.askRequestId,
      );
      if (url.href !== window.location.href)
        window.history.pushState(
          { ...window.history.state, shauryaSource: true },
          "",
          url,
        );
    }
    sourceConversation.current = undefined;
    sourceRestore.current = undefined;
    setSourceQuery("");
    setSourceContext(context);
    setSourceId(id);
  };
  const [sourceSelection, setSourceSelection] = useState<string>();
  useEffect(() => setSourceSelection(undefined), [sourceId]);
  useEffect(() => {
    if (!shaurya) return;
    const restore = () => {
      const restoredParams = new URLSearchParams(window.location.search);
      const nextSource = restoredParams.get("source") || undefined;
      setSourceId(nextSource);
      setSourceContext(sourceContextAtLocation(restoredParams));
      setSourceQuery("");
      setConversationEntry((current) => {
        const next = conversationAtLocation(true);
        const active = visibleThread.current;
        if (
          next?.threadId &&
          current?.key === active?.entryKey &&
          next.threadId === active?.id &&
          !current?.composeOnly
        )
          return current;
        return next;
      });
    };
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, [shaurya]);
  const source = useEvidence(
    sourceId,
    sourceContext?.workflowEvidence,
    shaurya ? sourceContext?.askRequestId : undefined,
    ui.section === "understanding" ? workspaceIdentity : undefined,
  );
  const citedArtifact = source.data?.artifact;
  const sourceView = source.data
    ? sourceReading(source.data, sourceContext?.humanReport)
    : undefined;
  const acceptedOriginal = source.data
    ? workflowOriginal(source.data, sourceContext?.workflowEvidence)
    : undefined;
  const sourceClaim = sourceContext?.claim && (
    <details className="source-claim" open={!acceptedOriginal}>
      <summary>Claim being checked</summary>
      <p>{sourceContext.claim}</p>
    </details>
  );
  const [reviewedChoice, setChoiceToConfirm] = useState<{
    option: DecisionOption;
    decision: NonNullable<typeof decision.data>;
  }>();
  const choiceToConfirm = reviewedChoice?.option;
  const changedDuringReview = Boolean(
    reviewedChoice &&
    (decision.data?.version !== reviewedChoice.decision.version ||
      decision.data?.decision_id !== reviewedChoice.decision.decision_id ||
      decision.data?.status !== "open"),
  );
  const [utilityChoice, setUtilityChoice] = useState<
    | {
        kind: "scenario";
        scenario: ScenarioVersion;
        action: "accept" | "reject";
      }
    | {
        kind: "delegation";
        delegation: DelegationVersion;
        action: "accept" | "revoke";
      }
  >();
  const commitDecision = useCommitDecision();
  const scenarios = useScenarios(
    ui.utility === "scenarios" || Boolean(ui.selectedGoalId),
  );
  const transitionScenario = useTransitionScenario();
  const scenarioComparison = useScenarioComparison(
    utilityChoice?.kind === "scenario"
      ? utilityChoice.scenario.scenario_id
      : undefined,
  );
  const delegations = useDelegations(ui.utility === "delegations");
  const transitionDelegation = useTransitionDelegation();
  const ask = useAsk();
  const [goalExplanation, setGoalExplanation] = useState<
    GoalExplainRequest & {
      goalId: string;
      goalVersionId: string;
      title: string;
      section: typeof ui.section;
      context: ReadingContext;
    }
  >();
  const explanationInFlight = useRef(false);
  const explanationOpener = useRef<HTMLElement | null>(null);
  const explanationScreen = Boolean(
    goalExplanation && !ask.data && (ask.isPending || ask.isError),
  );
  const [earlierAnswers, setEarlierAnswers] = useState<AskResponse[]>([]);
  const [resumeWorkflow, setResumeWorkflow] = useState<{
    workflowId: string;
    conversationId: string;
    request?: number;
  }>();
  const workflowResumeSequence = useRef(0);
  const isResumingWorkflow = (answer: AskResponse) =>
    resumeWorkflow?.conversationId === answer.conversation_id &&
    resumeWorkflow.workflowId ===
      answer.message_receipt?.workflow?.authoring_id;
  const workflowResumeHandled = (request: number) =>
    setResumeWorkflow((current) =>
      current?.request === request
        ? { ...current, request: undefined }
        : current,
    );
  const deniedAnswer =
    ask.error instanceof ApiError && [401, 403, 404].includes(ask.error.status);
  const displayedAnswer =
    ask.data ??
    (!explanationScreen && !deniedAnswer && (ask.isPending || ask.isError)
      ? earlierAnswers.at(-1)
      : undefined);
  const longAnswerMessage = Boolean(
    displayedAnswer &&
    (displayedAnswer.query.length > 120 ||
      displayedAnswer.query.includes("\n")),
  );
  const answerMessagePreview =
    displayedAnswer?.query.replace(/\s+/g, " ").trim() ?? "";
  const answerFirstLine = displayedAnswer?.query
    .split(/\r?\n/)
    .find((line) => line.trim())
    ?.trim();
  const answerHeading =
    answerFirstLine && answerFirstLine.length <= 120
      ? answerFirstLine
      : "Ask Fyralis";
  useEffect(() => {
    if (deniedAnswer) setEarlierAnswers([]);
  }, [deniedAnswer]);
  const recoveredAsk = useRef<string | null>(null);
  const savedAskId = savedAskRequest();
  const failedSavedAskId =
    ask.isError && ask.variables?.resumeId === savedAskId ? savedAskId : null;
  useEffect(() => {
    const resumeId = pendingAskRequest() ?? savedAskId;
    if (!resumeId) {
      recoveredAsk.current = null;
      return;
    }
    if (goalExplanation || ask.isPending || recoveredAsk.current === resumeId)
      return;
    recoveredAsk.current = resumeId;
    if (ask.data?.conversation_id === resumeId) return;
    ask.mutate(
      { question: "", resumeId },
      {
        onSuccess: (answer) => {
          retainSavedAskScope(answer, resumeId);
          const now = useUI.getState();
          const openSaved =
            initialSavedAnswer.current.id === resumeId &&
            now.section === initialSavedAnswer.current.section &&
            now.selectedGoalId === initialSavedAnswer.current.goalId &&
            now.homeFilter === initialSavedAnswer.current.homeFilter &&
            !(now.section === "work" && now.selectedWorkId) &&
            !now.askOpen &&
            !now.utility &&
            !deferReply.current &&
            privateWritingCount.current === 0 &&
            !answer.message_work_id &&
            !answer.message_receipt?.work &&
            !answer.message_receipt?.workflow;
          initialSavedAnswer.current.id = null;
          // Only the native request's selected identity restores Work context. An answer
          // may attach newly created work without having been a question about that work.
          if (answer.message_work_id) {
            const workId = answer.message_work_id;
            setAskWorkId(workId);
            setAskScopeOverride(null);
            setIncomingReading({
              scope: `work:${workId}`,
              context: {
                workId,
                label: "Selected work",
                text: `Selected work reference: ${workId}. Resolve its current native record before answering.`,
              },
              initialQuestion: "",
            });
            if (now.section !== "work" || !now.selectedWorkId)
              useUI.getState().selectWork(workId);
          }
          deferReply.current = !openSaved;
          if (openSaved && !fixture()) {
            openConversation({
              threadId: answer.thread_id,
              focusRequestId: answer.thread_id
                ? answer.conversation_id
                : undefined,
              savedAnswer: answer.thread_id ? undefined : answer,
              goalId: answer.goal_id ?? undefined,
              title: answer.goal_id
                ? titleForGoal(answer.goal_id)
                : "Your company",
            });
            setExploringAnswer(true);
          } else setExploringAnswer(!openSaved);
        },
      },
    );
  }, [
    canAsk,
    savedAskId,
    ask.isPending,
    ask.data?.conversation_id,
    goalExplanation,
  ]);
  const [exploringAnswer, setExploringAnswer] = useState(false);
  const deferReply = useRef(false);
  const personal = usePersonalGoals(
    ui.section === "home" &&
      !ui.selectedGoalId &&
      (exploringAnswer || (!displayedAnswer && (!savedAskId || ask.isError))),
  );
  const openingSavedAnswer = Boolean(
    initialSavedAnswer.current.id &&
    savedAskId &&
    !displayedAnswer &&
    !ask.isError &&
    !exploringAnswer &&
    !ui.askOpen &&
    ui.section === "home" &&
    !ui.selectedGoalId,
  );
  useEffect(() => {
    // A saved work receipt remains accessible while exploring another view.
    if (savedAskRequest()) {
      if (ask.data) setExploringAnswer(true);
    } else if (!exploringAnswer && !ask.isPending && !pendingAskRequest()) {
      ask.reset();
      setEarlierAnswers([]);
    }
  }, [ui.section, ui.selectedGoalId, ask.reset]);
  useEffect(() => {
    if (!deferReply.current) setExploringAnswer(false);
    deferReply.current = false;
  }, [ask.data?.conversation_id]);
  const markNotificationRead = useMarkNotificationRead();
  const setGoalPinned = useSetGoalPinned();
  const logout = useLogout();
  const [askScopeOverride, setAskScopeOverride] = useState<string | null>();
  const [askWorkSelection, setAskWorkId] = useState<string>();
  const answerScopes = useRef(
    new Map<
      string,
      {
        goalId?: string;
        workId?: string;
        firstTurnId: string;
        explanationContext?: ReadingContext;
        sourceOrigin?: SourceOrigin;
        clearAcceptedDraft?: () => void;
      }
    >(),
  );
  const answerScope = displayedAnswer
    ? answerScopes.current.get(displayedAnswer.conversation_id)
    : undefined;
  const retainSavedAskScope = (answer: AskResponse, receiptId?: string) => {
    const issued = answerScopes.current.get(
      receiptId ?? answer.conversation_id,
    );
    issued?.clearAcceptedDraft?.();
    if (issued) delete issued.clearAcceptedDraft;
    if (!answerScopes.current.has(answer.conversation_id))
      answerScopes.current.set(
        answer.conversation_id,
        (receiptId && answerScopes.current.get(receiptId)) || {
          goalId: answer.goal_id ?? undefined,
          workId: answer.message_work_id,
          firstTurnId: answer.conversation_id,
        },
      );
  };
  const [workVisited, setWorkVisited] = useState(ui.section === "work");
  const [requestsVisited, setRequestsVisited] = useState(
    ui.section === "requests",
  );
  useEffect(() => {
    if (ui.section === "work") setWorkVisited(true);
    if (ui.section === "requests") setRequestsVisited(true);
  }, [ui.section]);
  // A conversation keeps its submitted scope while the founder inspects other pages.
  // A separate composer still starts from the explicit foreground destination.
  const continuingScope =
    displayedAnswer && !exploringAnswer && !ui.askOpen && !ui.utility
      ? answerScope
      : undefined;
  const askWorkId = continuingScope ? continuingScope.workId : askWorkSelection;
  const askGoalId = continuingScope
    ? continuingScope.goalId
    : askScopeOverride === undefined
      ? ui.selectedGoalId
      : (askScopeOverride ?? undefined);
  const [askEntryMode, setAskEntryMode] = useState<
    "global" | "goal" | "assignment" | "workflow"
  >("global");
  const editingAssignment = ui.askOpen && askEntryMode === "assignment";
  const questionScope = editingAssignment
    ? "assignment"
    : askWorkId
      ? `work:${askWorkId}`
      : askGoalId
        ? `goal:${askGoalId}`
        : "company";
  const openWork = (id: string) => {
    if (conversationEntry) {
      rememberConversation();
      if (!shaurya) removeThreadBookmark();
      setConversationEntry(undefined);
    }
    deferReply.current = true;
    setExploringAnswer(true);
    ui.setAskOpen(false);
    if (shaurya) {
      setSourceId(undefined);
      ui.openWorkResource(undefined, id);
    } else ui.openWork(id);
  };
  const navigateWorkspace = (location: WorkspaceLocation) => {
    rememberConversation();
    deferReply.current = true;
    setExploringAnswer(true);
    setSourceId(undefined);
    if (ui.workflowSetup) void workspaceIndex.refetch();
    const fromMorningBrief =
      location.section === "workflow" && (briefRoute || returnToBrief);
    ui.openWorkspace(
      location,
      fromMorningBrief ? { fromMorningBrief: true } : undefined,
    );
    setConversationEntry(conversationAtLocation(true));
    const changedPage =
      location.section !== ui.section ||
      location.workflow !== ui.workflow ||
      Boolean(location.setup) !== Boolean(ui.workflowSetup);
    if (
      changedPage &&
      (location.section === "brief" ||
        location.section === "workflow" ||
        location.section === "alerts" ||
        location.section === "understanding" ||
        (location.section === "ask" &&
          workflowHome &&
          !location.history &&
          !location.threadId)) &&
      !location.caseId
    ) {
      requestAnimationFrame(() =>
        document
          .querySelector<HTMLElement>(".shaurya-route-page")
          ?.focus({ preventScroll: true }),
      );
    }
  };
  const openMainView = (section: ProductSection) => {
    if (shaurya) {
      navigateWorkspace({ section });
      return;
    }
    removeThreadBookmark();
    rememberConversation();
    setConversationEntry(undefined);
    // Explicit navigation has an effect even when the underlying section is unchanged.
    deferReply.current = true;
    setExploringAnswer(true);
    ui.setAskOpen(false);
    ui.openDecision(undefined);
    ui.setSection(section);
  };
  const openUpdates = () => {
    rememberConversation();
    if (!shaurya) removeThreadBookmark();
    setConversationEntry(undefined);
    if (shaurya) setSourceId(undefined);
    ui.setUtility("notifications", shaurya);
  };
  const [goalConversationState, setGoalConversationState] = useState<{
    goalId: string;
    version: string;
    available: boolean;
  }>();
  const [goalAskHost, setGoalAskHost] = useState<HTMLDivElement | null>(null);
  const [goalAskSelection, setGoalAskSelection] = useState<{
    id: string;
    text: string;
    goalId: string;
    version: string;
  }>();
  const [workflowAskTarget, setWorkflowAskTarget] = useState<{
    scope: WorkspaceAskScope;
    label: string;
  } | null>(null);
  const openDefaultAsk = (event?: { currentTarget: HTMLElement }) => {
    if (shaurya && !canUseModelAsk) return;
    if (conversationEntry) {
      document
        .querySelector<HTMLTextAreaElement>(".ask-conversation textarea")
        ?.focus();
      return;
    }
    if (workflowAskTarget && ui.section === "workflow" && !ui.utility) {
      openWorkspaceAsk(workflowAskTarget.scope, workflowAskTarget.label);
      return;
    }
    const retainedGoalWriting =
      goalConversationState?.available &&
      goalConversationState.goalId === selected?.goal_id &&
      goalConversationState.version === selected?.version_id;
    if (
      !fixture() &&
      !(ui.section === "work" && ui.selectedWorkId) &&
      !retainedGoalWriting
    ) {
      const goalId =
        ui.utility === "notifications" ? undefined : ui.selectedGoalId;
      const selection = window.getSelection();
      const anchor = selection?.anchorNode;
      const readingSurface = (
        anchor instanceof Element ? anchor : anchor?.parentElement
      )?.closest<HTMLElement>("[data-goal-reading-id]");
      const passage =
        readingSurface && readingSurface.dataset.goalReadingId === goalId
          ? selectedPassage(readingSurface, selection)
          : undefined;
      const held = !activeThreads.current.has(goalId ?? "company")
        ? privateWriting.entries.find(
            ([key, entry]) =>
              key.endsWith(":draft") &&
              entry.recovery?.threadId &&
              entry.recovery.goalId === goalId &&
              !entry.recovery.workspace,
          )
        : undefined;
      openConversation(
        {
          composeOnly: true,
          goalId,
          goalVersionId: goalId ? selected?.version_id : undefined,
          title: goalId ? selectedTitle : "Your company",
          threadId: held?.[1].recovery?.threadId,
          recoveredDraft: held ? { text: String(held[1].value) } : undefined,
          question:
            questionScope === (goalId ? `goal:${goalId}` : "company")
              ? question || undefined
              : undefined,
          context:
            passage && selected
              ? {
                  text: passage.text,
                  label: "Selected goal passage",
                  goalId: selected.goal_id,
                  goalVersionId: selected.version_id,
                }
              : readingContext &&
                  !readingContext.workId &&
                  readingContext.goalId === goalId
                ? readingContext
                : undefined,
        },
        event?.currentTarget,
      );
      if (passage) window.getSelection()?.removeAllRanges();
      return;
    }
    setAskInstant(false);
    if (ui.askOpen) {
      askEntryRef.current
        ?.querySelector<HTMLTextAreaElement>("textarea")
        ?.focus({ preventScroll: true });
      return;
    }
    if (ui.section === "work" && ui.selectedWorkId && !ui.utility) {
      if (isAssignment(ui.selectedWorkId)) {
        openAssignmentAsk(ui.selectedWorkId);
      } else {
        openReadingAsk({
          workId: ui.selectedWorkId,
          label: "Selected work",
          text: "Use the selected work’s current saved context.",
        });
      }
      return;
    }
    if (displayedAnswer && !exploringAnswer && !ui.utility) {
      const input = answerRef.current?.querySelector<HTMLTextAreaElement>(
        ".ask-inline textarea",
      );
      input?.focus({ preventScroll: true });
      return;
    }
    const continuingGoal = Boolean(
      goalDockReady &&
      goalConversationState?.available &&
      goalConversationState.goalId === selected?.goal_id &&
      goalConversationState.version === selected?.version_id &&
      (askEntryMode === "goal" || (!question.trim() && !readingContext)),
    );
    const readingSurface =
      inspectorRef.current?.querySelector<HTMLElement>(".founder-brief");
    const passage =
      goalDockReady && readingSurface
        ? selectedPassage(readingSurface, window.getSelection())
        : undefined;
    if (passage && selected) {
      if (continuingGoal)
        setGoalAskSelection({
          id: crypto.randomUUID(),
          text: passage.text,
          goalId: selected.goal_id,
          version: selected.version_id,
        });
      else {
        openReadingAsk({
          text: passage.text,
          label: "Selected goal passage",
          goalId: selected.goal_id,
          goalVersionId: selected.version_id,
        });
        window.getSelection()?.removeAllRanges();
        return;
      }
      window.getSelection()?.removeAllRanges();
    }
    setAskEntryMode(continuingGoal ? "goal" : "global");
    setAskWorkId(undefined);
    setAskScopeOverride(ui.utility === "notifications" ? null : undefined);
    if (ui.utility === "notifications") {
      deferReply.current = true;
      setExploringAnswer(true);
      ui.setUtility(undefined);
    }
    ui.setAskOpen(true);
  };
  useEffect(() => {
    if (
      askLanding &&
      canUseModelAsk &&
      !conversationEntry &&
      !ui.selectedDecisionId &&
      !sourceId
    )
      openDefaultAsk();
  }, [
    askLanding,
    canUseModelAsk,
    conversationEntry,
    ui.selectedDecisionId,
    sourceId,
  ]);
  const openWorkspaceAsk = (scope: WorkspaceAskScope, label: string) => {
    if (!canUseModelAsk) return;
    const key = threadScopeKey(undefined, scope);
    const held = !activeThreads.current.has(key)
      ? privateWriting.entries.find(
          ([draftKey, entry]) =>
            draftKey.endsWith(":draft") &&
            entry.recovery?.threadId &&
            entry.recovery.workspace &&
            threadScopeKey(undefined, entry.recovery.workspace) === key,
        )
      : undefined;
    openConversation({
      composeOnly: true,
      title: label,
      returnLabel: "Back to workflow",
      workspace: scope,
      threadId: held?.[1].recovery?.threadId,
      recoveredDraft: held ? { text: String(held[1].value) } : undefined,
    });
  };
  const openConversationGoal = (id: string, threadId?: string) => {
    if (shaurya) {
      navigateWorkspace({ section: "goals", goalId: id });
      return;
    }
    removeThreadBookmark();
    rememberConversation(threadId);
    setConversationEntry(undefined);
    ui.selectGoal(id);
  };
  const openStaffCase = (
    workflow: WorkspaceWorkflow,
    caseId: string,
    subscriptionId?: string,
  ) =>
    navigateWorkspace({
      section: "workflow",
      workflow,
      caseId,
      subscriptionId,
    });
  const openInbox = (questionId?: string) =>
    navigateWorkspace({ section: "alerts", questionId });
  const openInboxDecision = (id: string) => {
    rememberConversation();
    setConversationEntry(undefined);
    if (decisionFromHistory !== id)
      window.history.pushState(
        { shauryaDecision: { scope: decisionHistoryScope, id } },
        "",
      );
    ui.openDecision(id);
  };
  const openNewWorkspaceConversation = () => {
    navigateWorkspace({ section: "ask" });
    const threadId = crypto.randomUUID();
    localThreads.current.add(threadId);
    openConversation({ composeOnly: true, title: "Your company", threadId });
  };
  useEffect(
    () => setAskScopeOverride(undefined),
    [ui.selectedGoalId, ui.section],
  );
  useEffect(() => {
    if (!conversationEntry?.composeOnly) return;
    const currentGoal =
      ui.utility === "notifications" ? undefined : ui.selectedGoalId;
    if (currentGoal !== conversationEntry.goalId) {
      removeThreadBookmark();
      setConversationEntry(undefined);
    }
  }, [ui.selectedGoalId, ui.utility]);
  const goalsForDraft = useRef<GoalSummary[]>([]);
  const titleForGoal = (id: string) => {
    const goal = goalsForDraft.current.find((entry) => entry.goal_id === id);
    return goal ? goalTitle(goal) : "this goal";
  };
  const [question, setQuestion] = useGoalDraft(
    editingAssignment ? assignmentDraftKey : `ask:${questionScope}:draft`,
    "",
    (value) => Boolean(value.trim()),
    (value) =>
      editingAssignment
        ? assignmentDraftRecovery(value)
        : {
            title: askWorkId
              ? "Ask · selected work"
              : askGoalId
                ? `Ask · ${titleForGoal(askGoalId)}`
                : "Ask · your company",
            resume: "ask" as const,
            goalId: askGoalId,
            workId: askWorkId,
            content: value,
          },
  );
  const assignmentPersistence = useWritingPersistence(assignmentDraftKey);
  const [readingContext, setReadingContext] = useGoalDraft<
    ReadingContext | undefined
  >(`ask:${questionScope}:context`, undefined);
  const [incomingReading, setIncomingReading] = useState<{
    scope: string;
    context: ReadingContext;
    initialQuestion: string;
  }>();
  const [stopAskError, setStopAskError] = useState(false);
  const liveQuestion = useRef({
    scope: questionScope,
    text: question,
    context: readingContext,
  });
  liveQuestion.current = {
    scope: questionScope,
    text: question,
    context: readingContext,
  };
  useLayoutEffect(() => {
    if (!incomingReading || incomingReading.scope !== questionScope) return;
    setReadingContext(incomingReading.context);
    setQuestion((current) =>
      current.trim() ? current : incomingReading.initialQuestion,
    );
    setIncomingReading(undefined);
  }, [incomingReading, questionScope]);
  const openReadingAsk = (
    context: ReadingContext,
    initialQuestion = "",
    threadId?: string,
  ) => {
    if (!fixture() && !context.workId) {
      openConversation({
        threadId,
        goalId: context.goalId,
        goalVersionId: context.goalVersionId,
        title: context.goalId ? titleForGoal(context.goalId) : "Your company",
        context,
        question: initialQuestion || question || undefined,
        returnLabel: context.evidenceId ? "Back to source" : undefined,
      });
      return;
    }
    setAskEntryMode("global");
    if (ui.utility === "notifications") {
      deferReply.current = true;
      setExploringAnswer(true);
    }
    const scope = context.workId
      ? `work:${context.workId}`
      : context.goalId
        ? `goal:${context.goalId}`
        : "company";
    setAskWorkId(context.workId);
    setIncomingReading({ scope, context, initialQuestion });
    setAskScopeOverride(context.goalId ?? null);
    ui.setAskOpen(true);
  };
  const openAssignmentAsk = (id: string, title?: string) => {
    const saved = queryClient.getQueryData<{ assignment: { title: string } }>([
      "assignment",
      session.data?.actor_object_id,
      id,
    ]);
    setExploringAnswer(true);
    openReadingAsk({
      workId: id,
      label: title ?? saved?.assignment.title ?? "This assignment",
      text: "Use the selected assignment’s current saved context.",
    });
  };
  const openExplicitWorkAsk = () => {
    setAskWorkId(undefined);
    setAskScopeOverride(null);
    setAskEntryMode("assignment");
    ui.setAskOpen(true);
  };
  const [decisionReceipt, setDecisionReceipt] = useState<{
    decisionId: string;
    question: string;
    choice: string;
    goalIds: string[];
    workId?: string;
    workApproval?: boolean;
  }>();
  const [receiptCopied, setReceiptCopied] = useState(false);
  const decisionAcknowledgements: DecisionAcknowledgement[] = [
    ...(!personal.isError
      ? (personal.data?.core?.items.flatMap((item) =>
          (item.decision_updates ?? []).map((update) => ({
            update,
            goal: item.goal,
            gap: item.gap,
          })),
        ) ?? [])
      : []),
    ...(!company.isError
      ? (company.data?.decision_updates ?? []).flatMap((update) => {
          const goal = company.data?.goal_index.goals.find(
            (g) => g.goal_id === update.goal_id,
          );
          const gap = company.data?.goal_gaps?.find(
            (g) => g.goal_id === update.goal_id,
          )?.gap;
          return goal && gap ? [{ update, goal, gap }] : [];
        })
      : []),
    ...(!focus.isError && focus.data
      ? (focus.data.decision_updates ?? []).map((update) => ({
          update,
          goal: focus.data!.goal,
          gap: focus.data!.gap,
        }))
      : []),
  ]
    .filter(
      ({ update, gap }) =>
        gap.assessment_id &&
        gap.assessed_at &&
        new Date(update.committed_at) > new Date(gap.assessed_at),
    )
    .map(({ update, goal, gap }) => ({
      decisionId: update.decision_id,
      goalId: goal.goal_id,
      goalVersionId: goal.version_id,
      assessmentId: gap.assessment_id!,
      question: update.question,
      choice: update.choice,
    }))
    .filter(
      (receipt, index, all) =>
        all.findIndex(
          (r) =>
            r.goalId === receipt.goalId && r.decisionId === receipt.decisionId,
        ) === index,
    );
  const [utilityMessage, setUtilityMessage] = useState<string>();
  const decisionReceiptRef = useRef<HTMLElement>(null);
  const inspectorRef = useRef<HTMLElement>(null);
  const returnFocusRef = useRef<HTMLElement | null>(null);
  const sourceDialogRef = useRef<HTMLElement>(null);
  const askEntryRef = useRef<HTMLDivElement>(null);
  const askOpenerRef = useRef<HTMLElement | null>(null);
  const [askEntryPresent, setAskEntryPresent] = useState(ui.askOpen);
  const [askInstant, setAskInstant] = useState(false);
  const closeGlobalAsk = (instant = false) => {
    setAskInstant(instant);
    ui.setAskOpen(false);
    const origin = sourceAskOrigin.current;
    if (
      origin &&
      liveQuestion.current.context?.evidenceId === origin.id &&
      origin.section === ui.section &&
      origin.goalId === ui.selectedGoalId
    ) {
      sourceRestore.current = origin.scrollTop;
      setSourceQuery(origin.query);
      setSourceContext(origin.context);
      setSourceId(origin.id);
      // A resumed draft/choice can autofocus after layout. Keep its source as
      // the active keyboard layer until the reader explicitly closes it.
      requestAnimationFrame(() =>
        sourceDialogRef.current?.focus({ preventScroll: true }),
      );
    }
  };
  const answerRef = useRef<HTMLElement>(null);
  const focusedAnswerRef = useRef<string | undefined>(undefined);
  const explanationArrival = useRef<string | undefined>(undefined);
  const mainNavRef = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const input = ui.askOpen
      ? askEntryRef.current?.querySelector<HTMLTextAreaElement>("textarea")
      : answerRef.current?.querySelector<HTMLTextAreaElement>(
          ".ask-inline textarea",
        );
    if (!input) return;
    const resize = () => {
      input.style.height = "auto";
      input.style.height = `${input.scrollHeight}px`;
    };
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, [
    question,
    questionScope,
    ui.askOpen,
    displayedAnswer?.conversation_id,
    exploringAnswer,
  ]);
  const answerLinkRef = useRef<HTMLButtonElement | null>(null);
  const decisionDialogRef = useRef<HTMLDivElement>(null);
  const decisionConfirmationRef = useRef<HTMLDivElement>(null);
  const decisionOptionRefs = useRef(new Map<string, HTMLButtonElement>());
  const utilityDialogRef = useRef<HTMLDivElement>(null);
  // Keep the closing surface alive for the fold; hidden controls cannot receive focus.
  useEffect(() => {
    if (ui.askOpen) {
      setAskEntryPresent(true);
      return;
    }
    const timer = window.setTimeout(() => setAskEntryPresent(false), 240);
    return () => window.clearTimeout(timer);
  }, [ui.askOpen]);
  useLayoutEffect(() => {
    const entry = askEntryRef.current;
    if (!entry || showDrafts) return;
    if (!ui.askOpen) {
      // Explicit navigation owns focus. Folding from inside Ask returns to its opener.
      if (
        entry.contains(document.activeElement) ||
        document.activeElement === document.body
      ) {
        const returnTo = askOpenerRef.current?.isConnected
          ? askOpenerRef.current
          : entry.parentElement?.querySelector<HTMLElement>(".ask-launcher");
        returnTo?.focus({ preventScroll: true });
      }
      askOpenerRef.current = null;
      return;
    }
    const previous = document.activeElement as HTMLElement | null;
    askOpenerRef.current = previous;
    const focus = () =>
      entry
        .querySelector<HTMLTextAreaElement>("textarea")
        ?.focus({ preventScroll: true });
    focus();
    // The first layout can still be the collapsed grid track in native browsers.
    const frame = requestAnimationFrame(() => {
      if (
        document.activeElement === previous ||
        document.activeElement === document.body
      )
        focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [ui.askOpen, showDrafts]);
  const showingAnswer = Boolean(
    (displayedAnswer || explanationScreen) &&
    !exploringAnswer &&
    ui.utility !== "notifications",
  );
  const readingInAsk =
    ui.askOpen || showingAnswer || Boolean(conversationEntry);
  const decisionVisible = Boolean(ui.selectedDecisionId && !readingInAsk);
  useEffect(() => {
    // An explicit approval handoff from an Ask receipt opens its existing workspace.
    if (ui.selectedDecisionId) setExploringAnswer(true);
  }, [ui.selectedDecisionId]);
  const closeDecisionReview = () => {
    const decisionId = ui.selectedDecisionId;
    const goalId = ui.selectedGoalId;
    const section = ui.section;
    if (decisionId && decisionFromHistory === decisionId) {
      window.history.back();
      return;
    }
    ui.openDecision(undefined);
    requestAnimationFrame(() => {
      const current = useUI.getState();
      if (
        document.activeElement !== document.body ||
        current.selectedGoalId !== goalId ||
        current.section !== section
      )
        return;
      // An Ask answer can remount the Goal and detach the original opener.
      // Resolve its current action without overriding a deliberate focus move.
      const row = [
        ...(inspectorRef.current?.querySelectorAll<HTMLElement>(
          "[data-goal-decision]",
        ) ?? []),
      ].find((item) => item.dataset.goalDecision === decisionId);
      const target =
        row?.querySelector<HTMLButtonElement>(".brief-request-action") ??
        (goalId
          ? inspectorRef.current
          : mainNavRef.current?.querySelector<HTMLButtonElement>(".active"));
      target?.focus({ preventScroll: true });
    });
  };
  const closeSource = () => {
    if (shaurya && new URLSearchParams(window.location.search).has("source")) {
      if (window.history.state?.shauryaSource) window.history.back();
      else {
        const url = new URL(window.location.href);
        for (const key of workspaceSourceParams) url.searchParams.delete(key);
        window.history.replaceState(window.history.state, "", url);
      }
    }
    setSourceId(undefined);
    if (
      conversationEntry?.returnLabel === "Back to source" &&
      !sourceConversation.current?.threadId
    ) {
      rememberConversation();
      removeThreadBookmark();
      setConversationEntry(undefined);
      const origin = sourceAskOrigin.current;
      if (
        origin?.section === ui.section &&
        origin.goalId === ui.selectedGoalId &&
        origin.utility
      )
        ui.setUtility(origin.utility);
    }
    if (decisionVisible && choiceToConfirm)
      requestAnimationFrame(() =>
        decisionConfirmationRef.current?.focus({ preventScroll: true }),
      );
  };
  useDialogFocus(decisionDialogRef, decisionVisible, closeDecisionReview);
  useDialogFocus(
    utilityDialogRef,
    Boolean(ui.utility) && ui.utility !== "notifications",
    () => ui.setUtility(undefined),
  );
  useDialogFocus(sourceDialogRef, sourceId, closeSource);
  useLayoutEffect(() => {
    if (
      sourceRestore.current === undefined ||
      !source.data ||
      source.isError ||
      !sourceDialogRef.current
    )
      return;
    const search = sourceDialogRef.current.querySelector<HTMLDetailsElement>(
      ".source-original-search",
    );
    if (sourceQuery && search) search.open = true;
    sourceDialogRef.current.scrollTop = sourceRestore.current;
    sourceRestore.current = undefined;
  }, [sourceId, source.data, source.isError, sourceQuery]);
  useLayoutEffect(() => {
    if (!choiceToConfirm || !decisionVisible) return;
    const review = decisionConfirmationRef.current;
    review?.scrollIntoView?.({ block: "nearest" });
    review?.focus({ preventScroll: true });
  }, [choiceToConfirm, decisionVisible]);
  useEffect(() => {
    if (
      ask.data &&
      !ui.askOpen &&
      !exploringAnswer &&
      focusedAnswerRef.current !== ask.data.conversation_id
    ) {
      focusedAnswerRef.current = ask.data.conversation_id;
      if (!resumeWorkflow?.request)
        requestAnimationFrame(() => {
          const explicitExplanation =
            explanationArrival.current === ask.data?.conversation_id;
          if (
            deferReply.current ||
            useUI.getState().askOpen ||
            (!explicitExplanation && liveQuestion.current.text.trim()) ||
            (explicitExplanation &&
              document.activeElement?.matches(
                'textarea, input, [contenteditable="true"]',
              ))
          )
            return;
          if (answerRef.current) {
            if (explicitExplanation) explanationArrival.current = undefined;
            answerRef.current.scrollTop = 0;
            const reading = answerRef.current.querySelector<HTMLElement>(
              ".ask-result-content",
            );
            if (reading) reading.scrollTop = 0;
            answerRef.current.focus({ preventScroll: true });
          }
        });
    }
  }, [ask.data?.conversation_id, ui.askOpen]);
  useLayoutEffect(() => {
    if (ui.selectedGoalId) {
      if (!returnFocusRef.current)
        returnFocusRef.current = document.activeElement as HTMLElement;
      if (inspectorRef.current) inspectorRef.current.scrollTop = 0;
      if (
        !ui.askOpen &&
        !conversationEntry &&
        !ui.selectedDecisionId &&
        !ui.utility
      )
        inspectorRef.current?.focus({ preventScroll: true });
    } else if (returnFocusRef.current) {
      const opener = returnFocusRef.current;
      const target =
        opener !== document.body &&
        opener.isConnected &&
        opener.getClientRects().length
          ? opener
          : document.querySelector<HTMLElement>(
              ui.section === "goals"
                ? '[aria-label="Your company goals"] [aria-label="Search Goals"]'
                : 'main[aria-label="Your relevant goals"]',
            );
      target?.focus({ preventScroll: true });
      returnFocusRef.current = null;
    }
  }, [ui.selectedGoalId, ui.section]);
  useEffect(() => {
    setChoiceToConfirm(undefined);
  }, [ui.selectedDecisionId]);
  useEffect(() => {
    setUtilityChoice(undefined);
    setUtilityMessage(undefined);
  }, [ui.utility]);
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        if (workflowHome) return;
        event.preventDefault();
        // A visible modal keeps its writing and keyboard layer. Its own explicit Ask
        // handoff can carry the right source/context without opening a hidden composer.
        if (
          document.activeElement?.closest('[role="dialog"][aria-modal="true"]')
        )
          return;
        openDefaultAsk();
        setAskInstant(true);
      } else if (event.key === "Escape") {
        if (sourceId) closeSource();
        else if (conversationEntry) closeConversation();
        else if (ui.askOpen) {
          closeGlobalAsk(true);
        } else if (ui.selectedDecisionId) closeDecisionReview();
        else if (utilityChoice) setUtilityChoice(undefined);
        else if (ui.utility) ui.setUtility(undefined);
        else if (ui.inspectorOpen) ui.selectGoal(undefined);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    ui,
    sourceId,
    utilityChoice,
    displayedAnswer,
    exploringAnswer,
    conversationEntry,
    workflowHome,
    workflowAskTarget,
    canUseModelAsk,
  ]);
  const personalProjection = personalCompany(personal.data);
  const goals = [
    ...new Map(
      [
        ...(personalProjection?.goal_index.goals ?? []),
        ...(company.data?.goal_index.goals ?? []),
        ...(focus.data?.related_goals ?? []),
        ...(focus.data ? [focus.data.goal] : []),
      ].map((goal) => [goal.goal_id, goal]),
    ).values(),
  ];
  const linkedGoalLabel = (
    id: string,
    titles?: { goal_id: string; title: string }[],
  ) => {
    const known = goals.find((goal) => goal.goal_id === id);
    const remote = titles?.find((goal) => goal.goal_id === id);
    return known
      ? goalTitle(known)
      : remote
        ? recordExcerpt(remote.title, 112)
        : "Related goal";
  };
  const reviewIds = useMemo(
    () =>
      new Set(
        company.data?.review_queue.items.map((item) => item.goal.goal_id) ?? [],
      ),
    [company.data],
  );
  const selected =
    focus.data && focus.data.goal.goal_id === ui.selectedGoalId
      ? focus.data.goal
      : goals.find((goal) => goal.goal_id === ui.selectedGoalId);
  const selectedOverview =
    selected && focus.errorUpdatedAt <= focus.dataUpdatedAt
      ? [
          ...(company.data?.goal_gaps ?? []),
          ...(personalProjection?.goal_gaps ?? []),
        ].find(
          (item) =>
            item.goal_id === selected.goal_id &&
            item.gap.goal_version_id === selected.version_id,
        )?.gap
      : undefined;
  const selectedReadFailed = focus.isError && !focus.isFetching;
  const selectedTitleGap =
    selected && focus.data?.gap.goal_version_id === selected.version_id
      ? focus.data.gap
      : !focus.data && focus.isFetching
        ? selectedOverview
        : undefined;
  const selectedTitle = selected
    ? goalTitle(
        selected,
        selectedReadFailed
          ? undefined
          : (selectedTitleGap ??
              company.data?.goal_gaps?.find(
                (item) =>
                  item.goal_id === selected.goal_id &&
                  item.gap.goal_version_id === selected.version_id,
              )?.gap),
      )
    : "";
  const answerReturnLabel =
    ui.section === "work"
      ? "Work"
      : selected
        ? selectedTitle
        : ui.section === "requests"
          ? "Delivery requests"
          : ui.section === "home"
            ? "Home"
            : "Company goals";
  const savedPersonalNext =
    selected && !personal.isError && focus.data?.gap.freshness === "current"
      ? homeAttention(personal.data).find(
          (item) =>
            item.goal.goal_id === selected.goal_id &&
            item.goal.version_id === selected.version_id &&
            item.gap.assessment_id === focus.data?.gap.assessment_id,
        )?.next
      : undefined;
  goalsForDraft.current = goals;
  const composerGoal = goals.find((goal) => goal.goal_id === askGoalId);
  const askGoal = goals.find(
    (goal) => goal.goal_id === displayedAnswer?.goal_id,
  );
  const answerRecords: AnswerGoalRecord[] = [
    ...(!company.isError
      ? (company.data?.goal_index.goals ?? []).map((goal) => ({
          goal,
          gap: company.data?.goal_gaps?.find(
            (entry) => entry.goal_id === goal.goal_id,
          )?.gap,
        }))
      : []),
    ...(!personal.isError
      ? (personalProjection?.goal_index.goals ?? []).map((goal) => ({
          goal,
          gap: personalProjection?.goal_gaps?.find(
            (entry) => entry.goal_id === goal.goal_id,
          )?.gap,
        }))
      : []),
    ...(!focus.isError && focus.data
      ? [{ goal: focus.data.goal, gap: focus.data.gap }]
      : []),
  ];
  const openAnswerGoal = (goalId: string, opener: HTMLButtonElement) => {
    answerLinkRef.current = opener;
    setExploringAnswer(true);
    ui.selectGoal(goalId);
    requestAnimationFrame(() =>
      inspectorRef.current?.focus({ preventScroll: true }),
    );
  };
  const dismissAnswer = () => {
    clearSavedAskRequest();
    recoveredAsk.current = null;
    ask.reset();
    setEarlierAnswers([]);
    setGoalExplanation(undefined);
    setExploringAnswer(false);
    requestAnimationFrame(() => {
      if (ui.selectedGoalId)
        inspectorRef.current?.focus({ preventScroll: true });
      else
        mainNavRef.current
          ?.querySelector<HTMLButtonElement>(".active")
          ?.focus();
    });
  };
  const leaveAnswer = () => {
    deferReply.current = true;
    setExploringAnswer(true);
    ui.setAskOpen(false);
    const origin = answerScope?.sourceOrigin;
    if (
      origin &&
      !origin.protectedReview &&
      origin.section === ui.section &&
      origin.goalId === ui.selectedGoalId
    ) {
      sourceRestore.current = origin.scrollTop;
      setSourceQuery(origin.query);
      setSourceContext(origin.context);
      setSourceId(origin.id);
      return;
    }
    requestAnimationFrame(() => {
      // Returning from a source question can resume a protected request or choice.
      // Its focus is more specific than the background Goal/navigation fallback.
      const resumedReview = document.activeElement?.closest<HTMLElement>(
        '[role="dialog"][aria-modal="true"]',
      );
      if (
        resumedReview &&
        !resumedReview.closest("[hidden], [inert], .workspace-hidden")
      )
        return;
      if (
        (goalExplanation?.goalId ?? answerScope?.explanationContext?.goalId) &&
        (goalExplanation?.goalId ?? answerScope?.explanationContext?.goalId) ===
          ui.selectedGoalId &&
        explanationOpener.current?.isConnected
      )
        explanationOpener.current.focus({ preventScroll: true });
      else if (ui.selectedGoalId)
        inspectorRef.current?.focus({ preventScroll: true });
      else
        mainNavRef.current
          ?.querySelector<HTMLButtonElement>(".active")
          ?.focus();
    });
  };
  const runGoalExplanation = (
    request: NonNullable<typeof goalExplanation>,
    retry = false,
  ) => {
    if (!fixture()) {
      openConversation({
        goalId: request.goalId,
        goalVersionId: request.goalVersionId,
        title: request.title,
        context: request.context,
        question: request.question,
        displayQuestion: `Explain ${request.label}`,
        autoSend: true,
      });
      return;
    }
    if (
      !canAsk ||
      ask.isPending ||
      explanationInFlight.current ||
      (!retry && pendingAskRequest())
    )
      return;
    explanationInFlight.current = true;
    if (displayedAnswer)
      setEarlierAnswers((all) =>
        all.some(
          (answer) =>
            answer.conversation_id === displayedAnswer.conversation_id,
        )
          ? all
          : [...all, displayedAnswer],
      );
    setGoalExplanation(request);
    setAskEntryMode("global");
    setAskWorkId(undefined);
    setAskScopeOverride(request.goalId);
    setStopAskError(false);
    deferReply.current = false;
    setExploringAnswer(false);
    ui.setAskOpen(false);
    ask.reset();
    ask.mutate(
      {
        question: request.question,
        goalId: request.goalId,
        goalVersionId: request.goalVersionId,
        context: request.context,
        mode: "quick_answer",
        resumeId: retry ? (pendingAskRequest() ?? undefined) : undefined,
      },
      {
        onSuccess: (answer) => {
          answerScopes.current.set(answer.conversation_id, {
            goalId: request.goalId,
            firstTurnId: answer.conversation_id,
            explanationContext: request.context,
          });
          setGoalExplanation(undefined);
          explanationArrival.current = answer.conversation_id;
          const now = useUI.getState();
          const keepPlace =
            deferReply.current ||
            now.section !== request.section ||
            now.selectedGoalId !== request.goalId ||
            now.askOpen;
          deferReply.current = keepPlace;
          focusedAnswerRef.current = undefined;
          setExploringAnswer(keepPlace);
        },
        onSettled: () => {
          explanationInFlight.current = false;
        },
      },
    );
    requestAnimationFrame(() =>
      answerRef.current?.focus({ preventScroll: true }),
    );
  };
  const explainGoal = (request: GoalExplainRequest) => {
    if (
      !selected ||
      !canAsk ||
      ask.isPending ||
      explanationInFlight.current ||
      pendingAskRequest()
    )
      return;
    explanationOpener.current = document.activeElement as HTMLElement | null;
    const context: ReadingContext = {
      label: request.label,
      goalId: selected.goal_id,
      goalVersionId: selected.version_id,
      evidenceId: request.evidenceId,
      text: [
        `Goal version: ${selected.version_id}`,
        `Goal status: ${selected.status}${selected.close_reason ? `; ${selected.close_reason}` : ""}`,
        focus.data?.gap.assessment_id
          ? `Assessment: ${focus.data.gap.assessment_id}; ${focus.data.gap.freshness}`
          : "Assessment not available.",
        `Selected item: ${request.passage.slice(0, 1500)}${request.passage.length > 1500 ? "\n[Further selected context omitted; resolve the native record.]" : ""}`,
        `Goal: ${selected.desired_state.slice(0, 350)}${selected.desired_state.length > 350 ? " [Goal text excerpt; resolve its native record.]" : ""}`,
      ].join("\n\n"),
    };
    runGoalExplanation({
      ...request,
      context,
      goalId: selected.goal_id,
      goalVersionId: selected.version_id,
      title: selectedTitle,
      section: ui.section,
    });
  };
  const askVisualResult = displayedAnswer?.visual_result;
  const receiptInGoal = Boolean(
    decisionReceipt &&
    selected &&
    ui.inspectorOpen &&
    !showingAnswer &&
    !ui.utility &&
    !focus.isError &&
    decisionsAfterAssessment(
      decisionAcknowledgements,
      selected,
      focus.data?.gap,
    ).some((entry) => entry.decisionId === decisionReceipt.decisionId),
  );
  const goalDockReady = Boolean(
    selected &&
    ui.inspectorOpen &&
    !showingAnswer &&
    !ui.utility &&
    !focus.isError &&
    (focus.data ||
      (focus.isFetching &&
        [
          ...(company.data?.goal_gaps ?? []),
          ...(personalProjection?.goal_gaps ?? []),
        ].some(
          (item) =>
            item.goal_id === selected.goal_id &&
            item.gap.goal_version_id === selected.version_id &&
            item.gap.assessment_id,
        ))),
  );
  const usingGoalDock = goalDockReady && askEntryMode === "goal";
  const hasAskDraft = usingGoalDock
    ? privateWriting.entries.some(
        ([, entry]) =>
          entry.recovery?.resume === "goal-conversation" &&
          entry.recovery.goalId === selected?.goal_id &&
          entry.recovery.versionId === selected?.version_id,
      )
    : Boolean(question.trim());
  const priorAnswers = earlierAnswers.filter(
    (answer) => answer.conversation_id !== displayedAnswer?.conversation_id,
  );
  const identityDenied = [personal.error, company.error].some(
    (error) => error instanceof ApiError && [401, 403].includes(error.status),
  );
  if (
    identity.current.actor !== session.data?.actor_object_id ||
    identityDenied
  )
    identity.current = { actor: session.data?.actor_object_id };
  if (!identityDenied) {
    identity.current.company =
      company.data?.company_name ??
      personal.data?.company_name ??
      identity.current.company;
    identity.current.person =
      personal.data?.core?.person_name ??
      personal.data?.view?.person_name ??
      identity.current.person;
  }
  const companyName =
    (shaurya ? session.data?.company_name : undefined) ??
    identity.current.company ??
    session.data?.capability_provider_options?.[0]?.name ??
    "Company";
  const displayPersonName = identity.current.person;
  const goalScenarios = (scenarios.data ?? []).filter(
    (item) =>
      !selected ||
      item.target_goals?.some((goal) => goal.goal_id === selected.goal_id),
  );
  const goalDelegations = (delegations.data ?? []).filter(
    (item) => !selected || item.target_goal_ids.includes(selected.goal_id),
  );
  const selectedPinned = Boolean(
    company.data?.attention.some(
      (item) => item.goal_id === selected?.goal_id && item.source === "pinned",
    ),
  );
  const pinForSelected = Boolean(
    selected && setGoalPinned.variables?.goalId === selected.goal_id,
  );
  const nextForSelected = Boolean(
    selected && resolveNext.variables?.goalId === selected.goal_id,
  );
  const acceptForSelected = Boolean(
    selected && acceptNext.variables?.goal_id === selected.goal_id,
  );
  const commitForSelected =
    commitDecision.variables?.decision.decision_id === ui.selectedDecisionId;
  const decisionConflict =
    commitForSelected &&
    commitDecision.isError &&
    commitDecision.error instanceof ApiError &&
    commitDecision.error.status === 409;
  const waitingForGoal = selected
    ? goalDecisions(
        selected.goal_id,
        goals,
        focus.data?.graph ?? company.data?.graph,
        waiting.data ?? [],
      )
    : [];
  const parentGoals =
    focus.data?.graph.relations
      .filter(
        (relation) =>
          relation.child_goal_id === selected?.goal_id &&
          relation.relation_type === "required_for" &&
          relation.status === "active",
      )
      .map((relation) =>
        goals.find((goal) => goal.goal_id === relation.parent_goal_id),
      )
      .filter((goal): goal is GoalSummary => Boolean(goal)) ?? [];
  const originalGoalSourceIds = [
    ...new Set(selected?.source_evidence_ids ?? []),
  ];
  const renderAskComposer = (inline = false) => {
    const assigning = !inline && editingAssignment;
    const teaching = !inline && askEntryMode === "workflow" && !readingContext;
    const continuesConversation = Boolean(
      displayedAnswer && (inline || (!exploringAnswer && readingContext)),
    );
    const turns = displayedAnswer ? [...earlierAnswers, displayedAnswer] : [];
    const firstTurn = answerScope
      ? turns.findIndex(
          (answer) => answer.conversation_id === answerScope.firstTurnId,
        )
      : -1;
    const assignmentScope =
      askWorkId && isAssignment(askWorkId) ? askWorkId : undefined;
    const readContext: ReadingContext | undefined = continuesConversation
      ? {
          text: conversationContext(
            turns
              .slice(firstTurn < 0 ? Math.max(0, turns.length - 1) : firstTurn)
              .map((answer) => ({
                question: answer.query,
                answer,
              })),
            answerScope?.explanationContext?.text ?? readingContext?.text,
          ),
          label: "Conversation so far",
          goalId: askGoalId,
          goalVersionId: composerGoal?.version_id,
          evidenceId: readingContext?.evidenceId,
          workId: readingContext?.workId,
        }
      : readingContext;
    const composedContext = assignmentScope
      ? {
          ...(readContext ?? { text: "", label: "This assignment" }),
          workId: assignmentScope,
        }
      : readContext;
    const questionLimit = Math.max(
      1,
      4000 - questionWithContext("", composedContext).length,
    );
    return (
      <form
        className={inline ? "ask-panel ask-inline" : "ask-panel"}
        aria-busy={ask.isPending}
        onSubmit={(event) => {
          event.preventDefault();
          if (
            canUseModelAsk &&
            question.trim() &&
            question.length <= questionLimit &&
            !ask.isPending
          ) {
            setGoalExplanation(undefined);
            if (displayedAnswer)
              setEarlierAnswers((all) =>
                all.some(
                  (a) => a.conversation_id === displayedAnswer.conversation_id,
                )
                  ? all
                  : [...all, displayedAnswer],
              );
            if (!inline) ask.reset();
            setStopAskError(false);
            const submitted = question;
            deferReply.current = false;
            const origin = {
              section: ui.section,
              goalId: ui.selectedGoalId,
              scope: questionScope,
              context: readingContext,
              sourceOrigin: continuesConversation
                ? answerScope?.sourceOrigin
                : readingContext?.evidenceId &&
                    readingContext.evidenceId === sourceAskOrigin.current?.id
                  ? sourceAskOrigin.current
                  : undefined,
            };
            ask.mutate(
              {
                question: question.trim(),
                goalId: askGoalId,
                goalVersionId: composerGoal?.version_id,
                context: composedContext,
                options: teaching
                  ? { message_intent: "add_workflow" }
                  : assigning
                    ? { message_intent: "start_work" }
                    : undefined,
              },
              {
                onSuccess: (answer) => {
                  answerScopes.current.set(answer.conversation_id, {
                    goalId: askGoalId,
                    workId: askWorkId,
                    firstTurnId:
                      continuesConversation && answerScope
                        ? answerScope.firstTurnId
                        : answer.conversation_id,
                    explanationContext: undefined,
                    sourceOrigin: origin.sourceOrigin,
                  });
                  const now = useUI.getState();
                  const latest = liveQuestion.current;
                  const keepPlace =
                    deferReply.current ||
                    now.section !== origin.section ||
                    now.selectedGoalId !== origin.goalId ||
                    latest.scope !== origin.scope ||
                    latest.context !== origin.context ||
                    (!inline && !now.askOpen) ||
                    (inline && now.askOpen) ||
                    (!inline &&
                      latest.text !== submitted &&
                      Boolean(latest.text.trim()));
                  deferReply.current = keepPlace;
                  if (
                    inline &&
                    !keepPlace &&
                    latest.text !== submitted &&
                    latest.text.trim()
                  )
                    focusedAnswerRef.current = answer.conversation_id;
                  else if (!keepPlace) focusedAnswerRef.current = undefined;
                  setExploringAnswer(keepPlace);
                  setQuestion((current) =>
                    current === submitted ? "" : current,
                  );
                  if (!keepPlace) now.setAskOpen(false);
                },
                onError: () => {
                  // Bind an interrupted issued receipt to its original selected scope.
                  // A later read must not infer scope from the answer's output Goal.
                  const receiptId = pendingAskRequest();
                  if (receiptId)
                    answerScopes.current.set(receiptId, {
                      goalId: askGoalId,
                      workId: askWorkId,
                      firstTurnId:
                        continuesConversation && answerScope
                          ? answerScope.firstTurnId
                          : receiptId,
                      explanationContext: undefined,
                      sourceOrigin: origin.sourceOrigin,
                      clearAcceptedDraft: () =>
                        setQuestion((current) =>
                          current === submitted ? "" : current,
                        ),
                    });
                },
              },
            );
          }
        }}
      >
        {!inline && (
          <button
            type="button"
            className="close"
            onClick={(event) => closeGlobalAsk(event.detail === 0)}
            aria-label="Close Ask Fyralis"
          >
            <ProductIcon name="close" size={18} />
          </button>
        )}
        <div className="ask-composer-heading">
          <strong>
            {inline
              ? "Continue this conversation"
              : teaching
                ? "Add workflow"
                : assigning
                  ? workflowHome
                    ? "Draft an assignment"
                    : "Assign work to Fyralis"
                  : "Ask Fyralis"}
          </strong>
          <p className="ask-scope">
            {inline
              ? "Follow-up · "
              : assigning || teaching
                ? "Workspace · "
                : "Asking about: "}
            {askWorkId
              ? isAssignment(askWorkId)
                ? (readingContext?.label ?? "this assignment")
                : "this work"
              : askGoalId
                ? composerGoal
                  ? composerGoal.goal_id === selected?.goal_id
                    ? selectedTitle
                    : goalTitle(composerGoal)
                  : "this goal"
                : "your company"}
          </p>
          {assigning && (
            <p className="ask-scope">
              Describe what you want delivered and any limits that matter.
            </p>
          )}
          {assigning &&
            workflowHome &&
            (question.trim() ||
              assignmentPersistence.status?.state === "failed") && (
              <p role="status" className="ask-scope">
                {assignmentPersistence.status?.state === "conflict" ? (
                  "This draft changed in another tab. Copy this text before reopening the saved draft."
                ) : assignmentPersistence.status?.state === "failed" ? (
                  <>
                    {question.trim()
                      ? "Assignment draft hasn’t saved."
                      : "Assignment draft couldn’t be loaded."}{" "}
                    <button
                      type="button"
                      onClick={() => assignmentPersistence.retry()}
                    >
                      Try again
                    </button>
                  </>
                ) : assignmentPersistence.saved ? (
                  "Assignment draft saved."
                ) : (
                  "Saving assignment draft…"
                )}
              </p>
            )}
        </div>
        {ask.data &&
          exploringAnswer &&
          focusedAnswerRef.current !== ask.data.conversation_id && (
            <div className="ask-ready" role="status">
              <p>Your reply is ready when you are.</p>
              <button
                type="button"
                onClick={() => {
                  ui.setAskOpen(false);
                  deferReply.current = false;
                  setExploringAnswer(false);
                }}
              >
                Read reply
              </button>
            </div>
          )}
        {readingContext &&
          !(
            assignmentScope &&
            readingContext.workId === assignmentScope &&
            !readingContext.evidenceId
          ) &&
          !(inline && answerScope?.explanationContext) && (
            <div
              className={`ask-reading-context${inline ? " ask-inline-context" : ""}`}
            >
              <div>
                <small>{readingContext.label}</small>
                <button
                  type="button"
                  aria-label="Remove reading context"
                  onClick={() => setReadingContext(undefined)}
                >
                  <ProductIcon name="close" />
                </button>
              </div>
              <details>
                <summary>Read selected context</summary>
                <blockquote>{readingContext.text}</blockquote>
              </details>
              {readingContext.goalVersionId &&
                composerGoal?.version_id !== readingContext.goalVersionId && (
                  <small>
                    This passage is from an earlier goal version. Ask will check
                    the current records.
                  </small>
                )}
            </div>
          )}
        <>
          <textarea
            data-dialog-initial-focus
            aria-label="Ask Fyralis"
            aria-describedby={inline ? "ask-followup-hint" : "ask-entry-hint"}
            rows={1}
            placeholder={
              inline
                ? "Ask a follow-up…"
                : teaching
                  ? "Describe how your team does the work, including what to check…"
                  : assigning
                    ? "Prepare a review brief for the next release…"
                    : "Ask a question, share an update, or assign work…"
            }
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                !event.shiftKey &&
                !event.nativeEvent.isComposing
              ) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
          />
          {question.length > questionLimit - 200 && (
            <p
              className="message-length"
              role={question.length > questionLimit ? "alert" : undefined}
            >
              {question.length > questionLimit
                ? `Your writing is intact. Shorten this message by ${question.length - questionLimit} characters${readingContext ? ", or remove the reading context" : ""}.`
                : `${questionLimit - question.length} characters remaining with this context.`}
            </p>
          )}
          {!canUseModelAsk && (
            <p role="status">
              {workflowHome && assigning
                ? "You can save a draft here. Submitting an assignment requires model access."
                : "Ask is unavailable in this workspace. Saved goals and sources remain available."}
            </p>
          )}
          <div className="ask-mode-shortcuts">
            <p
              className="ask-composer-hint"
              id={inline ? "ask-followup-hint" : "ask-entry-hint"}
            >
              {canUseModelAsk
                ? "Enter to send · Shift + Enter for a new line"
                : "Shift + Enter for a new line"}
            </p>
            <button
              type="submit"
              aria-label={
                teaching
                  ? "Draft workflow"
                  : assigning
                    ? "Start work"
                    : "Send to Fyralis"
              }
              className="primary"
              disabled={
                !canUseModelAsk ||
                !question.trim() ||
                question.length > questionLimit ||
                ask.isPending
              }
            >
              <span>
                {teaching
                  ? "Draft workflow"
                  : assigning
                    ? "Start work"
                    : "Send"}
              </span>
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
          {ask.isPending && (
            <div>
              <AnswerProgress startedAt={ask.submittedAt || undefined} />
              <button
                type="button"
                onClick={() =>
                  void api.cancelAsk().catch(() => setStopAskError(true))
                }
              >
                Stop this reply
              </button>
              {stopAskError && (
                <p role="alert">
                  The stop request didn’t reach Fyralis. Your message is still
                  here; try stopping again.
                </p>
              )}
            </div>
          )}
          {ask.isError && (
            <p className="local-error" role="alert">
              {ask.error instanceof ApiError &&
              ask.error.code === "ask_cancelled"
                ? "Question stopped. An inference already in progress may finish; no further model call will start."
                : failedSavedAskId
                  ? "The saved receipt is unavailable. Retry saved work to read the same request again."
                  : "Fyralis couldn’t finish this reply. Your writing is still here; you can try sending it again."}
            </p>
          )}
        </>
      </form>
    );
  };
  const inlineWorkspaceAsk =
    askLanding && (!conversationEntry || conversationEntry.composeOnly);
  const inboxProps = {
    identity: workspaceIdentity,
    webStaffQuestions: canUseWebStaffInbox,
    simulatedStaffQuestions: canUseStaffInbox,
    reportingTimezone: session.data?.reporting_timezone,
    onOpenDecision: openInboxDecision,
    onOpenWork: openWork,
    onOpenCase: openStaffCase,
    onOpenInbox: openInbox,
    onOpenFollowUp: (followUpId: string) =>
      navigateWorkspace({ section: "alerts", followUpId }),
  };
  const workflowLocation = ui.workflow && {
    section: "workflow" as const,
    workflow: ui.workflow,
    subscriptionId: ui.workflowSubscriptionId,
    tab: ui.workflowTab,
  };
  const conversationContent = conversationEntry && (
    <AskConversation
      key={conversationEntry.key}
      entry={conversationEntry}
      onConversationStarted={() =>
        setConversationEntry((current) =>
          current?.key === conversationEntry.key
            ? { ...current, composeOnly: false }
            : current,
        )
      }
      canAsk={
        canUseModelAsk ||
        (canAsk &&
          Boolean(
            conversationEntry.context?.invoice ||
            conversationEntry.context?.analytics,
          ))
      }
      allowNewConversation={!workflowHome}
      onOpenHistory={
        shaurya
          ? () => navigateWorkspace({ section: "ask", history: true })
          : undefined
      }
      onHistoryThreadOpen={
        shaurya
          ? (threadId, replyId) =>
              navigateWorkspace({ section: "ask", threadId, replyId })
          : undefined
      }
      onOpenNewConversation={
        shaurya && askLanding && canUseModelAsk
          ? openNewWorkspaceConversation
          : undefined
      }
      onRemoveWorkspaceScope={
        shaurya && !workflowHome ? openNewWorkspaceConversation : undefined
      }
      onBookmarkAcceptedThread={
        shaurya ? bookmarkAcceptedWorkspaceThread : undefined
      }
      recentConversation={
        conversationEntry.history && conversationReturn
          ? {
              threadId: conversationReturn.threadId,
              title: conversationReturn.title,
              open: () => {
                const threadId = conversationReturn.threadId;
                if (
                  shaurya &&
                  threadId &&
                  !localThreads.current.has(threadId)
                ) {
                  navigateWorkspace({ section: "ask", threadId });
                  return;
                }
                if (shaurya) navigateWorkspace({ section: "ask" });
                else ui.setUtility(undefined);
                openConversation(
                  conversationReturn,
                  conversationOpener.current ?? undefined,
                );
              },
            }
          : undefined
      }
      onOpenWork={openWork}
      onClose={closeConversation}
      onOpenEvidence={(id, context, workspace) => {
        const kind =
          workspace &&
          workspaceIndexData?.workflows.find(({ subscriptions }) =>
            subscriptions?.some(
              ({ subscription_id }) =>
                subscription_id === workspace.subscription_id,
            ),
          )?.kind;
        if (kind && workspace?.case_id)
          context = {
            ...context,
            workflowEvidence: {
              kind,
              caseId: workspace.case_id,
              subscriptionId: workspace.subscription_id,
              snapshotId: workspace.snapshot_id,
            },
          };
        openSource(id, context);
        const active =
          visibleThread.current?.entryKey === conversationEntry.key
            ? visibleThread.current
            : undefined;
        sourceConversation.current = {
          sourceId: id,
          threadId: active?.id,
          goalId: active?.goalId ?? conversationEntry.goalId,
        };
      }}
      onRefresh={() => {
        if (ui.selectedGoalId) void focus.refetch();
      }}
      goalTitle={titleForGoal}
      onSelectThread={(id, goalId, persisted, workspace) => {
        if (persisted) localThreads.current.delete(id);
        else localThreads.current.add(id);
        if (activeEntryKey.current !== conversationEntry.key) return;
        const scope = workspace ?? conversationEntry.workspace;
        activeThreads.current.set(threadScopeKey(goalId, scope), id);
        visibleThread.current = {
          entryKey: conversationEntry.key,
          id,
          goalId,
          workspace: scope,
        };
      }}
      onReply={(answer, threadId) => {
        replyThreads.current.set(answer.conversation_id, {
          threadId,
          goalId: conversationEntry.goalId,
          title: conversationEntry.title,
        });
        if (answer.message_receipt?.report?.status === "saved_for_processing")
          for (const key of ["focus", "state-context", "evidence"])
            void queryClient.invalidateQueries({ queryKey: [key] });
      }}
      resumeWorkflow={resumeWorkflow}
      onWorkflowResumeHandled={workflowResumeHandled}
      relatedGoals={(ids, threadId) => (
        <AnswerGoalLinks
          records={goalsUsingEvidence(ids, answerRecords).filter(
            ({ goal }) => goal.goal_id !== conversationEntry.goalId,
          )}
          onOpen={(id) => openConversationGoal(id, threadId)}
        />
      )}
      onOpenGoal={openConversationGoal}
    />
  );
  const askDock = (
    <footer
      className={`ask-dock${ui.askOpen ? " is-open" : ""}${ui.inspectorOpen && selected && !ui.utility ? " ask-dock-goal" : ""}`}
      data-motion={askInstant ? "instant" : "pointer"}
      hidden={
        (shaurya && !canUseModelAsk && !ui.askOpen) ||
        (askLanding && !conversationEntry?.history) ||
        (Boolean(conversationEntry) &&
          !(shaurya && conversationEntry?.history)) ||
        (showingAnswer && !ui.askOpen)
      }
    >
      <div className="ask-dock-inner">
        <div
          className="ask-launcher-row"
          aria-hidden={ui.askOpen}
          inert={ui.askOpen}
        >
          <button
            className="ask-launcher"
            aria-label={
              ui.inspectorOpen && selected && !ui.utility
                ? `Ask Fyralis about ${selectedTitle}`
                : undefined
            }
            onMouseDown={(event) => {
              if (ui.inspectorOpen && selected && !ui.utility)
                event.preventDefault();
            }}
            aria-hidden={ui.askOpen}
            aria-describedby={hasAskDraft ? "ask-retained-draft" : undefined}
            aria-keyshortcuts="Control+K Meta+K"
            inert={ui.askOpen}
            onClick={
              shaurya && conversationEntry?.history
                ? openNewWorkspaceConversation
                : openDefaultAsk
            }
            aria-expanded={ui.askOpen || (showingAnswer ? undefined : false)}
            aria-controls={
              ui.askOpen || !showingAnswer ? "ask-entry" : undefined
            }
          >
            <svg
              className="ask-icon"
              viewBox="0 0 20 20"
              width="18"
              height="18"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              aria-hidden="true"
            >
              <path d="M5 3.5h10a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H8l-4 3v-3a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Z" />
              <path d="M6 7.5h8M6 10.5h5" />
            </svg>
            {ui.inspectorOpen && selected && !ui.utility ? (
              <span className="ask-goal-identity">
                <strong>Ask Fyralis</strong>{" "}
                <small>about {selectedTitle}</small>
              </span>
            ) : (
              <span className="ask-goal-identity">
                <strong>Ask Fyralis</strong>{" "}
                <small>
                  {showingAnswer
                    ? "Ask a follow-up…"
                    : ui.section === "work" && ui.selectedWorkId && !ui.utility
                      ? isAssignment(ui.selectedWorkId)
                        ? "Ask about this assignment…"
                        : "Ask about this work…"
                      : ui.selectedGoalId && ui.utility !== "notifications"
                        ? "Ask about this goal…"
                        : workflowAskTarget &&
                            ui.section === "workflow" &&
                            !ui.utility
                          ? workflowAskTarget.label
                          : "Ask about your company…"}
                </small>
              </span>
            )}
          </button>
          {hasAskDraft && (
            <span className="ask-draft-indicator" id="ask-retained-draft">
              Draft
            </span>
          )}
          {!ui.askOpen &&
          (!ui.inspectorOpen || !selected || ui.utility) &&
          (canAsk || conversationReturn) ? (
            <button
              type="button"
              className="ask-history-entry"
              aria-label="Conversations"
              title="Conversations"
              onClick={(event) =>
                openConversation(
                  { title: "Your company", history: true },
                  event.currentTarget,
                )
              }
            >
              <ProductIcon name="history" size={18} />
            </button>
          ) : (
            <kbd aria-hidden="true">⌘ K</kbd>
          )}
        </div>
        <div
          id="ask-entry"
          className={`ask-entry${ui.askOpen ? " is-open" : ""}`}
          role="region"
          aria-label="Ask Fyralis"
          aria-hidden={!ui.askOpen}
          inert={!ui.askOpen}
          ref={askEntryRef}
        >
          <div className="ask-entry-reveal">
            {(ui.askOpen || askEntryPresent) &&
              !usingGoalDock &&
              renderAskComposer()}
            <div className="goal-ask-slot" ref={setGoalAskHost} />
          </div>
        </div>
      </div>
    </footer>
  );
  const workspaceFrontDoor = {
    section: morningBrief ? "brief" : "ask",
  } as const;
  return (
    <div className={`app-shell${shaurya ? " shaurya-shell" : ""}`}>
      <header className={`topbar${shaurya ? " shaurya-topbar" : ""}`}>
        <div className="brand">
          {shaurya ? (
            <a
              className="shaurya-brand-link"
              aria-label="Fyralis home"
              href={workspaceHref(workspaceFrontDoor)}
              onClick={(event) => {
                if (
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey
                )
                  return;
                event.preventDefault();
                navigateWorkspace(workspaceFrontDoor);
              }}
            >
              <span className="brand-mark">
                <FyralisMark />
              </span>
              <strong>Fyralis</strong>
            </a>
          ) : (
            <>
              <span className="brand-mark">
                <FyralisMark />
              </span>
              <strong>Fyralis</strong>
            </>
          )}
          <span className="company-name">{companyName}</span>
          {!writes &&
            !session.data?.operations?.capability_requests &&
            !session.data?.operations?.invoice_import &&
            !session.data?.operations?.invoice_review &&
            !session.data?.operations?.invoice_reconcile &&
            !session.data?.operations?.analytics &&
            !canUseStaffInbox &&
            !canUseWebStaffInbox &&
            !canReviewStaffCases &&
            !session.data?.operations?.work &&
            !session.data?.operations?.feedback && (
              <small className="brief-scope-note">
                Saved view · changes unavailable
              </small>
            )}
        </div>
        {shaurya ? (
          <ShauryaNavigation
            current={
              ui.utility
                ? undefined
                : {
                    section: askLanding ? "ask" : ui.section,
                    workflow: ui.workflow,
                  }
            }
            index={workspaceIndexData}
            unread={
              workspaceAttention.isSuccess
                ? workspaceAttention.data.items.filter((item) => item.unread)
                    .length
                : undefined
            }
            navRef={mainNavRef}
            onNavigate={navigateWorkspace}
            onNewConversation={
              canUseModelAsk ? openNewWorkspaceConversation : undefined
            }
            workflowHome={workflowHome}
            morningBrief={morningBrief}
            nativeLinks={[
              { section: "home", label: "Home" },
              { section: "goals", label: "Company goals" },
              ...(canReadUnderstanding
                ? [
                    {
                      section: "understanding" as const,
                      label: "Business understanding",
                    },
                  ]
                : []),
              ...(canOpenWork || session.data?.operations?.work_navigation
                ? [{ section: "work" as const, label: "Work" }]
                : []),
              ...(session.data?.operations?.invoices
                ? [{ section: "invoices" as const, label: "Invoices" }]
                : []),
              ...(session.data?.operations?.analytics
                ? [{ section: "analytics" as const, label: "Analytics" }]
                : []),
              ...(session.data?.operations?.capability_requests
                ? [{ section: "requests" as const, label: "Delivery requests" }]
                : []),
            ]}
          />
        ) : (
          <nav className="home-nav" aria-label="Main views" ref={mainNavRef}>
            <button
              aria-current={
                ui.section === "home" &&
                !ui.utility &&
                !showingAnswer &&
                !ui.askOpen &&
                !conversationEntry
                  ? "page"
                  : undefined
              }
              className={
                ui.section === "home" &&
                !ui.utility &&
                !showingAnswer &&
                !ui.askOpen &&
                !conversationEntry
                  ? "active"
                  : ""
              }
              onClick={() => openMainView("home")}
            >
              <ProductIcon name="home" />
              Today
            </button>
            <button
              aria-current={
                ui.section === "goals" &&
                !ui.utility &&
                !showingAnswer &&
                !ui.askOpen &&
                !conversationEntry
                  ? "page"
                  : undefined
              }
              className={
                ui.section === "goals" &&
                !ui.utility &&
                !showingAnswer &&
                !ui.askOpen &&
                !conversationEntry
                  ? "active"
                  : ""
              }
              onClick={() => openMainView("goals")}
            >
              <ProductIcon name="goals" />
              Company
            </button>
            {canOpenWork ? (
              <button
                aria-current={
                  ui.section === "work" &&
                  !ui.utility &&
                  !showingAnswer &&
                  !ui.askOpen &&
                  !conversationEntry
                    ? "page"
                    : undefined
                }
                className={
                  ui.section === "work" &&
                  !ui.utility &&
                  !showingAnswer &&
                  !ui.askOpen &&
                  !conversationEntry
                    ? "active"
                    : ""
                }
                onClick={() => openMainView("work")}
              >
                Work
              </button>
            ) : (
              session.data?.operations?.work_navigation && (
                <a href="/?view=work">Work</a>
              )
            )}
            {canAsk && (
              <button
                type="button"
                aria-current={
                  ui.askOpen || conversationEntry || showingAnswer
                    ? "page"
                    : undefined
                }
                className={
                  ui.askOpen || conversationEntry || showingAnswer
                    ? "active"
                    : ""
                }
                onClick={openDefaultAsk}
              >
                <ProductIcon name="chat" />
                Ask
              </button>
            )}
            {session.data?.operations?.decisions_navigation && (
              <a href="/?home=decisions">Decisions</a>
            )}
            {session.data?.operations?.invoices && (
              <button
                aria-current={
                  ui.section === "invoices" && !ui.utility && !showingAnswer
                    ? "page"
                    : undefined
                }
                className={
                  ui.section === "invoices" && !ui.utility && !showingAnswer
                    ? "active"
                    : ""
                }
                onClick={() => openMainView("invoices")}
              >
                Invoices
              </button>
            )}
            {session.data?.operations?.analytics && (
              <button
                aria-current={
                  ui.section === "analytics" && !ui.utility && !showingAnswer
                    ? "page"
                    : undefined
                }
                className={
                  ui.section === "analytics" && !ui.utility && !showingAnswer
                    ? "active"
                    : ""
                }
                onClick={() => openMainView("analytics")}
              >
                Analytics
              </button>
            )}
            {session.data?.operations?.capability_requests && (
              <button
                aria-current={
                  ui.section === "requests" && !ui.utility && !showingAnswer
                    ? "page"
                    : undefined
                }
                className={
                  ui.section === "requests" && !ui.utility && !showingAnswer
                    ? "active"
                    : ""
                }
                onClick={() => openMainView("requests")}
                aria-label="Delivery requests"
              >
                <span className="nav-request-full">Delivery requests</span>
                <span className="nav-request-short">Requests</span>
              </button>
            )}
          </nav>
        )}

        <div className="top-actions">
          <button
            className={`updates-entry${ui.utility === "notifications" ? " active" : ""}`}
            aria-current={ui.utility === "notifications" ? "page" : undefined}
            onClick={openUpdates}
          >
            <ProductIcon name="updates" />
            Company updates
          </button>
          {privateWriting.entries.length > 0 && (
            <button
              className="drafts-entry"
              onClick={() => setShowDrafts(true)}
            >
              Unsent writing
            </button>
          )}
          <details
            className="account-menu"
            onBlur={(event) => {
              if (
                event.relatedTarget &&
                !event.currentTarget.contains(event.relatedTarget as Node)
              )
                event.currentTarget.open = false;
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.preventDefault();
                event.currentTarget.open = false;
                event.currentTarget.querySelector("summary")?.focus();
              }
            }}
          >
            <summary>
              <span className="account-label">Account</span>
              <span className="mobile-more-label">More</span>
            </summary>
            <div>
              <div
                className="mobile-workspace-actions"
                onClick={(event) => {
                  if ((event.target as HTMLElement).closest("button"))
                    (
                      event.currentTarget.closest(
                        "details",
                      ) as HTMLDetailsElement
                    ).open = false;
                }}
              >
                <button
                  aria-current={
                    ui.utility === "notifications" ? "page" : undefined
                  }
                  onClick={openUpdates}
                >
                  Company updates
                </button>
                {privateWriting.entries.length > 0 && (
                  <button onClick={() => setShowDrafts(true)}>
                    Unsent writing
                  </button>
                )}
              </div>
              <small>{displayPersonName ?? "Your session"}</small>
              {session.data?.operations?.runtime_settings === true && (
                <button onClick={() => setShowRuntimeSettings(true)}>
                  Pilot settings
                </button>
              )}
              <button
                className="sign-out-entry"
                onClick={() =>
                  unsavedDrafts || unsavedRequests
                    ? setConfirmSignOut(true)
                    : logout.mutate()
                }
                disabled={logout.isPending}
              >
                {logout.isPending ? "Signing out…" : "Sign out"}
              </button>
              {logout.isError && (
                <span className="top-error" role="status">
                  Sign out failed. Try again.
                </span>
              )}
            </div>
          </details>
        </div>
      </header>
      {session.data?.operations?.human_reports && (
        <div className="human-questions-slot">
          <HumanQuestions
            key={sessionIdentity(session.data)}
            showAttention={session.data.operations.human_attention === true}
          />
        </div>
      )}
      {privateWriting.loadFailed && (
        <p className="private-draft-load-error" role="alert">
          Saved follow-up drafts couldn’t be loaded.{" "}
          <button onClick={privateWriting.retryLoad}>Try again</button>
        </p>
      )}

      {session.data?.operations?.runtime_settings === true && (
        <RuntimeSettingsDialog
          key={session.data.actor_object_id ?? "operator"}
          open={showRuntimeSettings}
          onClose={() => setShowRuntimeSettings(false)}
        />
      )}
      {showDrafts && (
        <DraftRecovery
          onClose={() => setShowDrafts(false)}
          onOpenGoal={(id) =>
            shaurya ? openConversationGoal(id) : ui.selectGoal(id)
          }
          onResumeWork={openWork}
          onResumeWorkHub={() => {
            openMainView("work");
            setPrivateWorkResume((request) => request + 1);
          }}
          onResumeRequest={() => {
            openMainView("requests");
            setPrivateRequestResume((request) => request + 1);
          }}
          onResumeFollowUp={(draft) => {
            if (!draft.goalId) return;
            void queryClient.invalidateQueries({
              queryKey: ["focus", draft.goalId],
            });
            if (shaurya)
              navigateWorkspace({ section: "goals", goalId: draft.goalId });
            else ui.selectGoal(draft.goalId);
            setFollowUpResume({
              ...draft,
              request: ++followUpResumeSequence.current,
            });
          }}
          onResumeWorkflow={(draft) => {
            if (!draft.workflowId || !draft.conversationId) return;
            setResumeWorkflow({
              workflowId: draft.workflowId,
              conversationId: draft.conversationId,
              request: ++workflowResumeSequence.current,
            });
            const threaded = replyThreads.current.get(draft.conversationId);
            if (threaded) {
              if (visibleThread.current?.id !== threaded.threadId)
                openConversation(threaded);
              return;
            }
            ui.setAskOpen(false);
            ui.setUtility(undefined);
            const present = [displayedAnswer, ...earlierAnswers].some(
              (answer) =>
                answer?.conversation_id === draft.conversationId &&
                answer?.message_receipt?.workflow?.authoring_id ===
                  draft.workflowId,
            );
            if (present) setExploringAnswer(false);
            else if (draft.conversationId)
              ask.mutate(
                { question: "", resumeId: draft.conversationId },
                {
                  onSuccess: (answer) => {
                    retainSavedAskScope(answer);
                    setExploringAnswer(false);
                  },
                },
              );
          }}
          onResumeConversation={(draft) => {
            if (draft.threadId) {
              const writing = privateWriting.entries.find(
                ([key, entry]) =>
                  key.endsWith(":draft") &&
                  entry.recovery?.threadId === draft.threadId,
              );
              const context = privateWriting.entries.find(
                ([key, entry]) =>
                  key.endsWith(":context") &&
                  entry.recovery?.threadId === draft.threadId,
              );
              openConversation({
                threadId: draft.threadId,
                goalId: draft.goalId,
                title: draft.title,
                workspace: draft.workspace,
                recoveredDraft: {
                  text: writing ? String(writing[1].value) : "",
                  context: context?.[1].value as ReadingContext | undefined,
                },
              });
              return;
            }
            if (draft.resume === "goal-conversation" && draft.goalId) {
              setAskEntryMode("goal");
              ui.selectGoal(draft.goalId);
              ui.setAskOpen(true);
            } else {
              setAskEntryMode("global");
              setAskScopeOverride(draft.goalId ?? null);
              setAskWorkId(draft.workId);
              ui.setAskOpen(true);
            }
          }}
          onResumeAssignment={
            canAsk && canRunWork
              ? () => {
                  if (
                    shaurya &&
                    workspaceIndexData?.workflows.some(
                      (entry) =>
                        entry.kind === "management" &&
                        entry.management_delegation_available,
                    )
                  ) {
                    if (ui.workflow !== "management")
                      navigateWorkspace({
                        section: "workflow",
                        workflow: "management",
                      });
                  } else if (ui.section !== "work") openMainView("work");
                  openExplicitWorkAsk();
                }
              : undefined
          }
          onResumeGoal={
            canRevise || canCreate
              ? (id) => {
                  if (id && canRevise) {
                    ui.selectGoal(id);
                    setGoalEditor("edit");
                  } else if (!id && canCreate) setGoalEditor("new");
                }
              : undefined
          }
        />
      )}
      {confirmSignOut && (
        <div
          className="ask-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Unsent drafts"
          ref={signOutRef}
          tabIndex={-1}
        >
          <div className="work-panel">
            <h2>Keep your unsent work</h2>
            <p>
              Your drafts are kept while you browse. Signing out discards text
              you have not saved or copied.
            </p>
            {unsavedDrafts && (
              <button
                className="primary"
                onClick={() => {
                  setConfirmSignOut(false);
                  setShowDrafts(true);
                }}
              >
                Review unsent writing
              </button>
            )}

            {unsavedRequests && (
              <button
                className={unsavedDrafts ? "" : "primary"}
                onClick={() => {
                  setConfirmSignOut(false);
                  openMainView("requests");
                }}
              >
                Return to Work requests
              </button>
            )}
            <button onClick={() => setConfirmSignOut(false)}>
              Keep working
            </button>
            <button
              onClick={() => {
                setConfirmSignOut(false);
                logout.mutate();
              }}
            >
              Discard drafts and sign out
            </button>
          </div>
        </div>
      )}
      {ui.utility && (
        <div
          className={
            ui.utility === "notifications" ? "updates-page" : "ask-overlay"
          }
          hidden={
            ui.utility === "notifications" &&
            Boolean(conversationEntry && !conversationEntry.composeOnly)
          }
          role={ui.utility === "notifications" ? "main" : "dialog"}
          aria-modal={ui.utility === "notifications" ? undefined : true}
          aria-label={
            ui.utility === "notifications"
              ? "Company updates"
              : `${ui.utility} workspace`
          }
          ref={utilityDialogRef}
          tabIndex={-1}
        >
          <div
            className={`work-panel utility-panel${ui.utility === "notifications" ? " company-news-panel" : ""}`}
          >
            <button
              className="close"
              onClick={() => ui.setUtility(undefined)}
              aria-label={`Close ${ui.utility} workspace`}
            >
              <ProductIcon name="close" size={18} />
            </button>
            {ui.utility === "notifications" ? (
              <h1>Company updates</h1>
            ) : (
              <>
                <small className="eyebrow">
                  {selected && ["scenarios", "delegations"].includes(ui.utility)
                    ? selectedTitle
                    : "Company workspace"}
                </small>
                <h2>
                  {ui.utility === "scenarios"
                    ? "Proposed approaches"
                    : ui.utility === "delegations"
                      ? "Delegated permissions"
                      : "Company updates"}
                </h2>
              </>
            )}
            {utilityMessage && <p role="status">{utilityMessage}</p>}
            {ui.utility === "notifications" ? (
              <GoalUpdates
                company={updates.data}
                onAsk={
                  canAsk
                    ? (context) => {
                        ui.setUtility(undefined);
                        openReadingAsk(context);
                      }
                    : undefined
                }
                onOpenEvidence={openSource}
                loading={updates.isFetching}
                readError={updates.error}
                onRetry={() => void updates.refetch()}
                hasMore={updates.hasNextPage}
                onLoadMore={() => void updates.fetchNextPage()}
                onOpenGoal={(id) => {
                  ui.setUtility(undefined);
                  ui.selectGoal(id);
                }}
                onRead={(id) => markNotificationRead.mutate(id)}
                saving={
                  markNotificationRead.isPending
                    ? markNotificationRead.variables
                    : undefined
                }
                failed={markNotificationRead.isError}
              />
            ) : ui.utility === "scenarios" ? (
              <div className="record-list">
                {scenarios.isLoading && <p>Loading route scenarios…</p>}
                {scenarios.isError && (
                  <p className="local-error">
                    Route scenarios are temporarily unavailable.
                    <button onClick={() => void scenarios.refetch()}>
                      Try again
                    </button>
                  </p>
                )}
                {goalScenarios.map((scenario) => (
                  <article key={scenario.scenario_id}>
                    <div>
                      <strong>{scenario.title}</strong>
                      <p>{scenario.description}</p>
                      <span className="record-status">{scenario.status}</span>
                    </div>
                    {scenario.allowed_actions?.length && (
                      <div className="row-actions">
                        <button
                          disabled={
                            !canRoute ||
                            !scenario.allowed_actions?.includes("reject") ||
                            transitionScenario.isPending
                          }
                          onClick={() =>
                            setUtilityChoice({
                              kind: "scenario",
                              scenario,
                              action: "reject",
                            })
                          }
                        >
                          Reject
                        </button>
                        <button
                          className="primary"
                          disabled={
                            !canRoute ||
                            !scenario.allowed_actions?.includes("accept") ||
                            transitionScenario.isPending
                          }
                          onClick={() =>
                            setUtilityChoice({
                              kind: "scenario",
                              scenario,
                              action: "accept",
                            })
                          }
                        >
                          Review proposed route
                        </button>
                      </div>
                    )}
                  </article>
                ))}
                {!scenarios.isLoading &&
                  !scenarios.isError &&
                  !goalScenarios.length && (
                    <p>
                      {selected
                        ? "No route proposals are linked to this goal."
                        : "No route scenarios are currently open."}
                    </p>
                  )}
                {transitionScenario.isError && (
                  <p className="local-error">
                    The route changed or could not be updated. Review the latest
                    comparison before trying again.
                    <button
                      onClick={() => {
                        void scenarios.refetch();
                        void scenarioComparison.refetch();
                      }}
                    >
                      Refresh proposal
                    </button>
                  </p>
                )}
              </div>
            ) : (
              <div className="record-list">
                {delegations.isLoading && <p>Loading delegated authority…</p>}
                {delegations.isError && (
                  <p className="local-error">
                    Delegated authority is temporarily unavailable.
                    <button onClick={() => void delegations.refetch()}>
                      Try again
                    </button>
                  </p>
                )}
                {goalDelegations.map((delegation) => (
                  <article key={delegation.delegation_id}>
                    <div>
                      <strong>{delegation.scope} authority</strong>
                      <p>{delegation.rationale}</p>
                      <p>
                        From{" "}
                        {delegation.delegator_object_id ===
                        session.data?.actor_object_id
                          ? "you"
                          : (delegation.delegator_name ??
                            "the recorded grantor")}{" "}
                        to{" "}
                        {delegation.delegate_object_id ===
                        session.data?.actor_object_id
                          ? "you"
                          : (delegation.delegate_name ??
                            "the recorded delegate")}
                      </p>
                      <p>
                        For{" "}
                        {delegation.target_goal_ids
                          .map((id) =>
                            linkedGoalLabel(id, delegation.target_goals),
                          )
                          .join(", ")}
                      </p>
                      <details className="authority-dates">
                        <summary>
                          Validity ·{" "}
                          {delegation.valid_from
                            ? briefDate(delegation.valid_from)
                            : "Start date unavailable"}
                          {delegation.valid_to
                            ? ` – ${briefDate(delegation.valid_to)}`
                            : " · no end date recorded"}
                        </summary>
                        <small>
                          {delegation.valid_from
                            ? `From ${new Date(delegation.valid_from).toLocaleString()}`
                            : "Start date unavailable"}
                          {delegation.valid_to
                            ? ` until ${new Date(delegation.valid_to).toLocaleString()}`
                            : " · no end date recorded"}
                        </small>
                      </details>
                      <span className="record-status">{delegation.status}</span>
                    </div>
                    <div className="row-actions">
                      {delegation.allowed_actions?.includes("accept") && (
                        <button
                          className="primary"
                          disabled={
                            !canDelegation || transitionDelegation.isPending
                          }
                          onClick={() =>
                            setUtilityChoice({
                              kind: "delegation",
                              delegation,
                              action: "accept",
                            })
                          }
                        >
                          Accept
                        </button>
                      )}
                      {delegation.allowed_actions?.includes("revoke") && (
                        <button
                          disabled={
                            !canDelegation || transitionDelegation.isPending
                          }
                          onClick={() =>
                            setUtilityChoice({
                              kind: "delegation",
                              delegation,
                              action: "revoke",
                            })
                          }
                        >
                          Revoke
                        </button>
                      )}
                    </div>
                  </article>
                ))}
                {!delegations.isLoading &&
                  !delegations.isError &&
                  !goalDelegations.length && (
                    <p>
                      {selected
                        ? "No authority records are linked to this goal."
                        : "No delegations are currently visible."}
                    </p>
                  )}
                {transitionDelegation.isError && (
                  <p className="local-error">
                    The authority request changed or could not be updated.
                    <button onClick={() => void delegations.refetch()}>
                      Refresh authority request
                    </button>
                  </p>
                )}
              </div>
            )}
            {utilityChoice && (
              <div className="decision-confirmation">
                <strong>
                  {utilityChoice.kind === "scenario"
                    ? `${utilityChoice.action === "accept" ? "Accept" : "Reject"} this route?`
                    : `${utilityChoice.action === "accept" ? "Accept" : "Revoke"} this delegated authority?`}
                </strong>
                <p>
                  {utilityChoice.kind === "scenario"
                    ? utilityChoice.scenario.title
                    : `${utilityChoice.delegation.scope} authority for ${utilityChoice.delegation.delegate_name ?? "the recorded delegate"} on ${utilityChoice.delegation.target_goal_ids.map((id) => linkedGoalLabel(id, utilityChoice.delegation.target_goals)).join(", ")}`}
                </p>
                <p>
                  {utilityChoice.kind === "scenario"
                    ? utilityChoice.action === "accept"
                      ? "This applies the proposed route changes to the goals above. The work still needs to be carried out."
                      : "This records your rejection of the route proposal."
                    : utilityChoice.action === "accept"
                      ? "You accept the recorded authority and its limits for the goals above."
                      : "This revokes the recorded delegated authority in Fyralis."}
                </p>
                {utilityChoice.kind === "scenario" && (
                  <div className="scenario-comparison">
                    <p className="brief-scope-note">
                      Recording a decision saves your choice. Accepting this
                      proposal separately applies its route changes; it does not
                      carry out or authorize the work.
                    </p>
                    {scenarioComparison.isLoading && (
                      <p>Comparing the current and proposed routes…</p>
                    )}
                    {scenarioComparison.isError && (
                      <p role="alert">
                        The route comparison could not be read.
                        <button
                          onClick={() => void scenarioComparison.refetch()}
                        >
                          Try again
                        </button>
                      </p>
                    )}
                    {scenarioComparison.data?.comparison.routes.map(
                      (route, index) => (
                        <section key={index}>
                          <strong>Route {index + 1}</strong>
                          <dl>
                            <dt>Current</dt>
                            <dd>
                              {route.current?.description ?? "No current route"}
                              {route.current && (
                                <p>
                                  {route.current.requirement_goal_ids
                                    .map((id) =>
                                      linkedGoalLabel(
                                        id,
                                        scenarioComparison.data?.target_goals,
                                      ),
                                    )
                                    .join(" · ")}
                                </p>
                              )}
                            </dd>
                            <dt>Proposed</dt>
                            <dd>
                              {route.proposed.description}
                              <p>
                                {route.proposed.requirement_goal_ids
                                  .map((id) =>
                                    linkedGoalLabel(
                                      id,
                                      scenarioComparison.data?.target_goals,
                                    ),
                                  )
                                  .join(" · ")}
                              </p>
                              <p>{route.proposed.rationale}</p>
                            </dd>
                          </dl>
                        </section>
                      ),
                    )}
                    {scenarioComparison.data?.impacts.map((impact) => (
                      <article key={impact.goal_id}>
                        <strong>
                          {linkedGoalLabel(
                            impact.goal_id,
                            impact.goal_title
                              ? [
                                  {
                                    goal_id: impact.goal_id,
                                    title: impact.goal_title,
                                  },
                                ]
                              : scenarioComparison.data?.target_goals,
                          )}
                        </strong>
                        <p>
                          {impact.gap.brief?.position ??
                            impact.gap.text ??
                            "No saved assessment available."}
                        </p>
                      </article>
                    ))}
                  </div>
                )}
                {utilityChoice.kind === "scenario" &&
                  scenarioComparison.data &&
                  scenarioComparison.data.comparison.scenario.version !==
                    utilityChoice.scenario.version && (
                    <p role="alert">
                      This proposal changed. Review the latest comparison above
                      before continuing.
                      <button
                        onClick={() => {
                          transitionScenario.reset();
                          setUtilityChoice({
                            ...utilityChoice,
                            scenario:
                              scenarioComparison.data!.comparison.scenario,
                          });
                        }}
                      >
                        Use this reviewed proposal
                      </button>
                    </p>
                  )}
                {utilityChoice.kind === "scenario" &&
                  scenarioComparison.data &&
                  !scenarioComparison.data.comparison.scenario.allowed_actions?.includes(
                    utilityChoice.action,
                  ) && (
                    <p role="status">
                      This proposal is no longer available for this action. Its
                      route, status or your authority may have changed. Review
                      the current proposal before continuing.
                    </p>
                  )}
                {utilityChoice.kind === "delegation" &&
                  delegations.data?.some(
                    (item) =>
                      item.delegation_id ===
                        utilityChoice.delegation.delegation_id &&
                      item.version !== utilityChoice.delegation.version,
                  ) && (
                    <p role="alert">
                      This authority request changed. Review its latest details
                      before continuing.
                      <button
                        onClick={() => {
                          const latest = delegations.data!.find(
                            (item) =>
                              item.delegation_id ===
                              utilityChoice.delegation.delegation_id,
                          )!;
                          transitionDelegation.reset();
                          setUtilityChoice({
                            ...utilityChoice,
                            delegation: latest,
                          });
                        }}
                      >
                        Use the latest request
                      </button>
                    </p>
                  )}
                <div className="decision-confirmation-actions">
                  <button
                    onClick={() => {
                      setUtilityChoice(undefined);
                      requestAnimationFrame(() =>
                        utilityDialogRef.current?.focus(),
                      );
                    }}
                  >
                    Cancel
                  </button>
                  <button
                    className="primary"
                    disabled={
                      transitionScenario.isPending ||
                      transitionDelegation.isPending ||
                      (utilityChoice.kind === "scenario" &&
                        (!canRoute ||
                          scenarioComparison.isFetching ||
                          !scenarioComparison.data ||
                          scenarioComparison.data.comparison.scenario
                            .version !== utilityChoice.scenario.version ||
                          !scenarioComparison.data.comparison.scenario.allowed_actions?.includes(
                            utilityChoice.action,
                          ))) ||
                      (utilityChoice.kind === "delegation" &&
                        (delegations.isFetching ||
                          delegations.data?.find(
                            (item) =>
                              item.delegation_id ===
                              utilityChoice.delegation.delegation_id,
                          )?.version !== utilityChoice.delegation.version ||
                          !canDelegation ||
                          !utilityChoice.delegation.allowed_actions?.includes(
                            utilityChoice.action,
                          )))
                    }
                    onClick={() => {
                      if (utilityChoice.kind === "scenario")
                        transitionScenario.mutate(
                          {
                            scenario:
                              scenarioComparison.data!.comparison.scenario,
                            action: utilityChoice.action,
                          },
                          {
                            onSuccess: () => {
                              setUtilityMessage(
                                `Route ${utilityChoice.action === "accept" ? "accepted" : "rejected"}. The work has not been executed by this action.`,
                              );
                              setUtilityChoice(undefined);
                              requestAnimationFrame(() =>
                                utilityDialogRef.current?.focus(),
                              );
                            },
                          },
                        );
                      else
                        transitionDelegation.mutate(
                          {
                            delegation: utilityChoice.delegation,
                            action: utilityChoice.action,
                          },
                          {
                            onSuccess: () => {
                              setUtilityMessage(
                                `Authority ${utilityChoice.action === "accept" ? "accepted" : "revoked"}. Review the recorded scope before relying on it.`,
                              );
                              setUtilityChoice(undefined);
                              requestAnimationFrame(() =>
                                utilityDialogRef.current?.focus(),
                              );
                            },
                          },
                        );
                    }}
                  >
                    Confirm {utilityChoice.action}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      {briefRoute &&
        !ui.utility &&
        !showingAnswer &&
        (!conversationEntry || conversationEntry.composeOnly) && (
          <main
            aria-label="Morning brief"
            className="shaurya-page shaurya-route-page"
            tabIndex={-1}
          >
            {morningBrief ? (
              <MorningBrief
                identity={workspaceIdentity}
                actorId={session.data?.actor_object_id ?? undefined}
                reportingTimezone={session.data?.reporting_timezone}
                index={workspaceIndex}
                onNavigate={navigateWorkspace}
                onOpenDecision={openInboxDecision}
                onOpenSource={openSource}
              />
            ) : (
              <div className="shaurya-route-message">
                <h1>Morning brief</h1>
                <p>Morning brief is unavailable for this account.</p>
              </div>
            )}
          </main>
        )}
      {shaurya &&
        ui.section === "understanding" &&
        !ui.utility &&
        !showingAnswer &&
        !conversationEntry &&
        (canReadUnderstanding ? (
          <BusinessUnderstanding
            key={workspaceIdentity}
            identity={workspaceIdentity}
            onOpenEvidence={(id, author) =>
              openSource(id, {
                title: author ? `Reply from ${author}` : "Employee reply",
              })
            }
          />
        ) : (
          <main
            className="shaurya-page shaurya-route-page"
            aria-label="Business understanding"
            tabIndex={-1}
          >
            <h1>Business understanding</h1>
            <p>Business understanding is unavailable for this account.</p>
          </main>
        ))}
      {shaurya &&
        !ui.utility &&
        !showingAnswer &&
        (!conversationEntry || conversationEntry.composeOnly) &&
        (ui.section === "alerts" ? (
          <div className="shaurya-page shaurya-route-page" tabIndex={-1}>
            <ShauryaInbox
              {...inboxProps}
              questionId={params.get("question") || undefined}
              followUpId={params.get("followUp") || undefined}
              sharedFollowUpId={params.get("sharedFollowUp") || undefined}
            />
          </div>
        ) : ui.section === "workflow" ? (
          <div className="shaurya-page shaurya-route-page" tabIndex={-1}>
            {returnToBrief && (
              <a
                className="shaurya-brief-return"
                href={workspaceHref(workspaceFrontDoor)}
                onClick={(event) => {
                  if (
                    event.button !== 0 ||
                    event.metaKey ||
                    event.ctrlKey ||
                    event.shiftKey ||
                    event.altKey
                  )
                    return;
                  event.preventDefault();
                  navigateWorkspace(workspaceFrontDoor);
                }}
              >
                <ProductIcon name="back" size={17} /> Back to morning brief
              </a>
            )}
            {workflowLocation && ui.workflowSetup ? (
              <>
                <div className="shaurya-setup-back">
                  <button
                    type="button"
                    onClick={() => navigateWorkspace(workflowLocation)}
                  >
                    <ProductIcon name="back" />{" "}
                    {workspaceWorkflowTitle(
                      workflowLocation.workflow,
                      workflowIndexEntry?.management_delegation_available,
                    )}
                  </button>
                </div>
                <StaffPresetSetup
                  key={`${inboxProps.identity}:${workflowLocation.workflow}`}
                  identity={inboxProps.identity}
                  preset={workflowLocation.workflow}
                  onConfirmed={(subscriptionId) =>
                    navigateWorkspace({
                      ...workflowLocation,
                      subscriptionId,
                      tab: "overview",
                    })
                  }
                />
              </>
            ) : workflowLocation &&
              workflowIndexEntry &&
              canOpenWorkspaceEntry(workflowIndexEntry) ? (
              <WorkflowWorkspace
                key={workflowLocation.workflow}
                identity={inboxProps.identity}
                kind={workflowLocation.workflow}
                pageTitle={workspaceWorkflowTitle(
                  workflowLocation.workflow,
                  workflowIndexEntry.management_delegation_available,
                )}
                actorId={session.data?.actor_object_id ?? undefined}
                dealerOrderJourneys={
                  (workflowLocation.workflow === "collections" ||
                    workflowLocation.workflow === "orders") &&
                  workspaceAttention.isSuccess &&
                  workspaceAttention.isFetchedAfterMount &&
                  !workspaceAttention.isFetching
                    ? workspaceAttention.data.dealer_order_journeys
                    : undefined
                }
                onNavigateLinkedRecord={navigateWorkspace}
                onOpenFollowUp={inboxProps.onOpenFollowUp}
                canRequestFollowUp={
                  session.data?.operations?.shaurya_follow_up_issuer === true
                }
                subscriptionId={ui.workflowSubscriptionId}
                caseId={ui.workflowCaseId}
                tab={ui.workflowTab}
                onSelectSubscription={(subscriptionId) =>
                  navigateWorkspace({
                    ...workflowLocation,
                    subscriptionId,
                    tab: ui.workflowTab,
                  })
                }
                onSelectTab={(tab) =>
                  navigateWorkspace({ ...workflowLocation, tab })
                }
                onSelectCase={(caseId, subscriptionId) =>
                  navigateWorkspace({
                    ...workflowLocation,
                    subscriptionId:
                      subscriptionId ?? workflowLocation.subscriptionId,
                    tab: ui.workflowTab,
                    caseId: caseId ?? undefined,
                  })
                }
                onOpenAsk={canUseModelAsk ? openWorkspaceAsk : undefined}
                onAskTargetChange={setWorkflowAskTarget}
                onOpenWork={openWork}
                onOpenEvidence={openSource}
                onOpenSetup={
                  workflowIndexEntry.setup_available
                    ? () =>
                        navigateWorkspace({ ...workflowLocation, setup: true })
                    : undefined
                }
                onStartWork={
                  canRunWork && canAsk ? openExplicitWorkAsk : undefined
                }
                onOpenConversation={(requestId, threadId) =>
                  threadId
                    ? navigateWorkspace({
                        ...workflowLocation,
                        threadId,
                        replyId: requestId,
                      })
                    : openConversation({
                        title: "Management",
                        returnLabel: "Back to Management",
                        savedRequestId: requestId,
                      })
                }
              />
            ) : (
              <div className="shaurya-route-message" role="main">
                <h1>
                  {ui.workflow
                    ? workspaceWorkflowTitle(
                        ui.workflow,
                        workflowIndexEntry?.management_delegation_available,
                      )
                    : "Workflows"}
                </h1>
                {workspaceIndex.isPending ? (
                  <p role="status">Opening workflows…</p>
                ) : workspaceIndex.isError ? (
                  <p role="alert">
                    Workflows could not be loaded.{" "}
                    <button
                      type="button"
                      onClick={() => void workspaceIndex.refetch()}
                    >
                      Try again
                    </button>
                  </p>
                ) : (
                  <p>This workflow is unavailable in your current workspace.</p>
                )}
              </div>
            )}
          </div>
        ) : null)}
      <div
        className="legacy-workspace"
        hidden={
          (briefRoute && !ui.utility) ||
          Boolean(conversationEntry && !conversationEntry.composeOnly)
        }
      >
        {failedSavedAskId && (
          <aside
            className="answer-return"
            role="alert"
            aria-label="Saved work unavailable"
          >
            <p>This saved work receipt couldn’t be opened.</p>
            <button
              disabled={ask.isPending}
              onClick={() =>
                ask.mutate(
                  { question: "", resumeId: failedSavedAskId },
                  {
                    onSuccess: (answer) => {
                      retainSavedAskScope(answer);
                      deferReply.current = true;
                      setExploringAnswer(true);
                    },
                  },
                )
              }
            >
              Retry saved work
            </button>
            <button onClick={dismissAnswer}>Dismiss saved work</button>
          </aside>
        )}
        {exploringAnswer &&
          displayedAnswer &&
          !adoptedAnswers.current.has(displayedAnswer.conversation_id) && (
            <aside className="answer-return" aria-label="Your saved answer">
              <button
                onClick={() => {
                  if (
                    !fixture() &&
                    !displayedAnswer.message_work_id &&
                    !displayedAnswer.message_receipt?.work &&
                    !displayedAnswer.message_receipt?.workflow
                  ) {
                    openConversation({
                      threadId: displayedAnswer.thread_id,
                      focusRequestId: displayedAnswer.thread_id
                        ? displayedAnswer.conversation_id
                        : undefined,
                      savedAnswer: displayedAnswer.thread_id
                        ? undefined
                        : displayedAnswer,
                      goalId: displayedAnswer.goal_id ?? undefined,
                      title: displayedAnswer.goal_id
                        ? titleForGoal(displayedAnswer.goal_id)
                        : "Your company",
                    });
                    return;
                  }
                  deferReply.current = false;
                  focusedAnswerRef.current = displayedAnswer.conversation_id;
                  ui.setUtility(undefined);
                  setExploringAnswer(false);
                  requestAnimationFrame(() => {
                    const target = answerLinkRef.current;
                    if (target?.isConnected)
                      target.focus({ preventScroll: true });
                    else answerRef.current?.focus({ preventScroll: true });
                  });
                }}
              >
                <ProductIcon name="back" size={16} /> Return to answer{" "}
                <span>{displayedAnswer.query}</span>
              </button>
              {!ask.isPending && (
                <button
                  aria-label="Dismiss saved answer"
                  onClick={dismissAnswer}
                >
                  <ProductIcon name="close" size={18} />
                </button>
              )}
            </aside>
          )}
        {exploringAnswer && explanationScreen && goalExplanation && (
          <aside className="answer-return" aria-label="Your explanation">
            <button
              onClick={() => {
                deferReply.current = false;
                ui.setUtility(undefined);
                setExploringAnswer(false);
                requestAnimationFrame(() =>
                  answerRef.current?.focus({ preventScroll: true }),
                );
              }}
            >
              Return to explanation <span>{goalExplanation.label}</span>
            </button>
          </aside>
        )}
        {decisionReceipt && (
          <section
            className="decision-receipt"
            role="status"
            tabIndex={-1}
            ref={decisionReceiptRef}
            aria-label="Decision recorded"
          >
            {decisionReceipt.workId || decisionReceipt.workApproval ? (
              <div>
                <small>Decision recorded</small>
                <p>
                  {decisionReceipt.choice} Fyralis will use this choice when the
                  assignment continues.
                </p>
              </div>
            ) : (
              <div>
                {!receiptInGoal && (
                  <>
                    <small>Decision recorded</small>
                    <h2>{decisionReceipt.question}</h2>
                    <p>{decisionReceipt.choice}</p>
                  </>
                )}
                <p>
                  Your choice is saved. No message was sent. Share it to hand
                  over the next step.
                </p>
                <button
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(
                        `${decisionReceipt.question}\n\nDecision: ${decisionReceipt.choice}\n\nCould you confirm who will take the next step and when to expect an update?`,
                      );
                      setReceiptCopied(true);
                    } catch {
                      setReceiptCopied(false);
                    }
                  }}
                >
                  {receiptCopied
                    ? "Copied · nothing sent"
                    : "Copy decision to share"}
                </button>
                {decisionReceipt.goalIds[0] && !receiptInGoal && (
                  <button
                    onClick={() => ui.selectGoal(decisionReceipt.goalIds[0])}
                  >
                    View related goal
                  </button>
                )}
              </div>
            )}
            <button
              aria-label="Dismiss decision receipt"
              onClick={() => setDecisionReceipt(undefined)}
            >
              <ProductIcon name="close" size={18} />
            </button>
          </section>
        )}
        {(ui.section === "work" || workVisited) && canOpenWork && (
          <div
            className={`home-surface ${ui.section !== "work" || ui.inspectorOpen || showingAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
          >
            {canReviewStaffCases &&
              ui.section === "work" &&
              !ui.selectedWorkId && (
                <StaffCases key={staffIdentity} identity={staffIdentity} />
              )}
            {canUseStaffInbox &&
              ui.section === "work" &&
              !ui.selectedWorkId && (
                <StaffQuestions
                  key={staffIdentity}
                  identity={staffIdentity}
                  reportingTimezone={session.data?.reporting_timezone}
                />
              )}
            {canUseWebStaffInbox &&
              ui.section === "work" &&
              !ui.selectedWorkId && (
                <StaffQuestions
                  key={`web:${staffIdentity}`}
                  identity={staffIdentity}
                  channel="web"
                  reportingTimezone={session.data?.reporting_timezone}
                />
              )}
            {canTrackCommitments &&
              ui.section === "work" &&
              !ui.selectedWorkId && (
                <CommitmentQueue
                  key={session.data?.actor_object_id ?? "signedout"}
                  identity={session.data?.actor_object_id ?? ""}
                  lead={Boolean(session.data?.operations?.commitment_review)}
                />
              )}
            {(canRunWork || canBrowseWork) && (
              <WorkHub
                key={session.data?.actor_object_id ?? "signedout"}
                readOnly={!canRunWork}
                active={
                  ui.section === "work" &&
                  !ui.inspectorOpen &&
                  !showingAnswer &&
                  ui.utility !== "notifications"
                }
                selectedWorkId={ui.selectedWorkId}
                resumeWritingRequest={privateWorkResume}
                onAskAssignment={canUseModelAsk ? openAssignmentAsk : undefined}
                onSelectWork={(id) => {
                  deferReply.current = true;
                  setExploringAnswer(true);
                  ui.selectWork(id || undefined);
                }}
                onOpenGoal={(id) => {
                  openMainView("goals");
                  useUI.getState().selectGoal(id);
                }}
                onOpenEvidence={openSource}
                onAsk={
                  canUseModelAsk
                    ? (work, intent) => {
                        if (intent === "teaching") {
                          setAskWorkId(undefined);
                          setAskScopeOverride(null);
                          setReadingContext(undefined);
                          setAskEntryMode("workflow");
                          ui.setAskOpen(true);
                        } else if (work)
                          openReadingAsk({
                            workId: work.request.command_id,
                            goalId: work.request.goal_id ?? undefined,
                            label: "Selected work",
                            text: `Work reference: ${work.request.command_id}\nRequested outcome: ${work.request.outcome}\nRead the current native job before answering or proposing an action.`,
                          });
                        else openExplicitWorkAsk();
                      }
                    : undefined
                }
              />
            )}
          </div>
        )}
        {(ui.section === "requests" || requestsVisited) &&
          session.data?.operations?.capability_requests && (
            <div
              className={`home-surface ${ui.section !== "requests" || ui.inspectorOpen || showingAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
            >
              <CapabilityRequests
                resumeWritingRequest={privateRequestResume}
                openRequest={attentionRequest}
                onOpenRequestHandled={(request) =>
                  setAttentionRequest((current) =>
                    current?.request === request ? undefined : current,
                  )
                }
                prepared={preparedRequest}
                onPreparedHandled={() => setPreparedRequest(undefined)}
                onOpenGoal={ui.selectGoal}
                onUnsavedChange={setUnsavedRequests}
                key={session.data.actor_object_id ?? "signedout"}
                providers={session.data.capability_provider_options ?? []}
                actor={session.data.actor_object_id ?? ""}
              />
            </div>
          )}
        {ui.section === "invoices" && session.data?.operations?.invoices && (
          <div
            className={`home-surface ${showingAnswer || conversationEntry || openingSavedAnswer || ui.utility ? "workspace-hidden" : ""}`}
          >
            <InvoicePilot
              identity={sessionIdentity(session.data)}
              canImport={Boolean(session.data.operations.invoice_import)}
              canReview={Boolean(session.data.operations.invoice_review)}
              onOpenWork={
                session.data.operations.invoice_reconcile ? openWork : undefined
              }
              onAskReceipts={
                canAsk
                  ? (invoice) =>
                      openReadingAsk(
                        { label: "Selected ERP invoice", text: "", invoice },
                        "Which receipts make up the posted quantity?",
                      )
                  : undefined
              }
              onAsk={
                canAsk && canRunWork
                  ? (instruction) =>
                      openConversation({
                        question: instruction,
                        title: "Invoice reconciliation",
                        returnLabel: "Invoices",
                      })
                  : undefined
              }
            />
          </div>
        )}
        {ui.section === "analytics" && session.data?.operations?.analytics && (
          <div
            className={`home-surface ${showingAnswer || conversationEntry || openingSavedAnswer || ui.utility ? "workspace-hidden" : ""}`}
          >
            <AnalyticsWorkspace
              identity={sessionIdentity(session.data)}
              operations={session.data.operations}
              onAsk={
                canAsk
                  ? (analytics, question) =>
                      openConversation({
                        title: "ERP analytics",
                        returnLabel: "Analytics",
                        context: {
                          label: "Selected ERP analysis",
                          text: "",
                          analytics,
                        },
                        question,
                      })
                  : undefined
              }
            />
          </div>
        )}
        {!showingAnswer &&
          !ui.inspectorOpen &&
          !ui.utility &&
          ((ui.section === "work" && !canOpenWork) ||
            (ui.section === "requests" &&
              !session.data?.operations?.capability_requests) ||
            (ui.section === "invoices" &&
              !session.data?.operations?.invoices) ||
            (ui.section === "analytics" &&
              !session.data?.operations?.analytics)) && (
            <main className="goal-home" aria-label="Feature unavailable">
              <div className="goal-home-inner">
                <h1>
                  {ui.section === "work"
                    ? "Work"
                    : ui.section === "invoices"
                      ? "Invoices"
                      : ui.section === "analytics"
                        ? "Analytics"
                        : "Delivery requests"}{" "}
                  isn’t available in this workspace
                </h1>
                <p className="brief-scope-note">
                  Your saved records remain unchanged. Return Home to continue
                  with the information available to you.
                </p>
                <button
                  className="home-primary"
                  onClick={() => openMainView("home")}
                >
                  Go to Home
                </button>
              </div>
            </main>
          )}
        {openingSavedAnswer && (
          <main className="goal-home" aria-label="Saved answer">
            <div className="goal-home-inner">
              <p role="status">Opening your saved answer…</p>
            </div>
          </main>
        )}
        <div
          className={`home-surface ${briefRoute || ui.section === "requests" || ui.section === "work" || ui.section === "invoices" || ui.section === "analytics" || (shaurya && (workspaceRoute || askLanding)) || ui.inspectorOpen || showingAnswer || openingSavedAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
        >
          <div
            className={`home-surface ${ui.section !== "home" ? "workspace-hidden" : ""}`}
          >
            <PersonalGoalHome
              onReadSavedAdvice={(advice) =>
                advice.threadId
                  ? openConversation({
                      threadId: advice.threadId,
                      title: "Your company",
                      returnLabel: "Home",
                    })
                  : openConversation({
                      title: "Your company",
                      returnLabel: "Home",
                      savedRequestId: advice.requestId,
                    })
              }
              operationalCount={operationalAttentionCount}
              hasOperationalAttention={Boolean(
                session.data?.operations?.work ||
                session.data?.operations?.capability_requests,
              )}
              recentReply={
                session.data?.operations?.work &&
                session.data.actor_object_id &&
                ui.section === "home" &&
                ui.homeFilter !== "decisions" &&
                !ui.inspectorOpen &&
                !showingAnswer &&
                !openingSavedAnswer &&
                !ui.utility ? (
                  <HomeReplyHandoff
                    key={session.data.actor_object_id}
                    actor={session.data.actor_object_id}
                    onOpenWork={openWork}
                  />
                ) : null
              }
              onOpenEvidence={openSource}
              additionalAttention={
                <HomeWorkAttention
                  onCountChange={setOperationalAttentionCount}
                  actor={session.data?.actor_object_id ?? ""}
                  workAvailable={Boolean(session.data?.operations?.work)}
                  providers={
                    session.data?.operations?.capability_requests
                      ? (session.data.capability_provider_options ?? [])
                      : []
                  }
                  active={
                    ui.section === "home" &&
                    ui.homeFilter !== "decisions" &&
                    !ui.inspectorOpen &&
                    !showingAnswer &&
                    !ui.utility
                  }
                  onOpenWork={openWork}
                  onOpenRequest={(target) => {
                    openMainView("requests");
                    setAttentionRequest({
                      ...target,
                      request: ++attentionRequestSequence.current,
                    });
                  }}
                />
              }
              readOnly={
                !writes &&
                !canDecision &&
                !session.data?.operations?.work &&
                !session.data?.operations?.capability_requests
              }
              data={personal.data}
              decisionAcknowledgements={decisionAcknowledgements}
              companyRecords={company.data}
              companyFailed={company.isError}
              waitingLoading={waiting.isLoading}
              waitingFailed={waiting.isError}
              canRecordDecision={canDecision}
              onRetryWaiting={() => void waiting.refetch()}
              loading={personal.isFetching}
              personName={displayPersonName}
              failed={personal.isError}
              waiting={waiting.data ?? []}
              onRetry={() => {
                void personal.refetch();
              }}
              onOpenGoal={(goalId, target) => {
                setHomeGoalAttention(
                  target
                    ? {
                        goalId,
                        target,
                        request: ++homeNavigationSequence.current,
                      }
                    : undefined,
                );
                ui.selectGoal(goalId);
              }}
              onOpenDecision={(decisionId) => ui.openDecision(decisionId)}
              onBrowseCompany={() => ui.setSection("goals")}
              onBrowseUpdates={() => ui.setUtility("notifications")}
              onCreateGoal={
                canCreate && session.data?.goal_owner_options?.length
                  ? () => setGoalEditor("new")
                  : undefined
              }
              onAsk={openDefaultAsk}
            />
          </div>
          <div
            className={`home-surface ${ui.section === "home" ? "workspace-hidden" : ""}`}
          >
            <GoalHome
              assessmentsLoading={company.assessmentsLoading}
              unloadedAssessmentGoalIds={company.unloadedAssessmentGoalIds}
              appliedSearch={catalogSearch}
              reviewSuspended={readingInAsk}
              company={company.data}
              onSearch={(q, pinned) => {
                setCatalogSearch(q);
                setCatalogPinned(pinned);
              }}
              onLoadMore={() => void company.fetchNextPage()}
              loadingMore={company.isFetchingNextPage}
              onCreateGoal={
                canCreate && session.data?.goal_owner_options?.length
                  ? () => setGoalEditor("new")
                  : undefined
              }
              decisionAcknowledgements={decisionAcknowledgements}
              lastOpened={lastOpened}
              loading={company.isFetching}
              failed={company.isError}
              waiting={waiting.data ?? []}
              waitingLoading={waiting.isLoading}
              waitingFailed={waiting.isError}
              onRetryWaiting={() => void waiting.refetch()}
              preview={fixture()}
              onRetry={() => {
                void company.refetch();
              }}
              onOpenGoal={(goalId) => {
                ui.selectGoal(goalId);
              }}
              onOpenDecision={(decisionId) => ui.openDecision(decisionId)}
              onOpenEvidence={openSource}
              onAsk={(prompt, goalId) => {
                if (goalId) ui.selectGoal(goalId);
                openReadingAsk(
                  { text: "", label: "Company goals", goalId },
                  prompt,
                );
              }}
            />
          </div>
        </div>
        <div
          className={`workspace home-goal-focus ${ui.inspectorOpen && !showingAnswer && ui.utility !== "notifications" ? "has-inspector" : "workspace-hidden"}`}
        >
          <main
            className="inspector goal-overview-workspace"
            ref={inspectorRef}
            tabIndex={-1}
            aria-label="Goal detail"
            aria-hidden={!ui.inspectorOpen}
          >
            <div className="goal-detail-toolbar">
              <button
                className="goal-back"
                onClick={() => ui.selectGoal(undefined)}
                aria-label={
                  ui.section === "home"
                    ? "Back to Today"
                    : ui.section === "requests"
                      ? "Back to work requests"
                      : ui.section === "work"
                        ? "Back to Work"
                        : "Back to company goals"
                }
              >
                <ProductIcon name="back" />{" "}
                {ui.section === "home"
                  ? "Home"
                  : ui.section === "requests"
                    ? "Work requests"
                    : ui.section === "work"
                      ? "Work"
                      : "Company goals"}
              </button>
              {selected && (
                <div className="goal-quick-actions">
                  <button
                    type="button"
                    className="goal-conversation-history"
                    aria-label="Conversations"
                    title="Conversations"
                    onClick={() =>
                      openConversation({
                        goalId: selected.goal_id,
                        goalVersionId: selected.version_id,
                        title: selectedTitle,
                        history: true,
                      })
                    }
                  >
                    <ProductIcon name="history" size={18} />
                  </button>
                  <details
                    className="goal-tools"
                    onKeyDown={(event) => {
                      if (event.key !== "Escape" || !event.currentTarget.open)
                        return;
                      event.preventDefault();
                      event.currentTarget.open = false;
                      event.currentTarget.querySelector("summary")?.focus();
                    }}
                    onToggle={(event) => {
                      if (event.currentTarget.open)
                        setCompanyContextRequested(true);
                    }}
                  >
                    <summary>
                      Goal options <ProductIcon name="chevron" size={16} />
                    </summary>
                    <div>
                      <button onClick={() => ui.setUtility("delegations")}>
                        Review delegated permissions
                      </button>
                      {canRevise && (
                        <button onClick={() => setGoalEditor("edit")}>
                          Edit goal statement
                        </button>
                      )}
                      <button
                        disabled={!writes || !company.data || company.isError}
                        aria-disabled={setGoalPinned.isPending || undefined}
                        onClick={() => {
                          if (setGoalPinned.isPending) return;
                          setGoalPinned.mutate({
                            goalId: selected.goal_id,
                            pinned: !selectedPinned,
                          });
                        }}
                      >
                        {!company.data && !company.isError
                          ? "Reading pin…"
                          : pinForSelected && setGoalPinned.isPending
                            ? "Saving pin…"
                            : selectedPinned
                              ? "Unpin goal"
                              : "Pin goal"}
                      </button>
                      {company.isError && (
                        <button onClick={() => void company.refetch()}>
                          Retry goal options
                        </button>
                      )}
                      {pinForSelected && setGoalPinned.isSuccess && (
                        <p className="goal-action-feedback">
                          {setGoalPinned.data.pinned
                            ? "Pinned. Find this goal in Pinned."
                            : "Pin removed."}
                        </p>
                      )}
                    </div>
                  </details>
                </div>
              )}
            </div>
            {selected && (
              <div className="cockpit-content">
                {pinForSelected && setGoalPinned.isError && (
                  <p className="goal-action-feedback local-error" role="alert">
                    The pin could not be saved. Try the pin control again.
                  </p>
                )}
                {pinForSelected && setGoalPinned.isSuccess && (
                  <p className="goal-pin-announcement" role="status">
                    {setGoalPinned.data.pinned
                      ? "Goal pinned."
                      : "Goal pin removed."}
                  </p>
                )}
                <GoalBrief
                  reviewSuspended={readingInAsk}
                  savedApproaches={
                    goalScenarios.length ? (
                      <div className="goal-saved-approaches">
                        <button
                          className="brief-secondary"
                          aria-label="Review saved approaches"
                          onClick={() => ui.setUtility("scenarios")}
                        >
                          Review saved approaches · {goalScenarios.length}
                          <ForwardIcon />
                        </button>
                      </div>
                    ) : scenarios.isError ? (
                      <div className="goal-saved-approaches">
                        <span>Saved approaches couldn’t be loaded.</span>
                        <button onClick={() => void scenarios.refetch()}>
                          Retry saved approaches
                        </button>
                      </div>
                    ) : undefined
                  }
                  purpose={
                    <GoalConnections
                      mode="purpose"
                      goal={selected}
                      goals={goals}
                      graph={focus.data?.graph}
                      personal={personal.data}
                      onOpenGoal={ui.selectGoal}
                      onOpenSource={openSource}
                    />
                  }
                  onReturn={() => ui.setSection("home")}
                  readOnly={
                    !writes &&
                    !canDecision &&
                    !session.data?.operations?.work &&
                    !session.data?.operations?.capability_requests
                  }
                  onPrepareWork={
                    session.data?.operations?.capability_requests &&
                    session.data?.capability_provider_options?.length
                      ? (need) => {
                          setPreparedRequest({
                            request: ++preparedRequestSequence.current,
                            goalId: selected.goal_id,
                            title: selectedTitle,
                            outcome: need.outcome,
                            specification: `Goal: ${selected.desired_state}\n\n${need.context}`,
                          });
                          ui.setSection("requests");
                        }
                      : undefined
                  }
                  resumeDraft={followUpResume}
                  onResumeDraftHandled={() => setFollowUpResume(undefined)}
                  key={selected.version_id}
                  goal={selected}
                  decisionAcknowledgements={decisionAcknowledgements}
                  personId={
                    personal.isError
                      ? undefined
                      : (personal.data?.person_id ??
                        session.data?.actor_object_id ??
                        undefined)
                  }
                  focus={focus.data}
                  company={company.data}
                  savedOverview={selectedOverview}
                  loading={focus.isFetching && !focus.data}
                  failed={selectedReadFailed}
                  waiting={waitingForGoal}
                  personalNext={savedPersonalNext}
                  attentionReadPending={focus.isFetching}
                  attention={
                    homeGoalAttention?.goalId === selected.goal_id &&
                    !(
                      homeGoalAttention.target.kind === "decision" &&
                      waiting.isLoading
                    )
                      ? homeGoalAttention
                      : undefined
                  }
                  onAttentionHandled={() => setHomeGoalAttention(undefined)}
                  onOpenEvidence={openSource}
                  onOpenDecision={ui.openDecision}
                  canRecordDecision={canDecision}
                  onOpenGoal={ui.selectGoal}
                  onOpenWork={openWork}
                  canStartAssignment={
                    canAsk && waiting.isSuccess && !waiting.isError
                  }
                  onRetry={() => {
                    const goalId = selected.goal_id;
                    const panel = inspectorRef.current;
                    void focus.refetch().then((result) => {
                      const current = useUI.getState();
                      if (
                        !result.isError &&
                        current.selectedGoalId === goalId &&
                        !current.askOpen &&
                        !current.selectedDecisionId &&
                        !current.utility &&
                        panel?.isConnected &&
                        document.activeElement === document.body
                      )
                        panel.focus({ preventScroll: true });
                    });
                  }}
                  refresh={
                    canRefresh
                      ? {
                          pending:
                            (refreshBrief.isPending &&
                              refreshBrief.variables?.goalId ===
                                selected.goal_id) ||
                            ["pending", "running"].includes(
                              focus.data?.gap.refresh_state ?? "",
                            ),
                          run: () =>
                            refreshBrief.mutate({
                              goalId: selected.goal_id,
                              goalVersionId: selected.version_id,
                            }),
                          message:
                            refreshBrief.variables?.goalId ===
                              selected.goal_id && refreshBrief.data
                              ? refreshBrief.data.refresh.status === "failed"
                                ? "The assessment stopped. Retry to recover the saved request."
                                : refreshBrief.data.refresh.status ===
                                    "indeterminate"
                                  ? "The model call needs operator review before continuing."
                                  : refreshBrief.data.refresh.status ===
                                      "obsolete"
                                    ? "The evidence changed during assessment. Request a fresh update."
                                    : refreshBrief.data.refresh.status !==
                                        "completed"
                                      ? "An assessment is already running. This view will update when it finishes."
                                      : refreshBrief.data.next_status ===
                                          "needs_adoption"
                                        ? "Assessment saved. Confirm this proposed pursuit before requesting an action recommendation."
                                        : refreshBrief.data.next_status ===
                                            "not_authorized"
                                          ? "Assessment saved. This session does not have permission to generate a next move."
                                          : [
                                                "failed",
                                                "indeterminate",
                                              ].includes(
                                                refreshBrief.data.next_status,
                                              )
                                            ? "Assessment saved; the next move needs recovery. Retry the update to inspect the same request."
                                            : refreshBrief.data.next_status ===
                                                "not_ready"
                                              ? "The brief is incomplete or changed during assessment. Review the latest position before refreshing."
                                              : "Assessment updated."
                              : undefined,
                          error:
                            refreshBrief.isError &&
                            refreshBrief.variables?.goalId === selected.goal_id
                              ? refreshBrief.error instanceof ApiError &&
                                refreshBrief.error.status === 409
                                ? "The Goal or its evidence changed. Review the latest outcome, then refresh again."
                                : refreshBrief.error instanceof ApiError &&
                                    refreshBrief.error.status === 403
                                  ? "This session has not been authorized to assess Goals."
                                  : "The update could not be completed. Retry uses the same saved request."
                              : undefined,
                        }
                      : undefined
                  }
                  acceptNext={
                    canAcceptNext
                      ? {
                          pending: acceptForSelected && acceptNext.isPending,
                          run: () => {
                            if (
                              focus.data?.latest_next &&
                              focus.data.gap.freshness === "current"
                            )
                              acceptNext.mutate(focus.data.latest_next);
                          },
                          error:
                            acceptForSelected && acceptNext.isError
                              ? "This step could not be saved. Review the latest assessment and your permission, then try again."
                              : undefined,
                        }
                      : undefined
                  }
                  findNext={
                    canNext
                      ? {
                          pending: nextForSelected && resolveNext.isPending,
                          run: () => {
                            if (
                              focus.data?.gap.assessment_id &&
                              focus.data.gap.freshness === "current" &&
                              focus.data.gap.goal_version_id ===
                                selected.version_id
                            )
                              resolveNext.mutate({
                                goalId: selected.goal_id,
                                goalVersionId: selected.version_id,
                                gapAssessmentId: focus.data.gap.assessment_id,
                              });
                          },
                          error:
                            nextForSelected && resolveNext.isError
                              ? "The next move could not be generated. Review the assessment and try again."
                              : undefined,
                        }
                      : undefined
                  }
                  canAsk={canAsk}
                  goalRecord={
                    <section
                      className="goal-supporting-details"
                      aria-label="Goal record"
                      key={selected.goal_id}
                    >
                      <div className="goal-brief-meta">
                        <span
                          className={`status ${conditionFor(selected, reviewIds)}`}
                        >
                          {conditionFor(selected, reviewIds) === "unknown"
                            ? `${selected.status === "active" ? "Open" : "Closed"} goal record`
                            : conditionFor(selected, reviewIds).replaceAll(
                                "_",
                                " ",
                              )}
                        </span>
                        {parentGoals.length > 0 && (
                          <span>
                            Required for{" "}
                            {parentGoals
                              .map((goal) => goalTitle(goal))
                              .join(", ")}
                          </span>
                        )}
                      </div>
                      <section aria-label="Original Goal sources">
                        <h2 className="goal-source-heading">
                          Original goal sources
                        </h2>
                        <div className="goal-assessment-sources">
                          {originalGoalSourceIds.map((id, index) => (
                            <button
                              key={id}
                              className="source-open"
                              onClick={() => openSource(id)}
                            >
                              Read Goal source {index + 1}{" "}
                              <ProductIcon name="external" size={16} />
                            </button>
                          ))}
                        </div>
                        {!originalGoalSourceIds.length && (
                          <p className="brief-scope-note">
                            No original source is linked to this goal record.
                          </p>
                        )}
                      </section>
                      {focus.data && focus.data.history.length > 0 && (
                        <section>
                          <label>Goal history</label>
                          <div className="history-list">
                            {focus.data.history.map((version) => (
                              <article key={version.version_id}>
                                <strong>{version.desired_state}</strong>
                                <span>
                                  {new Date(
                                    version.updated_at,
                                  ).toLocaleString()}
                                </span>
                              </article>
                            ))}
                          </div>
                        </section>
                      )}
                      <GoalContext
                        key={selected.goal_id}
                        goalId={selected.goal_id}
                        onOpenEvidence={openSource}
                      />

                      <details className="goal-record-details">
                        <summary>Goal record and other context</summary>
                        <section>
                          <label>Full Goal record</label>
                          <p>{selected.desired_state}</p>
                        </section>
                        <section>
                          <label>Standing and origin</label>
                          <p>
                            {selected.standing === "inferred"
                              ? "Proposed from evidence"
                              : selected.standing}{" "}
                            · {creationLabel(selected)}
                          </p>
                        </section>
                        <section>
                          <label>Record dates</label>
                          <p>
                            Goal updated{" "}
                            {new Date(selected.updated_at).toLocaleString()}.
                            {selected.last_supported_at
                              ? ` Last supporting source ${new Date(selected.last_supported_at).toLocaleDateString()}.`
                              : " Last supporting source date unavailable."}
                            {selected.status === "active" &&
                              " Open means no closure has been recorded; it does not confirm current pursuit."}
                          </p>
                        </section>
                      </details>
                    </section>
                  }
                  onExplain={explainGoal}
                  explainUnavailable={
                    ask.isPending
                      ? "Fyralis is answering another question."
                      : pendingAskRequest()
                        ? "Resume the interrupted reply first."
                        : undefined
                  }
                  askSelection={goalAskSelection}
                  onConversationChange={(available) =>
                    setGoalConversationState((current) =>
                      current?.goalId === selected.goal_id &&
                      current.version === selected.version_id &&
                      current.available === available
                        ? current
                        : {
                            goalId: selected.goal_id,
                            version: selected.version_id,
                            available,
                          },
                    )
                  }
                  askDock={
                    usingGoalDock
                      ? {
                          host: goalAskHost,
                          open: ui.askOpen,
                          present: ui.askOpen || askEntryPresent,
                          close: () => ui.setAskOpen(false),
                        }
                      : undefined
                  }
                  canUpdate={
                    session.data?.operations?.feedback === true || fixture()
                  }
                  feedback={
                    focus.data && (
                      <FactualClarifications
                        goal={focus.data.goal}
                        gap={focus.data.gap}
                        onRefresh={() => void focus.refetch()}
                        onOpenEvidence={openSource}
                      />
                    )
                  }
                />
                <GoalOutcomes
                  goalId={selected.goal_id}
                  onOpenEvidence={openSource}
                  historical={selected.status === "closed"}
                />
                <GoalConnections
                  mode="related"
                  gaps={
                    company.data?.goal_gaps ??
                    personal.data?.core?.items.map((item) => ({
                      goal_id: item.goal.goal_id,
                      gap: item.gap,
                    }))
                  }
                  goal={selected}
                  goals={goals}
                  graph={focus.data?.graph}
                  personal={personal.data}
                  onOpenGoal={(id) => ui.selectGoal(id)}
                  onOpenSource={openSource}
                />
              </div>
            )}
            {ui.selectedGoalId && !selected && (
              <div
                className="goal-focus-message"
                role={focus.isError ? "alert" : "status"}
              >
                <h2>
                  {focus.isError
                    ? "This goal couldn’t be opened"
                    : "Opening this goal…"}
                </h2>
                <p>
                  {focus.isError
                    ? "Try again, or return to your goals."
                    : "Reading the saved goal and its latest assessment. You can keep browsing and return while this loads."}
                </p>
                {focus.isError && (
                  <button onClick={() => void focus.refetch()}>
                    Try again
                  </button>
                )}
              </div>
            )}
          </main>
        </div>
        {explanationScreen && goalExplanation && (
          <main
            className={`ask-result-surface ${exploringAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
            aria-label="Ask result"
            ref={answerRef}
            tabIndex={-1}
          >
            <div className="ask-result-content goal-explanation-result">
              <button
                className="goal-back"
                onClick={leaveAnswer}
                aria-label={`Back from Ask result: ${goalExplanation.title}`}
              >
                <ProductIcon name="back" size={16} /> {goalExplanation.title}
              </button>
              <h1>{goalExplanation.label}</h1>
              <p className="brief-scope-note">
                Ask Fyralis · {goalExplanation.title}
              </p>
              {ask.isPending ? (
                <>
                  <AnswerProgress startedAt={ask.submittedAt || undefined} />
                  <button
                    onClick={() =>
                      void api.cancelAsk().catch(() => setStopAskError(true))
                    }
                  >
                    Stop this reply
                  </button>
                  {stopAskError && (
                    <p role="alert">
                      The stop request didn’t reach Fyralis. Try stopping again.
                    </p>
                  )}
                </>
              ) : (
                <div role="alert">
                  <p>
                    {ask.error instanceof ApiError &&
                    ask.error.code === "ask_cancelled"
                      ? "Explanation stopped. Your writing is intact."
                      : "Fyralis couldn’t finish this explanation. Your writing is intact."}
                  </p>
                  <button
                    className="primary"
                    disabled={!canAsk}
                    onClick={() => runGoalExplanation(goalExplanation, true)}
                  >
                    Try explanation again
                  </button>
                </div>
              )}
            </div>
          </main>
        )}
        {displayedAnswer && !explanationScreen && (
          <main
            className={`ask-result-surface ${exploringAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
            aria-label="Ask result"
            ref={answerRef}
            tabIndex={-1}
          >
            <div className="ask-result-content">
              <button
                className="goal-back"
                onClick={leaveAnswer}
                aria-label={`Back from Ask result: ${answerReturnLabel}`}
              >
                <ProductIcon name="back" size={16} /> {answerReturnLabel}
              </button>
              <h1>{answerScope?.explanationContext?.label ?? answerHeading}</h1>
              {longAnswerMessage && (
                <details className="ask-original-message">
                  <summary>
                    <span>Your message</span>:{" "}
                    {answerMessagePreview.slice(0, 120)}
                    {answerMessagePreview.length > 120 ? "…" : ""}
                  </summary>
                  <p>{displayedAnswer.query}</p>
                </details>
              )}
              {displayedAnswer.message_receipt?.workflow && (
                <ConversationReceipt
                  answer={displayedAnswer}
                  onOpenWork={openWork}
                  workflowResumeRequest={
                    isResumingWorkflow(displayedAnswer)
                      ? resumeWorkflow?.request
                      : undefined
                  }
                  onWorkflowResumeHandled={workflowResumeHandled}
                  goal={askGoal}
                  gap={focus.data?.gap}
                  onOpenEvidence={openSource}
                  onRefresh={() => {
                    if (ui.selectedGoalId) void focus.refetch();
                  }}
                  showNavigation={false}
                />
              )}
              {displayedAnswer.answer && (
                <div className="query-answer">
                  {displayedAnswer.message_work_id &&
                    ask.variables?.resumeId ===
                      displayedAnswer.conversation_id && (
                      <p className="answer-coverage">
                        Saved answer based on records at the time of this
                        question. Current work progress is shown below.
                      </p>
                    )}
                  {displayedAnswer.matched_question && (
                    <p className="answer-coverage">
                      Stored answer to: {displayedAnswer.matched_question}
                    </p>
                  )}
                  {displayedAnswer.segments?.length ||
                  displayedAnswer.summary_segment ? (
                    <>
                      {displayedAnswer.answer_as_of && (
                        <small className="brief-scope-note">
                          Answered using records available{" "}
                          {new Date(
                            displayedAnswer.answer_as_of,
                          ).toLocaleDateString()}
                          .
                        </small>
                      )}
                      <CitedAnswer
                        showSources={false}
                        key={displayedAnswer.conversation_id}
                        summary={displayedAnswer.summary_segment}
                        segments={displayedAnswer.segments}
                        fallback={displayedAnswer.answer}
                        onOpenEvidence={openSource}
                        relatedGoals={(ids) => (
                          <AnswerGoalLinks
                            records={goalsUsingEvidence(
                              ids,
                              answerRecords,
                            ).filter(
                              ({ goal }) =>
                                goal.goal_id !== displayedAnswer?.goal_id,
                            )}
                            onOpen={openAnswerGoal}
                          />
                        )}
                      />
                    </>
                  ) : (
                    <CitedAnswer
                      showSources={false}
                      key={displayedAnswer.conversation_id}
                      fallback={displayedAnswer.answer}
                      onOpenEvidence={openSource}
                    />
                  )}
                </div>
              )}
              {displayedAnswer.goal_id &&
                displayedAnswer.goal_id !== ui.selectedGoalId &&
                askVisualResult?.type !== "goal_focus" && (
                  <button
                    className="ask-goal-action"
                    aria-label={`Open goal: ${askGoal ? goalTitle(askGoal) : "Goal for this answer"}`}
                    onClick={(event) =>
                      openAnswerGoal(
                        displayedAnswer!.goal_id!,
                        event.currentTarget,
                      )
                    }
                  >
                    <strong>
                      Open goal <ForwardIcon />
                    </strong>
                    <span>
                      {askGoal ? goalTitle(askGoal) : "Goal for this answer"}
                    </span>
                  </button>
                )}
              {askVisualResult && "coverage" in askVisualResult && (
                <p className="brief-scope-note">
                  {askVisualResult.coverage}
                  {askVisualResult.complete === false
                    ? " This covers part of the saved results."
                    : ""}
                </p>
              )}
              {askVisualResult?.type === "goal_attention" && (
                <div className="query-visual-list">
                  {!askVisualResult.goal_ids.length && (
                    <div className="query-empty">
                      <p>
                        No goals were returned in this saved view. Home may
                        still have requests for your input.
                      </p>
                      <button
                        onClick={() => {
                          ask.reset();
                          setExploringAnswer(false);
                          ui.setSection("home");
                        }}
                      >
                        Review Home <ProductIcon name="forward" size={16} />
                      </button>
                    </div>
                  )}
                  {askVisualResult.goal_ids.map((id) => {
                    const record = answerRecords.find(
                      ({ goal }) => goal.goal_id === id,
                    );
                    return (
                      <button
                        key={id}
                        onClick={(event) =>
                          openAnswerGoal(id, event.currentTarget)
                        }
                      >
                        <strong>
                          {record
                            ? goalTitle(record.goal, record.gap)
                            : recordExcerpt(
                                askVisualResult.goals?.find(
                                  (goal) => goal.goal_id === id,
                                )?.title ?? "Open goal",
                                112,
                              )}
                        </strong>
                        {askVisualResult.reasons
                          ?.find((item) => item.goal_id === id)
                          ?.reasons.map((reason, index) => (
                            <span key={index}>{reason}</span>
                          ))}
                        <span>View goal →</span>
                      </button>
                    );
                  })}
                </div>
              )}
              {askVisualResult?.type === "model_diff" && (
                <div className="history-list">
                  {!askVisualResult.changes.length && (
                    <p>No changes were returned for this view.</p>
                  )}
                  {askVisualResult.changes.map((change) => (
                    <article key={change.change_id}>
                      <strong>{change.summary}</strong>
                      <span>
                        {new Date(change.occurred_at).toLocaleString()}
                      </span>
                      <button
                        onClick={(event) =>
                          openAnswerGoal(change.goal_id, event.currentTarget)
                        }
                      >
                        Open goal <ProductIcon name="forward" size={16} />
                      </button>
                    </article>
                  ))}
                </div>
              )}
              {askVisualResult?.type === "goal_focus" && (
                <button
                  className="primary"
                  onClick={(event) =>
                    openAnswerGoal(askVisualResult.goal_id, event.currentTarget)
                  }
                >
                  Open {askGoal ? goalTitle(askGoal) : "goal"}{" "}
                  <ProductIcon name="forward" size={16} />
                </button>
              )}
              {!displayedAnswer.message_receipt?.workflow && (
                <ConversationReceipt
                  answer={displayedAnswer}
                  onOpenWork={openWork}
                  goal={askGoal}
                  gap={focus.data?.gap}
                  onOpenEvidence={openSource}
                  onRefresh={() => {
                    if (ui.selectedGoalId) void focus.refetch();
                  }}
                  showNavigation={false}
                />
              )}
              <AnswerSources
                answer={displayedAnswer}
                onOpenEvidence={openSource}
              />
              {priorAnswers.length > 0 && (
                <details
                  className="ask-conversation-history"
                  open={
                    priorAnswers.some(isResumingWorkflow) ? true : undefined
                  }
                  onToggle={(event) => {
                    if (
                      !event.currentTarget.open &&
                      priorAnswers.some(isResumingWorkflow)
                    )
                      setResumeWorkflow(undefined);
                  }}
                >
                  <summary>Earlier messages · {priorAnswers.length}</summary>
                  {priorAnswers.map((answer) => (
                    <details
                      className="ask-earlier-turn"
                      key={answer.conversation_id}
                      open={isResumingWorkflow(answer) ? true : undefined}
                      onToggle={(event) => {
                        if (
                          !event.currentTarget.open &&
                          isResumingWorkflow(answer)
                        )
                          setResumeWorkflow(undefined);
                      }}
                    >
                      <summary>{answer.query}</summary>
                      <p className="ask-turn-scope">
                        {answerScopes.current.get(answer.conversation_id)
                          ?.workId
                          ? "About selected work"
                          : answerScopes.current.get(answer.conversation_id)
                                ?.goalId
                            ? `About ${titleForGoal(answerScopes.current.get(answer.conversation_id)!.goalId!)}`
                            : answerScopes.current.has(answer.conversation_id)
                              ? "About your company"
                              : "Saved request · original scope not recorded"}
                        {answerScopes.current.get(answer.conversation_id)
                          ?.sourceOrigin && " · Original source included"}
                      </p>
                      <CitedAnswer
                        showSources={false}
                        segments={answer.segments}
                        summary={answer.summary_segment}
                        fallback={answer.answer}
                        onOpenEvidence={openSource}
                      />
                      <AnswerSources
                        answer={answer}
                        onOpenEvidence={openSource}
                      />
                      <ConversationReceipt
                        answer={answer}
                        onOpenWork={openWork}
                        workflowResumeRequest={
                          isResumingWorkflow(answer)
                            ? resumeWorkflow?.request
                            : undefined
                        }
                        onWorkflowResumeHandled={workflowResumeHandled}
                        showActions={false}
                        onOpenEvidence={openSource}
                        onRefresh={() => {
                          if (ui.selectedGoalId) void focus.refetch();
                        }}
                      />
                    </details>
                  ))}
                </details>
              )}
            </div>
            {!ui.askOpen && (
              <footer className="ask-dock ask-dock-followup">
                <div className="ask-dock-inner">{renderAskComposer(true)}</div>
              </footer>
            )}
          </main>
        )}
        {!shaurya && askDock}
      </div>
      {shaurya && inlineWorkspaceAsk && (
        <div className="shaurya-page">
          <main
            className="shaurya-ask-layout shaurya-route-page"
            tabIndex={-1}
            aria-label={workflowHome ? "Workflows" : "Ask workspace"}
          >
            {workflowHome ? (
              <header className="shaurya-workflow-home-heading">
                <div>
                  <h1>Workflows</h1>
                  <p>Open-ended Ask is unavailable in this demo.</p>
                </div>
                {canAsk && (
                  <a
                    href={workspaceHref({ section: "ask", history: true })}
                    onClick={(event) => {
                      if (
                        event.metaKey ||
                        event.ctrlKey ||
                        event.shiftKey ||
                        event.altKey
                      )
                        return;
                      event.preventDefault();
                      navigateWorkspace({ section: "ask", history: true });
                    }}
                  >
                    <ProductIcon name="history" /> Conversations
                  </a>
                )}
              </header>
            ) : (
              <h1>Ask Fyralis</h1>
            )}
            {!workflowHome && !canAsk && (
              <p>Ask is unavailable for your current session.</p>
            )}
            <ShauryaWorkflowDirectory
              index={workspaceIndex}
              onNavigate={navigateWorkspace}
              isHome={workflowHome}
            />
            <ShauryaInbox {...inboxProps} compact />
          </main>
        </div>
      )}
      {conversationContent}
      {shaurya && askDock}
      {decisionVisible && (
        <div
          className="ask-overlay decision-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Decision workspace"
          key={ui.selectedDecisionId}
          ref={decisionDialogRef}
          tabIndex={-1}
        >
          <div className="work-panel decision-panel">
            <button
              className="close"
              onClick={closeDecisionReview}
              aria-label="Close decision workspace"
            >
              <ProductIcon name="close" size={18} />
            </button>
            {decision.isFetching && !decision.data && (
              <p className="decision-review-header" role="status">
                Loading the decision…
              </p>
            )}
            {decision.isError && !decision.isFetching && (
              <p className="local-error decision-review-header" role="alert">
                This decision could not be loaded.
                <button
                  onClick={() => {
                    const panel = decisionDialogRef.current;
                    void decision.refetch().then(() =>
                      requestAnimationFrame(() => {
                        if (panel?.isConnected) panel.focus();
                      }),
                    );
                  }}
                >
                  Try again
                </button>
              </p>
            )}
            {decision.data && (
              <>
                <div className="decision-review-header">
                  <h2>{decisionQuestion}</h2>
                  <p>
                    {exactApproval && decision.data.status === "open"
                      ? exactApproval.consequence
                      : decision.data.status === "open"
                        ? decision.data.blocking_reason
                        : null}
                  </p>
                </div>
                <div className="decision-review-body">
                  {exactApproval && (
                    <ExactDecisionReview approval={exactApproval} />
                  )}
                  {decision.data.basis_evidence_ids.length > 0 && (
                    <div
                      className="goal-assessment-sources"
                      role="group"
                      aria-label="Decision sources"
                    >
                      {[...new Set(decision.data.basis_evidence_ids)].map(
                        (id, index) => (
                          <button
                            key={id}
                            className="source-open"
                            onClick={() => openSource(id)}
                          >
                            Decision source {index + 1}{" "}
                            <ProductIcon name="external" size={16} />
                          </button>
                        ),
                      )}
                    </div>
                  )}
                  {decision.data.constraints.some(
                    (item) => item !== exactApproval?.exactRecord,
                  ) && (
                    <div className="constraint">
                      <strong>Constraints</strong>
                      {decision.data.constraints
                        .filter((item) => item !== exactApproval?.exactRecord)
                        .map((item) => (
                          <span key={item}>{item}</span>
                        ))}
                    </div>
                  )}
                  {exactApproval && (
                    <details className="decision-exact-record">
                      <summary>Exact approval record</summary>
                      <pre>{exactApproval.exactRecord}</pre>
                    </details>
                  )}
                </div>
                <div className="decision-review-footer">
                  {decision.isFetching && (
                    <p role="status">Updating the decision…</p>
                  )}
                  {decision.data.status !== "open" && (
                    <p role="status">
                      {decision.data.status === "committed"
                        ? `Decision recorded: ${decision.data.options.find((option) => option.option_id === decision.data!.chosen_option_id)?.description ?? "A choice has been saved."}`
                        : `This decision is ${decision.data.status}.`}
                    </p>
                  )}
                  {!canDecision && decision.data.status === "open" && (
                    <p role="status">
                      {briefRoute
                        ? "Review only. Bring your preferred option to the meeting."
                        : "You can review this decision. Recording a choice is unavailable in this workspace."}
                    </p>
                  )}
                  {(!exactApproval ||
                    (decision.data.status === "open" && !choiceToConfirm)) && (
                    <div
                      className={
                        exactApproval
                          ? "decision-review-options"
                          : "choice-list"
                      }
                    >
                      {approvalOptions.map((option) => (
                        <button
                          key={option.option_id}
                          className={
                            exactApproval && option.option_id === "approve"
                              ? "primary"
                              : undefined
                          }
                          ref={(element) => {
                            if (element)
                              decisionOptionRefs.current.set(
                                option.option_id,
                                element,
                              );
                            else
                              decisionOptionRefs.current.delete(
                                option.option_id,
                              );
                          }}
                          disabled={
                            !canDecision ||
                            decision.isFetching ||
                            decisionConflict ||
                            decision.data!.status !== "open" ||
                            commitDecision.isPending
                          }
                          onClick={() => {
                            commitDecision.reset();
                            setChoiceToConfirm({
                              option,
                              decision: decision.data!,
                            });
                          }}
                        >
                          {exactApproval && option.option_id === "approve"
                            ? exactApproval.publication
                              ? "Approve publication"
                              : "Approve change"
                            : exactApproval && option.option_id === "revise"
                              ? "Request revision"
                              : option.description}
                        </button>
                      ))}
                    </div>
                  )}
                  {choiceToConfirm && (
                    <div
                      className="decision-confirmation"
                      ref={decisionConfirmationRef}
                      role="region"
                      aria-label="Review your choice"
                      tabIndex={-1}
                    >
                      <strong>
                        {exactApproval &&
                        choiceToConfirm.option_id === "approve"
                          ? exactApproval.publication
                            ? "Approve this exact version?"
                            : "Approve this exact change?"
                          : exactApproval &&
                              choiceToConfirm.option_id === "revise"
                            ? "Request a revision?"
                            : "Record this choice?"}
                      </strong>
                      <p>
                        {exactApproval &&
                        choiceToConfirm.option_id === "approve"
                          ? exactApproval.consequence
                          : choiceToConfirm.description}
                      </p>
                      {changedDuringReview && (
                        <p role="alert">
                          The decision changed while you were reviewing it.
                          Cancel this choice and review the updated decision.
                        </p>
                      )}
                      {!exactApproval && (
                        <p>
                          {decision.data.required_scope === "approval"
                            ? "This records your choice for the exact action under review."
                            : "This saves your choice and makes it available for the next goal assessment."}
                        </p>
                      )}
                      <div className="decision-confirmation-actions">
                        <button
                          onClick={() => {
                            const chosen = choiceToConfirm.option_id;
                            setChoiceToConfirm(undefined);
                            requestAnimationFrame(() =>
                              decisionOptionRefs.current.get(chosen)?.focus(),
                            );
                          }}
                        >
                          Cancel
                        </button>
                        <button
                          className="primary"
                          disabled={
                            !canDecision ||
                            changedDuringReview ||
                            commitDecision.isPending ||
                            decision.isFetching ||
                            decisionConflict
                          }
                          onClick={() =>
                            commitDecision.mutate(
                              {
                                decision: reviewedChoice!.decision,
                                optionId: choiceToConfirm.option_id,
                              },
                              {
                                onSuccess: (committed) => {
                                  const choice =
                                    committed.options.find(
                                      (option) =>
                                        option.option_id ===
                                        committed.chosen_option_id,
                                    )?.description ?? "Choice recorded";
                                  setDecisionReceipt({
                                    decisionId: committed.decision_id,
                                    question:
                                      exactApproval?.title ??
                                      committed.question,
                                    workApproval: Boolean(exactApproval),
                                    choice:
                                      committed.options.find(
                                        (option) =>
                                          option.option_id ===
                                          committed.chosen_option_id,
                                      )?.description ?? "Choice recorded",
                                    goalIds: committed.related_goal_ids,
                                    workId:
                                      ui.section === "work"
                                        ? ui.selectedWorkId
                                        : undefined,
                                  });
                                  setReceiptCopied(false);
                                  if (
                                    useUI.getState().selectedDecisionId ===
                                    committed.decision_id
                                  ) {
                                    setChoiceToConfirm(undefined);
                                    if (
                                      decisionFromHistory ===
                                      committed.decision_id
                                    )
                                      closeDecisionReview();
                                    else ui.openDecision(undefined);
                                  }
                                  requestAnimationFrame(() => {
                                    const current = useUI.getState();
                                    if (
                                      current.inspectorOpen &&
                                      current.selectedGoalId &&
                                      committed.related_goal_ids.includes(
                                        current.selectedGoalId,
                                      ) &&
                                      inspectorRef.current
                                    )
                                      inspectorRef.current.scrollTop = 0;
                                    decisionReceiptRef.current?.focus();
                                  });
                                },
                              },
                            )
                          }
                        >
                          {commitDecision.isPending
                            ? "Recording…"
                            : exactApproval &&
                                choiceToConfirm.option_id === "approve"
                              ? "Confirm approval"
                              : exactApproval &&
                                  choiceToConfirm.option_id === "revise"
                                ? "Confirm revision request"
                                : "Confirm choice"}
                        </button>
                      </div>
                    </div>
                  )}
                  {commitForSelected && commitDecision.isError && (
                    <div className="local-error" role="alert">
                      <p>
                        {commitDecision.error instanceof ApiError &&
                        commitDecision.error.status === 409
                          ? "The decision changed. Refresh its options before choosing again."
                          : "Your choice could not be saved. Refresh the decision and try again."}
                      </p>
                      <button
                        onClick={() => {
                          setChoiceToConfirm(undefined);
                          commitDecision.reset();
                          const panel = decisionDialogRef.current;
                          void decision.refetch().then(() =>
                            requestAnimationFrame(() => {
                              if (panel?.isConnected) panel.focus();
                            }),
                          );
                        }}
                      >
                        Refresh decision
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}
            {shaurya &&
              canUseModelAsk &&
              decisionQuestion &&
              !choiceToConfirm && (
                <div className="shaurya-decision-ask">
                  <button
                    type="button"
                    className="ask-launcher"
                    onClick={(event) => {
                      openConversation(
                        {
                          composeOnly: true,
                          title: decisionQuestion,
                          returnLabel: "Back to decision",
                          context: {
                            label: "Decision for review",
                            text: decisionQuestion,
                          },
                        },
                        event.currentTarget,
                      );
                    }}
                  >
                    <ProductIcon name="chat" size={18} /> Ask about this
                    decision
                  </button>
                </div>
              )}
          </div>
        </div>
      )}
      {goalEditor && (goalEditor === "new" || selected) && (
        <GoalEditor
          key={goalEditor === "edit" ? selected?.goal_id : "new"}
          goal={goalEditor === "edit" ? selected : undefined}
          onClose={() => setGoalEditor(undefined)}
          onSaved={(id) => {
            setGoalEditor(undefined);
            ui.selectGoal(id);
          }}
        />
      )}
      {sourceId && (
        <div
          className="source-backdrop"
          key={sourceId}
          role="presentation"
          onClick={closeSource}
        >
          <section
            className={`source-drawer${sourceContext?.workflowEvidence ? " source-drawer--workflow" : ""}`}
            ref={sourceDialogRef}
            tabIndex={-1}
            role="dialog"
            aria-modal="true"
            aria-label="Original source"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="source-drawer-head">
              {acceptedOriginal && (
                <div className="source-original-identity">
                  <h2>{acceptedOriginal.artifact}</h2>
                  <p>{acceptedOriginal.revision}</p>
                </div>
              )}
              <button aria-label="Close source" onClick={closeSource}>
                <ProductIcon name="close" />
              </button>
            </div>
            {source.isFetching && !source.data && (
              <p role="status">Opening source…</p>
            )}
            {source.isError && !source.isFetching && (
              <p className="local-error" role="alert">
                {source.error instanceof ApiError && source.error.status === 403
                  ? "This source is not available with your current access."
                  : sourceContext?.workflowEvidence &&
                      source.error instanceof ApiError &&
                      source.error.status === 409
                    ? "This source version changed. Return to the record and refresh it to open the current source."
                    : "This source could not be loaded."}
                <button
                  onClick={() => {
                    const panel = sourceDialogRef.current;
                    void source.refetch().then(() =>
                      requestAnimationFrame(() => {
                        if (panel?.isConnected) panel.focus();
                      }),
                    );
                  }}
                >
                  Try again
                </button>
              </p>
            )}
            {source.data && (
              <>
                {!acceptedOriginal && (
                  <>
                    <h2>
                      {citedArtifact?.artifact_id ??
                        sourceView?.ticket ??
                        sourceContext?.title ??
                        sourceView?.title}
                    </h2>
                    {sourceView?.ticket && (
                      <p className="source-title">{sourceView.title}</p>
                    )}
                    <p className="source-date">
                      {source.data.source_updated_at ||
                      source.data.source_created_at
                        ? `${source.data.source_updated_at ? "Updated" : "Created"} ${new Date(
                            (source.data.source_updated_at ||
                              source.data.source_created_at)!,
                          ).toLocaleDateString(undefined, {
                            month: "long",
                            day: "numeric",
                            year: "numeric",
                          })}`
                        : "Source dates not recorded"}
                    </p>
                    {sourceClaim}
                  </>
                )}
                {citedArtifact ? (
                  <ArtifactDownload file={citedArtifact}>
                    Download original · Revision{" "}
                    {citedArtifact.logical_revision}
                  </ArtifactDownload>
                ) : (
                  <div
                    className={
                      acceptedOriginal
                        ? "source-content source-original-content"
                        : "source-content"
                    }
                    data-ask-passage
                    onMouseUp={(event) => {
                      const passage = selectedPassage(
                        event.currentTarget,
                        window.getSelection(),
                      );
                      setSourceSelection(passage?.text);
                    }}
                    onKeyUp={(event) => {
                      const passage = selectedPassage(
                        event.currentTarget,
                        window.getSelection(),
                      );
                      setSourceSelection(passage?.text);
                    }}
                    tabIndex={0}
                  >
                    {acceptedOriginal ? (
                      <>
                        {acceptedOriginal.body.startsWith("Row ") ? (
                          <section aria-label="Cited rows">
                            <p>{acceptedOriginal.body}</p>
                          </section>
                        ) : (
                          <p>{acceptedOriginal.body}</p>
                        )}
                        <details className="source-original-search">
                          <summary>Search original text</summary>
                          <SourceFinder
                            text={source.data.content}
                            query={sourceQuery}
                            onQuery={setSourceQuery}
                          />
                        </details>
                      </>
                    ) : (
                      <SourceFinder
                        text={source.data.content}
                        query={sourceQuery}
                        onQuery={setSourceQuery}
                      >
                        <SourceReading
                          text={sourceView?.body ?? source.data.content}
                        />
                      </SourceFinder>
                    )}
                  </div>
                )}
                {acceptedOriginal && sourceClaim}
                {!citedArtifact && (
                  <details className="source-exact">
                    <summary>Exact original text</summary>
                    <pre>{source.data.content}</pre>
                  </details>
                )}
                <details className="source-metadata">
                  <summary>Source details</summary>
                  {sourceView?.metadata.map((line) => (
                    <p key={line}>{line}</p>
                  ))}
                  <dl>
                    <dt>Created</dt>
                    <dd>
                      {source.data.source_created_at
                        ? new Date(
                            source.data.source_created_at,
                          ).toLocaleString()
                        : "Not recorded"}
                    </dd>
                    <dt>Source updated</dt>
                    <dd>
                      {source.data.source_updated_at
                        ? new Date(
                            source.data.source_updated_at,
                          ).toLocaleString()
                        : "Not recorded"}
                    </dd>
                    <dt>Captured</dt>
                    <dd>
                      {new Date(source.data.recorded_at).toLocaleString()}
                    </dd>
                    <dt>Locator</dt>
                    <dd>{source.data.source_locator}</dd>
                    <dt>Evidence ID</dt>
                    <dd>{source.data.evidence_id}</dd>
                  </dl>
                </details>
                {source.data.source_locator.startsWith("fyralis://media/") && (
                  <MediaOriginal locator={source.data.source_locator} />
                )}
                {!acceptedOriginal && (
                  <p className="home-scope-note">
                    This is the recorded source passage. Interpretations
                    elsewhere in the workspace should be checked against it and
                    newer evidence.
                  </p>
                )}
                {canUseModelAsk && (
                  <div className="source-conversation-actions">
                    {sourceSelection && (
                      <small>
                        Selected passage · {sourceSelection.length} characters
                      </small>
                    )}
                    <button
                      onClick={() => {
                        sourceAskOrigin.current = {
                          id: sourceId,
                          context: sourceContext,
                          query: sourceQuery,
                          scrollTop: sourceDialogRef.current?.scrollTop ?? 0,
                          section: ui.section,
                          goalId: ui.selectedGoalId,
                          utility: ui.utility,
                          protectedReview: Boolean(
                            ui.selectedDecisionId ||
                            [
                              ...document.querySelectorAll(
                                ".follow-up-backdrop, .home-dialog-backdrop",
                              ),
                            ].some(
                              (review) =>
                                !review.closest("[hidden], .workspace-hidden"),
                            ),
                          ),
                        };
                        const linked =
                          selected?.source_evidence_ids?.includes(sourceId) ||
                          focus.data?.gap.answer?.segments.some((segment) =>
                            segment.citations.some(
                              (citation) => citation.evidence_id === sourceId,
                            ),
                          );
                        const matches = matchingSourcePassages(
                          source.data!.content,
                          sourceQuery,
                        ).join("\n\n");
                        openReadingAsk(
                          {
                            label: sourceSelection
                              ? "Selected original-source passage"
                              : matches
                                ? "Matching original-source passages"
                                : "Original source excerpt",
                            text:
                              sourceSelection ??
                              (matches || source.data!.content).slice(0, 2200),
                            evidenceId: sourceId,
                            goalId:
                              sourceConversation.current?.sourceId === sourceId
                                ? sourceConversation.current.goalId
                                : linked
                                  ? selected?.goal_id
                                  : undefined,
                            goalVersionId:
                              linked &&
                              (!sourceConversation.current ||
                                sourceConversation.current.goalId ===
                                  selected?.goal_id)
                                ? selected?.version_id
                                : undefined,
                          },
                          "",
                          sourceConversation.current?.sourceId === sourceId
                            ? sourceConversation.current.threadId
                            : undefined,
                        );
                        setSourceId(undefined);
                        ui.setUtility(undefined);
                      }}
                    >
                      {sourceSelection
                        ? "Ask about this passage"
                        : "Ask about this source"}
                    </button>
                    <span>
                      Ask, correct an interpretation, or add what you know.
                    </span>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

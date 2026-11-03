import { WorkHub } from "./WorkHub";
import { CapabilityRequests } from "./CapabilityRequests";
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
} from "../model";
import { useUI } from "../state/ui";
import {
  ApiError,
  api,
  pendingAskRequest,
  savedAskRequest,
  clearSavedAskRequest,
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
  useSetGoalPinned,
  useTransitionDelegation,
  useTransitionScenario,
  useWaiting,
  useOperation,
  useScenarioComparison,
} from "./useProductData";
import { useDialogFocus } from "./useDialogFocus";
import { GoalHome } from "./GoalHome";
import { PersonalGoalHome, personalCompany } from "./PersonalGoalHome";
import { GoalConnections } from "./GoalConnections";
import {
  GoalDraftProvider,
  useGoalDraft,
  useUnsavedGoalDrafts,
} from "./GoalDrafts";
import { DraftRecovery } from "./DraftRecovery";
import { GoalBrief } from "./GoalBrief";
import {
  FactualClarifications,
  GoalOutcomes,
  GoalContext,
  GoalEditor,
} from "./GoalFeedback";
import { GoalUpdates } from "./GoalUpdates";
import { ConversationReceipt } from "./ConversationReceipt";
import { SourceReading, sourceReading } from "./SourceReading";
import { CitedAnswer } from "./CitedAnswer";
import { conversationContext } from "./answerContext";
import {
  questionWithContext,
  selectedPassage,
  type ReadingContext,
} from "./readingContext";
import { AnswerProgress } from "./AnswerProgress";
import "../design/ask-reading.css";
import "../design/digestible.css";
import { AnswerGoalLinks } from "./AnswerGoalLinks";
import { goalsUsingEvidence, type AnswerGoalRecord } from "./answerGoals";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";
import { allGoalChecksMet, goalDecisions } from "./goalStructure";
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

export function App() {
  const session = useSession();
  const login = useLogin();
  const [operatorSecret, setOperatorSecret] = useState("");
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
          <span className="brand-mark">F</span>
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
          <span className="brand-mark">F</span>
          <h1>Open Fyralis</h1>
          <p>
            Enter the operator access secret to start a protected browser
            session.
          </p>
          <input
            autoFocus
            type="password"
            autoComplete="current-password"
            aria-label="Operator access secret"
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
            <p className="local-error">The access secret was not accepted.</p>
          )}
        </form>
      </main>
    );
  return (
    <GoalDraftProvider
      key={session.data?.actor_object_id ?? "authenticated-workspace"}
    >
      <ProductApp />
    </GoalDraftProvider>
  );
}

function ProductApp() {
  const queryClient = useQueryClient();
  useProductEvents();
  const ui = useUI();
  const personal = usePersonalGoals(
    ui.section === "home" && !ui.selectedGoalId,
  );
  const unsavedDrafts = useUnsavedGoalDrafts();
  const [unsavedRequests, setUnsavedRequests] = useState(false);
  const [confirmSignOut, setConfirmSignOut] = useState(false);
  const [showDrafts, setShowDrafts] = useState(false);
  const signOutRef = useRef<HTMLDivElement>(null);
  useDialogFocus(signOutRef, confirmSignOut, () => setConfirmSignOut(false));
  const identity = useRef<{
    actor?: string | null;
    company?: string;
    person?: string;
  }>({});
  const session = useSession();
  const writes = useOperation("company_write");
  const canAsk = useOperation("ask");
  const canRefresh = useOperation("assessment_refresh");
  const canNext = useOperation("next_resolve");
  const canAcceptNext = useOperation("next_accept");
  const canDecision = useOperation("decision_commit");
  const canRoute = useOperation("route_transition");
  const canDelegation = useOperation("delegation_transition");
  const canCreate = useOperation("goal_create");
  const canRevise = useOperation("goal_revise");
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
      companyContextRequested ||
      ui.utility === "notifications" ||
      ui.section !== "home",
    ui.section === "goals" ? catalogSearch : "",
    ui.section === "goals" && catalogPinned,
  );
  const waiting = useWaiting();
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
  const [sourceId, setSourceId] = useState<string>();
  const [sourceSelection, setSourceSelection] = useState<string>();
  useEffect(() => setSourceSelection(undefined), [sourceId]);
  const source = useEvidence(sourceId);
  const sourceView = source.data ? sourceReading(source.data) : undefined;
  const [choiceToConfirm, setChoiceToConfirm] = useState<DecisionOption>();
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
  const scenarios = useScenarios(ui.utility === "scenarios");
  const transitionScenario = useTransitionScenario();
  const scenarioComparison = useScenarioComparison(
    utilityChoice?.kind === "scenario"
      ? utilityChoice.scenario.scenario_id
      : undefined,
  );
  const delegations = useDelegations(ui.utility === "delegations");
  const transitionDelegation = useTransitionDelegation();
  const ask = useAsk();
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
    (!deniedAnswer && (ask.isPending || ask.isError)
      ? earlierAnswers.at(-1)
      : undefined);
  const longAnswerMessage = Boolean(
    displayedAnswer &&
    (displayedAnswer.query.length > 120 ||
      displayedAnswer.query.includes("\n")),
  );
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
    if (!canAsk || ask.isPending || recoveredAsk.current === resumeId) return;
    recoveredAsk.current = resumeId;
    if (ask.data?.conversation_id === resumeId) return;
    ask.mutate(
      { question: "", resumeId },
      {
        onSuccess: (answer) => {
          // Only the native request's selected identity restores Work context. An answer
          // may attach newly created work without having been a question about that work.
          if (answer.message_work_id) {
            const workId = answer.message_work_id;
            answerScopes.current.set(answer.conversation_id, {
              workId,
              firstTurnId: answer.conversation_id,
            });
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
            useUI.getState().selectWork(workId);
          }
          deferReply.current = true;
          setExploringAnswer(true);
        },
      },
    );
  }, [canAsk, savedAskId, ask.isPending, ask.data?.conversation_id]);
  const [exploringAnswer, setExploringAnswer] = useState(false);
  const deferReply = useRef(false);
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
      }
    >(),
  );
  const answerScope = displayedAnswer
    ? answerScopes.current.get(displayedAnswer.conversation_id)
    : undefined;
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
  const questionScope = askWorkId
    ? `work:${askWorkId}`
    : askGoalId
      ? `goal:${askGoalId}`
      : "company";
  const openWork = (id: string) => {
    deferReply.current = true;
    setExploringAnswer(true);
    ui.setAskOpen(false);
    ui.selectWork(id);
    ui.setSection("work");
  };
  const openMainView = (section: "home" | "goals" | "work" | "requests") => {
    // Explicit navigation has an effect even when the underlying section is unchanged.
    deferReply.current = true;
    setExploringAnswer(true);
    ui.setAskOpen(false);
    ui.setSection(section);
  };
  const openDefaultAsk = () => {
    if (displayedAnswer && !exploringAnswer && !ui.utility) {
      const input = answerRef.current?.querySelector<HTMLTextAreaElement>(
        ".ask-inline textarea",
      );
      input?.focus({ preventScroll: true });
      input?.scrollIntoView?.({ block: "center" });
      return;
    }
    if (ui.section === "work" && ui.selectedWorkId && !ui.utility) {
      openReadingAsk({
        workId: ui.selectedWorkId,
        label: "Selected work",
        text: `Selected work reference: ${ui.selectedWorkId}. Resolve its current native record before answering.`,
      });
      return;
    }
    setAskWorkId(undefined);
    setAskScopeOverride(ui.utility === "notifications" ? null : undefined);
    if (ui.utility === "notifications") {
      deferReply.current = true;
      setExploringAnswer(true);
      ui.setUtility(undefined);
    }
    ui.setAskOpen(true);
  };
  useEffect(
    () => setAskScopeOverride(undefined),
    [ui.selectedGoalId, ui.section],
  );
  const goalsForDraft = useRef<GoalSummary[]>([]);
  const [question, setQuestion] = useGoalDraft(
    `ask:${questionScope}:draft`,
    "",
    (value) => Boolean(value.trim()),
    (value) => ({
      title: askWorkId
        ? "Ask · selected work"
        : askGoalId
          ? `Ask · ${goalTitle(goalsForDraft.current.find((g) => g.goal_id === askGoalId) ?? ({ desired_state: "this goal" } as GoalSummary))}`
          : "Ask · your company",
      resume: "ask" as const,
      goalId: askGoalId,
      workId: askWorkId,
      content: value,
    }),
  );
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
  const openReadingAsk = (context: ReadingContext, initialQuestion = "") => {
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
  const [decisionReceipt, setDecisionReceipt] = useState<{
    decisionId: string;
    question: string;
    choice: string;
    goalIds: string[];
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
  const askDialogRef = useRef<HTMLDivElement>(null);
  const answerRef = useRef<HTMLElement>(null);
  const focusedAnswerRef = useRef<string | undefined>(undefined);
  const mainNavRef = useRef<HTMLElement>(null);
  const answerLinkRef = useRef<HTMLButtonElement | null>(null);
  const decisionDialogRef = useRef<HTMLDivElement>(null);
  const decisionConfirmationRef = useRef<HTMLDivElement>(null);
  const decisionOptionRefs = useRef(new Map<string, HTMLButtonElement>());
  const utilityDialogRef = useRef<HTMLDivElement>(null);
  useDialogFocus(askDialogRef, ui.askOpen, () => ui.setAskOpen(false));
  useDialogFocus(decisionDialogRef, ui.selectedDecisionId, () =>
    ui.openDecision(undefined),
  );
  useDialogFocus(
    utilityDialogRef,
    Boolean(ui.utility) && ui.utility !== "notifications",
    () => ui.setUtility(undefined),
  );
  useDialogFocus(sourceDialogRef, sourceId, () => setSourceId(undefined));
  useLayoutEffect(() => {
    if (!choiceToConfirm) return;
    const review = decisionConfirmationRef.current;
    review?.scrollIntoView?.({ block: "nearest" });
    review?.focus({ preventScroll: true });
  }, [choiceToConfirm]);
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
          if (
            deferReply.current ||
            useUI.getState().askOpen ||
            liveQuestion.current.text.trim()
          )
            return;
          if (answerRef.current) {
            answerRef.current.scrollTop = 0;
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
      if (!ui.askOpen && !ui.selectedDecisionId && !ui.utility)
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
  const sessionExpired = [
    company.error,
    personal.error,
    waiting.error,
    focus.error,
    outcomes.error,
    resolveNext.error,
    refreshBrief.error,
    acceptNext.error,
    decision.error,
    source.error,
    scenarios.error,
    delegations.error,
    ask.error,
    commitDecision.error,
    transitionScenario.error,
    transitionDelegation.error,
    markNotificationRead.error,
    setGoalPinned.error,
    logout.error,
  ].some((error) => error instanceof ApiError && error.status === 401);
  useEffect(() => {
    setChoiceToConfirm(undefined);
  }, [ui.selectedDecisionId, decision.data?.version]);
  useEffect(() => {
    setUtilityChoice(undefined);
    setUtilityMessage(undefined);
  }, [ui.utility]);
  useEffect(() => {
    if (sessionExpired)
      void queryClient.resetQueries({ queryKey: ["session"], exact: true });
  }, [queryClient, sessionExpired]);
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        // A visible modal keeps its writing and keyboard layer. Its own explicit Ask
        // handoff can carry the right source/context without opening a hidden composer.
        if (
          document.activeElement?.closest('[role="dialog"][aria-modal="true"]')
        )
          return;
        openDefaultAsk();
      } else if (event.key === "Escape") {
        if (sourceId) setSourceId(undefined);
        else if (ui.askOpen) ui.setAskOpen(false);
        else if (ui.selectedDecisionId) ui.openDecision(undefined);
        else if (utilityChoice) setUtilityChoice(undefined);
        else if (ui.utility) ui.setUtility(undefined);
        else if (ui.inspectorOpen) ui.selectGoal(undefined);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [ui, sourceId, utilityChoice, displayedAnswer, exploringAnswer]);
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
    requestAnimationFrame(() => {
      if (ui.selectedGoalId)
        inspectorRef.current?.focus({ preventScroll: true });
      else
        mainNavRef.current
          ?.querySelector<HTMLButtonElement>(".active")
          ?.focus();
    });
  };
  const askVisualResult = displayedAnswer?.visual_result;
  const showingAnswer = Boolean(
    displayedAnswer && !exploringAnswer && ui.utility !== "notifications",
  );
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
  const priorAnswers = earlierAnswers.filter(
    (answer) => answer.conversation_id !== displayedAnswer?.conversation_id,
  );
  const askSources = [
    ...new Map(
      [
        ...(displayedAnswer?.summary_segment
          ? [displayedAnswer.summary_segment]
          : []),
        ...(displayedAnswer?.segments ?? []),
      ].flatMap((segment) =>
        segment.citations.map(
          (citation) => [citation.evidence_id, citation] as const,
        ),
      ),
    ).values(),
  ];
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
    identity.current.company ??
    session.data?.capability_provider_options?.[0]?.name ??
    "Company";
  const displayPersonName = identity.current.person;
  const selectedNeedsUpdate =
    selected &&
    decisionsAfterAssessment(
      decisionAcknowledgements,
      selected,
      focus.data?.gap,
    ).length > 0;
  const selectedChecksMet =
    selected && allGoalChecksMet(selected, focus.data?.gap);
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
  const assessmentSourceIds = [
    ...new Set([
      ...(focus.data?.gap.brief?.evidence_ids ?? []),
      ...(focus.data?.gap.answer?.segments.flatMap((segment) =>
        segment.citations.map((citation) => citation.evidence_id),
      ) ?? []),
      ...(focus.data?.gap.conditions.flatMap((condition) => [
        ...condition.evidence_ids,
        ...(condition.interventions?.flatMap(
          (intervention) => intervention.evidence_ids,
        ) ?? []),
      ]) ?? []),
    ]),
  ];
  const renderAskComposer = (inline = false) => {
    const continuesConversation = Boolean(
      displayedAnswer && (inline || (!exploringAnswer && readingContext)),
    );
    const turns = displayedAnswer ? [...earlierAnswers, displayedAnswer] : [];
    const firstTurn = answerScope
      ? turns.findIndex(
          (answer) => answer.conversation_id === answerScope.firstTurnId,
        )
      : -1;
    const composedContext: ReadingContext | undefined = continuesConversation
      ? {
          text: conversationContext(
            turns
              .slice(firstTurn < 0 ? Math.max(0, turns.length - 1) : firstTurn)
              .map((answer) => ({
                question: answer.query,
                answer,
              })),
            readingContext?.text,
          ),
          label: "Conversation so far",
          goalId: askGoalId,
          goalVersionId: composerGoal?.version_id,
          evidenceId: readingContext?.evidenceId,
          workId: readingContext?.workId,
        }
      : readingContext;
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
            canAsk &&
            question.trim() &&
            question.length <= questionLimit &&
            !ask.isPending
          ) {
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
            };
            ask.mutate(
              {
                question: question.trim(),
                goalId: askGoalId,
                goalVersionId: composerGoal?.version_id,
                context: composedContext,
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
              },
            );
          }
        }}
      >
        {!inline && (
          <button
            type="button"
            className="close"
            onClick={() => ui.setAskOpen(false)}
            aria-label="Close Ask Fyralis"
          >
            ×
          </button>
        )}
        <p className="ask-scope">
          {inline ? "Follow-up · " : "Asking about: "}
          {askWorkId
            ? "this work"
            : askGoalId
              ? composerGoal
                ? goalTitle(composerGoal)
                : "this goal"
              : "your company"}
        </p>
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
        {readingContext && (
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
                ×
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
            aria-describedby="ask-composer-hint"
            rows={inline ? 2 : 3}
            placeholder={
              inline
                ? "Ask a follow-up…"
                : "Ask a question or share what changed…"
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
          {!canAsk && (
            <p role="status">
              Ask is unavailable in this workspace. Saved goals and sources
              remain available.
            </p>
          )}
          <div className="ask-mode-shortcuts">
            <p className="ask-composer-hint" id="ask-composer-hint">
              Enter to send · Shift + Enter for a new line
            </p>
            <button
              type="submit"
              className="primary"
              disabled={
                !canAsk ||
                !question.trim() ||
                question.length > questionLimit ||
                ask.isPending
              }
            >
              Send to Fyralis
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
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">F</span>
          <strong>Fyralis</strong>
          <span className="company-name">{companyName}</span>
          {!writes &&
            !session.data?.operations?.capability_requests &&
            !session.data?.operations?.work && (
              <small className="brief-scope-note">
                Saved view · changes unavailable
              </small>
            )}
        </div>
        <nav className="home-nav" aria-label="Main views" ref={mainNavRef}>
          <button
            aria-current={
              ui.section === "home" && !ui.utility && !showingAnswer
                ? "page"
                : undefined
            }
            className={
              ui.section === "home" && !ui.utility && !showingAnswer
                ? "active"
                : ""
            }
            onClick={() => openMainView("home")}
          >
            Home
          </button>
          <button
            aria-current={
              ui.section === "goals" && !ui.utility && !showingAnswer
                ? "page"
                : undefined
            }
            className={
              ui.section === "goals" && !ui.utility && !showingAnswer
                ? "active"
                : ""
            }
            onClick={() => openMainView("goals")}
          >
            Company goals
          </button>
          {session.data?.operations?.work && (
            <button
              aria-current={
                ui.section === "work" && !ui.utility && !showingAnswer
                  ? "page"
                  : undefined
              }
              className={
                ui.section === "work" && !ui.utility && !showingAnswer
                  ? "active"
                  : ""
              }
              onClick={() => openMainView("work")}
            >
              Work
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
            >
              Work requests
            </button>
          )}
        </nav>
        <button
          className={`ask-top${showingAnswer || ui.askOpen ? " active" : ""}`}
          onClick={openDefaultAsk}
          aria-haspopup={showingAnswer ? undefined : "dialog"}
          aria-expanded={showingAnswer ? undefined : ui.askOpen}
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
            <circle cx="8.5" cy="8.5" r="5.5" />
            <path d="m12.5 12.5 4.5 4.5" />
          </svg>
          <span>
            {showingAnswer
              ? "Ask a follow-up…"
              : ui.section === "work" && ui.selectedWorkId && !ui.utility
                ? "Ask about this work…"
                : ui.selectedGoalId && ui.utility !== "notifications"
                  ? "Ask about this goal…"
                  : "Ask about your company…"}
          </span>
          <kbd>⌘ K</kbd>
        </button>
        <div className="top-actions">
          <button
            className="ask-mobile"
            onClick={openDefaultAsk}
            aria-haspopup={showingAnswer ? undefined : "dialog"}
            aria-expanded={showingAnswer ? undefined : ui.askOpen}
            aria-label={
              showingAnswer
                ? "Ask a follow-up"
                : ui.section === "work" && ui.selectedWorkId && !ui.utility
                  ? "Ask about this work"
                  : ui.selectedGoalId && ui.utility !== "notifications"
                    ? "Ask about this goal"
                    : "Ask about your company"
            }
          >
            Ask
          </button>
          <button
            className={`updates-entry${ui.utility === "notifications" ? " active" : ""}`}
            aria-current={ui.utility === "notifications" ? "page" : undefined}
            onClick={() => ui.setUtility("notifications")}
          >
            Company updates
          </button>
          {unsavedDrafts && (
            <button
              className="drafts-entry"
              onClick={() => setShowDrafts(true)}
            >
              Unsent writing
            </button>
          )}
          <details className="account-menu">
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
                  onClick={() => ui.setUtility("notifications")}
                >
                  Company updates
                </button>
                {unsavedDrafts && (
                  <button onClick={() => setShowDrafts(true)}>
                    Unsent writing
                  </button>
                )}
              </div>
              <small>{displayPersonName ?? "Your session"}</small>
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
      {showDrafts && (
        <DraftRecovery
          onClose={() => setShowDrafts(false)}
          onOpenGoal={(id) => ui.selectGoal(id)}
          onResumeWork={openWork}
          onResumeWorkflow={(draft) => {
            if (!draft.workflowId || !draft.conversationId) return;
            setResumeWorkflow({
              workflowId: draft.workflowId,
              conversationId: draft.conversationId,
              request: ++workflowResumeSequence.current,
            });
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
                { onSuccess: () => setExploringAnswer(false) },
              );
          }}
          onResumeConversation={(draft) => {
            if (draft.resume === "goal-conversation" && draft.goalId)
              ui.selectGoal(draft.goalId);
            else {
              setAskScopeOverride(draft.goalId ?? null);
              setAskWorkId(draft.workId);
              ui.setAskOpen(true);
            }
          }}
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
      {failedSavedAskId && (
        <aside
          className="answer-return"
          role="alert"
          aria-label="Saved work unavailable"
        >
          <p>This saved work receipt couldn’t be opened.</p>
          <button
            disabled={!canAsk || ask.isPending}
            onClick={() =>
              ask.mutate(
                { question: "", resumeId: failedSavedAskId },
                {
                  onSuccess: () => {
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
      {exploringAnswer && displayedAnswer && (
        <aside className="answer-return" aria-label="Your saved answer">
          <button
            onClick={() => {
              deferReply.current = false;
              focusedAnswerRef.current = displayedAnswer.conversation_id;
              setExploringAnswer(false);
              requestAnimationFrame(() => {
                const target = answerLinkRef.current;
                if (target?.isConnected) target.focus({ preventScroll: true });
                else answerRef.current?.focus({ preventScroll: true });
              });
            }}
          >
            ← Return to answer <span>{displayedAnswer.query}</span>
          </button>
          {!ask.isPending && (
            <button aria-label="Dismiss saved answer" onClick={dismissAnswer}>
              ×
            </button>
          )}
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
          <div>
            {!receiptInGoal && (
              <>
                <small>Decision recorded</small>
                <h2>{decisionReceipt.question}</h2>
                <p>{decisionReceipt.choice}</p>
              </>
            )}
            <p>
              Your choice is saved. No message was sent. Share it to hand over
              the next step.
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
              <button onClick={() => ui.selectGoal(decisionReceipt.goalIds[0])}>
                View related goal
              </button>
            )}
          </div>
          <button
            aria-label="Dismiss decision receipt"
            onClick={() => setDecisionReceipt(undefined)}
          >
            ×
          </button>
        </section>
      )}
      {(ui.section === "work" || workVisited) &&
        session.data?.operations?.work && (
          <div
            className={`home-surface ${ui.section !== "work" || ui.inspectorOpen || showingAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
          >
            <WorkHub
              key={session.data.actor_object_id ?? "signedout"}
              selectedWorkId={ui.selectedWorkId}
              onSelectWork={(id) => ui.selectWork(id || undefined)}
              onAsk={(work?: WorkFrame) => {
                if (work)
                  openReadingAsk({
                    workId: work.request.command_id,
                    goalId: work.request.goal_id ?? undefined,
                    label: "Selected work",
                    text: `Work reference: ${work.request.command_id}\nRequested outcome: ${work.request.outcome}\nRead the current native job before answering or proposing an action.`,
                  });
                else {
                  setAskWorkId(undefined);
                  setAskScopeOverride(null);
                  ui.setAskOpen(true);
                }
              }}
            />
          </div>
        )}
      {(ui.section === "requests" || requestsVisited) &&
        session.data?.operations?.capability_requests && (
          <div
            className={`home-surface ${ui.section !== "requests" || ui.inspectorOpen || showingAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
          >
            <CapabilityRequests
              key={session.data.actor_object_id ?? "signedout"}
              providers={session.data.capability_provider_options ?? []}
              actor={session.data.actor_object_id ?? ""}
              onUnsavedChange={setUnsavedRequests}
            />
          </div>
        )}
      <div
        className={`home-surface ${ui.section === "requests" || ui.section === "work" || ui.inspectorOpen || showingAnswer || ui.utility === "notifications" ? "workspace-hidden" : ""}`}
      >
        <div
          className={`home-surface ${ui.section !== "home" ? "workspace-hidden" : ""}`}
        >
          <PersonalGoalHome
            data={personal.data}
            decisionAcknowledgements={decisionAcknowledgements}
            companyRecords={company.data}
            onReadCompanyContext={() => setCompanyContextRequested(true)}
            companyLoading={company.isFetching}
            companyFailed={company.isError}
            onRetryCompany={() => void company.refetch()}
            waitingLoading={waiting.isLoading}
            waitingFailed={waiting.isError}
            onRetryWaiting={() => void waiting.refetch()}
            loading={personal.isFetching}
            personName={displayPersonName}
            failed={personal.isError}
            waiting={waiting.data ?? []}
            onRetry={() => {
              void personal.refetch();
            }}
            onOpenGoal={(goalId) => ui.selectGoal(goalId)}
            onOpenSource={setSourceId}
            onOpenDecision={(decisionId) => ui.openDecision(decisionId)}
            onBrowseCompany={() => ui.setSection("goals")}
            onAsk={openDefaultAsk}
          />
        </div>
        <div
          className={`home-surface ${ui.section === "home" ? "workspace-hidden" : ""}`}
        >
          <GoalHome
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
            onOpenEvidence={setSourceId}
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
          className="inspector"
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
                ui.section === "home" ? "Back to Home" : "Back to company goals"
              }
            >
              ← {ui.section === "home" ? "Home" : "Company goals"}
            </button>
            {selected && (
              <div className="goal-quick-actions">
                <details className="goal-tools">
                  <summary>Goal options</summary>
                  <div>
                    {canRevise && (
                      <button onClick={() => setGoalEditor("edit")}>
                        Edit goal statement
                      </button>
                    )}
                    <button
                      disabled={!writes || setGoalPinned.isPending}
                      onClick={() =>
                        setGoalPinned.mutate({
                          goalId: selected.goal_id,
                          pinned: !selectedPinned,
                        })
                      }
                    >
                      {pinForSelected && setGoalPinned.isPending
                        ? "Saving pin…"
                        : selectedPinned
                          ? "Unpin goal"
                          : "Pin goal"}
                    </button>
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
                <p className="goal-action-feedback" role="status">
                  {setGoalPinned.data.pinned
                    ? "Pinned. Find this goal in Pinned."
                    : "Pin removed."}
                </p>
              )}
              <GoalBrief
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
                savedOverview={
                  focus.errorUpdatedAt > focus.dataUpdatedAt
                    ? undefined
                    : [
                        ...(company.data?.goal_gaps ?? []),
                        ...(personalProjection?.goal_gaps ?? []),
                      ].find(
                        (item) =>
                          item.goal_id === selected.goal_id &&
                          item.gap.goal_version_id === selected.version_id,
                      )?.gap
                }
                loading={focus.isFetching && !focus.data}
                failed={focus.isError && !focus.isFetching}
                waiting={waitingForGoal}
                onOpenEvidence={setSourceId}
                onOpenDecision={ui.openDecision}
                onOpenGoal={ui.selectGoal}
                onOpenWork={openWork}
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
                          refreshBrief.variables?.goalId === selected.goal_id &&
                          refreshBrief.data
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
                                        : ["failed", "indeterminate"].includes(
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
                feedback={
                  focus.data && (
                    <FactualClarifications
                      goal={focus.data.goal}
                      gap={focus.data.gap}
                      onRefresh={() => void focus.refetch()}
                      onOpenEvidence={setSourceId}
                    />
                  )
                }
              />
              <GoalOutcomes
                goalId={selected.goal_id}
                onOpenEvidence={setSourceId}
              />
              <GoalConnections
                goal={selected}
                goals={goals}
                graph={focus.data?.graph}
                personal={personal.data}
                onOpenGoal={(id) => ui.selectGoal(id)}
                onOpenSource={setSourceId}
              />
              <details
                className="goal-supporting-details"
                key={selected.goal_id}
              >
                <summary>Goal record & sources</summary>
                <div className="goal-brief-meta">
                  <span
                    className={`status ${conditionFor(selected, reviewIds)}`}
                  >
                    {conditionFor(selected, reviewIds) === "unknown"
                      ? `${selected.status === "active" ? "Open" : "Closed"} goal record`
                      : conditionFor(selected, reviewIds).replaceAll("_", " ")}
                  </span>
                  {parentGoals.length > 0 && (
                    <span>
                      Required for{" "}
                      {parentGoals.map((goal) => goalTitle(goal)).join(", ")}
                    </span>
                  )}
                </div>
                <section aria-label="Original Goal sources">
                  <h2 className="goal-source-heading">Original goal sources</h2>
                  <div className="goal-assessment-sources">
                    {originalGoalSourceIds.map((id, index) => (
                      <button
                        key={id}
                        className="source-open"
                        onClick={() => setSourceId(id)}
                      >
                        Read Goal source {index + 1} ↗
                      </button>
                    ))}
                  </div>
                  {!originalGoalSourceIds.length && (
                    <p className="brief-scope-note">
                      No original source is linked to this goal record.
                    </p>
                  )}
                </section>
                {assessmentSourceIds.length > 0 && (
                  <section aria-label="Assessment sources">
                    <h2 className="goal-source-heading">Assessment sources</h2>
                    <div className="goal-assessment-sources">
                      {assessmentSourceIds.map((id, index) => (
                        <button
                          key={id}
                          className="source-open"
                          onClick={() => setSourceId(id)}
                        >
                          Read assessment source {index + 1} ↗
                        </button>
                      ))}
                    </div>
                  </section>
                )}
                {focus.data && focus.data.history.length > 0 && (
                  <section>
                    <label>Goal history</label>
                    <div className="history-list">
                      {focus.data.history.map((version) => (
                        <article key={version.version_id}>
                          <strong>{version.desired_state}</strong>
                          <span>
                            {new Date(version.updated_at).toLocaleString()}
                          </span>
                        </article>
                      ))}
                    </div>
                  </section>
                )}
                <GoalContext
                  key={selected.goal_id}
                  goalId={selected.goal_id}
                  onOpenEvidence={setSourceId}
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
                <div className="inspector-actions">
                  {focus.data?.gap.assessment_id &&
                    !selectedChecksMet &&
                    !selectedNeedsUpdate && (
                      <button
                        disabled={
                          !canNext ||
                          resolveNext.isPending ||
                          focus.data.gap.freshness !== "current" ||
                          selected.status !== "active"
                        }
                        onClick={() =>
                          resolveNext.mutate({
                            goalId: selected.goal_id,
                            goalVersionId: focus.data!.goal.version_id,
                            gapAssessmentId: focus.data!.gap.assessment_id!,
                          })
                        }
                      >
                        {nextForSelected && resolveNext.isPending
                          ? "Finding next…"
                          : focus.data.latest_next
                            ? "Reconsider next step"
                            : "Explore next steps"}
                      </button>
                    )}
                  <button onClick={() => ui.setUtility("scenarios")}>
                    Routes for this goal
                  </button>
                  <button onClick={() => ui.setUtility("delegations")}>
                    Authority for this goal
                  </button>
                  <button className="primary" onClick={openDefaultAsk}>
                    Ask Fyralis
                  </button>
                </div>
              </details>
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
                <button onClick={() => void focus.refetch()}>Try again</button>
              )}
            </div>
          )}
        </main>
      </div>
      {displayedAnswer && (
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
              aria-label="Back from Ask result"
            >
              ←{" "}
              {ui.section === "work"
                ? "Work"
                : selected
                  ? goalTitle(selected)
                  : ui.section === "requests"
                    ? "Work requests"
                    : ui.section === "home"
                      ? "Home"
                      : "Company goals"}
            </button>
            <h1>{longAnswerMessage ? "Ask Fyralis" : displayedAnswer.query}</h1>
            {longAnswerMessage && (
              <details className="ask-original-message">
                <summary>Your message</summary>
                <p>{displayedAnswer.query}</p>
              </details>
            )}
            {displayedAnswer.goal_id &&
              askVisualResult?.type !== "goal_focus" && (
                <button
                  className="query-context"
                  onClick={(event) =>
                    openAnswerGoal(
                      displayedAnswer!.goal_id!,
                      event.currentTarget,
                    )
                  }
                >
                  {askGoal
                    ? goalTitle(askGoal)
                    : "Open the goal for this answer"}{" "}
                  →
                </button>
              )}
            {displayedAnswer.message_receipt?.workflow && (
              <ConversationReceipt
                answer={displayedAnswer}
                workflowResumeRequest={
                  isResumingWorkflow(displayedAnswer)
                    ? resumeWorkflow?.request
                    : undefined
                }
                onWorkflowResumeHandled={workflowResumeHandled}
                goal={askGoal}
                gap={focus.data?.gap}
                onOpenEvidence={setSourceId}
                onRefresh={() => void focus.refetch()}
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
                      summary={displayedAnswer.summary_segment}
                      segments={displayedAnswer.segments}
                      fallback={displayedAnswer.answer}
                      onOpenEvidence={setSourceId}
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
                    fallback={displayedAnswer.answer}
                    onOpenEvidence={setSourceId}
                  />
                )}
              </div>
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
                      No goals were returned in this saved view. Home may still
                      have requests for your input.
                    </p>
                    <button
                      onClick={() => {
                        ask.reset();
                        setExploringAnswer(false);
                        ui.setSection("home");
                      }}
                    >
                      Review Home →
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
                    <span>{new Date(change.occurred_at).toLocaleString()}</span>
                    <button
                      onClick={(event) =>
                        openAnswerGoal(change.goal_id, event.currentTarget)
                      }
                    >
                      Open goal →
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
                Open {askGoal ? goalTitle(askGoal) : "goal"} →
              </button>
            )}
            {!displayedAnswer.message_receipt?.workflow && (
              <ConversationReceipt
                answer={displayedAnswer}
                goal={askGoal}
                gap={focus.data?.gap}
                onOpenEvidence={setSourceId}
                onRefresh={() => void focus.refetch()}
                showNavigation={false}
              />
            )}
            {(askSources.length > 0 || displayedAnswer.coverage_statement) && (
              <details className="answer-source-inventory">
                <summary>
                  {askSources.length
                    ? `Sources & context · ${askSources.length}`
                    : "Answer context"}
                </summary>
                {displayedAnswer.coverage_statement && (
                  <p>{displayedAnswer.coverage_statement}</p>
                )}
                <div className="evidence-list">
                  {askSources.map((citation) => (
                    <article key={citation.evidence_id}>
                      <strong>
                        {citation.document_title ?? "Source evidence"}
                      </strong>
                      <button
                        className="source-open"
                        onClick={() => setSourceId(citation.evidence_id)}
                      >
                        Read original source ↗
                      </button>
                    </article>
                  ))}
                </div>
              </details>
            )}
            {!ui.askOpen && renderAskComposer(true)}
            {priorAnswers.length > 0 && (
              <details
                className="ask-conversation-history"
                open={priorAnswers.some(isResumingWorkflow) ? true : undefined}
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
                    <CitedAnswer
                      segments={answer.segments}
                      summary={answer.summary_segment}
                      fallback={answer.answer}
                      onOpenEvidence={setSourceId}
                    />
                    <ConversationReceipt
                      answer={answer}
                      workflowResumeRequest={
                        isResumingWorkflow(answer)
                          ? resumeWorkflow?.request
                          : undefined
                      }
                      onWorkflowResumeHandled={workflowResumeHandled}
                      showActions={false}
                      onOpenEvidence={setSourceId}
                      onRefresh={() => void focus.refetch()}
                    />
                  </details>
                ))}
              </details>
            )}
          </div>
        </main>
      )}
      {ui.askOpen && (
        <div
          className="ask-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Ask Fyralis"
          ref={askDialogRef}
          tabIndex={-1}
        >
          {renderAskComposer()}
        </div>
      )}
      {ui.selectedDecisionId && (
        <div
          className="ask-overlay"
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
              onClick={() => ui.openDecision(undefined)}
              aria-label="Close decision workspace"
            >
              ×
            </button>
            <small className="eyebrow">Decision</small>
            {decision.isFetching && !decision.data && (
              <p role="status">Loading the decision…</p>
            )}
            {decision.isError && !decision.isFetching && (
              <p className="local-error">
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
                <h2>{decision.data.question}</h2>
                <p>{decision.data.blocking_reason}</p>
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
                          onClick={() => setSourceId(id)}
                        >
                          Decision source {index + 1} ↗
                        </button>
                      ),
                    )}
                  </div>
                )}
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
                    You can review this decision. Recording a choice is
                    unavailable in this workspace.
                  </p>
                )}
                {decision.data.constraints.length > 0 && (
                  <div className="constraint">
                    <strong>Constraints</strong>
                    {decision.data.constraints.map((item) => (
                      <span key={item}>{item}</span>
                    ))}
                  </div>
                )}
                <div className="choice-list">
                  {decision.data.options.map((option) => (
                    <button
                      key={option.option_id}
                      ref={(element) => {
                        if (element)
                          decisionOptionRefs.current.set(
                            option.option_id,
                            element,
                          );
                        else
                          decisionOptionRefs.current.delete(option.option_id);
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
                        setChoiceToConfirm(option);
                      }}
                    >
                      <strong>{option.description}</strong>
                      <span>Choose this option</span>
                    </button>
                  ))}
                </div>
                {choiceToConfirm && (
                  <div
                    className="decision-confirmation"
                    ref={decisionConfirmationRef}
                    role="region"
                    aria-label="Review your choice"
                    tabIndex={-1}
                  >
                    <strong>Record this choice?</strong>
                    <p>{choiceToConfirm.description}</p>
                    <p>
                      This saves your choice and makes it available for the next
                      goal assessment.
                    </p>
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
                          commitDecision.isPending ||
                          decision.isFetching ||
                          decisionConflict
                        }
                        onClick={() =>
                          commitDecision.mutate(
                            {
                              decision: decision.data!,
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
                                  question: committed.question,
                                  choice:
                                    committed.options.find(
                                      (option) =>
                                        option.option_id ===
                                        committed.chosen_option_id,
                                    )?.description ?? "Choice recorded",
                                  goalIds: committed.related_goal_ids,
                                });
                                setReceiptCopied(false);
                                if (
                                  useUI.getState().selectedDecisionId ===
                                  committed.decision_id
                                ) {
                                  setChoiceToConfirm(undefined);
                                  ui.openDecision(undefined);
                                }
                                requestAnimationFrame(() =>
                                  decisionReceiptRef.current?.focus(),
                                );
                              },
                            },
                          )
                        }
                      >
                        {commitDecision.isPending
                          ? "Recording…"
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
              </>
            )}
          </div>
        </div>
      )}
      {ui.utility && (
        <div
          className={
            ui.utility === "notifications" ? "updates-page" : "ask-overlay"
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
              ×
            </button>
            {ui.utility === "notifications" ? (
              <h1>Company updates</h1>
            ) : (
              <>
                <small className="eyebrow">
                  {selected && ["scenarios", "delegations"].includes(ui.utility)
                    ? goalTitle(selected)
                    : "Company workspace"}
                </small>
                <h2>
                  {ui.utility === "scenarios"
                    ? "Route scenarios"
                    : ui.utility === "delegations"
                      ? "Delegated authority"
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
                onOpenEvidence={setSourceId}
                loading={updates.isFetching}
                readFailed={updates.isError}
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
          onClick={() => setSourceId(undefined)}
        >
          <section
            className="source-drawer"
            ref={sourceDialogRef}
            tabIndex={-1}
            role="dialog"
            aria-modal="true"
            aria-label="Original source"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="source-drawer-head">
              <span className="home-section-kicker">
                Original authorized source
              </span>
              <button
                aria-label="Close source"
                onClick={() => setSourceId(undefined)}
              >
                ×
              </button>
            </div>
            {source.isFetching && !source.data && (
              <p role="status">Opening source…</p>
            )}
            {source.isError && !source.isFetching && (
              <p className="local-error">
                {source.error instanceof ApiError && source.error.status === 403
                  ? "This source is not available with your current access."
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
                <h2>{sourceView?.ticket ?? sourceView?.title}</h2>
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
                <div
                  className="source-content"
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
                  <SourceReading
                    text={sourceView?.body ?? source.data.content}
                  />
                </div>
                <details className="source-exact">
                  <summary>Exact original text</summary>
                  <pre>{source.data.content}</pre>
                </details>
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
                <p className="home-scope-note">
                  This is the recorded source passage. Interpretations elsewhere
                  in the workspace should be checked against it and newer
                  evidence.
                </p>
                {canAsk && (
                  <div className="source-conversation-actions">
                    {sourceSelection && (
                      <small>
                        Selected passage · {sourceSelection.length} characters
                      </small>
                    )}
                    <button
                      onClick={() => {
                        const linked =
                          selected?.source_evidence_ids?.includes(sourceId) ||
                          focus.data?.gap.answer?.segments.some((segment) =>
                            segment.citations.some(
                              (citation) => citation.evidence_id === sourceId,
                            ),
                          );
                        openReadingAsk({
                          label: sourceSelection
                            ? "Selected original-source passage"
                            : "Original source excerpt",
                          text:
                            sourceSelection ??
                            source.data!.content.slice(0, 2200),
                          evidenceId: sourceId,
                          goalId: linked ? selected?.goal_id : undefined,
                          goalVersionId: linked
                            ? selected?.version_id
                            : undefined,
                        });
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

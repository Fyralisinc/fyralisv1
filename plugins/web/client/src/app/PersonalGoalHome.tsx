import type { SourceContext } from "./SourceReading";
import { ProductIcon } from "./ProductIcon";
import { useSavedCompanyAdvice } from "./useProductData";
import { useAssessmentCoverage } from "./useProductData";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import type { CompanyProjection, PersonalGoals, WaitingItem } from "../model";
import { DecisionRequests } from "./DecisionRequests";
import { HomeGoalCard } from "./HomeGoalCard";
import {
  homeAgenda,
  homeAttention,
  type GoalAttentionTarget,
} from "./homeAttention";
import {
  goalStructure,
  savedGoalCondition,
  currentGoalConditions,
} from "./goalStructure";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";
import { goalTitle } from "./goalPresentation";
import { useUI } from "../state/ui";
import "../design/personal-goals.css";
import "../design/home-navigation.css";
export function personalCompany(
  data?: PersonalGoals,
): CompanyProjection | undefined {
  if (!data?.core) return undefined;
  return {
    company_name: data.company_name ?? "Company",
    goal_index: {
      goals: data.core.items.map((item) => item.goal),
      next_cursor: null,
    },
    goal_gaps: data.core.items.map((item) => ({
      goal_id: item.goal.goal_id,
      gap: item.gap,
    })),
    graph: data.core.graph,
    review_queue: { items: [], next_cursor: null },
    attention: [],
    material_changes: [],
    capabilities: [],
    state_changes: [],
  };
}

export function PersonalGoalHome({
  data,
  personName,
  decisionAcknowledgements = [],
  companyRecords,
  companyFailed = false,
  waitingLoading = false,
  waitingFailed = false,
  canRecordDecision = true,
  onRetryWaiting,
  loading,
  failed,
  waiting,
  onRetry,
  onOpenGoal,
  onOpenDecision,
  onBrowseCompany,
  onBrowseUpdates,
  onCreateGoal,
  readOnly = false,
  additionalAttention,
  recentReply,
  onOpenEvidence,
  hasOperationalAttention = false,
  operationalCount = 0,
  onReadSavedAdvice,
}: {
  data?: PersonalGoals;
  personName?: string;
  decisionAcknowledgements?: DecisionAcknowledgement[];
  companyRecords?: CompanyProjection;
  companyFailed?: boolean;
  waitingLoading?: boolean;
  waitingFailed?: boolean;
  canRecordDecision?: boolean;
  onRetryWaiting?: () => void;
  loading: boolean;
  failed: boolean;
  waiting: WaitingItem[];
  onRetry: () => void;
  onOpenGoal: (id: string, target?: GoalAttentionTarget) => void;
  onOpenDecision: (id: string) => void;
  onBrowseCompany: () => void;
  onBrowseUpdates?: () => void;
  onCreateGoal?: () => void;
  readOnly?: boolean;
  additionalAttention?: ReactNode;
  recentReply?: ReactNode;
  onOpenEvidence?: (id: string, context?: SourceContext) => void;
  hasOperationalAttention?: boolean;
  operationalCount?: number;
  onAsk?: () => void;
  onReadSavedAdvice?: (advice: {
    threadId?: string;
    requestId?: string;
    title: string;
  }) => void;
}) {
  const mainRef = useRef<HTMLElement>(null);
  const focusedEntry = useRef<
    { element: HTMLElement; index: number } | undefined
  >(undefined);
  // A refreshed queue can remove the row that just received return focus.
  useEffect(() => {
    const previous = focusedEntry.current;
    const main = mainRef.current;
    if (
      !previous ||
      previous.element.isConnected ||
      !main ||
      main.closest(".workspace-hidden, [hidden], [inert]") ||
      document.activeElement !== document.body
    )
      return;
    const entries = [
      ...main.querySelectorAll<HTMLElement>("[data-home-goal-entry]"),
    ].filter((element) => !element.closest("[hidden]"));
    focusedEntry.current = undefined;
    (entries[Math.min(previous.index, entries.length - 1)] ?? main).focus({
      preventScroll: true,
    });
  });
  const filter = useUI((state) => state.homeFilter);
  const setFilter = useUI((state) => state.setHomeFilter);
  const decisionsOnly = filter === "decisions";
  const [visible, setVisible] = useState(3);
  const [suggestionsVisible, setSuggestionsVisible] = useState(3);
  const [decisionsVisible, setDecisionsVisible] = useState(3);
  const linked = failed ? [] : (data?.core?.items ?? []);
  const personalMode = linked.length > 0;
  const homeActive = useUI(
    (state) =>
      state.section === "home" && !state.inspectorOpen && !state.utility,
  );
  const savedAdvice = useSavedCompanyAdvice(
    homeActive && !personalMode && Boolean(onReadSavedAdvice),
  );
  const adviceTitle =
    savedAdvice.data?.title.match(/^[^?？！]*[?？！]/u)?.[0] ??
    savedAdvice.data?.title;
  const allLinkedChecksMet =
    personalMode &&
    linked.every(({ goal, gap }) => {
      const checks = currentGoalConditions(goal, gap, decisionAcknowledgements);
      return (
        checks.length > 0 &&
        checks.every((check) => check.status === "satisfied")
      );
    });
  // A retained company network-error snapshot may be browsed, but is not promoted as a new action.
  const eligible = homeAttention(
    failed ? undefined : data,
    companyFailed ? undefined : companyRecords,
  );
  const currentRequests = waitingFailed || waitingLoading ? [] : waiting;
  const requestedGoalIds = new Set(
    currentRequests.flatMap((item) => item.blocking_goal_ids),
  );
  // A goal-level decision link does not establish that it resolves every check.
  const actions = eligible;
  const allGoals = personalMode
    ? linked.map((item) => item.goal)
    : (companyRecords?.goal_index.goals ?? []);
  const currentActions = new Set([
    ...eligible.map((item) => item.goal.goal_id),
    ...requestedGoalIds,
  ]);
  const otherLinked = linked.filter(
    (item) => !currentActions.has(item.goal.goal_id),
  );
  const retryFocus = useRef(false);
  const previousCount = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!retryFocus.current || loading || failed) return;
    retryFocus.current = false;
    if (document.activeElement === document.body)
      mainRef.current?.focus({ preventScroll: true });
  }, [loading, failed]);
  useEffect(() => {
    if (previousCount.current === undefined) return;
    [
      ...(mainRef.current?.querySelectorAll<HTMLElement>(
        "[data-home-goal-entry]",
      ) ?? []),
    ]
      .filter((element) => !element.closest("[hidden]"))
      [previousCount.current]?.focus();
    previousCount.current = undefined;
  }, [visible, suggestionsVisible, decisionsVisible]);
  const requestGoals = [
    ...new Map(
      [
        ...(companyRecords?.goal_index.goals ?? []),
        ...linked.map((item) => item.goal),
      ].map((goal) => [goal.goal_id, goal]),
    ).values(),
  ];
  const agenda = homeAgenda(
    personalMode ? actions : [],
    currentRequests,
    requestGoals,
  );
  const recordedSupport = goalStructure(
    requestGoals,
    personalMode
      ? data?.core?.graph
      : companyFailed
        ? undefined
        : companyRecords?.graph,
  ).relations;
  const pendingChoices = linked.flatMap(({ goal, gap }) =>
    decisionsAfterAssessment(decisionAcknowledgements, goal, gap).map(
      (receipt) => ({ receipt, goal, gap }),
    ),
  );
  const pendingGoalIds = new Set(
    pendingChoices.map(({ goal }) => goal.goal_id),
  );
  const decisionAgenda = homeAgenda([], currentRequests, requestGoals);
  const needsYou = agenda.entries.filter(
    ({ requests, action }) =>
      requests.length > 0 || Boolean(action?.interventions.length),
  );
  const suggestions = agenda.entries.filter(
    (entry) => !needsYou.includes(entry),
  );
  const featured = !decisionsOnly ? needsYou[0] : undefined;
  const remainingNeeds = featured ? needsYou.slice(1) : needsYou;
  const remainingLimit = visible - (featured ? 1 : 0);
  const renderGoalCard = (
    entry: (typeof needsYou)[number],
    featured = false,
  ) => (
    <HomeGoalCard
      key={entry.goal.goal_id}
      entry={entry}
      featured={featured}
      overviewGap={
        linked.find((item) => item.goal.goal_id === entry.goal.goal_id)?.gap ??
        companyRecords?.goal_gaps?.find(
          (item) => item.goal_id === entry.goal.goal_id,
        )?.gap
      }
      assessmentBeforeDecision={pendingGoalIds.has(entry.goal.goal_id)}
      canRecordDecision={canRecordDecision}
      onOpenGoal={onOpenGoal}
      onOpenDecision={onOpenDecision}
      onOpenEvidence={onOpenEvidence}
    />
  );
  const goalCards = (
    entries: ReturnType<typeof homeAgenda>["entries"],
    label: string,
    limit: number,
    more: () => void,
    groupOffset = 0,
  ) =>
    entries.length > 0 && (
      <section className="home-interventions" aria-label={label}>
        <h2>{label}</h2>
        <div className="home-action-grid">
          {entries.slice(0, limit).map((entry) => renderGoalCard(entry))}
        </div>
        {entries.length > limit && (
          <button
            className="home-more"
            onClick={() => {
              previousCount.current = groupOffset + limit;
              more();
            }}
          >
            Show {Math.min(3, entries.length - limit)} more
          </button>
        )}
      </section>
    );
  return (
    <main
      className="goal-home founder-home"
      aria-label="Your relevant goals"
      ref={mainRef}
      tabIndex={-1}
      onFocusCapture={(event) => {
        const element = (event.target as HTMLElement).closest<HTMLElement>(
          "[data-home-goal-entry]",
        );
        focusedEntry.current = element
          ? {
              element,
              index: [
                ...event.currentTarget.querySelectorAll(
                  "[data-home-goal-entry]",
                ),
              ]
                .filter((item) => !item.closest("[hidden]"))
                .indexOf(element),
            }
          : undefined;
      }}
      onBlurCapture={(event) => {
        if (
          event.relatedTarget &&
          !event.currentTarget.contains(event.relatedTarget as Node)
        )
          focusedEntry.current = undefined;
      }}
    >
      <div className="goal-home-inner">
        {featured && (
          <div className="home-brief-heading">
            <span>Today</span>
            <PrioritiesHelp />
          </div>
        )}
        {!featured && (
          <header className="home-focus-heading">
            <div>
              <div className="home-title-row">
                <h1>
                  {readOnly
                    ? "For your awareness"
                    : !(loading && !data) &&
                        !failed &&
                        !personalMode &&
                        !currentRequests.length &&
                        !hasOperationalAttention
                      ? "Start with a goal"
                      : "Your priorities"}
                </h1>
                {!decisionsOnly && <PrioritiesHelp />}
              </div>
              {readOnly && (
                <p className="home-coverage">
                  You can review saved goals. Decisions and goal changes require
                  write access.
                </p>
              )}
            </div>
          </header>
        )}
        {recentReply}
        {featured && renderGoalCard(featured, true)}
        {(decisionsOnly ||
          (loading && !data) ||
          failed ||
          personalMode ||
          waitingLoading ||
          waitingFailed ||
          currentRequests.length > 0) && (
          <div className="home-filters" role="group" aria-label="Filter Home">
            <button
              type="button"
              aria-pressed={!decisionsOnly}
              onClick={() => setFilter("all")}
            >
              All
            </button>
            <button
              type="button"
              aria-pressed={decisionsOnly}
              onClick={() => setFilter("decisions")}
            >
              Decisions
            </button>
          </div>
        )}
        {decisionsOnly && (
          <>
            {goalCards(
              decisionAgenda.entries,
              "Decisions to review",
              decisionsVisible,
              () => setDecisionsVisible((count) => count + 3),
            )}
            {(waitingLoading ||
              waitingFailed ||
              decisionAgenda.unlinked.length > 0 ||
              !decisionAgenda.entries.length) && (
              <DecisionRequests
                items={decisionAgenda.unlinked}
                loading={waitingLoading}
                failed={waitingFailed}
                canRecordDecision={canRecordDecision}
                onRetry={onRetryWaiting}
                onOpen={onOpenDecision}
              />
            )}
          </>
        )}
        <div hidden={decisionsOnly}>
          {goalCards(
            remainingNeeds,
            featured ? "Also needs you" : "Needs you",
            remainingLimit,
            () => setVisible((count) => count + 3),
            featured ? 1 : 0,
          )}
          {(waitingFailed || waitingLoading || agenda.unlinked.length > 0) && (
            <DecisionRequests
              items={agenda.unlinked}
              loading={waitingLoading}
              failed={waitingFailed}
              canRecordDecision={canRecordDecision}
              onRetry={onRetryWaiting}
              onOpen={onOpenDecision}
            />
          )}
          {additionalAttention}
          {goalCards(
            suggestions,
            "Suggested next steps",
            suggestionsVisible,
            () => setSuggestionsVisible((count) => count + 3),
            Math.min(visible, needsYou.length),
          )}
          {failed ? (
            <p className="home-coverage home-coverage-error" role="alert">
              Your personal goals couldn’t be loaded.{" "}
              <button
                onClick={() => {
                  retryFocus.current = true;
                  onRetry();
                }}
              >
                Try again
              </button>
            </p>
          ) : loading && !data && !savedAdvice.data ? (
            <p className="home-coverage" role="status">
              Reading your goals…
            </p>
          ) : !personalMode && operationalCount === 0 ? (
            <div className="home-no-actions">
              <p>
                {savedAdvice.data
                  ? "Start with your saved company conversation."
                  : "Your personal priorities aren’t available yet."}
              </p>
              {savedAdvice.data && (
                <div className="home-saved-advice">
                  <p>{adviceTitle}</p>
                  <p>
                    <small>Company-wide · Saved </small>
                    <time dateTime={savedAdvice.data.date}>
                      {new Date(savedAdvice.data.date).toLocaleDateString(
                        undefined,
                        {
                          month: "short",
                          day: "numeric",
                        },
                      )}
                    </time>
                  </p>
                  <button
                    type="button"
                    className="home-primary"
                    onClick={() => onReadSavedAdvice?.(savedAdvice.data!)}
                  >
                    Read saved company advice{" "}
                    <ProductIcon name="forward" size={16} />
                  </button>
                </div>
              )}
              <div className="home-browse-actions">
                <button
                  type="button"
                  className={savedAdvice.data ? "home-refresh" : "home-primary"}
                  onClick={onBrowseCompany}
                >
                  Browse company goals
                </button>
                {onBrowseUpdates && (
                  <button
                    type="button"
                    className="home-refresh"
                    onClick={onBrowseUpdates}
                  >
                    Browse company updates
                  </button>
                )}
                {onCreateGoal && (
                  <button
                    type="button"
                    className="home-refresh"
                    onClick={onCreateGoal}
                  >
                    Add a goal
                  </button>
                )}
              </div>
            </div>
          ) : null}
          {personalMode &&
            linked.some(
              ({ goal, gap }) =>
                !gap?.assessment_id ||
                gap.goal_version_id !== goal.version_id ||
                gap.freshness !== "current",
            ) && (
              <p className="home-coverage" role="status">
                Some goals need a fresh assessment.{" "}
                <button onClick={onBrowseCompany}>Browse company goals</button>
              </p>
            )}
          {personalMode &&
            !hasOperationalAttention &&
            !actions.length &&
            !currentRequests.length &&
            !(loading && !data) && (
              <div className="home-no-actions">
                <h2>
                  {allLinkedChecksMet
                    ? "No requests for you in these assessments"
                    : "No requests for you in this view"}
                </h2>
                <p>
                  {allLinkedChecksMet
                    ? "The checks in these assessments are met."
                    : "You can review your other goals below, including any that need updated information."}
                </p>
              </div>
            )}
          {otherLinked.length > 0 && (
            <details className="home-other-goals home-other-summary">
              <summary>
                Other goals <span>{otherLinked.length}</span>
              </summary>
              {otherLinked.map(({ goal, gap }) => (
                <button
                  key={goal.goal_id}
                  onClick={() => onOpenGoal(goal.goal_id)}
                  aria-label={`Open ${goalTitle(goal, gap)}`}
                >
                  <strong>{goalTitle(goal, gap)}</strong>
                  <span>
                    {pendingGoalIds.has(goal.goal_id)
                      ? "Decision recorded · update needed"
                      : gap.clarification_replies?.length
                        ? "Reply saved · update needed"
                        : gap.freshness === "unavailable"
                          ? "Current assessment needed"
                          : savedGoalCondition(
                              goal,
                              gap,
                              decisionAcknowledgements,
                            )}{" "}
                    →
                  </span>
                </button>
              ))}
            </details>
          )}
          {personalMode && (
            <details className="home-coverage home-coverage-footer">
              <summary>About this view</summary>
              <p>{data?.core?.coverage}</p>
              <CompanyAssessmentCoverage
                preloaded={data?.core?.assessment_coverage}
                available={data?.core?.assessment_coverage_available ?? false}
              />
            </details>
          )}
          {!personalMode &&
            companyRecords?.attention.some(
              (item) => item.source === "pinned",
            ) && (
              <details className="home-pinned">
                <summary>Pinned goals</summary>
                {companyRecords.attention
                  .filter((item) => item.source === "pinned")
                  .map((pin) => {
                    const goal = allGoals.find(
                      (item) => item.goal_id === pin.goal_id,
                    );
                    return goal ? (
                      <button
                        key={goal.goal_id}
                        onClick={() => onOpenGoal(goal.goal_id)}
                      >
                        {goalTitle(goal)}{" "}
                        <ProductIcon name="forward" size={16} />
                      </button>
                    ) : null;
                  })}
              </details>
            )}
        </div>
      </div>
    </main>
  );
}

function PrioritiesHelp() {
  const id = useId();
  const [visible, setVisible] = useState(false);
  return (
    <span
      className="home-priorities-help"
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
    >
      <button
        type="button"
        aria-label="How personal priorities work"
        aria-describedby={id}
        onFocus={() => setVisible(true)}
        onBlur={() => setVisible(false)}
        onClick={() => setVisible(true)}
        onKeyDown={(event) => {
          if (event.key === "Escape" && visible) {
            setVisible(false);
            event.stopPropagation();
          }
        }}
      >
        <svg
          aria-hidden="true"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
        >
          <circle cx="12" cy="12" r="9" />
          <path d="M12 11v5m0-8v.1" />
        </svg>
      </button>
      <span
        id={id}
        className="home-priorities-tooltip"
        role="tooltip"
        hidden={!visible}
      >
        <strong aria-hidden="true">How personal priorities work</strong>
        Fyralis uses recorded ownership, involvement and requests to establish
        your priorities. Company-wide advice stays separate from requests that
        specifically need you. Pin a goal from its options to bookmark it.
      </span>
    </span>
  );
}

function CompanyAssessmentCoverage({
  preloaded,
  available,
}: {
  preloaded?: import("../model").AssessmentCoverage;
  available: boolean;
}) {
  const read = useAssessmentCoverage(available && !preloaded);
  const coverage = preloaded ?? read.data;
  if (!available && !preloaded) return null;
  return (
    <details className="home-coverage">
      <summary>
        {coverage &&
        coverage.current_goal_version_assessments < coverage.active_goals
          ? `${coverage.active_goals - coverage.current_goal_version_assessments} ${coverage.active_goals - coverage.current_goal_version_assessments === 1 ? "goal has" : "goals have"} no assessment for the latest version`
          : "What this attention view covers"}
        {coverage?.pending_refreshes
          ? ` · ${coverage.pending_refreshes} updates queued or running`
          : ""}
        {coverage?.failed_refreshes
          ? ` · ${coverage.failed_refreshes} updates need recovery`
          : ""}
      </summary>
      {read.isLoading && <p>Reading saved assessment coverage…</p>}
      {read.isError && (
        <p role="alert">
          Coverage could not be read.
          <button onClick={() => void read.refetch()}>Try again</button>
        </p>
      )}
      {coverage && (
        <>
          <p>
            {coverage.current_goal_version_assessments} of{" "}
            {coverage.active_goals} active goal records have an assessment for
            their latest goal version.
          </p>
          <p>
            Missing assessments can hide goals that need you. This count does
            not confirm that every assessment reflects the latest company
            evidence.
          </p>
          <p>
            {coverage.pending_refreshes}{" "}
            {coverage.pending_refreshes === 1 ? "update" : "updates"} pending ·{" "}
            {coverage.failed_refreshes}{" "}
            {coverage.failed_refreshes === 1 ? "update needs" : "updates need"}{" "}
            recovery.{" "}
            {coverage.pending_refreshes === 0 &&
              "No assessment update is queued or running in this saved coverage."}
          </p>
        </>
      )}
    </details>
  );
}

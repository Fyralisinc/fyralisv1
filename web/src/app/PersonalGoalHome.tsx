import { useAssessmentCoverage } from "./useProductData";
import { useEffect, useRef, useState } from "react";
import type { CompanyProjection, PersonalGoals, WaitingItem } from "../model";
import { DecisionRequests } from "./DecisionRequests";
import { GoalFollowUp } from "./GoalFollowUp";
import { HomeGoalCard } from "./HomeGoalCard";
import { homeAgenda, homeAttention } from "./homeAttention";
import { useGoalReplyReader } from "./GoalDrafts";
import { replyRequestKey } from "./goalReplies";
import {
  savedGoalCondition,
  currentGoalConditions,
  goalStructure,
} from "./goalStructure";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";
import { goalTitle } from "./goalPresentation";
import "../design/personal-goals.css";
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
  companyLoading = false,
  companyFailed = false,
  onRetryCompany,
  onReadCompanyContext,
  waitingLoading = false,
  waitingFailed = false,
  onRetryWaiting,
  loading,
  failed,
  waiting,
  onRetry,
  onOpenGoal,
  onOpenSource,
  onOpenDecision,
  onBrowseCompany,
  onAsk,
}: {
  data?: PersonalGoals;
  personName?: string;
  decisionAcknowledgements?: DecisionAcknowledgement[];
  companyRecords?: CompanyProjection;
  companyLoading?: boolean;
  companyFailed?: boolean;
  onRetryCompany?: () => void;
  onReadCompanyContext?: () => void;
  waitingLoading?: boolean;
  waitingFailed?: boolean;
  onRetryWaiting?: () => void;
  loading: boolean;
  failed: boolean;
  waiting: WaitingItem[];
  onRetry: () => void;
  onOpenGoal: (id: string) => void;
  onOpenSource: (id: string) => void;
  onOpenDecision: (id: string) => void;
  onBrowseCompany: () => void;
  onAsk?: () => void;
}) {
  const mainRef = useRef<HTMLElement>(null);
  const replies = useGoalReplyReader();
  const [visible, setVisible] = useState(6);
  const [companyContextOpen, setCompanyContextOpen] = useState(false);
  useEffect(() => {
    if (data && !loading && !failed && !data.core?.items.length) {
      setCompanyContextOpen(true);
      onReadCompanyContext?.();
    }
  }, [Boolean(data), loading, failed, data?.core?.items.length]);
  const [savedReplyGoal, setSavedReplyGoal] = useState<string>();
  const [followUp, setFollowUp] = useState<{
    goalId: string;
    versionId: string;
    assessmentId: string;
    scope: string;
    conditionId: string;
    interventionIndex?: number;
  }>();
  const linked = failed ? [] : (data?.core?.items ?? []);
  const personalMode = linked.length > 0;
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
  const active = eligible.find(
    (item) =>
      item.goal.goal_id === followUp?.goalId &&
      item.goal.version_id === followUp.versionId &&
      item.gap.assessment_id === followUp.assessmentId &&
      item.scope === followUp.scope &&
      item.interventions.some(
        (intervention) =>
          intervention.conditionId === followUp.conditionId &&
          intervention.interventionIndex === followUp.interventionIndex,
      ),
  );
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
  const partial = Boolean(
    !personalMode && companyRecords?.goal_index.next_cursor,
  );
  const retryFocus = useRef(false);
  const previousCount = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!followUp || active) return;
    const returned = linked.find(
      ({ goal, gap }) =>
        goal.goal_id === followUp.goalId &&
        goal.version_id === followUp.versionId &&
        gap.assessment_id === followUp.assessmentId,
    );
    if (
      returned?.gap.clarification_replies?.some(
        (reply) =>
          followUp.interventionIndex !== undefined &&
          reply.request_key ===
            replyRequestKey(followUp.conditionId, followUp.interventionIndex),
      )
    )
      setSavedReplyGoal(followUp.goalId);
    setFollowUp(undefined);
    if (document.activeElement === document.body)
      mainRef.current?.focus({ preventScroll: true });
  }, [followUp, active, linked]);
  useEffect(() => {
    if (!retryFocus.current || loading || failed) return;
    retryFocus.current = false;
    if (document.activeElement === document.body)
      mainRef.current?.focus({ preventScroll: true });
  }, [loading, failed]);
  useEffect(() => {
    if (previousCount.current === undefined) return;
    mainRef.current
      ?.querySelectorAll<HTMLElement>(".home-action-card h3 button")
      [previousCount.current]?.focus();
    previousCount.current = undefined;
  }, [visible]);
  const requestGoals = [
    ...new Map(
      [
        ...(companyRecords?.goal_index.goals ?? []),
        ...linked.map((item) => item.goal),
      ].map((goal) => [goal.goal_id, goal]),
    ).values(),
  ];
  const agenda = homeAgenda(
    actions,
    personalMode ? currentRequests : [],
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
  const outstandingCount = agenda.entries.filter(
    (entry) =>
      entry.requests.length > 0 ||
      !entry.action ||
      entry.action.next ||
      entry.action.interventions.some(
        (i) =>
          !replies(
            entry.goal,
            entry.action?.gap,
            replyRequestKey(i.conditionId, i.interventionIndex),
          ).complete,
      ),
  ).length;
  const pendingGoalIds = new Set(
    pendingChoices.map(({ goal }) => goal.goal_id),
  );
  const uncertainGoals = otherLinked.filter(
    ({ goal, gap }) =>
      !currentGoalConditions(goal, gap, decisionAcknowledgements).length,
  );
  const otherGoalsRef = useRef<HTMLDetailsElement>(null);
  const showOtherGoals = () => {
    if (!otherGoalsRef.current) return;
    otherGoalsRef.current.open = true;
    otherGoalsRef.current.querySelector("summary")?.focus();
    otherGoalsRef.current.scrollIntoView({ block: "start" });
  };
  const companyCards = (
    <>
      {agenda.entries.length > 0 && (
        <section
          className="home-interventions"
          aria-label={
            personalMode
              ? "Ways to move your goals forward"
              : "Company assessments"
          }
        >
          {!personalMode && (
            <div className="home-section-heading">
              <h2>
                {personalMode
                  ? "Ways to move your goals forward"
                  : "Company assessments"}
              </h2>
              <span>
                {agenda.entries.length}{" "}
                {agenda.entries.length === 1 ? "goal" : "goals"}
                {personalMode && currentRequests.length > 0
                  ? ` · ${currentRequests.length} ${currentRequests.length === 1 ? "decision" : "decisions"}`
                  : ""}
                {partial ? " in the records loaded so far" : ""}
              </span>
            </div>
          )}
          <div className="home-action-grid">
            {agenda.entries.slice(0, visible).map((entry) => (
              <HomeGoalCard
                key={`${entry.goal.version_id}:${entry.action?.gap.assessment_id}`}
                entry={entry}
                overviewGap={
                  data?.core?.items.find(
                    (item) => item.goal.goal_id === entry.goal.goal_id,
                  )?.gap ??
                  companyRecords?.goal_gaps?.find(
                    (item) => item.goal_id === entry.goal.goal_id,
                  )?.gap
                }
                assessmentBeforeDecision={pendingGoalIds.has(
                  entry.goal.goal_id,
                )}
                supportedGoals={requestGoals.filter(
                  (goal) =>
                    goal.goal_id !== entry.goal.goal_id &&
                    recordedSupport.some(
                      (relation) =>
                        relation.child_goal_id === entry.goal.goal_id &&
                        relation.parent_goal_id === goal.goal_id,
                    ),
                )}
                onOpenDecision={onOpenDecision}
                onOpenGoal={onOpenGoal}
                onOpenSource={onOpenSource}
                onFollowUp={(conditionId, interventionIndex) => {
                  setSavedReplyGoal(undefined);
                  setFollowUp({
                    goalId: entry.goal.goal_id,
                    versionId: entry.goal.version_id,
                    assessmentId: entry.action!.gap.assessment_id!,
                    scope: entry.action!.scope,
                    conditionId,
                    interventionIndex,
                  });
                }}
              />
            ))}
          </div>
          {agenda.entries.length > visible && (
            <button
              className="home-more"
              onClick={() => {
                previousCount.current = visible;
                setVisible((count) => count + 6);
              }}
            >
              Show {Math.min(6, agenda.entries.length - visible)} more goals
            </button>
          )}
        </section>
      )}
    </>
  );
  return (
    <main
      className="goal-home founder-home"
      aria-label="Your relevant goals"
      ref={mainRef}
      tabIndex={-1}
    >
      <div className="goal-home-inner">
        <header className="home-focus-heading">
          <div>
            <p>
              {(personName ?? data?.core?.person_name)
                ? `For ${personName ?? data?.core?.person_name}`
                : "Your workspace"}
            </p>
            <h1>
              {(personalMode && actions.length) || currentRequests.length
                ? "Where you’re needed"
                : personalMode
                  ? "Your goals"
                  : "Where would you like to start?"}
            </h1>
          </div>
        </header>
        {personalMode && (
          <nav className="home-overview" aria-label="Attention overview">
            <strong>
              {outstandingCount === 0
                ? "No requests for you in this view"
                : `${outstandingCount} ${outstandingCount === 1 ? "goal needs" : "goals need"} your involvement`}
            </strong>
            {otherLinked.length > 0 && (
              <button onClick={showOtherGoals}>
                {otherLinked.length} other{" "}
                {otherLinked.length === 1 ? "goal" : "goals"}
                {uncertainGoals.length > 0
                  ? ` · ${uncertainGoals.length} ${uncertainGoals.length === 1 ? "needs" : "need"} a current assessment`
                  : ""}
              </button>
            )}
          </nav>
        )}
        {savedReplyGoal && (
          <p className="home-save-confirmation" role="status">
            Your answer is saved.{" "}
            <button onClick={() => onOpenGoal(savedReplyGoal)}>
              View answer
            </button>
          </p>
        )}
        {(waitingLoading ||
          waitingFailed ||
          (!personalMode && waiting.length > 0) ||
          agenda.unlinked.length > 0) && (
          <DecisionRequests
            items={personalMode ? agenda.unlinked : waiting}
            loading={waitingLoading}
            failed={waitingFailed}
            onRetry={onRetryWaiting}
            onOpen={onOpenDecision}
            goals={requestGoals}
            onOpenGoal={onOpenGoal}
          />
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
        ) : loading && !data ? (
          <p className="home-coverage" role="status">
            Reading your goal connections and saved next moves…
          </p>
        ) : !personalMode ? (
          <div className="home-no-actions">
            <h2>Get your bearings, then move forward</h2>
            <p>
              Your personal goal connections haven’t been established yet. You
              can still ask about the company, find a goal, or explore saved
              assessments.
            </p>
            {onAsk && (
              <button className="home-primary" onClick={onAsk}>
                Ask Fyralis
              </button>
            )}
            <button className="home-refresh" onClick={onBrowseCompany}>
              Find a company goal
            </button>
            <button
              className="home-refresh"
              disabled={loading}
              onClick={onRetry}
            >
              {loading
                ? "Checking saved updates…"
                : "Check personal connections"}
            </button>
          </div>
        ) : null}
        {!personalMode && (
          <section
            className="home-company-context"
            aria-label="Saved company assessments"
          >
            <h2>Saved company assessments</h2>
            <p className="brief-scope-note">
              Company records, shown without a personal priority ranking.
            </p>
            {companyLoading && !companyRecords && (
              <p role="status">Reading available assessments…</p>
            )}
            {(companyRecords?.goal_index.goals ?? [])
              .flatMap((goal) => {
                const gap = companyRecords?.goal_gaps?.find(
                  (entry) => entry.goal_id === goal.goal_id,
                )?.gap;
                return gap?.assessment_id &&
                  gap.goal_version_id === goal.version_id &&
                  gap.freshness !== "unavailable"
                  ? [{ goal, gap }]
                  : [];
              })
              .slice(0, 3)
              .map(({ goal, gap }) => (
                <button
                  className="home-saved-assessment"
                  key={goal.goal_id}
                  onClick={() => onOpenGoal(goal.goal_id)}
                >
                  <strong>{goalTitle(goal, gap)}</strong>
                  <span>
                    {savedGoalCondition(goal, gap, decisionAcknowledgements)}
                  </span>
                </button>
              ))}
            {companyRecords &&
              !companyLoading &&
              !companyFailed &&
              !companyRecords.goal_gaps?.some(
                (entry) =>
                  entry.gap.assessment_id &&
                  entry.gap.freshness !== "unavailable",
              ) && (
                <p>
                  No saved assessments are available in these loaded records.
                </p>
              )}
            <button className="home-refresh" onClick={onBrowseCompany}>
              Explore company goals →
            </button>
          </section>
        )}
        {personalMode && companyCards}
        {personalMode &&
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
        {companyContextOpen && companyFailed && (
          <p className="home-coverage home-coverage-error" role="alert">
            Company context couldn’t be refreshed.{" "}
            {onRetryCompany && (
              <button onClick={onRetryCompany}>Try again</button>
            )}
          </p>
        )}
        {companyContextOpen &&
          !personalMode &&
          partial &&
          companyLoading &&
          actions.length > 0 && (
            <p className="home-coverage" role="status">
              Showing the company goals loaded so far. Explore company goals to
              load more.
            </p>
          )}
        {otherLinked.length > 0 && (
          <details
            className="home-other-goals home-other-summary"
            open={
              otherLinked.some(({ gap }) => gap.freshness === "unavailable") &&
              actions.length === 0
            }
            ref={otherGoalsRef}
          >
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
                      {goalTitle(goal)} →
                    </button>
                  ) : null;
                })}
            </details>
          )}
        {active && followUp && (
          <GoalFollowUp
            key={`${active.goal.version_id}:${active.gap.assessment_id}`}
            goal={active.goal}
            gap={active.gap}
            personId={data?.person_id}
            onOpenSource={onOpenSource}
            request={followUp}
            onRefresh={onRetry}
            onClose={() => setFollowUp(undefined)}
            onOpenGoal={() => {
              setFollowUp(undefined);
              onOpenGoal(active.goal.goal_id);
            }}
          />
        )}
      </div>
    </main>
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

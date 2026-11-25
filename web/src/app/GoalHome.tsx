import { ProductIcon } from "./ProductIcon";
import { decisionTitle } from "./ExactDecisionReview";
import { CheckProgress, ForwardIcon } from "./GoalVisuals";
import { useEffect, useRef, useState } from "react";
import { fixtureInsights } from "../data/executiveFixture";
import type {
  CompanyProjection,
  ExecutiveInsight,
  GapRead,
  GoalSummary,
  GoalFocus,
  StateChange,
  WaitingItem,
} from "../model";
import "../design/goal-home.css";
import { useDialogFocus } from "./useDialogFocus";
import { goalTitle, goalAssessmentUpdate } from "./goalPresentation";
import { useGoalReplyReader } from "./GoalDrafts";
import {
  goalDecisions,
  goalStructure,
  savedGoalCondition,
  currentGoalConditions,
} from "./goalStructure";

import { GoalImpactLinks } from "./GoalImpactLinks";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";

interface GoalHomeProps {
  reviewSuspended?: boolean;
  company?: CompanyProjection;
  lastOpened?: Pick<GoalFocus, "goal" | "gap">;
  loading: boolean;
  failed: boolean;
  waiting: WaitingItem[];
  waitingLoading?: boolean;
  waitingFailed?: boolean;
  onRetryWaiting?: () => void;
  preview: boolean;
  decisionAcknowledgements?: DecisionAcknowledgement[];
  onSearch?: (query: string, pinned: boolean) => void;
  appliedSearch?: string;
  assessmentsLoading?: boolean;
  unloadedAssessmentGoalIds?: ReadonlySet<string>;
  onLoadMore?: () => void;
  loadingMore?: boolean;
  onCreateGoal?: () => void;
  onRetry: () => void;
  onOpenGoal: (goalId: string) => void;
  onOpenDecision: (decisionId: string) => void;
  onOpenEvidence: (evidenceId: string) => void;
  onAsk: (question: string, goalId?: string) => void;
}

const conditionCopy: Record<string, string> = {
  healthy: "On course",
  moving: "Moving",
  at_risk: "Needs a closer look",
  blocked: "Blocked",
  inferred: "Proposed",
  achieved: "Achieved",
  unknown: "Progress unknown",
};

const insightCopy: Record<ExecutiveInsight["kind"], string> = {
  constraint: "Constraint to resolve",
  assumption: "Assumption to examine",
  opportunity: "Possible opportunity",
};

const dateLabel = (value: string) =>
  new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));

function goalCondition(goal: GoalSummary) {
  return goal.presentation_condition ?? "unknown";
}

function gapStatusLabel(freshness: GapRead["freshness"]) {
  if (freshness === "current") return "Saved assessment";
  if (freshness === "stale") return "Earlier assessment";
  return "Assessment date uncertain";
}

export function GoalHome({
  reviewSuspended = false,
  company,
  lastOpened,
  loading,
  failed,
  waiting,
  waitingLoading = false,
  waitingFailed = false,
  onRetryWaiting,
  preview,
  decisionAcknowledgements = [],
  onRetry,
  onSearch,
  appliedSearch,
  assessmentsLoading = false,
  unloadedAssessmentGoalIds,
  onLoadMore,
  loadingMore = false,
  onCreateGoal,
  onOpenGoal,
  onOpenDecision,
  onOpenEvidence,
  onAsk,
}: GoalHomeProps) {
  const replies = useGoalReplyReader();
  const searchKey = "search";
  const filterKey = "filter";
  const savedParams = new URLSearchParams(window.location.search);
  const searchRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(savedParams.get(searchKey) ?? "");
  const [filter, setFilter] = useState<
    | "grouped"
    | "all"
    | "assessed"
    | "pinned"
    | "decisions"
    | "blocked"
    | "verification"
  >(
    [
      "grouped",
      "all",
      "assessed",
      "pinned",
      "decisions",
      "blocked",
      "verification",
    ].includes(savedParams.get(filterKey) ?? "")
      ? (savedParams.get(filterKey) as
          | "grouped"
          | "all"
          | "assessed"
          | "pinned"
          | "decisions"
          | "blocked"
          | "verification")
      : "all",
  );
  useEffect(() => {
    const timer = setTimeout(() => onSearch?.(query, filter === "pinned"), 250);
    return () => clearTimeout(timer);
  }, [query, filter, onSearch]);
  const searching = Boolean(
    onSearch &&
    (loading ||
      (appliedSearch !== undefined && query.trim() !== appliedSearch.trim())),
  );
  const rememberBrowse = (nextQuery: string, nextFilter: string) => {
    const url = new URL(window.location.href);
    if (nextQuery) url.searchParams.set(searchKey, nextQuery);
    else url.searchParams.delete(searchKey);
    if (nextFilter !== "all") url.searchParams.set(filterKey, nextFilter);
    else url.searchParams.delete(filterKey);
    window.history.replaceState({}, "", url);
  };
  useEffect(() => {
    const restore = () => {
      const params = new URLSearchParams(window.location.search);
      setQuery(params.get(searchKey) ?? "");
      const saved = params.get(filterKey);
      setFilter(
        saved === "grouped" ||
          saved === "all" ||
          saved === "assessed" ||
          saved === "pinned" ||
          saved === "decisions" ||
          saved === "blocked" ||
          saved === "verification"
          ? saved
          : "all",
      );
    };
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, [searchKey, filterKey]);
  const dialogRef = useRef<HTMLElement>(null);
  const [visibleCount, setVisibleCount] = useState(8);
  const [continued, setContinued] = useState(false);
  const [expandedGoalIds, setExpandedGoalIds] = useState<Set<string>>(
    () => new Set(),
  );
  const [selectedInsightId, setSelectedInsightId] = useState<string>();
  const [selectedChangeId, setSelectedChangeId] = useState<string>();
  const insights = preview ? fixtureInsights : [];
  const changes = company?.state_changes ?? [];
  const recentChanges = [...changes].sort((a, b) =>
    b.occurred_at.localeCompare(a.occurred_at),
  );
  const selectedInsight = insights.find(
    (item) => item.insight_id === selectedInsightId,
  );
  const selectedChange = changes.find(
    (item) => item.change_id === selectedChangeId,
  );
  const goals = company?.goal_index.goals ?? [];
  const partial = Boolean(company?.goal_index.next_cursor);
  const showLastOpened =
    !failed &&
    partial &&
    lastOpened &&
    !goals.some((goal) => goal.goal_id === lastOpened.goal.goal_id) &&
    !query.trim() &&
    filter !== "pinned" &&
    filter !== "decisions" &&
    filter !== "blocked" &&
    filter !== "verification" &&
    (filter !== "assessed" ||
      (lastOpened.gap.assessment_id &&
        lastOpened.gap.goal_version_id === lastOpened.goal.version_id));
  const normalizedQuery = query.trim().toLocaleLowerCase();
  const constrained =
    Boolean(normalizedQuery) || !["all", "grouped"].includes(filter);
  const structure = goalStructure(goals, company?.graph);
  const childGoalIds = structure.childIds;
  const gaps = new Map(
    company?.goal_gaps?.map((item) => [item.goal_id, item.gap]) ?? [],
  );
  const blockedCount = goals.filter((goal) =>
    currentGoalConditions(
      goal,
      gaps.get(goal.goal_id),
      decisionAcknowledgements,
    ).some((check) => check.status === "blocked"),
  ).length;
  const verificationCount = goals.filter((goal) =>
    currentGoalConditions(
      goal,
      gaps.get(goal.goal_id),
      decisionAcknowledgements,
    ).some((check) => check.status === "unknown"),
  ).length;
  const checkedGoalCount = goals.filter(
    (goal) =>
      currentGoalConditions(
        goal,
        gaps.get(goal.goal_id),
        decisionAcknowledgements,
      ).length > 0,
  ).length;
  const pinnedIds = new Set(
    company?.attention
      .filter((item) => item.source === "pinned")
      .map((item) => item.goal_id),
  );
  const decisionsFor = (id: string) =>
    goalDecisions(id, goals, company?.graph, waiting);
  const matchingGoals = goals.filter((goal) => {
    const gap = gaps.get(goal.goal_id);
    return (
      `${goalTitle(goal, gap)} ${goal.desired_state}`
        .toLocaleLowerCase()
        .includes(normalizedQuery) &&
      (filter !== "assessed" ||
        (gap?.assessment_id && gap.goal_version_id === goal.version_id)) &&
      (filter !== "pinned" || pinnedIds.has(goal.goal_id)) &&
      (filter !== "decisions" || decisionsFor(goal.goal_id).length > 0) &&
      (filter !== "blocked" ||
        currentGoalConditions(goal, gap, decisionAcknowledgements).some(
          (check) => check.status === "blocked",
        )) &&
      (filter !== "verification" ||
        currentGoalConditions(goal, gap, decisionAcknowledgements).some(
          (check) => check.status === "unknown",
        )) &&
      (filter !== "grouped" ||
        normalizedQuery ||
        !childGoalIds.has(goal.goal_id))
    );
  });
  const continuationUnavailable =
    matchingGoals.length <= visibleCount &&
    (!partial || !onLoadMore || loadingMore || searching || assessmentsLoading);
  const goalActivity = new Map<string, StateChange[]>();
  for (const change of recentChanges) {
    for (const { goal_id: goalId } of change.goal_impacts)
      goalActivity.set(goalId, [...(goalActivity.get(goalId) ?? []), change]);
  }

  useDialogFocus(
    dialogRef,
    !reviewSuspended && Boolean(selectedInsight || selectedChange),
    () => {
      setSelectedInsightId(undefined);
      setSelectedChangeId(undefined);
    },
  );

  return (
    <main className="goal-home goal-catalog" aria-label="Your company goals">
      <div className="goal-home-inner">
        <header className="goal-overview-heading">
          <div>
            <h1>Company goals</h1>
            <p role={assessmentsLoading || searching ? "status" : undefined}>
              {assessmentsLoading
                ? "Reading saved progress… You can open a goal now."
                : query.trim() && searching
                  ? "Searching company goals…"
                  : partial
                    ? loading
                      ? "Checking for updates · your current view stays available."
                      : "More company goals available"
                    : loading && company
                      ? "Checking for updates · your current view stays available."
                      : ""}
            </p>
          </div>
          <div className="goal-overview-tools">
            {onCreateGoal && (
              <button className="goal-add-action" onClick={onCreateGoal}>
                Add goal
              </button>
            )}
            {preview && (
              <span className="home-preview-label">Illustrative preview</span>
            )}
          </div>
        </header>

        <div className="goal-search-row">
          <input
            className="goal-card-search"
            ref={searchRef}
            aria-label="Search Goals"
            placeholder="Find a goal…"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              rememberBrowse(event.target.value, filter);
              setVisibleCount(8);
              setContinued(false);
            }}
          />
          {query && (
            <button
              onClick={() => {
                setQuery("");
                rememberBrowse("", filter);
                setVisibleCount(8);
                setContinued(false);
                searchRef.current?.focus();
              }}
            >
              Clear search
            </button>
          )}
        </div>

        <div className="goal-browse-bar">
          <div
            className="goal-filters"
            role="group"
            aria-label="Filter company goals"
          >
            {(
              [
                ["all", "All goals"],
                ["grouped", "Grouped"],
                ["decisions", "Needs your decision"],
                ["blocked", "Blocked"],
                ["verification", "Needs verification"],
                ["assessed", "With an assessment"],
                ["pinned", "Pinned"],
              ] as const
            )
              .filter(
                ([value]) =>
                  ["all", "pinned"].includes(value) ||
                  (value === "grouped" && structure.relations.length > 0),
              )
              .map(([value, label]) => (
                <button
                  key={value}
                  aria-label={label}
                  aria-pressed={filter === value}
                  onClick={() => {
                    setFilter(value);
                    rememberBrowse(query, value);
                    setVisibleCount(8);
                    setContinued(false);
                  }}
                >
                  {label}
                  {(value === "blocked" || value === "verification") && (
                    <span className="goal-filter-count" aria-hidden="true">
                      {value === "blocked" ? blockedCount : verificationCount}
                    </span>
                  )}
                </button>
              ))}
            <details className="goal-filter-options">
              <summary>More filters</summary>{" "}
              {(
                [
                  ["all", "All goals"],
                  ["grouped", "Grouped"],
                  ["decisions", "Needs your decision"],
                  ["blocked", "Blocked"],
                  ["verification", "Needs verification"],
                  ["assessed", "With an assessment"],
                  ["pinned", "Pinned"],
                ] as const
              )
                .filter(
                  ([value]) =>
                    !["all", "pinned"].includes(value) &&
                    (value !== "grouped" || !structure.relations.length),
                )
                .map(([value, label]) => (
                  <button
                    key={value}
                    aria-label={label}
                    aria-pressed={filter === value}
                    onClick={() => {
                      setFilter(value);
                      rememberBrowse(query, value);
                      setVisibleCount(8);
                      setContinued(false);
                    }}
                  >
                    {label}
                    {(value === "blocked" || value === "verification") && (
                      <span className="goal-filter-count" aria-hidden="true">
                        {value === "blocked" ? blockedCount : verificationCount}
                      </span>
                    )}
                  </button>
                ))}
            </details>{" "}
          </div>
          {!["all", "pinned"].includes(filter) && (
            <span className="goal-active-filter">
              Showing:{" "}
              {
                {
                  grouped: "Grouped",
                  decisions: "Needs your decision",
                  blocked: "Blocked",
                  verification: "Needs verification",
                  assessed: "With an assessment",
                }[
                  filter as
                    | "grouped"
                    | "decisions"
                    | "blocked"
                    | "verification"
                    | "assessed"
                ]
              }
            </span>
          )}
        </div>
        {partial && filter !== "all" && filter !== "pinned" && (
          <p className="goal-grouping-note">
            Filters apply to the goals loaded so far.
          </p>
        )}
        {filter === "grouped" &&
          !normalizedQuery &&
          structure.relations.length > 0 && (
            <p className="goal-grouping-note">
              Supporting goals are grouped under the goals they support.
            </p>
          )}
        {(filter === "blocked" || filter === "verification") && (
          <p className="goal-grouping-note" role="status">
            {filter === "blocked"
              ? "Goals with a blocker in their current saved assessment."
              : "Goals with missing confirmation in their current saved assessment. This does not mean the work is blocked."}{" "}
          </p>
        )}
        {filter === "decisions" && (
          <p
            className="goal-grouping-note"
            role={waitingFailed ? "alert" : "status"}
          >
            {waitingFailed
              ? "Decision requests couldn’t be loaded."
              : waitingLoading
                ? "Checking recorded decision requests…"
                : "Goals linked to a recorded request for your decision, including supporting work."}
            {waitingFailed && onRetryWaiting && (
              <button onClick={onRetryWaiting}>Try again</button>
            )}
          </p>
        )}

        {showLastOpened && (
          <div className="home-message">
            <span>Last opened · </span>
            <button onClick={() => onOpenGoal(lastOpened.goal.goal_id)}>
              {goalTitle(lastOpened.goal, lastOpened.gap)} <ProductIcon name="forward" size={16} />
            </button>
            <p>More company goals are available below.</p>
          </div>
        )}
        {loading && !company && (
          <div className="home-message">Reading your Goals…</div>
        )}
        {failed && (
          <div className="home-message home-message-error">
            Your Goals could not be loaded.{" "}
            <button onClick={onRetry}>Retry</button>
          </div>
        )}

        {company &&
          (goals.length ? (
            <section
              className="goal-card-field goal-directory goal-scan-list"
              aria-label="Company goal list"
            >
              {matchingGoals.slice(0, visibleCount).map((goal) => {
                const condition = goalCondition(goal);
                const savedGap = gaps.get(goal.goal_id);
                const gap =
                  savedGap?.goal_version_id === goal.version_id
                    ? savedGap
                    : undefined;
                const decisions = decisionsFor(goal.goal_id);
                const recordedChoices = decisionsAfterAssessment(
                  decisionAcknowledgements,
                  goal,
                  gap,
                );
                const beforeDecision = recordedChoices.length > 0;
                const children = structure.children.get(goal.goal_id) ?? [];
                const blockedChildren = [
                  ...structure.descendants(goal.goal_id),
                ].filter((id) => {
                  const child = goals.find((item) => item.goal_id === id);
                  return (
                    child &&
                    savedGoalCondition(
                      child,
                      gaps.get(id),
                      decisionAcknowledgements,
                    ) === "Blocked"
                  );
                }).length;
                const activity = goalActivity.get(goal.goal_id)?.[0];
                const insight = insights.find(
                  (item) => item.related_goal_ids[0] === goal.goal_id,
                );
                const assessmentPending =
                  assessmentsLoading || unloadedAssessmentGoalIds?.has(goal.goal_id);
                const summary =
                  (gap?.assessment_id &&
                  gap?.goal_version_id === goal.version_id
                    ? (gap?.brief?.position ?? gap?.text)
                    : null) ??
                  (gap?.freshness === "unavailable"
                    ? "A current assessment is unavailable. Open this goal to review its records or assess the latest evidence."
                    : assessmentPending
                      ? "Reading saved progress… You can open this goal now."
                      : "No progress assessment saved yet.");
                const sourceId =
                  gap?.answer?.segments.flatMap(
                    (segment) => segment.citations,
                  )[0]?.evidence_id ?? goal.source_evidence_ids?.[0];
                return (
                  <article
                    className="goal-overview-card"
                    key={goal.goal_id}
                    aria-label={goalTitle(goal, gap)}
                  >
                    <div className="goal-card-focus">
                      <span className="goal-card-meta">
                        {goal.standing !== "declared" && <span>Proposed</span>}
                        <span
                          id={`catalog-status-${encodeURIComponent(goal.goal_id)}`}
                          className={
                            assessmentPending
                              ? "sr-only"
                              : `goal-card-condition condition-${preview ? condition : savedGoalCondition(goal, gap, decisionAcknowledgements) === "Blocked" ? "blocked" : "unknown"}`
                          }
                        >
                          <i aria-hidden="true" />
                          {assessmentPending
                            ? "Reading progress…"
                            : beforeDecision
                              ? "Decision recorded"
                              : preview
                                ? (conditionCopy[condition] ?? condition)
                                : savedGoalCondition(
                                    goal,
                                    gap,
                                    decisionAcknowledgements,
                                  )}
                        </span>
                      </span>
                      <h2>{goalTitle(goal, gap)}</h2>
                      {structure.relations
                        .filter((link) => link.child_goal_id === goal.goal_id)
                        .map((link) => {
                          const parent = goals.find(
                            (item) => item.goal_id === link.parent_goal_id,
                          );
                          return parent ? (
                            <span
                              className="goal-card-parent"
                              key={link.relation_id}
                            >
                              {link.relation_type === "required_for"
                                ? "Required for"
                                : "Contributes to"}{" "}
                              {goalTitle(parent)}
                            </span>
                          ) : null;
                        })}
                      {replies(goal, gap).answered > 0 && (
                        <span className="goal-reply-receipt">
                          Your reply is saved · progress still needs assessment
                        </span>
                      )}
                      {gap?.assessment_id && (
                        <CheckProgress
                          id={`catalog-checks-${encodeURIComponent(goal.goal_id)}`}
                          conditions={gap.conditions}
                          historical={
                            goal.status !== "active" ||
                            beforeDecision ||
                            gap.freshness !== "current" ||
                            Boolean(goalAssessmentUpdate(goal, gap))
                          }
                        />
                      )}
                      <button
                        className="goal-open-label"
                        aria-label={`Open goal: ${goalTitle(goal, gap)}`}
                        aria-describedby={`catalog-status-${encodeURIComponent(goal.goal_id)}${gap?.assessment_id && gap.conditions.length ? ` catalog-checks-${encodeURIComponent(goal.goal_id)}` : ""}`}
                        onClick={() => onOpenGoal(goal.goal_id)}
                      >
                        Open goal <ForwardIcon />
                      </button>
                    </div>
                    {(children.length > 0 ||
                      decisions.length > 0 ||
                      sourceId ||
                      activity ||
                      insight ||
                      summary) && (
                      <details
                        className="goal-directory-context"
                        open={expandedGoalIds.has(goal.goal_id)}
                        onToggle={(event) => {
                          const open = event.currentTarget.open;
                          setExpandedGoalIds((previous) => {
                            if (previous.has(goal.goal_id) === open)
                              return previous;
                            const next = new Set(previous);
                            if (open) next.add(goal.goal_id);
                            else next.delete(goal.goal_id);
                            return next;
                          });
                        }}
                      >
                        <summary>
                          Preview
                          <ForwardIcon down />
                        </summary>
                        <span className="goal-card-assessment">
                          {beforeDecision ? (
                            <span>
                              {recordedChoices
                                .map((choice) => choice.choice)
                                .join(" · ")}{" "}
                              The overview needs updating; earlier checks remain
                              available in the goal.
                            </span>
                          ) : (
                            <>
                              <span>{summary}</span>
                            </>
                          )}
                        </span>

                        {children.length > 0 && (
                          <details className="goal-card-children">
                            <summary>
                              {children.length} direct supporting{" "}
                              {children.length === 1 ? "goal" : "goals"}
                              {blockedChildren > 0 &&
                                ` · ${blockedChildren} blocked in supporting work`}
                            </summary>
                            {children.map((id) => {
                              const child = goals.find(
                                (item) => item.goal_id === id,
                              )!;
                              return (
                                <button key={id} onClick={() => onOpenGoal(id)}>
                                  <span>{goalTitle(child, gaps.get(id))}</span>
                                  <small>
                                    {decisionsAfterAssessment(
                                      decisionAcknowledgements,
                                      child,
                                      gaps.get(id),
                                    ).length
                                      ? "Decision recorded · overview needs updating"
                                      : savedGoalCondition(
                                          child,
                                          gaps.get(id),
                                          decisionAcknowledgements,
                                        )}
                                  </small>
                                </button>
                              );
                            })}
                          </details>
                        )}
                        {decisions.slice(0, 2).map((item) => (
                          <button
                            className="goal-card-decision"
                            key={item.item_id}
                            onClick={() => onOpenDecision(item.item_id)}
                          >
                            <span
                              className="goal-card-decision-dot"
                              aria-hidden="true"
                            />
                            <span>
                              {item.blocking_goal_ids.includes(goal.goal_id)
                                ? "Your decision"
                                : "Decision on supporting work"}{" "}
                              · {decisionTitle(item.title)}
                            </span>
                            <span aria-hidden="true">→</span>
                          </button>
                        ))}
                        {decisions.length > 2 && (
                          <button
                            className="goal-card-decision"
                            onClick={() => onOpenGoal(goal.goal_id)}
                          >
                            View all {decisions.length} requests for this goal <ProductIcon name="forward" size={16} />
                          </button>
                        )}
                        {(sourceId || activity || insight) && (
                          <div className="goal-card-context">
                            {sourceId && (
                              <button onClick={() => onOpenEvidence(sourceId)}>
                                Read source <ProductIcon name="external" size={16} />
                              </button>
                            )}
                            {activity && (
                              <button
                                onClick={() =>
                                  setSelectedChangeId(activity.change_id)
                                }
                              >
                                Recorded change <ProductIcon name="external" size={16} />
                              </button>
                            )}
                            {insight && (
                              <button
                                onClick={() =>
                                  setSelectedInsightId(insight.insight_id)
                                }
                              >
                                Connected finding <ProductIcon name="external" size={16} />
                              </button>
                            )}
                          </div>
                        )}
                      </details>
                    )}
                  </article>
                );
              })}
            </section>
          ) : !constrained && !searching ? (
            <div className="home-message">
              No Goals are visible yet. Add or authorize a Goal to begin.
            </div>
          ) : null)}
        {company &&
          !searching &&
          !failed &&
          (goals.length > 0 || constrained) &&
          matchingGoals.length === 0 &&
          !(filter === "decisions" && (waitingLoading || waitingFailed)) && (
            <div className="goal-search-empty" role="status">
              <h2>
                {partial
                  ? "No matches in the goals loaded so far"
                  : query
                    ? `No goals match “${query.trim()}”`
                    : filter === "pinned"
                      ? "No pinned goals yet"
                      : filter === "decisions"
                        ? "No matching decision requests"
                        : filter === "blocked"
                          ? "No confirmed blockers in these assessments"
                          : filter === "verification"
                            ? "No verification checks in these assessments"
                            : "No saved assessments in this view"}
              </h2>
              <p>
                {partial
                  ? loading
                    ? "Checking the saved results…"
                    : "More records are available. Load more below; filters apply to loaded results."
                  : query
                    ? "Try another search or show all company goals."
                    : filter === "pinned"
                      ? "Pin a goal from its details to find it here."
                      : filter === "decisions"
                        ? "No recorded request is linked to these goals. All recorded requests remain available in Home’s Decisions filter."
                        : filter === "blocked" || filter === "verification"
                          ? "This only covers current saved assessments. Unassessed goals and earlier assessments may still need attention."
                          : "Try another search or show all company goals."}
              </p>
              <button
                onClick={() => {
                  setQuery("");
                  setFilter("all");
                  rememberBrowse("", "all");
                  searchRef.current?.focus();
                }}
              >
                Show all goals
              </button>
            </div>
          )}
        {company && (matchingGoals.length > 0 || (partial && onLoadMore)) && (
          <div className="goal-card-browse">
            {matchingGoals.length > 0 && (
              <span aria-live="polite">
                {Math.min(visibleCount, matchingGoals.length)} of{" "}
                {matchingGoals.length}{" "}
                {filter === "grouped" && !query
                  ? `goal groups · ${goals.length} total goals`
                  : `${query ? "matching" : "recorded"} goals`}
                {partial ? " loaded so far" : ""}
              </span>
            )}
            {(matchingGoals.length > visibleCount ||
              (partial && onLoadMore) ||
              continued) && (
              <button
                aria-disabled={continuationUnavailable}
                onClick={() => {
                  if (continuationUnavailable) return;
                  setContinued(true);
                  if (matchingGoals.length > visibleCount)
                    setVisibleCount((value) => value + 8);
                  else onLoadMore?.();
                }}
              >
                {matchingGoals.length <= visibleCount && !partial
                  ? "All results shown"
                  : loadingMore
                    ? "Loading more goals…"
                    : "Show more goals"}
              </button>
            )}
          </div>
        )}
        {company && goals.length > 0 && (
          <details className="goal-catalog-basis">
            <summary>About these goals</summary>
            <p>
              Shown in company record order. Current saved checks are available
              for {checkedGoalCount} of {goals.length} loaded goals.
              {checkedGoalCount < goals.length || partial
                ? " Other goals may still need attention."
                : ""}
            </p>
          </details>
        )}
      </div>

      {!reviewSuspended && (selectedInsight || selectedChange) && (
        <div className="home-dialog-backdrop" role="presentation">
          <section
            className="home-investigation"
            ref={dialogRef}
            tabIndex={-1}
            role="dialog"
            aria-modal="true"
            aria-label={
              selectedInsight ? "Connected finding" : "Recorded State update"
            }
          >
            <div className="home-investigation-head">
              <span className="home-section-kicker">
                {selectedInsight
                  ? "Illustrative connected finding"
                  : "Recorded State update"}
              </span>
              <button
                onClick={() => {
                  setSelectedInsightId(undefined);
                  setSelectedChangeId(undefined);
                }}
                aria-label="Close investigation"
              >
                <ProductIcon name="close" size={18} />
              </button>
            </div>
            {selectedInsight ? (
              <InsightDetail
                insight={selectedInsight}
                goalNames={
                  new Map(
                    goals.map((goal) => [goal.goal_id, goal.desired_state]),
                  )
                }
                onOpenGoal={(goalId) => {
                  setSelectedInsightId(undefined);
                  onOpenGoal(goalId);
                }}
                onOpenEvidence={(id) => {
                  onOpenEvidence(id);
                }}
                onAsk={() => {
                  setSelectedInsightId(undefined);
                  onAsk(
                    selectedInsight.suggested_question,
                    selectedInsight.related_goal_ids[0],
                  );
                }}
              />
            ) : selectedChange ? (
              <ChangeDetail
                change={selectedChange}
                onOpenGoal={(goalId) => {
                  setSelectedChangeId(undefined);
                  onOpenGoal(goalId);
                }}
                onOpenEvidence={(id) => {
                  onOpenEvidence(id);
                }}
              />
            ) : null}
          </section>
        </div>
      )}
    </main>
  );
}

function InsightDetail({
  insight,
  goalNames,
  onOpenGoal,
  onOpenEvidence,
  onAsk,
}: {
  insight: ExecutiveInsight;
  goalNames: Map<string, string>;
  onOpenGoal: (goalId: string) => void;
  onOpenEvidence: (evidenceId: string) => void;
  onAsk: () => void;
}) {
  return (
    <div className="home-investigation-body">
      <span className="home-insight-type">{insightCopy[insight.kind]}</span>
      <h2>{insight.headline}</h2>
      <p className="home-investigation-lead">{insight.finding}</p>
      <section className="home-investigation-section">
        <span className="home-section-kicker">
          How this view formed over time
        </span>
        <ol className="home-insight-timeline">
          {insight.timeline.map((event) => (
            <li key={`${event.at}:${event.event}`}>
              <time>{dateLabel(event.at)}</time>
              <p>{event.event}</p>
              {event.evidence_ids[0] && (
                <button onClick={() => onOpenEvidence(event.evidence_ids[0])}>
                  Read source <ProductIcon name="external" size={16} />
                </button>
              )}
            </li>
          ))}
        </ol>
      </section>
      <div className="home-investigation-grid">
        <section>
          <span className="home-section-kicker">Why it matters</span>
          <p>{insight.why_it_matters}</p>
        </section>
        <section>
          <span className="home-section-kicker">Why we are cautious</span>
          <p>{insight.counterpoint}</p>
        </section>
      </div>
      <section className="home-investigation-section">
        <span className="home-section-kicker">What would help settle this</span>
        <p>{insight.open_question}</p>
      </section>
      <div className="home-investigation-grid home-test-grid">
        <section>
          <span className="home-section-kicker">Possible test</span>
          <p>{insight.test_to_run}</p>
        </section>
        <section>
          <span className="home-section-kicker">
            What would change our mind
          </span>
          <p>{insight.what_would_change_view}</p>
        </section>
      </div>
      <section className="home-investigation-section">
        <span className="home-section-kicker">
          Original records behind this view
        </span>
        <div className="home-evidence-buttons">
          {insight.evidence_ids.map((id, index) => (
            <button key={id} onClick={() => onOpenEvidence(id)}>
              <span>Source {index + 1}</span>
              <strong>{id.replaceAll("-", " ")}</strong>
              <em>Read original ↗</em>
            </button>
          ))}
        </div>
      </section>
      <div className="home-investigation-actions">
        <button className="home-primary" onClick={onAsk}>
          Challenge this with Fyralis <ProductIcon name="external" size={16} />
        </button>
        {insight.related_goal_ids[0] &&
          goalNames.has(insight.related_goal_ids[0]) && (
            <button onClick={() => onOpenGoal(insight.related_goal_ids[0])}>
              Open related Goal
            </button>
          )}
      </div>
    </div>
  );
}

function ChangeDetail({
  change,
  onOpenGoal,
  onOpenEvidence,
}: {
  change: StateChange;
  onOpenGoal: (goalId: string) => void;
  onOpenEvidence: (evidenceId: string) => void;
}) {
  return (
    <div className="home-investigation-body">
      <span className="home-insight-type">
        {change.object_name} · {dateLabel(change.occurred_at)}
      </span>
      <h2>
        {change.previous_statement
          ? "Recorded understanding changed"
          : "New understanding was recorded"}
      </h2>
      <div className="home-investigation-grid">
        <section>
          <span className="home-section-kicker">Previous visible account</span>
          <p>
            {change.previous_statement ??
              "No earlier statement is available in this view."}
          </p>
        </section>
        <section>
          <span className="home-section-kicker">Current recorded account</span>
          <p>{change.current_statement}</p>
        </section>
      </div>
      <GoalImpactLinks
        impacts={change.goal_impacts}
        onOpenGoal={onOpenGoal}
        onOpenEvidence={onOpenEvidence}
      />
      <section className="home-investigation-section">
        <span className="home-section-kicker">Supporting Evidence</span>
        <div className="home-evidence-buttons">
          {change.evidence_ids.map((id, index) => (
            <button key={id} onClick={() => onOpenEvidence(id)}>
              <span>Source {index + 1}</span>
              <strong>{id.replaceAll("-", " ")}</strong>
              <em>Read original ↗</em>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}

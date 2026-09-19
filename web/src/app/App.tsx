import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type {
  GoalCondition,
  GoalNodeModel,
  GoalSummary,
  GraphRelation,
} from "../model";
import { useUI } from "../state/ui";
import { ApiError } from "../api/client";
import {
  useCommitDecision,
  useAsk,
  useCompany,
  useDecision,
  useDelegations,
  useFocus,
  useLogin,
  useLogout,
  useMarkNotificationRead,
  useOutcomes,
  useProductEvents,
  useScenarios,
  useSession,
  useTransitionDelegation,
  useTransitionScenario,
  useWaiting,
} from "./useProductData";

const conditionFor = (
  goal: GoalSummary,
  _reviewIds: Set<string>,
): GoalCondition =>
  goal.presentation_condition ??
  (goal.standing === "inferred"
    ? "inferred"
    : goal.status === "closed" && goal.close_reason === "achieved"
      ? "achieved"
      : "unknown");

function layout(
  goals: GoalSummary[],
  relations: GraphRelation[],
  reviewIds: Set<string>,
): GoalNodeModel[] {
  const ids = new Set(goals.map((goal) => goal.goal_id));
  const children = new Set(
    relations
      .filter((r) => ids.has(r.parent_goal_id) && ids.has(r.child_goal_id))
      .map((r) => r.child_goal_id),
  );
  const roots = goals.filter((goal) => !children.has(goal.goal_id));
  const level = new Map(roots.map((goal) => [goal.goal_id, 0]));
  for (let pass = 0; pass < goals.length; pass += 1)
    for (const relation of relations)
      if (level.has(relation.parent_goal_id))
        level.set(
          relation.child_goal_id,
          Math.min(2, (level.get(relation.parent_goal_id) ?? 0) + 1),
        );
  const rows = [0, 1, 2].map((rank) =>
    goals.filter((goal) => (level.get(goal.goal_id) ?? 2) === rank),
  );
  return rows.flatMap((row, rank) =>
    row.map((goal, index) => ({
      goal,
      condition: conditionFor(goal, reviewIds),
      level: rank === 0 ? "company" : rank === 1 ? "strategic" : "frontier",
      summary: reviewIds.has(goal.goal_id)
        ? "Current Gap needs attention"
        : "Moving through the current route",
      x: ((index + 1) / (row.length + 1)) * 100,
      y: [20, 48, 76][rank],
    })),
  );
}

function focusedGoalIds(selectedGoalId: string, relations: GraphRelation[]) {
  const visible = new Set([selectedGoalId]);
  for (let pass = 0; pass < relations.length; pass += 1) {
    for (const relation of relations) {
      if (visible.has(relation.child_goal_id))
        visible.add(relation.parent_goal_id);
    }
  }
  for (const relation of relations) {
    if (relation.parent_goal_id === selectedGoalId)
      visible.add(relation.child_goal_id);
  }
  return visible;
}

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
  return <ProductApp />;
}

function ProductApp() {
  const queryClient = useQueryClient();
  useProductEvents();
  const company = useCompany();
  const waiting = useWaiting();
  const ui = useUI();
  const focus = useFocus(ui.selectedGoalId);
  const outcomes = useOutcomes(ui.selectedGoalId);
  const decision = useDecision(ui.selectedDecisionId);
  const commitDecision = useCommitDecision();
  const scenarios = useScenarios();
  const transitionScenario = useTransitionScenario();
  const delegations = useDelegations();
  const transitionDelegation = useTransitionDelegation();
  const ask = useAsk();
  const markNotificationRead = useMarkNotificationRead();
  const logout = useLogout();
  const [question, setQuestion] = useState("");
  const sessionExpired = [
    company.error,
    waiting.error,
    focus.error,
    outcomes.error,
    decision.error,
    scenarios.error,
    delegations.error,
    ask.error,
    commitDecision.error,
    transitionScenario.error,
    transitionDelegation.error,
    markNotificationRead.error,
    logout.error,
  ].some((error) => error instanceof ApiError && error.status === 401);
  useEffect(() => {
    if (sessionExpired)
      void queryClient.resetQueries({ queryKey: ["session"], exact: true });
  }, [queryClient, sessionExpired]);
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        ui.setAskOpen(true);
      } else if (event.key === "Escape") {
        if (ui.askOpen) ui.setAskOpen(false);
        else if (ui.selectedDecisionId) ui.openDecision(undefined);
        else if (ui.utility) ui.setUtility(undefined);
        else if (ui.inspectorOpen) ui.selectGoal(undefined);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [ui]);
  const goals = company.data?.goal_index.goals ?? [];
  const reviewIds = useMemo(
    () =>
      new Set(
        company.data?.review_queue.items.map((item) => item.goal.goal_id) ?? [],
      ),
    [company.data],
  );
  const relations = ui.selectedGoalId
    ? (focus.data?.graph.relations ?? company.data?.graph.relations ?? [])
    : (company.data?.graph.relations ?? []);
  const visibleGoals = useMemo(() => {
    if (!ui.selectedGoalId) return goals;
    const visible = focusedGoalIds(ui.selectedGoalId, relations);
    return goals.filter((goal) => visible.has(goal.goal_id));
  }, [goals, relations, ui.selectedGoalId]);
  const nodes = useMemo(
    () => layout(visibleGoals, relations, reviewIds),
    [visibleGoals, relations, reviewIds],
  );
  const selected = goals.find((goal) => goal.goal_id === ui.selectedGoalId);
  const unread =
    company.data?.material_changes.filter((item) => item.unread).length ?? 0;
  const citations =
    focus.data?.gap.answer?.segments.flatMap((segment) => segment.citations) ??
    [];
  const companyName = company.data?.company_name ?? "Company";
  const initials = companyName
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">F</span>
          <strong>Fyralis</strong>
          <button>{companyName}⌄</button>
        </div>
        <button className="ask-top" onClick={() => ui.setAskOpen(true)}>
          ⌕ <span>Ask, navigate, or make a change…</span>
          <kbd>⌘ K</kbd>
        </button>
        <div className="top-actions">
          <button
            className="waiting-mobile"
            aria-label={`Open Waiting on You, ${waiting.data?.length ?? 0} items`}
            onClick={() => ui.setUtility("waiting")}
          >
            Waiting <span className="count">{waiting.data?.length ?? 0}</span>
          </button>
          <button onClick={() => ui.setUtility("scenarios")}>Scenarios</button>
          <button onClick={() => ui.setUtility("delegations")}>
            Delegations
          </button>
          <button onClick={() => ui.setUtility("notifications")}>
            Notifications <span className="count">{unread}</span>
          </button>
          <button onClick={() => logout.mutate()} disabled={logout.isPending}>
            {logout.isPending ? "Signing out…" : "Sign out"}
          </button>
          {logout.isError && (
            <span className="top-error" role="status">
              Sign out failed. Try again.
            </span>
          )}
          <span className="avatar">{initials}</span>
        </div>
      </header>
      <div
        className={`workspace ${ui.inspectorOpen ? "has-inspector" : ""} ${ui.waitingOpen ? "" : "waiting-collapsed"}`}
      >
        <aside className={`waiting-rail ${ui.waitingOpen ? "" : "collapsed"}`}>
          <button className="rail-heading" onClick={ui.toggleWaiting}>
            <strong>Waiting on You</strong>
            <span>{waiting.data?.length ?? 0}</span>
          </button>
          {waiting.isError && (
            <p className="local-error">Waiting items unavailable.</p>
          )}
          {waiting.isLoading && <p className="rail-state">Loading…</p>}
          {waiting.data?.map((item) => (
            <button
              className="wait-card"
              key={item.item_id}
              onClick={() => ui.openDecision(item.item_id)}
            >
              <small>{item.type}</small>
              <strong>{item.title}</strong>
              <span>{item.why}</span>
            </button>
          ))}
          {!waiting.isLoading && !waiting.isError && !waiting.data?.length && (
            <p className="rail-state">Nothing needs your input right now.</p>
          )}
          <p className="rail-note">
            Only work that cannot proceed without your input appears here.
          </p>
        </aside>
        <main className="company-canvas">
          <div className="canvas-heading">
            <small>Structured Goal Map</small>
            <strong>What matters right now</strong>
            <span>
              {nodes.length} visible Goals · current authorized projection
            </span>
          </div>
          {company.isLoading && (
            <div className="map-message">Loading the company world…</div>
          )}
          {company.isError && (
            <div className="map-message error">
              The company projection could not be loaded.{" "}
              <button onClick={() => company.refetch()}>Retry</button>
            </div>
          )}
          {!company.isLoading && !company.isError && nodes.length === 0 && (
            <div className="map-message">
              No Goals are visible yet. Add or authorize a Goal to begin.
            </div>
          )}
          <svg
            className="edges"
            aria-hidden="true"
            viewBox="0 0 1000 700"
            preserveAspectRatio="none"
          >
            {relations.map((edge) => {
              const a = nodes.find(
                (n) => n.goal.goal_id === edge.parent_goal_id,
              );
              const b = nodes.find(
                (n) => n.goal.goal_id === edge.child_goal_id,
              );
              if (!a || !b) return null;
              return (
                <path
                  key={edge.relation_id}
                  d={`M ${a.x * 10} ${a.y * 7} C ${a.x * 10} ${(a.y + b.y) * 3.5}, ${b.x * 10} ${(a.y + b.y) * 3.5}, ${b.x * 10} ${b.y * 7}`}
                />
              );
            })}
          </svg>
          <div className="goal-stage">
            {nodes.map((node) => (
              <button
                key={node.goal.goal_id}
                className={`goal-node ${node.level} ${node.condition} ${ui.selectedGoalId === node.goal.goal_id ? "selected" : ""}`}
                style={{ left: `${node.x}%`, top: `${node.y}%` }}
                onClick={() => ui.selectGoal(node.goal.goal_id)}
                aria-label={`${node.goal.desired_state}, ${node.condition.replace("_", " ")}`}
              >
                <span className="goal-icon">
                  {node.level === "company"
                    ? "◎"
                    : node.condition === "blocked"
                      ? "×"
                      : "◇"}
                </span>
                <span>
                  <strong>{node.goal.desired_state}</strong>
                  <small>
                    <i />
                    {node.condition.replace("_", " ")}
                  </small>
                </span>
              </button>
            ))}
          </div>
          <div className="timeline">
            <span>Earlier</span>
            <i />
            <b>Live</b>
          </div>
          <button className="ask-dock" onClick={() => ui.setAskOpen(true)}>
            <span>✦</span> Ask Fyralis anything about your company…
          </button>
        </main>
        <aside className="inspector" aria-hidden={!ui.inspectorOpen}>
          <button
            className="close"
            onClick={() => ui.selectGoal(undefined)}
            aria-label="Close inspector"
          >
            ×
          </button>
          {selected && (
            <>
              <small className="eyebrow">Goal</small>
              <h2>{selected.desired_state}</h2>
              <span className={`status ${conditionFor(selected, reviewIds)}`}>
                {conditionFor(selected, reviewIds).replace("_", " ")}
              </span>
              <section>
                <label>Current Gap</label>
                <p>
                  {focus.isLoading
                    ? "Loading current Gap…"
                    : focus.isError
                      ? "Current Goal details are temporarily unavailable."
                      : (focus.data?.gap.text ?? "No current assessed Gap.")}
                </p>
              </section>
              <section>
                <label>Standing</label>
                <p>{selected.standing}</p>
              </section>
              <section>
                <label>Updated</label>
                <p>{new Date(selected.updated_at).toLocaleString()}</p>
              </section>
              {citations.length > 0 && (
                <section>
                  <label>Evidence</label>
                  <div className="evidence-list">
                    {citations.map((citation) => (
                      <article key={citation.evidence_id}>
                        <strong>
                          {citation.document_title ?? "Source evidence"}
                        </strong>
                        <span>
                          {citation.source_locator ?? citation.evidence_id}
                        </span>
                      </article>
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
              {outcomes.data && outcomes.data.length > 0 && (
                <section>
                  <label>Outcome contracts</label>
                  <div className="history-list">
                    {outcomes.data.map((item) => (
                      <article key={item.expectation.expectation_id}>
                        <strong>
                          {item.expectation.context.immediate_effect}
                        </strong>
                        <span>
                          {item.status} ·{" "}
                          {item.latest_assessment?.status ?? "not assessed"}
                        </span>
                      </article>
                    ))}
                  </div>
                </section>
              )}
              {outcomes.isError && (
                <p className="local-error">
                  Outcome contracts are temporarily unavailable.
                </p>
              )}
              {company.data?.capabilities.some((item) =>
                selected.grounded_object_ids.includes(item.object_id),
              ) && (
                <section>
                  <label>Capabilities</label>
                  <div className="history-list">
                    {company.data.capabilities
                      .filter((item) =>
                        selected.grounded_object_ids.includes(item.object_id),
                      )
                      .map((item) => (
                        <article key={`${item.object_id}:${item.statement}`}>
                          <strong>{item.statement}</strong>
                          <span>
                            {item.strength} · {item.confidence} confidence
                          </span>
                        </article>
                      ))}
                  </div>
                </section>
              )}
              <div className="inspector-actions">
                <button onClick={() => ui.setUtility("scenarios")}>
                  Choose route
                </button>
                <button className="primary" onClick={() => ui.setAskOpen(true)}>
                  Ask Fyralis
                </button>
              </div>
            </>
          )}
        </aside>
      </div>
      {ui.askOpen && (
        <div
          className="ask-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Ask Fyralis"
        >
          <form
            className="ask-panel"
            onSubmit={(event) => {
              event.preventDefault();
              if (question.trim()) {
                ask.reset();
                ask.mutate({
                  question: question.trim(),
                  goalId: selected?.goal_id,
                });
              }
            }}
          >
            <button
              type="button"
              className="close"
              onClick={() => ui.setAskOpen(false)}
              aria-label="Close Ask Fyralis"
            >
              ×
            </button>
            <span>✦</span>
            <input
              autoFocus
              aria-label="Ask Fyralis"
              placeholder={
                selected
                  ? `Ask about ${selected.desired_state}…`
                  : "Ask Fyralis anything about your company…"
              }
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
            />
            {ask.isPending && (
              <p>Searching current authorized company evidence…</p>
            )}
            {ask.data && <div className="ask-answer">{ask.data.answer}</div>}
            {ask.isError && (
              <p className="local-error">
                Fyralis could not release a grounded answer.
              </p>
            )}
          </form>
        </div>
      )}
      {ui.selectedDecisionId && (
        <div
          className="ask-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Decision workspace"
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
            {decision.isLoading && <p>Loading the decision…</p>}
            {decision.isError && (
              <p className="local-error">
                This decision is no longer available.
              </p>
            )}
            {decision.data && (
              <>
                <h2>{decision.data.question}</h2>
                <p>{decision.data.blocking_reason}</p>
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
                      disabled={
                        decision.data.status !== "open" ||
                        commitDecision.isPending
                      }
                      onClick={() =>
                        commitDecision.mutate(
                          {
                            decision: decision.data!,
                            optionId: option.option_id,
                          },
                          { onSuccess: () => ui.openDecision(undefined) },
                        )
                      }
                    >
                      <strong>{option.description}</strong>
                      <span>Choose this option</span>
                    </button>
                  ))}
                </div>
                {commitDecision.isError && (
                  <p className="local-error">
                    The decision changed or could not be committed. Reopen it to
                    refresh.
                  </p>
                )}
              </>
            )}
          </div>
        </div>
      )}
      {ui.utility && (
        <div
          className="ask-overlay"
          role="dialog"
          aria-modal="true"
          aria-label={`${ui.utility} workspace`}
        >
          <div className="work-panel utility-panel">
            <button
              className="close"
              onClick={() => ui.setUtility(undefined)}
              aria-label={`Close ${ui.utility} workspace`}
            >
              ×
            </button>
            <small className="eyebrow">Company workspace</small>
            <h2>
              {ui.utility === "waiting"
                ? "Waiting on You"
                : ui.utility === "scenarios"
                  ? "Route scenarios"
                  : ui.utility === "delegations"
                    ? "Delegated authority"
                    : "Notifications"}
            </h2>
            {ui.utility === "waiting" ? (
              <div className="record-list">
                {waiting.isLoading && <p>Loading work that needs you…</p>}
                {waiting.isError && (
                  <p className="local-error">
                    Waiting items are temporarily unavailable.
                  </p>
                )}
                {waiting.data?.map((item) => (
                  <article key={item.item_id}>
                    <div>
                      <strong>{item.title}</strong>
                      <p>{item.why}</p>
                      <span className="record-status">{item.type}</span>
                    </div>
                    <div className="row-actions">
                      <button
                        className="primary"
                        onClick={() => {
                          ui.setUtility(undefined);
                          ui.openDecision(item.item_id);
                        }}
                      >
                        Open
                      </button>
                    </div>
                  </article>
                ))}
                {!waiting.isLoading &&
                  !waiting.isError &&
                  !waiting.data?.length && (
                    <p>Nothing needs your input right now.</p>
                  )}
              </div>
            ) : ui.utility === "notifications" ? (
              <div className="record-list">
                {company.data?.material_changes.map((change) => (
                  <article key={change.change_id}>
                    <div>
                      <strong>{change.summary}</strong>
                      <p>{new Date(change.occurred_at).toLocaleString()}</p>
                      <span className="record-status">
                        {change.unread ? "new" : "read"}
                      </span>
                    </div>
                    {change.unread && (
                      <div className="row-actions">
                        <button
                          disabled={
                            markNotificationRead.isPending &&
                            markNotificationRead.variables === change.change_id
                          }
                          onClick={() =>
                            markNotificationRead.mutate(change.change_id)
                          }
                        >
                          {markNotificationRead.isPending &&
                          markNotificationRead.variables === change.change_id
                            ? "Saving…"
                            : "Mark read"}
                        </button>
                      </div>
                    )}
                  </article>
                ))}
                {!company.isLoading &&
                  !company.data?.material_changes.length && (
                    <p>No material changes are currently visible.</p>
                  )}
                {markNotificationRead.isError && (
                  <p className="local-error">
                    The notification could not be updated. Try again.
                  </p>
                )}
              </div>
            ) : ui.utility === "scenarios" ? (
              <div className="record-list">
                {scenarios.isLoading && <p>Loading route scenarios…</p>}
                {scenarios.isError && (
                  <p className="local-error">
                    Route scenarios are temporarily unavailable.
                  </p>
                )}
                {scenarios.data?.map((scenario) => (
                  <article key={scenario.scenario_id}>
                    <div>
                      <strong>{scenario.title}</strong>
                      <p>{scenario.description}</p>
                      <span className="record-status">{scenario.status}</span>
                    </div>
                    {scenario.status === "draft" && (
                      <div className="row-actions">
                        <button
                          disabled={transitionScenario.isPending}
                          onClick={() =>
                            transitionScenario.mutate({
                              scenario,
                              action: "reject",
                            })
                          }
                        >
                          Reject
                        </button>
                        <button
                          className="primary"
                          disabled={transitionScenario.isPending}
                          onClick={() =>
                            transitionScenario.mutate({
                              scenario,
                              action: "accept",
                            })
                          }
                        >
                          Accept route
                        </button>
                      </div>
                    )}
                  </article>
                ))}
                {!scenarios.isLoading && !scenarios.data?.length && (
                  <p>No route scenarios are currently open.</p>
                )}
                {transitionScenario.isError && (
                  <p className="local-error">
                    The route changed or could not be updated. Refresh and try
                    again.
                  </p>
                )}
              </div>
            ) : (
              <div className="record-list">
                {delegations.isLoading && <p>Loading delegated authority…</p>}
                {delegations.isError && (
                  <p className="local-error">
                    Delegated authority is temporarily unavailable.
                  </p>
                )}
                {delegations.data?.map((delegation) => (
                  <article key={delegation.delegation_id}>
                    <div>
                      <strong>{delegation.scope} authority</strong>
                      <p>{delegation.rationale}</p>
                      <span className="record-status">{delegation.status}</span>
                    </div>
                    <div className="row-actions">
                      {delegation.status === "proposed" && (
                        <button
                          className="primary"
                          disabled={transitionDelegation.isPending}
                          onClick={() =>
                            transitionDelegation.mutate({
                              delegation,
                              action: "accept",
                            })
                          }
                        >
                          Accept
                        </button>
                      )}
                      {delegation.status === "accepted" && (
                        <button
                          disabled={transitionDelegation.isPending}
                          onClick={() =>
                            transitionDelegation.mutate({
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
                {!delegations.isLoading && !delegations.data?.length && (
                  <p>No delegations are currently visible.</p>
                )}
                {transitionDelegation.isError && (
                  <p className="local-error">
                    The delegation changed or could not be updated. Refresh and
                    try again.
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

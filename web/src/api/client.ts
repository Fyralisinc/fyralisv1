import type {
  AskResponse,
  WorkFrame,
  AssessmentCoverage,
  CompanyProjection,
  DecisionVersion,
  DelegationVersion,
  EvidenceSource,
  GoalFocus,
  GoalBriefRefreshResult,
  GoalNextRun,
  OutcomePage,
  ObservationPage,
  ProductSession,
  ScenarioComparison,
  StateContext,
  PersonalGoals,
  ScenarioVersion,
  WaitingItem,
} from "../model";

let csrfToken: string | undefined;
let sessionActor: string | null = null;
let sessionKnown = false;
let sessionEpoch = 0;
export const currentSessionVersion = () => sessionEpoch;

function bindSession(session: ProductSession, newLogin = false) {
  const actor = session.actor_object_id ?? null;
  if (newLogin || (sessionKnown && actor !== sessionActor)) {
    sessionEpoch += 1;
    clearAskRecovery();
  }
  sessionKnown = true;
  sessionActor = actor;
  csrfToken = session.csrf_token;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    detail?: string,
  ) {
    super(detail ?? code);
  }
}

export async function request<T>(
  path: string,
  init?: RequestInit,
  retryCsrf = true,
): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const requestEpoch = sessionEpoch;
  const requestActor = sessionActor;
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (method !== "GET" && method !== "HEAD" && csrfToken)
    headers.set("X-Fyralis-CSRF", csrfToken);
  const response = await fetch(`/api${path}`, {
    ...init,
    credentials: "same-origin",
    headers,
  });
  const body = await response
    .json()
    .catch(() => ({ error: "invalid_response" }));
  if (
    !response.ok &&
    response.status === 403 &&
    body.error === "csrf_required" &&
    retryCsrf &&
    method !== "GET" &&
    method !== "HEAD" &&
    path !== "/session"
  ) {
    if (requestEpoch !== sessionEpoch || requestActor !== sessionActor)
      throw new ApiError(401, "session_changed");
    // Another tab can refresh the shared cookie before this tab's CSRF value.
    // The session boundary rejected this request before executing its command.
    const current = await request<ProductSession>("/session", undefined, false);
    const changed = (current.actor_object_id ?? null) !== sessionActor;
    bindSession(current);
    if (
      changed ||
      requestEpoch !== sessionEpoch ||
      requestActor !== sessionActor
    )
      throw new ApiError(401, "session_changed");
    return request<T>(path, init, false);
  }
  if (!response.ok)
    throw new ApiError(
      response.status,
      body.error ?? "request_failed",
      body.message ??
        body.issues
          ?.map(
            (issue: { path: string[]; message: string }) =>
              `${issue.path.join(".")}: ${issue.message}`,
          )
          .join("; "),
    );
  return body as T;
}

const pendingAskKey = "fyralis.pendingAskRequest";
const pendingKey = (scope?: string) =>
  scope ? `${pendingAskKey}:${scope}` : pendingAskKey;
export const pendingAskRequest = (scope?: string) =>
  sessionStorage.getItem(pendingKey(scope));

// This bookmark contains only a native receipt ID. The server reauthorizes the
// saved answer and its current work on every read; no company text is persisted.
export const savedAskRequest = () =>
  new URLSearchParams(window.location.search).get("ask");

export function clearSavedAskRequest(id?: string) {
  if (id && savedAskRequest() !== id) return;
  const url = new URL(window.location.href);
  url.searchParams.delete("ask");
  window.history.replaceState(window.history.state, "", url);
}

function saveAskRequest(id: string) {
  const url = new URL(window.location.href);
  url.searchParams.set("ask", id);
  window.history.replaceState(window.history.state, "", url);
}

function clearAskRecovery() {
  clearSavedAskRequest();
  Object.keys(sessionStorage)
    .filter(
      (key) => key === pendingAskKey || key.startsWith(`${pendingAskKey}:`),
    )
    .forEach((key) => sessionStorage.removeItem(key));
}

async function finishAsk(
  initial: Promise<AskResponse>,
  requestId: string,
  scope?: string,
): Promise<AskResponse> {
  const key = pendingKey(scope);
  const epoch = sessionEpoch;
  const actor = sessionActor;
  const currentSession = () => epoch === sessionEpoch && actor === sessionActor;
  const checkSession = () => {
    if (!currentSession()) throw new ApiError(401, "session_changed");
  };
  let pendingId = requestId;
  const ownsPending = () => sessionStorage.getItem(key) === pendingId;
  const rememberWork = ownsPending();
  try {
    let answer = await initial;
    checkSession();
    if (answer.status === "pending" || answer.status === "running") {
      if (ownsPending()) {
        pendingId = answer.conversation_id;
        sessionStorage.setItem(key, pendingId);
      }
      answer = await waitForAsk(answer.conversation_id);
      checkSession();
    }
    const saveWork = rememberWork && ownsPending();
    if (ownsPending()) sessionStorage.removeItem(key);
    if (answer.status === "failed")
      throw new ApiError(422, "answer_unavailable");
    if (answer.status === "cancelled") throw new ApiError(409, "ask_cancelled");
    if (
      saveWork &&
      (answer.work ||
        answer.message_receipt?.work ||
        answer.message_receipt?.workflow)
    )
      saveAskRequest(answer.conversation_id);
    return answer;
  } catch (error) {
    if (currentSession() && error instanceof ApiError) {
      if (
        [400, 401, 403, 404, 409, 422].includes(error.status) &&
        ownsPending()
      )
        sessionStorage.removeItem(key);
      if (error.status === 401) clearSavedAskRequest(requestId);
    }
    throw error;
  }
}

async function waitForAsk(id: string): Promise<AskResponse> {
  const response = await fetch(`/api/ask/${encodeURIComponent(id)}/events`, {
    credentials: "same-origin",
    headers: { Accept: "text/event-stream" },
    signal: AbortSignal.timeout(1_200_000),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.error ?? "request_failed");
  }
  if (!response.body) throw new ApiError(502, "answer_stream_unavailable");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new ApiError(502, "answer_stream_interrupted");
      buffer += decoder.decode(value, { stream: true });
      let end: number;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const event = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        const data = event
          .split("\n")
          .filter((line) => line.startsWith("data: "))
          .map((line) => line.slice(6))
          .join("\n");
        if (data) return JSON.parse(data) as AskResponse;
      }
    }
  } finally {
    await reader.cancel();
  }
}

async function company(
  options: {
    cursor?: string | null;
    q?: string;
    pinned?: boolean;
    signal?: AbortSignal;
  } = {},
): Promise<CompanyProjection> {
  const params = new URLSearchParams({ limit: "20" });
  if (options.cursor) params.set("cursor", options.cursor);
  if (options.q?.trim()) params.set("q", options.q.trim());
  if (options.pinned) params.set("pinned", "true");
  const page = await request<CompanyProjection>(`/company/cards?${params}`, {
    signal: options.signal,
  });
  if (options.cursor && page.goal_index.next_cursor === options.cursor)
    throw new ApiError(502, "invalid_pagination");
  return page;
}

export function mergeCompanyPages(
  pages: CompanyProjection[],
  cursor: string | null,
): CompanyProjection {
  const first = pages[0];
  const unique = <T>(items: T[], key: (item: T) => string) => [
    ...new Map(items.map((item) => [key(item), item])).values(),
  ];
  return {
    ...first,
    decision_updates: unique(
      pages.flatMap((page) => page.decision_updates ?? []),
      (item) => `${item.goal_id}:${item.decision_id}`,
    ),
    goal_index: {
      ...first.goal_index,
      goals: pages.flatMap((page) => page.goal_index.goals),
      next_cursor: cursor,
    },
    review_queue: {
      ...first.review_queue,
      items: pages.flatMap((page) => page.review_queue.items),
      next_cursor: cursor,
    },
    graph: {
      relations: unique(
        pages.flatMap((page) => page.graph.relations),
        (item) => item.relation_id,
      ),
      routes: unique(
        pages.flatMap((page) => page.graph.routes),
        (item) => item.route_id,
      ),
    },
    attention: unique(
      pages.flatMap((page) => page.attention),
      (item) => `${item.goal_id}:${item.reason}`,
    ),
    material_changes: unique(
      pages.flatMap((page) => page.material_changes),
      (item) => item.change_id,
    ),
    state_changes: unique(
      pages.flatMap((page) => page.state_changes ?? []),
      (item) => item.change_id,
    ).sort((a, b) => b.occurred_at.localeCompare(a.occurred_at)),
    goal_gaps: unique(
      pages.flatMap((page) => page.goal_gaps ?? []),
      (item) => item.goal_id,
    ),
    capabilities: unique(
      pages.flatMap((page) => page.capabilities),
      (item) => `${item.object_id}:${item.statement}`,
    ),
  };
}

export const api = {
  readWork: (id: string) =>
    request<{ work: WorkFrame }>(`/work/${encodeURIComponent(id)}`),
  controlWork: (
    id: string,
    command: {
      command_id: string;
      expected_version: number;
      kind: "cancel" | "resume" | "reply" | "steer" | "reconcile";
      message: string;
      wait_key: string | null;
    },
  ) =>
    request<{ work: WorkFrame }>(`/work/${encodeURIComponent(id)}/control`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(command),
    }),

  personalGoals: (signal?: AbortSignal) =>
    request<PersonalGoals>("/company/personal-goals", { signal }),
  assessmentCoverage: () =>
    request<AssessmentCoverage>("/company/assessment-coverage"),
  session: async () => {
    const session = await request<ProductSession>("/session");
    bindSession(session);
    return session;
  },
  login: async (operatorSecret: string) => {
    const session = await request<ProductSession>("/session", {
      method: "POST",
      headers: { Authorization: `Bearer ${operatorSecret}` },
    });
    bindSession(session, true);
    return session;
  },
  logout: async () => {
    sessionEpoch += 1;
    clearAskRecovery();
    await request<{ authenticated: false }>("/session", { method: "DELETE" });
    csrfToken = undefined;
    sessionActor = null;
    Object.keys(sessionStorage)
      .filter((key) => key.startsWith("fyralis.operation."))
      .forEach((key) => sessionStorage.removeItem(key));
  },
  ask: async (
    question: string,
    goalId?: string,
    mode:
      "auto" | "quick_answer" | "visual_query" | "navigate" | "action" = "auto",
    options?: {
      message_text?: string;
      message_context?: string;
      goal_version_id?: string;
      state_entry_version_id?: string;
      work_id?: string;
      visual_type?: "model_diff" | "goal_attention";
      action?:
        | { type: "set_goal_pin"; pinned: boolean }
        | { type: "refresh_goal_next" };
    },
    pendingScope?: string,
  ) => {
    const requestId = crypto.randomUUID();
    sessionStorage.setItem(
      pendingKey(pendingScope),
      "product-ask:" + requestId,
    );
    return finishAsk(
      request<AskResponse>("/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          goal_id: goalId,
          mode,
          request_id: requestId,
          ...options,
        }),
      }),
      "product-ask:" + requestId,
      pendingScope,
    );
  },
  retryAskReport: (id: string, goalVersionId?: string) =>
    request<AskResponse>(`/ask/${encodeURIComponent(id)}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ goal_version_id: goalVersionId }),
    }),
  resumeAsk: async (id: string, pendingScope?: string) =>
    finishAsk(
      request<AskResponse>(`/ask/${encodeURIComponent(id)}`),
      id,
      pendingScope,
    ),
  goalConversationHistory: (
    goalId: string,
    goalVersionId: string,
    cursor?: string | null,
  ) => {
    const query = new URLSearchParams({
      goal_id: goalId,
      goal_version_id: goalVersionId,
    });
    if (cursor) query.set("cursor", cursor);
    return request<{ request_ids: string[]; next_cursor: string | null }>(
      `/ask/history?${query}`,
    );
  },
  cancelAsk: async (pendingScope?: string) => {
    const id = pendingAskRequest(pendingScope);
    if (id)
      await request<AskResponse>(`/ask/${encodeURIComponent(id)}/cancel`, {
        method: "POST",
      });
  },
  company,
  feedback: (body: {
    command_id: string;
    text: string;
    kind: "update" | "correction" | "suggestion";
    goal_id?: string;
    goal_version_id?: string;
    context?: string;
  }) =>
    request<{
      evidence_id: string;
      replayed: boolean;
      status: "saved_for_processing";
    }>("/ask/feedback", jsonCommand(body)),
  evidence: (id: string) =>
    request<EvidenceSource>(`/evidence/${encodeURIComponent(id)}`),
  markNotificationRead: (id: string) =>
    request(`/notifications/${encodeURIComponent(id)}/read`, {
      method: "POST",
    }),
  setGoalPinned: (goalId: string, pinned: boolean) =>
    request<{ goal_id: string; pinned: boolean }>(
      `/goals/${encodeURIComponent(goalId)}/home-preference`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ goal_id: goalId, pinned }),
      },
    ),
  focus: (goalId: string) =>
    request<GoalFocus>(
      `/goals/${encodeURIComponent(goalId)}/focus?context=brief`,
      { signal: AbortSignal.timeout(45_000) },
    ),
  refreshBrief: (goalId: string, goalVersionId: string, commandId: string) =>
    request<GoalBriefRefreshResult>(
      `/goals/${encodeURIComponent(goalId)}/brief/refresh`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: commandId,
          expected_goal_version_id: goalVersionId,
        }),
      },
    ),
  resolveNext: (
    goalId: string,
    goalVersionId: string,
    gapAssessmentId: string,
    commandId: string = crypto.randomUUID(),
  ) =>
    request<GoalNextRun>(`/goals/${encodeURIComponent(goalId)}/next/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        command_id: commandId,
        expected_goal_version_id: goalVersionId,
        expected_gap_assessment_id: gapAssessmentId,
      }),
    }),
  acceptNext: (next: GoalNextRun) => {
    if (!next.proposal_digest) throw new ApiError(409, "next_not_acceptable");
    return request<GoalNextRun>(
      `/goals/${encodeURIComponent(next.goal_id)}/next/runs/${encodeURIComponent(next.run_id)}/accept`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_goal_version_id: next.goal_version_id,
          expected_gap_assessment_id: next.gap_assessment_id,
          proposal_digest: next.proposal_digest,
        }),
      },
    );
  },
  waiting: async () =>
    (await request<{ items: WaitingItem[] }>("/waiting-on-you")).items,
  decision: (decisionId: string) =>
    request<DecisionVersion>(`/decisions/${encodeURIComponent(decisionId)}`),
  commitDecision: (decision: DecisionVersion, optionId: string) =>
    request<DecisionVersion>(
      `/decisions/${encodeURIComponent(decision.decision_id)}/commit`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_version: decision.version,
          chosen_option_id: optionId,
        }),
      },
    ),
  scenarios: () => request<ScenarioVersion[]>("/scenarios"),
  transitionScenario: (
    scenario: ScenarioVersion,
    action: "accept" | "reject",
  ) =>
    request<ScenarioVersion>(
      `/scenarios/${encodeURIComponent(scenario.scenario_id)}/${action}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_version: scenario.version,
        }),
      },
    ),
  delegations: async () =>
    (await request<{ items: DelegationVersion[] }>("/delegations")).items,
  transitionDelegation: (
    delegation: DelegationVersion,
    action: "accept" | "revoke",
  ) =>
    request<DelegationVersion>(
      `/delegations/${encodeURIComponent(delegation.delegation_id)}/${action}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_version: delegation.version,
        }),
      },
    ),
  outcomes: (goalId: string, cursor?: string | null) =>
    request<OutcomePage>(
      `/goals/${encodeURIComponent(goalId)}/expectations?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
    ),
  observations: (
    goalId: string,
    expectationId: string,
    cursor?: string | null,
  ) =>
    request<ObservationPage>(
      `/goals/${encodeURIComponent(goalId)}/expectations/${encodeURIComponent(expectationId)}/observations?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
    ),
  context: (goalId?: string, cursor?: string | null, signal?: AbortSignal) =>
    request<StateContext>(
      `${goalId ? `/goals/${encodeURIComponent(goalId)}` : "/company"}/context?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
      {
        signal: signal
          ? AbortSignal.any([signal, AbortSignal.timeout(45_000)])
          : AbortSignal.timeout(45_000),
      },
    ),
  scenarioComparison: (id: string) =>
    request<ScenarioComparison>(
      `/scenarios/${encodeURIComponent(id)}/comparison`,
    ),
  clarify: (
    goalId: string,
    body: {
      command_id: string;
      assessment_id: string;
      goal_version_id: string;
      question_id: string;
      response_text: string;
      request_key?: string;
    },
  ) =>
    request<{ evidence_id: string }>(
      `/goals/${encodeURIComponent(goalId)}/gap/clarifications`,
      jsonCommand(body),
    ),
  observe: (
    goalId: string,
    expectationId: string,
    body: {
      command_id: string;
      expected_assessment_id: string | null;
      text: string;
      corrects_evidence_id?: string | null;
    },
  ) =>
    request<{ evidence_id: string }>(
      `/goals/${encodeURIComponent(goalId)}/expectations/${encodeURIComponent(expectationId)}/observations`,
      jsonCommand(body),
    ),
  evaluate: (
    goalId: string,
    expectationId: string,
    expectedAssessmentId: string | null,
    commandId: string,
  ) =>
    request(
      `/goals/${encodeURIComponent(goalId)}/expectations/${encodeURIComponent(expectationId)}/evaluate`,
      jsonCommand({
        command_id: commandId,
        expected_assessment_id: expectedAssessmentId,
      }),
    ),
  createGoal: (body: {
    command_id: string;
    owner_object_id: string;
    desired_state: string;
  }) => request<{ goal: GoalFocus["goal"] }>("/goals", jsonCommand(body)),
  reviseGoal: (
    goal: GoalFocus["goal"],
    desiredState: string,
    commandId: string,
  ) =>
    request<{ goal: GoalFocus["goal"] }>(
      `/goals/${encodeURIComponent(goal.goal_id)}/revise`,
      jsonCommand({
        command_id: commandId,
        goal_id: goal.goal_id,
        expected_version_id: goal.version_id,
        desired_state: desiredState,
      }),
    ),
};
function jsonCommand(body: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

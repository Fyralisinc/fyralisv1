import type {
  CompanyProjection,
  DecisionVersion,
  DelegationVersion,
  GoalFocus,
  OutcomeContract,
  ScenarioVersion,
  WaitingItem,
} from "../model";

let csrfToken: string | undefined;

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
  ) {
    super(code);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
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
  if (!response.ok)
    throw new ApiError(response.status, body.error ?? "request_failed");
  return body as T;
}

async function company(): Promise<CompanyProjection> {
  const pages: CompanyProjection[] = [];
  const seen = new Set<string>();
  let cursor: string | null = null;
  do {
    const suffix: string = cursor
      ? `?limit=20&cursor=${encodeURIComponent(cursor)}`
      : "?limit=20";
    const page: CompanyProjection = await request<CompanyProjection>(
      `/company/home${suffix}`,
    );
    pages.push(page);
    cursor = page.goal_index.next_cursor;
    if (cursor && seen.has(cursor))
      throw new ApiError(502, "invalid_pagination");
    if (cursor) seen.add(cursor);
  } while (cursor);
  const first = pages[0];
  const unique = <T>(items: T[], key: (item: T) => string) => [
    ...new Map(items.map((item) => [key(item), item])).values(),
  ];
  return {
    ...first,
    goal_index: {
      ...first.goal_index,
      goals: pages.flatMap((page) => page.goal_index.goals),
      next_cursor: null,
    },
    review_queue: {
      ...first.review_queue,
      items: pages.flatMap((page) => page.review_queue.items),
      next_cursor: null,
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
    capabilities: unique(
      pages.flatMap((page) => page.capabilities),
      (item) => `${item.object_id}:${item.statement}`,
    ),
  };
}

export const api = {
  session: async () => {
    const session = await request<{ authenticated: true; csrf_token: string }>(
      "/session",
    );
    csrfToken = session.csrf_token;
    return session;
  },
  login: async (operatorSecret: string) => {
    const session = await request<{ authenticated: true; csrf_token: string }>(
      "/session",
      {
        method: "POST",
        headers: { Authorization: `Bearer ${operatorSecret}` },
      },
    );
    csrfToken = session.csrf_token;
    return session;
  },
  logout: async () => {
    await request<{ authenticated: false }>("/session", { method: "DELETE" });
    csrfToken = undefined;
  },
  ask: (question: string, goalId?: string) =>
    request<{ answer: string; goal_id: string | null; replayed: boolean }>(
      "/ask",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, goal_id: goalId }),
      },
    ),
  company,
  markNotificationRead: (id: string) =>
    request(`/notifications/${encodeURIComponent(id)}/read`, {
      method: "POST",
    }),
  focus: (goalId: string) =>
    request<GoalFocus>(`/goals/${encodeURIComponent(goalId)}/focus`),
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
  outcomes: async (goalId: string) =>
    (
      await request<{ items: OutcomeContract[] }>(
        `/goals/${encodeURIComponent(goalId)}/expectations`,
      )
    ).items,
};

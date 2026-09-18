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
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      ...(method !== "GET" && method !== "HEAD" && csrfToken
        ? { "X-Fyralis-CSRF": csrfToken }
        : {}),
      ...init?.headers,
    },
    ...init,
  });
  const body = await response
    .json()
    .catch(() => ({ error: "invalid_response" }));
  if (!response.ok)
    throw new ApiError(response.status, body.error ?? "request_failed");
  return body as T;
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
  company: () => request<CompanyProjection>("/company/home"),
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

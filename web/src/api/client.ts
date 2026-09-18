import type {
  CompanyProjection,
  DecisionVersion,
  DelegationVersion,
  GoalFocus,
  ScenarioVersion,
  WaitingItem,
} from "../model";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
  ) {
    super(code);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    headers: { Accept: "application/json", ...init?.headers },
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
  company: () => request<CompanyProjection>("/company/projection"),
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
};

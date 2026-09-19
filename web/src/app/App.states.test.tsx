import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  fixtureCompany,
  fixtureDecision,
  fixtureDelegations,
  fixtureFocus,
  fixtureScenarios,
  fixtureWaiting,
} from "../data/fixture";
import { useUI } from "../state/ui";
import { App } from "./App";

type Route = (
  path: string,
  method: string,
  init?: RequestInit,
) => Promise<Response> | Response;

class EventSourceStub {
  static instances: EventSourceStub[] = [];
  readonly listeners = new Map<string, EventListener[]>();
  closed = false;

  constructor(
    readonly url: string,
    readonly options?: EventSourceInit,
  ) {
    EventSourceStub.instances.push(this);
  }

  addEventListener(type: string, listener: EventListener) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  emit(type: string) {
    for (const listener of this.listeners.get(type) ?? [])
      listener(new Event(type));
  }

  close() {
    this.closed = true;
  }
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

function defaultRoute(path: string, method: string, _init?: RequestInit) {
  if (path === "/api/session" && method === "GET")
    return json(200, { authenticated: true, csrf_token: "csrf" });
  if (path === "/api/company/home") return json(200, fixtureCompany);
  if (path === "/api/waiting-on-you")
    return json(200, { items: fixtureWaiting });
  if (path === "/api/scenarios") return json(200, fixtureScenarios);
  if (path === "/api/delegations")
    return json(200, { items: fixtureDelegations });
  if (path.endsWith("/focus")) return json(200, fixtureFocus("atlas"));
  if (path.endsWith("/expectations")) return json(200, { items: [] });
  if (path === "/api/decisions/atlas-route") return json(200, fixtureDecision);
  return json(404, { error: "not_found" });
}

function installApi(route: Route = defaultRoute) {
  const fetch = vi.fn((input: string | URL | Request, init?: RequestInit) => {
    const raw = typeof input === "string" ? input : input.toString();
    const path = new URL(raw, window.location.origin).pathname;
    return Promise.resolve(
      route(path, (init?.method ?? "GET").toUpperCase(), init),
    );
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal("EventSource", EventSourceStub);
  return fetch;
}

function renderApp() {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: 0 },
      mutations: { retry: false },
    },
  });
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>,
    ),
  };
}

describe("Fyralis product state handling", () => {
  beforeEach(() => {
    EventSourceStub.instances = [];
    window.history.replaceState({}, "", "/");
    useUI.setState({
      selectedGoalId: undefined,
      inspectorOpen: false,
      waitingOpen: true,
      askOpen: false,
      selectedDecisionId: undefined,
      utility: undefined,
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("handles denied login and then opens an empty authorized company", async () => {
    let authenticated = false;
    installApi((path, method, init) => {
      if (path === "/api/session" && method === "GET")
        return authenticated
          ? json(200, { authenticated: true, csrf_token: "csrf" })
          : json(401, { error: "authentication_required" });
      if (path === "/api/session" && method === "POST") {
        const accepted =
          new Headers(init?.headers).get("Authorization") === "Bearer correct";
        authenticated = accepted;
        return accepted
          ? json(201, { authenticated: true, csrf_token: "csrf" })
          : json(401, { error: "authentication_required" });
      }
      if (path === "/api/company/home")
        return json(200, {
          ...fixtureCompany,
          goal_index: { goals: [], next_cursor: null },
          review_queue: { items: [], next_cursor: null },
          graph: { relations: [], routes: [] },
          attention: [],
          material_changes: [],
          capabilities: [],
        });
      if (path === "/api/waiting-on-you") return json(200, { items: [] });
      if (path === "/api/scenarios") return json(200, []);
      if (path === "/api/delegations") return json(200, { items: [] });
      return json(404, { error: "not_found" });
    });
    const user = userEvent.setup();
    renderApp();

    const secret = await screen.findByLabelText("Operator access secret");
    await user.type(secret, "wrong");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(
      await screen.findByText("The access secret was not accepted."),
    ).toBeVisible();
    await user.clear(secret);
    await user.type(secret, "correct");
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(
      await screen.findByText(
        "No Goals are visible yet. Add or authorize a Goal to begin.",
      ),
    ).toBeVisible();
    expect(
      screen.getByText("Nothing needs your input right now."),
    ).toBeVisible();
  });

  it("distinguishes session-service failure from a bad access secret and retries", async () => {
    let sessionCalls = 0;
    installApi((path, method, init) => {
      if (path === "/api/session" && method === "GET") {
        sessionCalls += 1;
        return sessionCalls === 1
          ? json(503, { error: "session_unavailable" })
          : json(200, { authenticated: true, csrf_token: "csrf" });
      }
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();

    expect(
      await screen.findByText("Fyralis is temporarily unavailable"),
    ).toBeVisible();
    expect(
      screen.queryByLabelText("Operator access secret"),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Structured Goal Map")).toBeVisible();
  });

  it("recovers from company failure and supports a real waiting-rail collapse", async () => {
    let companyCalls = 0;
    installApi((path, method, init) => {
      if (path === "/api/company/home" && companyCalls++ === 0)
        return json(503, { error: "goal_read_unavailable" });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    const rendered = renderApp();

    await user.click(await screen.findByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("button", {
        name: /Atlas is live for enterprise customers, blocked/i,
      }),
    ).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: /^Waiting on You\s*1$/ }),
    );
    expect(
      rendered.container.querySelector(".waiting-collapsed"),
    ).not.toBeNull();
    expect(
      rendered.container.querySelector(".waiting-rail.collapsed"),
    ).not.toBeNull();
  });

  it("refreshes server projections when the authenticated event stream invalidates them", async () => {
    let companyCalls = 0;
    let waitingCalls = 0;
    installApi((path, method, init) => {
      if (path === "/api/company/home") companyCalls += 1;
      if (path === "/api/waiting-on-you") waitingCalls += 1;
      return defaultRoute(path, method, init);
    });
    renderApp();

    await screen.findByText("Structured Goal Map");
    await waitFor(() => expect(EventSourceStub.instances).toHaveLength(1));
    expect(EventSourceStub.instances[0].url).toBe("/api/events");
    expect(EventSourceStub.instances[0].options).toEqual({
      withCredentials: true,
    });
    EventSourceStub.instances[0].emit("invalidate");

    await waitFor(() => {
      expect(companyCalls).toBeGreaterThanOrEqual(2);
      expect(waitingCalls).toBeGreaterThanOrEqual(2);
    });
  });

  it("labels focus and outcome failures instead of claiming there is no Gap", async () => {
    installApi((path, method, init) => {
      if (path.endsWith("/focus"))
        return json(503, { error: "goal_read_unavailable" });
      if (path.endsWith("/expectations"))
        return json(503, { error: "outcome_unavailable" });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Atlas is live for enterprise customers, blocked/i,
      }),
    );
    expect(
      await screen.findByText(
        "Current Goal details are temporarily unavailable.",
      ),
    ).toBeVisible();
    expect(
      screen.getByText("Outcome contracts are temporarily unavailable."),
    ).toBeVisible();
    expect(
      screen.queryByText("No current assessed Gap."),
    ).not.toBeInTheDocument();
  });

  it("renders every backend-supported Goal presentation condition", async () => {
    const conditionGoals = [
      {
        ...fixtureCompany.goal_index.goals[0],
        goal_id: "healthy",
        desired_state: "Healthy Goal",
        presentation_condition: "healthy" as const,
      },
      {
        ...fixtureCompany.goal_index.goals[0],
        goal_id: "achieved",
        desired_state: "Achieved Goal",
        status: "closed",
        close_reason: "achieved",
        presentation_condition: "achieved" as const,
      },
      {
        ...fixtureCompany.goal_index.goals[0],
        goal_id: "unknown",
        desired_state: "Unknown Goal",
        presentation_condition: "unknown" as const,
      },
    ];
    installApi((path, method, init) => {
      if (path === "/api/company/home")
        return json(200, {
          ...fixtureCompany,
          goal_index: { goals: conditionGoals, next_cursor: null },
          review_queue: { items: [], next_cursor: null },
          graph: { relations: [], routes: [] },
        });
      return defaultRoute(path, method, init);
    });
    renderApp();

    expect(
      await screen.findByRole("button", { name: "Healthy Goal, healthy" }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Achieved Goal, achieved" }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Unknown Goal, unknown" }),
    ).toBeVisible();
  });

  it("renders open, settled, and cancelled outcome contracts", async () => {
    installApi((path, method, init) => {
      if (path.endsWith("/expectations"))
        return json(200, {
          items: ["open", "settled", "cancelled"].map((status, index) => ({
            expectation: {
              expectation_id: `outcome-${status}`,
              accepted_at: "2026-09-18T08:00:00Z",
              context: {
                chosen_next: "Ship Atlas",
                immediate_effect: `${status} outcome`,
                expectation: {
                  observation: "Customer adoption",
                  expected_by: "2026-10-01T00:00:00Z",
                },
              },
            },
            status,
            latest_assessment:
              index === 0
                ? null
                : { status: "confirmed", freshness: "current" },
          })),
        });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Atlas is live for enterprise customers, blocked/i,
      }),
    );

    expect(await screen.findByText("open · not assessed")).toBeVisible();
    expect(screen.getByText("settled · confirmed")).toBeVisible();
    expect(screen.getByText("cancelled · confirmed")).toBeVisible();
  });

  it("explains a grounded Ask refusal without losing the question", async () => {
    installApi((path, method, init) => {
      if (path === "/api/ask" && method === "POST")
        return json(422, { error: "answer_unavailable" });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Ask Fyralis anything about your company/i,
      }),
    );
    const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
    await user.type(input, "What changed?");
    await user.keyboard("{Enter}");

    expect(
      await screen.findByText("Fyralis could not release a grounded answer."),
    ).toBeVisible();
    expect(input).toHaveValue("What changed?");
  });

  it("keeps a decision open and explains a stale-version conflict", async () => {
    installApi((path, method, init) => {
      if (path.endsWith("/commit") && method === "POST")
        return json(409, { error: "decision_conflict" });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByText("Choose Atlas certification route"),
    );
    await user.click(
      await screen.findByRole("button", {
        name: /Ship under the approved exception/i,
      }),
    );
    expect(
      await screen.findByText(
        /The decision changed or could not be committed/i,
      ),
    ).toBeVisible();
    expect(
      screen.getByRole("dialog", { name: "Decision workspace" }),
    ).toBeVisible();
  });

  it("shows query and mutation failures in scenario, delegation, and notification workspaces", async () => {
    installApi((path, method, init) => {
      if (path === "/api/scenarios")
        return method === "GET"
          ? json(503, { error: "scenario_unavailable" })
          : defaultRoute(path, method, init);
      if (path === "/api/delegations")
        return json(503, { error: "delegation_unavailable" });
      if (path.startsWith("/api/notifications/") && method === "POST")
        return json(409, { error: "invalid_goal_read" });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Structured Goal Map");

    await user.click(screen.getByRole("button", { name: "Scenarios" }));
    expect(
      await screen.findByText("Route scenarios are temporarily unavailable."),
    ).toBeVisible();
    await user.click(screen.getByLabelText("Close scenarios workspace"));
    await user.click(screen.getByRole("button", { name: "Delegations" }));
    expect(
      await screen.findByText(
        "Delegated authority is temporarily unavailable.",
      ),
    ).toBeVisible();
    await user.click(screen.getByLabelText("Close delegations workspace"));
    await user.click(screen.getByRole("button", { name: /Notifications/ }));
    await user.click(await screen.findByRole("button", { name: "Mark read" }));
    expect(
      await screen.findByText(
        "The notification could not be updated. Try again.",
      ),
    ).toBeVisible();
  });

  it("returns to login when an established browser session expires", async () => {
    let sessionChecks = 0;
    installApi((path, method, init) => {
      if (path === "/api/session" && method === "GET") {
        sessionChecks += 1;
        return sessionChecks === 1
          ? json(200, { authenticated: true, csrf_token: "csrf" })
          : json(401, { error: "authentication_required" });
      }
      if (path === "/api/company/home")
        return json(401, { error: "authentication_required" });
      return defaultRoute(path, method, init);
    });
    renderApp();

    expect(
      await screen.findByLabelText("Operator access secret"),
    ).toBeVisible();
    expect(sessionChecks).toBeGreaterThanOrEqual(2);
  });

  it("signs out through the protected session route and returns to login", async () => {
    let authenticated = true;
    const fetch = installApi((path, method, init) => {
      if (path === "/api/session" && method === "GET")
        return authenticated
          ? json(200, { authenticated: true, csrf_token: "csrf" })
          : json(401, { error: "authentication_required" });
      if (path === "/api/session" && method === "DELETE") {
        authenticated = false;
        return json(200, { authenticated: false });
      }
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();

    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(
      await screen.findByLabelText("Operator access secret"),
    ).toBeVisible();
    const logoutCall = fetch.mock.calls.find(
      ([input, init]) =>
        String(input) === "/api/session" && init?.method === "DELETE",
    );
    expect(new Headers(logoutCall?.[1]?.headers).get("X-Fyralis-CSRF")).toBe(
      "csrf",
    );
  });

  it("opens Ask from the keyboard and closes the active surface with Escape", async () => {
    installApi();
    const user = userEvent.setup();
    renderApp();
    await screen.findByText("Structured Goal Map");

    await user.keyboard("{Meta>}k{/Meta}");
    expect(screen.getByRole("dialog", { name: "Ask Fyralis" })).toBeVisible();
    await user.keyboard("{Escape}");
    await waitFor(() =>
      expect(
        screen.queryByRole("dialog", { name: "Ask Fyralis" }),
      ).not.toBeInTheDocument(),
    );
  });
});

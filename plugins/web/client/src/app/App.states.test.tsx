import { openRecentConversation, getAskReturn } from "../test/askSurface";
import {
  findAskSurface,
  getAskSurface,
  queryAskSurface,
} from "../test/askSurface";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  fixtureCompany as connectedCompany,
  fixtureDecision,
  fixtureDelegations,
  fixtureFocus,
  fixtureScenarios,
  fixtureWaiting,
} from "../data/fixture";
import { fixtureEvidence } from "../data/executiveFixture";
import { useUI } from "../state/ui";
import { App } from "./App";
import { activateBrowserSession } from "../api/client";
import type { ProductSession } from "../model";

// State/error workflows use an ungrouped catalog; hierarchy is exercised in GoalHome.test.
const fixtureCompany = {
  ...connectedCompany,
  graph: { relations: [], routes: [] },
};

type Route = (
  path: string,
  method: string,
  init?: RequestInit,
) => Promise<Response> | Response;

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

function defaultRoute(path: string, method: string, _init?: RequestInit) {
  if (path === "/api/company/personal-goals" && method === "GET")
    return json(200, { configured: false, view: null });
  if (path === "/api/session" && method === "GET")
    return json(200, {
      authenticated: true,
      csrf_token: "csrf",
      operations: {
        company_write: true,
        ask: true,
        assessment_refresh: true,
        next_resolve: true,
        next_accept: true,
        inquiry: true,
        goal_create: true,
        goal_revise: true,
        clarification: true,
        outcome_observation: true,
        outcome_evaluate: true,
        decision_commit: true,
        route_transition: true,
        delegation_transition: true,
      },
      actor_object_id: "alex",
      goal_owner_options: [{ object_id: "company", name: "Company" }],
    });
  if (path === "/api/company/cards") return json(200, fixtureCompany);
  if (path === "/api/goals" && method === "GET")
    return json(200, fixtureCompany.goal_index);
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
    ).then((response) =>
      path === "/api/company/personal-goals" && response.status === 404
        ? json(200, { configured: false, view: null })
        : response,
    );
  });
  vi.stubGlobal("fetch", fetch);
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
  it.each(["missing", "created", "updated", "same", "distinct"])(
    "keeps %s source creation, update and capture dates distinct through reopening",
    async (dates) => {
      const created = ["missing", "updated"].includes(dates)
        ? null
        : "2026-06-09T12:00:00Z";
      const updated =
        dates === "same"
          ? created
          : ["updated", "distinct"].includes(dates)
            ? "2026-07-21T12:00:00Z"
            : undefined;
      const captured = "2026-09-20T12:00:00Z";
      installApi((path, method, init) =>
        path.startsWith("/api/evidence/")
          ? json(200, {
              evidence_id: path.slice("/api/evidence/".length),
              kind: "ticket",
              content: "The ticket snapshot reports Done.",
              source_locator: "jira://ticket",
              source_item_key: "ticket",
              source_created_at: created,
              ...(updated === undefined ? {} : { source_updated_at: updated }),
              recorded_at: captured,
            })
          : defaultRoute(path, method, init),
      );
      const user = userEvent.setup();
      renderApp();
      await user.click(
        await screen.findByRole("button", {
          name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
        }),
      );
      await user.click(screen.getByText("How we know", { exact: true }));
      const opener = within(
        screen.getByRole("region", { name: "Full saved assessment" }),
      ).getByRole("button", { name: "Atlas launch review ↗" });
      await user.click(opener);
      const dialog = await screen.findByRole("dialog", {
        name: "Original source",
      });
      const stamp = updated ?? created;
      const heading = stamp
        ? `${updated ? "Updated" : "Created"} ${new Date(
            stamp,
          ).toLocaleDateString(undefined, {
            month: "long",
            day: "numeric",
            year: "numeric",
          })}`
        : "Source dates not recorded";
      expect(dialog.querySelector(".source-date")).toHaveTextContent(heading);
      await user.click(within(dialog).getByText("Source details"));
      for (const [label, stamp] of [
        ["Created", created],
        ["Source updated", updated],
        ["Captured", captured],
      ]) {
        const value = within(dialog).getByText(label!).nextElementSibling;
        expect(value).toHaveTextContent(
          stamp ? new Date(stamp).toLocaleString() : "Not recorded",
        );
      }
      await user.click(
        within(dialog).getByRole("button", { name: "Close source" }),
      );
      await user.click(opener);
      const reopened = await screen.findByRole("dialog", {
        name: "Original source",
      });
      expect(reopened.querySelector(".source-date")).toHaveTextContent(heading);
      expect(reopened).toHaveTextContent("The ticket snapshot reports Done.");
    },
  );

  it("lets the grantor revoke the exact accepted authority after confirmation", async () => {
    let grant: (typeof fixtureDelegations)[number] = {
      ...fixtureDelegations[0],
      status: "accepted",
      allowed_actions: ["revoke"],
    };
    const writes: Record<string, unknown>[] = [];
    installApi((path, method, init) => {
      if (path === "/api/delegations" && method === "GET")
        return json(200, { items: [grant] });
      if (
        path === `/api/delegations/${grant.delegation_id}/revoke` &&
        method === "POST"
      ) {
        const body = JSON.parse(String(init?.body));
        expect(body.expected_version).toBe(grant.version);
        writes.push(body);
        grant = {
          ...grant,
          status: "revoked",
          version: grant.version + 1,
          allowed_actions: [],
        };
        return json(200, grant);
      }
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    await user.click(screen.getByText("Goal options"));
    await user.click(
      screen.getByRole("button", { name: "Review delegated permissions" }),
    );
    await user.click(await screen.findByRole("button", { name: "Revoke" }));
    expect(screen.getByText("Revoke this delegated authority?")).toBeVisible();
    expect(writes).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Confirm revoke" }));
    expect(await screen.findByText("revoked")).toBeVisible();
    expect(writes).toHaveLength(1);
    expect(
      screen.queryByRole("button", { name: "Revoke" }),
    ).not.toBeInTheDocument();
  });

  it("keeps a unified contribution receipt through assessment invalidation and later recovery", async () => {
    const focus = fixtureFocus("atlas");
    let submitted: Record<string, unknown> | undefined;
    let saved: Record<string, unknown> | undefined;
    let draftRevision = 0;
    let refreshState = "pending" as "pending" | "running" | "failed";
    let completed = false;
    installApi((path, method, init) => {
      if (path === "/api/ask/threads")
        return json(200, { threads: [], next_cursor: null });
      if (path === "/api/ask/threads/draft")
        return json(200, { draft_revision: ++draftRevision });
      if (path.startsWith("/api/ask/threads/") && submitted && saved)
        return json(200, {
          thread_id: submitted.thread_id,
          goal_id: "atlas",
          title: "The team has a dated update.",
          updated_at: "2026-11-10T00:00:00Z",
          draft: "",
          draft_revision: draftRevision,
          messages: [saved],
        });
      if (path.endsWith("/focus"))
        return json(200, {
          ...focus,
          gap: {
            ...focus.gap,
            assessment_id: completed
              ? "new-assessment"
              : submitted
                ? null
                : focus.gap.assessment_id,
            freshness: submitted && !completed ? "unavailable" : "current",
            refresh_state: submitted && !completed ? refreshState : "idle",
            inquiry_admission: { status: "none", questions: [] },
            supporting_questions: [],
          },
        });
      if (path === "/api/ask" && method === "POST") {
        submitted = JSON.parse(String(init?.body));
        saved = {
          conversation_id: "unified-report",
          query: submitted!.question,
          mode: "quick_answer",
          goal_id: "atlas",
          outcome: "answered",
          answer: "The earlier interpretation must be checked.",
          segments: [],
          message_receipt: {
            report: {
              kind: "update",
              status: "saved_for_processing",
              evidence_id: "original-update",
            },
          },
        };
        return json(200, saved);
      }
      return defaultRoute(path, method, init);
    });
    window.history.replaceState({}, "", "/?view=company&goal=atlas");
    useUI.setState({
      section: "goals",
      homeFilter: "all",
      selectedGoalId: "atlas",
      inspectorOpen: true,
    });
    const { client } = renderApp();
    const user = userEvent.setup();
    await user.click(
      await screen.findByRole("button", {
        name: /Ask Fyralis about/,
      }),
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
      target: { value: "The team has a dated update." },
    });
    await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
    await screen.findByRole("button", { name: "Read your saved report" });
    expect(submitted).toMatchObject({
      message_text: "The team has a dated update.",
      goal_version_id: focus.goal.version_id,
      mode: "auto",
    });
    await user.click(getAskReturn(/^← /));
    expect(
      within(
        screen.getByRole("region", { name: "Where things stand" }),
      ).queryByText("The earlier interpretation must be checked."),
    ).not.toBeInTheDocument();
    await screen.findByText(/A new assessment is queued/);
    for (const [stage, message] of [
      ["running", "The assessment is being updated"],
      ["failed", "The latest assessment could not finish"],
      ["pending", "A new assessment is queued"],
    ] as const) {
      refreshState = stage;
      await act(async () => {
        await client.invalidateQueries({ queryKey: ["focus", "atlas"] });
      });
      await screen.findByText(new RegExp(message));
      expect(
        await screen.findByRole("button", { name: "Conversations" }),
      ).toBeVisible();
      await openRecentConversation(user);
      expect(
        await screen.findByRole("button", { name: "Read your saved report" }),
      ).toBeVisible();
      await user.click(getAskReturn(/^← /));
    }
    completed = true;
    await act(async () => {
      await client.invalidateQueries({ queryKey: ["focus", "atlas"] });
    });
    await waitFor(() =>
      expect(
        screen.queryByText(/A new assessment is queued/),
      ).not.toBeInTheDocument(),
    );
    expect(
      screen.getByRole("region", { name: "Where things stand" }),
    ).toHaveTextContent(focus.gap.brief?.position ?? focus.gap.text ?? "");
    await openRecentConversation(user);
    expect(
      await within(await findAskSurface()).findByText(
        "The earlier interpretation must be checked.",
      ),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Read your saved report" }),
    ).toBeVisible();
  });

  it("keeps a failed focus hidden until its explicit retry succeeds", async () => {
    let reads = 0;
    let release!: (response: Response) => void;
    installApi((path, method, init) => {
      if (!path.endsWith("/focus")) return defaultRoute(path, method, init);
      if (++reads === 1) return json(500, { error: "unavailable" });
      return new Promise<Response>((resolve) => {
        release = resolve;
      });
    });
    renderApp();
    const user = userEvent.setup();
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    await screen.findByText("The saved assessment couldn’t be loaded");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText("Opening the latest assessment…");
    expect(document.querySelector(".brief-answer")).toBeNull();
    expect(
      screen.queryByRole("button", { name: /Follow up on/ }),
    ).not.toBeInTheDocument();
    await act(async () => release(json(200, fixtureFocus("atlas"))));
    expect(
      await screen.findByRole("region", { name: "Where things stand" }),
    ).toHaveTextContent("Legal approval and rollback verification remain.");
    expect(
      screen.queryByText("The saved assessment couldn’t be loaded"),
    ).not.toBeInTheDocument();
  });
  it("loads company updates when requested from a populated personal home", async () => {
    useUI.setState({ section: "home" });
    const focused = fixtureFocus("atlas");
    const fetch = installApi((path, method, init) =>
      path === "/api/company/personal-goals"
        ? json(200, {
            configured: true,
            view: null,
            core: {
              person_name: "Founder",
              publication_sequence: 1,
              coverage: "Recorded links only.",
              graph: { relations: [], routes: [] },
              items: [
                {
                  goal: focused.goal,
                  gap: focused.gap,
                  latest_next: null,
                  relevance: [
                    {
                      kind: "owner",
                      related_goal_id: null,
                      relation_type: null,
                      rationale: null,
                    },
                  ],
                },
              ],
            },
          })
        : defaultRoute(path, method, init),
    );
    renderApp();
    await screen.findByRole("article", {
      name: "Atlas is live for enterprise customers",
    });
    expect(
      fetch.mock.calls.some(([path]) =>
        String(path).startsWith("/api/company/cards"),
      ),
    ).toBe(false);
    await userEvent
      .setup()
      .click(
        (await screen.findAllByRole("button", { name: "Company updates" }))[0],
      );
    await screen.findAllByRole("button", { name: "Open goal" });
    expect(
      fetch.mock.calls.some(([path]) =>
        String(path).startsWith("/api/company/cards"),
      ),
    ).toBe(true);
  });
  it("explains when both company updates sources are denied without offering a retry", async () => {
    installApi((path, method, init) =>
      path === "/api/company/cards" || path === "/api/company/context"
        ? json(403, { error: "goal_read_denied" })
        : defaultRoute(path, method, init),
    );
    renderApp();
    const user = userEvent.setup();
    await user.click(
      (await screen.findAllByRole("button", { name: "Company updates" }))[0],
    );
    const panel = await screen.findByRole("main", { name: "Company updates" });
    expect(
      await within(panel).findByText(
        "Company updates are unavailable for this account.",
      ),
    ).toBeVisible();
    expect(
      within(panel).queryByRole("button", { name: "Try again" }),
    ).toBeNull();
    expect(
      within(panel).queryByRole("textbox", { name: "Find company updates" }),
    ).toBeNull();
  });

  it.each(["goal updates", "company records"] as const)(
    "retries transient %s while explaining the other source is denied",
    async (source) => {
      const goals = source === "goal updates";
      const retryPath = goals ? "/api/company/cards" : "/api/company/context";
      const deniedPath = goals ? "/api/company/context" : "/api/company/cards";
      let attempts = 0;
      let recovered = false;
      installApi((path, method, init) => {
        if (path === deniedPath)
          return json(403, { error: "goal_read_denied" });
        if (path === retryPath) {
          attempts++;
          if (!recovered) return json(503, { error: "temporary_unavailable" });
          if (!goals)
            return json(200, {
              state_changes: fixtureCompany.state_changes,
              capabilities: [],
              next_cursor: null,
              complete: true,
            });
        }
        return defaultRoute(path, method, init);
      });
      renderApp();
      const user = userEvent.setup();
      await user.click(
        (await screen.findAllByRole("button", { name: "Company updates" }))[0],
      );
      const panel = await screen.findByRole("main", {
        name: "Company updates",
      });
      const unavailable = goals ? "Company records" : "Goal updates";
      expect(
        await within(panel).findByText(
          `${unavailable} are unavailable for this account.`,
        ),
      ).toBeVisible();
      const retry = await within(panel).findByRole("button", {
        name: "Try again",
      });
      const failedAttempts = attempts;
      recovered = true;
      await user.click(retry);
      const feed = within(panel).getByRole("feed");
      expect(
        (await within(feed).findAllByRole("article")).length,
      ).toBeGreaterThan(0);
      expect(attempts).toBe(failedAttempts + 1);
      expect(
        within(panel).queryByRole("button", { name: "Try again" }),
      ).toBeNull();
    },
  );

  it("retains a deep-linked goal when returning to a catalog that has not reached it yet", async () => {
    window.history.replaceState(
      {},
      "",
      "/?view=company&filter=assessed&goal=atlas",
    );
    useUI.setState({
      section: "goals",
      selectedGoalId: "atlas",
      inspectorOpen: true,
    });
    let pages = 0;
    installApi((path, method, init) => {
      // Both catalog reads must describe the same deliberately incomplete page.
      if (path === "/api/goals" && method === "GET")
        return json(200, {
          ...fixtureCompany.goal_index,
          goals: fixtureCompany.goal_index.goals.filter(
            (goal) => goal.goal_id !== "atlas",
          ),
          next_cursor: "next",
        });
      if (path !== "/api/company/cards")
        return defaultRoute(path, method, init);
      if (++pages === 1)
        return json(200, {
          ...fixtureCompany,
          goal_index: {
            goals: fixtureCompany.goal_index.goals.filter(
              (goal) => goal.goal_id !== "atlas",
            ),
            next_cursor: "next",
          },
        });
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () =>
          reject(init.signal!.reason),
        );
      });
    });
    const { client, unmount } = renderApp();
    await screen.findByRole("region", {
      name: "Path to completion",
    });
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Back to company goals" }));
    const recent = await screen.findByRole("button", {
      name: "Atlas is live for enterprise customers",
    });
    await userEvent.setup().click(recent);
    expect(
      await screen.findByRole("region", {
        name: "Path to completion",
      }),
    ).toBeVisible();
    unmount();
    client.clear();
  });

  it("opens goal evidence without requesting object-wide State history", async () => {
    const fetch = installApi(defaultRoute);
    const user = userEvent.setup();
    renderApp();
    await user.type(
      await screen.findByRole("textbox", { name: "Search Goals" }),
      "Atlas",
    );
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    await screen.findByRole("region", { name: "Where things stand" });
    await user.click(screen.getByText("How we know"));
    const focusCalls = fetch.mock.calls
      .map(([path]) => String(path))
      .filter((path) => path.includes("/focus"));
    expect(focusCalls.length).toBeGreaterThan(0);
    expect(
      focusCalls.every((path) => path.endsWith("/focus?context=brief")),
    ).toBe(true);
    expect(
      screen.queryByText("Inspect broader company records"),
    ).not.toBeInTheDocument();
  });

  it("opens the latest saved company advice from an empty personal Home without creating an assignment or a new answer", async () => {
    useUI.setState({ section: "home" });
    const company = {
      thread_id: "saved-company",
      goal_id: null,
      title: "Where should we focus?",
      updated_at: "2026-11-08T12:00:00Z",
    };
    const focused = {
      ...company,
      thread_id: "goal-only",
      goal_id: "atlas",
      updated_at: "2026-11-09T12:00:00Z",
    };
    const answer = {
      conversation_id: "saved-company-answer",
      thread_id: company.thread_id,
      goal_id: null,
      query: company.title,
      status: "completed",
      mode: "quick_answer",
      answer: "Confirm the next plant maintenance window.",
    };
    const fetch = installApi((path, method, init) => {
      if (path === "/api/ask/threads")
        return json(200, { threads: [focused, company], next_cursor: null });
      if (path === "/api/ask/threads/saved-company")
        return json(200, {
          ...company,
          draft: "",
          draft_revision: 0,
          messages: [answer],
        });
      return defaultRoute(path, method, init);
    });

    renderApp();
    const advice = await screen.findByRole("button", {
      name: "Read saved company advice",
    });
    expect(screen.getByText(company.title)).toBeVisible();
    expect(screen.getByText(/Company-wide · Saved/)).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Browse company updates" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("group", { name: "Saved company assessments" }),
    ).toBeNull();
    await userEvent.setup().click(advice);
    const chat = await findAskSurface();
    expect(await within(chat).findByText(answer.answer)).toBeVisible();
    expect(
      fetch.mock.calls.some(([url]) =>
        String(url).includes("/ask/threads/goal-only"),
      ),
    ).toBe(false);
    expect(fetch.mock.calls.some(([, init]) => init?.method === "POST")).toBe(
      false,
    );
  });

  it("puts priorities help in a tooltip and opens Goals and Company updates from Home", async () => {
    useUI.setState({ section: "home" });
    const fetch = installApi((path, method, init) =>
      path === "/api/company/personal-goals"
        ? json(200, {
            configured: true,
            person_id: "person-founder",
            view: null,
          })
        : defaultRoute(path, method, init),
    );
    renderApp();
    expect(
      await screen.findByRole("heading", {
        name: /Your priorities|Start with a goal/,
      }),
    ).toBeVisible();
    expect(
      await screen.findByText(/Your personal priorities aren’t available yet/),
    ).toBeVisible();
    expect(
      fetch.mock.calls.some(([path]) =>
        String(path).startsWith("/api/company/cards"),
      ),
    ).toBe(false);
    const user = userEvent.setup();
    const help = screen.getByRole("button", {
      name: "How personal priorities work",
    });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    await user.hover(help);
    expect(screen.getByRole("tooltip")).toHaveTextContent(
      /Fyralis uses recorded ownership, involvement and requests/,
    );
    await user.unhover(help);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    act(() => help.focus());
    expect(screen.getByRole("tooltip")).toBeVisible();
    await user.keyboard("{Escape}");
    expect(help).toHaveFocus();
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    expect(
      screen.queryByText("Browse saved company context"),
    ).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Browse company updates" }),
    );
    const updates = await screen.findByRole("main", {
      name: "Company updates",
    });
    expect(updates).toBeVisible();
    await user.click(
      within(updates).getByRole("button", {
        name: "Close notifications workspace",
      }),
    );
    await user.click(
      screen.getByRole("button", { name: "Browse company goals" }),
    );
    expect(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    ).toBeVisible();
    expect(useUI.getState().section).toBe("goals");
  });
  beforeEach(() => {
    window.history.replaceState({}, "", "/");
    useUI.setState({
      section: "goals",
      selectedGoalId: undefined,
      inspectorOpen: false,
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
      if (path === "/api/company/cards")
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
    await user.click(screen.getByRole("button", { name: "Today" }));
    expect(screen.queryByRole("button", { name: "Decisions" })).toBeNull();
    expect(
      screen.getByRole("button", { name: "Browse company goals" }),
    ).toBeVisible();
    expect(screen.queryByRole("region", { name: "Needs you" })).toBeNull();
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
    expect(
      await screen.findByRole("heading", { name: "Company goals" }),
    ).toBeVisible();
  });

  it.each([403, 503])(
    "keeps searched goals while reading, withdraws them on %s and recovers by explicit retry",
    async (status) => {
      let companyCalls = 0;
      let release: ((response: Response) => void) | undefined;
      installApi((path, method, init) => {
        if (path === "/api/company/cards" && ++companyCalls === 2)
          return new Promise<Response>((resolve) => {
            release = resolve;
          });
        return defaultRoute(path, method, init);
      });
      const user = userEvent.setup();
      renderApp();
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      });
      await user.type(screen.getByLabelText("Search Goals"), "Atlas");
      await waitFor(() => expect(release).toBeDefined());
      expect(
        screen.getByRole("button", {
          name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
        }),
      ).toBeVisible();
      expect(screen.getByRole("status")).toHaveTextContent(
        "Searching company goals…",
      );
      expect(screen.getByLabelText("Search Goals")).toHaveValue("Atlas");
      await act(async () => release!(json(status, { error: "unavailable" })));
      await screen.findByText(/Your Goals could not be loaded/);
      expect(
        screen.queryByRole("button", {
          name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
        }),
      ).not.toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Retry" }));
      expect(
        await screen.findByRole("button", {
          name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
        }),
      ).toBeVisible();
      expect(screen.getByLabelText("Search Goals")).toHaveValue("Atlas");
    },
  );

  it("recovers from company failure and reads decisions through Home", async () => {
    let companyCalls = 0;
    installApi((path, method, init) => {
      if (path === "/api/company/cards" && companyCalls++ === 0)
        return json(503, { error: "goal_read_unavailable" });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await user.click(await screen.findByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Today" }));
    await user.click(screen.getByRole("button", { name: "Decisions" }));
    expect(
      screen.getByRole("region", { name: "Decisions to review" }),
    ).toBeVisible();
  });

  it("refreshes server projections when the authenticated event stream invalidates them", async () => {
    let companyCalls = 0;
    let waitingCalls = 0;
    let release!: (response: Response) => void;
    const events = new Promise<Response>((resolve) => {
      release = resolve;
    });
    const fetch = installApi((path, method, init) => {
      if (path === "/api/company/cards") companyCalls += 1;
      if (path === "/api/waiting-on-you") waitingCalls += 1;
      if (path === "/api/events") return events;
      return defaultRoute(path, method, init);
    });
    renderApp();
    await screen.findByRole("article", {
      name: "Atlas is live for enterprise customers",
    });
    await waitFor(() => expect(waitingCalls).toBeGreaterThanOrEqual(1));
    const eventRead = fetch.mock.calls.find(
      ([path]) => String(path) === "/api/events",
    );
    expect(eventRead?.[1]?.credentials).toBe("same-origin");
    await act(async () =>
      release(
        new Response(
          'event: invalidate\ndata: {"publication_sequence":10}\n\nevent: invalidate\ndata: {"publication_sequence":11}\n\n',
          { headers: { "Content-Type": "text/event-stream" } },
        ),
      ),
    );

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
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    );
    expect(
      await screen.findByText(/The saved assessment couldn’t be loaded/),
    ).toBeVisible();
    await user.click(screen.getByText("How we know"));
    expect(
      screen.getByText("Action outcomes could not be read."),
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
      if (path === "/api/company/cards")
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
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Healthy Goal$/,
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: /^Open (?:goal: )?Achieved Goal$/ }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: /^Open (?:goal: )?Unknown Goal$/ }),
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
                  parent_effect: "Customer adoption improves",
                  observation_basis: "Measure customer adoption",
                  evaluation_horizon: "After October 1",
                },
              },
            },
            status,
            latest_assessment:
              index === 0
                ? null
                : {
                    assessment_id: `assessment-${index}`,
                    status: "completed",
                    freshness: "current",
                    answer: {
                      goal_outcome: {
                        execution_outcome: "completed",
                        execution_summary: "The action was performed.",
                        immediate_effect: {
                          status: "supported",
                          summary: "The immediate change was observed.",
                        },
                        parent_effect: {
                          status: "not_supported",
                          summary: "Customer adoption stayed flat.",
                        },
                        observation_sufficiency:
                          "Comparable measurement is available.",
                        concurrent_changes: "No concurrent changes recorded.",
                        disposition: "settle",
                        disposition_reason: "Effect assessed.",
                      },
                    },
                  },
          })),
        });
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    );

    expect(
      await screen.findByText("The effect has not been assessed yet."),
    ).toBeVisible();
    expect(screen.getAllByText("Benefit not established")).toHaveLength(2);
    expect(screen.getAllByText("Customer adoption stayed flat.")).toHaveLength(
      2,
    );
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
      (
        await screen.findAllByRole("button", {
          name: /Ask about your company/i,
        })
      )[0],
    );
    const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
    await user.type(input, "What changed?");
    await user.keyboard("{Enter}");

    expect(
      await screen.findByText(
        "The reply could not be completed. Your writing is preserved.",
      ),
    ).toBeVisible();
    expect(input).toHaveValue("What changed?");
  });

  it("keeps source retry and parent-decision focus when the original source control disappears", async () => {
    let decisionFails = false;
    let sourceReads = 0;
    installApi((path, method, init) => {
      if (path === "/api/decisions/atlas-route" && decisionFails)
        return json(503, { error: "unavailable" });
      if (path === "/api/evidence/atlas-legal-review") {
        if (++sourceReads === 2) return json(503, { error: "unavailable" });
        return json(200, fixtureEvidence["atlas-legal-review"]);
      }
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    const { client } = renderApp();
    const atlas = await screen.findByRole("article", {
      name: "Atlas is live for enterprise customers",
    });
    await user.click(within(atlas).getByText("Preview"));
    await user.click(
      await screen.findByRole("button", {
        name: /Your decision · Choose Atlas certification route/,
      }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Decision source 1" }),
    );
    const drawer = screen.getByRole("dialog", { name: "Original source" });
    await waitFor(() =>
      expect(drawer.querySelector(".source-content")).toHaveTextContent(
        fixtureEvidence["atlas-legal-review"].content,
      ),
    );
    await act(async () => {
      await client.refetchQueries({
        queryKey: ["evidence", "atlas-legal-review"],
      });
    });
    expect(await within(drawer).findByRole("alert")).toHaveTextContent(
      "This source could not be loaded.",
    );
    expect(
      within(drawer).queryByText(fixtureEvidence["atlas-legal-review"].content),
    ).not.toBeInTheDocument();
    await user.click(within(drawer).getByRole("button", { name: "Try again" }));
    await waitFor(() =>
      expect(drawer.querySelector(".source-content")).toHaveTextContent(
        fixtureEvidence["atlas-legal-review"].content,
      ),
    );
    await waitFor(() => expect(drawer).toHaveFocus());
    decisionFails = true;
    await act(async () => {
      await client.refetchQueries({ queryKey: ["decision", "atlas-route"] });
    });
    await user.click(
      within(drawer).getByRole("button", { name: "Close source" }),
    );
    const decisionPanel = screen.getByRole("dialog", {
      name: "Decision workspace",
    });
    await waitFor(() => expect(decisionPanel).toHaveFocus());
    expect(within(decisionPanel).getByRole("alert")).toHaveTextContent(
      "This decision could not be loaded.",
    );
    decisionFails = false;
    await user.click(
      within(decisionPanel).getByRole("button", { name: "Try again" }),
    );
    await within(decisionPanel).findByRole("button", {
      name: "Decision source 1",
    });
    await waitFor(() => expect(decisionPanel).toHaveFocus());
  });

  it("recovers a stale decision version and records an explicitly corrected choice", async () => {
    let version = 1;
    let attempts = 0;
    installApi((path, method, init) => {
      if (path === "/api/decisions/atlas-route" && method === "GET")
        return json(200, { ...fixtureDecision, version });
      if (path.endsWith("/commit") && method === "POST") {
        if (++attempts === 1) {
          version = 2;
          return json(409, { error: "decision_conflict" });
        }
        const body = JSON.parse(String(init?.body));
        expect(body.expected_version).toBe(2);
        expect(body.chosen_option_id).toBe("certify");
        return json(200, {
          ...fixtureDecision,
          version: 3,
          status: "committed",
          chosen_option_id: "certify",
        });
      }
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    renderApp();
    const atlas = await screen.findByRole("article", {
      name: "Atlas is live for enterprise customers",
    });
    await user.click(within(atlas).getByText("Preview"));
    await user.click(
      await screen.findByRole("button", {
        name: /Your decision · Choose Atlas certification route/,
      }),
    );
    await user.click(
      await screen.findByRole("button", {
        name: /Request a formal launch exception review/i,
      }),
    );
    await user.click(screen.getByRole("button", { name: "Confirm choice" }));
    expect(
      await screen.findByText(
        "The decision changed. Refresh its options before choosing again.",
      ),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Confirm choice" }),
    ).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Refresh decision" }));
    await waitFor(() =>
      expect(screen.queryByText("Record this choice?")).not.toBeInTheDocument(),
    );
    const corrected = await screen.findByRole("button", {
      name: /Wait for full certification/,
    });
    await user.click(corrected);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(corrected).toHaveFocus());
    await user.click(corrected);
    await user.click(screen.getByRole("button", { name: "Confirm choice" }));
    expect(
      await screen.findByRole("status", { name: "Decision recorded" }),
    ).toHaveTextContent("Wait for full certification.");
    expect(attempts).toBe(2);
  });

  it("reports a failed pin beside the control and preserves other attention on successful retry", async () => {
    let pinned = true;
    let attempts = 0;
    installApi((path, method, init) => {
      if (path === "/api/company/cards")
        return json(200, {
          ...fixtureCompany,
          attention: [
            ...fixtureCompany.attention,
            ...(pinned
              ? [
                  {
                    goal_id: "atlas",
                    source: "pinned",
                    reason: "Pinned by you.",
                  },
                ]
              : []),
          ],
        });
      if (path.endsWith("/home-preference")) {
        if (++attempts === 1) return json(503, { error: "unavailable" });
        const body = JSON.parse(String(init?.body));
        pinned = body.pinned;
        return json(200, { goal_id: "atlas", pinned });
      }
      return defaultRoute(path, method, init);
    });
    const user = userEvent.setup();
    const { client } = renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    await user.click(screen.getByText("Goal options"));
    await user.click(await screen.findByRole("button", { name: "Unpin goal" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The pin could not be saved",
    );
    await user.click(screen.getByRole("button", { name: "Unpin goal" }));
    expect(await screen.findByText("Pin removed.")).toBeVisible();
    expect(
      client
        .getQueryData<{ pages: (typeof fixtureCompany)[] }>([
          "company",
          "",
          false,
        ])
        ?.pages[0].attention.filter((item) => item.source === "fyralis"),
    ).toEqual(fixtureCompany.attention);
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
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    );
    expect(
      await screen.findByText("Saved approaches couldn’t be loaded."),
    ).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Retry saved approaches" }),
    );
    expect(
      await screen.findByRole("button", { name: "Retry saved approaches" }),
    ).toBeEnabled();
    await user.click(screen.getByText("Goal options"));
    await user.click(
      screen.getByRole("button", { name: "Review delegated permissions" }),
    );
    expect(
      await screen.findByText(
        "Delegated authority is temporarily unavailable.",
      ),
    ).toBeVisible();
    await user.click(screen.getByLabelText("Close delegations workspace"));
    await user.click(
      (await screen.findAllByRole("button", { name: /Company updates/ }))[0],
    );
    await user.click(
      await screen.findByRole("button", { name: "Mark latest read" }),
    );
    expect(
      await screen.findByText("The read status could not be saved. Try again."),
    ).toBeVisible();
  });

  it("withdraws a late read from an earlier login without resetting the authenticated workspace", async () => {
    let deliverEarlierRead!: (reply: Response) => void;
    let sessionReads = 0;
    let earlier = true;
    installApi((path, method, init) => {
      if (path === "/api/session") sessionReads++;
      if (path === "/api/waiting-on-you" && earlier) {
        return new Promise((resolve) => {
          deliverEarlierRead = resolve;
        });
      }
      return defaultRoute(path, method, init);
    });
    const { client } = renderApp();
    await waitFor(() => expect(deliverEarlierRead).toBeTypeOf("function"));
    const current = client.getQueryData<ProductSession>(["session"])!;
    const before = sessionReads;
    earlier = false;
    await act(async () => {
      activateBrowserSession(current);
      deliverEarlierRead(json(200, { items: [] }));
    });
    expect(sessionReads).toBe(before);
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Company" }));
    expect(
      await screen.findByRole("main", { name: "Your company goals" }),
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
      if (path === "/api/company/cards")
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

    await user.click(
      await screen.findByText("Account", { selector: ".account-label" }),
    );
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
    await screen.findByRole("heading", { name: "Company goals" });

    await user.keyboard("{Meta>}k{/Meta}");
    expect(getAskSurface()).toBeVisible();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(queryAskSurface()).not.toBeInTheDocument());
  });
});

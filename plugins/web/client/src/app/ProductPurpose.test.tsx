import { findAskSurface } from "../test/askSurface";
import { GoalConversationDock } from "../test/GoalConversationDock";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import type { ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { GoalConversation } from "./GoalConversation";
import { GoalDraftProvider } from "./GoalDrafts";
import { createPreviewApi } from "../preview/api";
import { createScenario } from "../preview/scenario";
import { useUI } from "../state/ui";
import { sourceReading } from "./SourceReading";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function renderProduct(node: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const view = render(node, {
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>
        <GoalDraftProvider>{children}</GoalDraftProvider>
      </QueryClientProvider>
    ),
  });
  return { ...view, client };
}
function app() {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(preview.fetch);
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  return {
    preview,
    fetch,
    user: userEvent.setup(),
    start: () => renderProduct(<App />),
  };
}

function requestsApp(roles = ["request"]) {
  const context = app();
  const { preview, fetch } = context;
  fetch.mockImplementation(async (input, init) => {
    const path = new URL(String(input), location.origin).pathname;
    const json = (body: unknown) =>
      new Response(JSON.stringify(body), {
        headers: { "Content-Type": "application/json" },
      });
    if (path === "/api/capability-requests")
      return json({
        actor_object_id: "synthetic-alex",
        actor_name: "Alex Morgan",
        roles,
        items: [],
      });
    if (path === "/api/capabilities") return json({ items: [] });
    const response = await preview.fetch(input, init);
    if (path === "/api/session") {
      const session = await response.json();
      return json({
        ...session,
        operations: {
          ...session.operations,
          work: false,
          capability_requests: true,
        },
        capability_provider_options: [
          { object_id: "rook", name: "Rook Systems" },
        ],
      });
    }
    return response;
  });
  return context;
}

it("separates original Goal sources from every recorded assessment source and opens the fourth brief source", async () => {
  const { preview, user, fetch, start } = app();
  useUI.setState({ section: "goals" });
  const focus = preview.data.focuses.atlas;
  focus.goal.source_evidence_ids = ["original-goal"];
  preview.data.goals.find((g) => g.goal_id === "atlas")!.source_evidence_ids = [
    "original-goal",
  ];
  focus.gap.brief!.evidence_ids = ["brief-1", "brief-2", "brief-3", "brief-4"];
  const cited = focus.gap.answer!.segments[0];
  cited.citations = [
    { ...cited.citations[0], evidence_id: "assessment-citation" },
  ];
  for (const condition of focus.gap.conditions) {
    condition.evidence_ids = ["condition-source"];
    for (const intervention of condition.interventions ?? [])
      intervention.evidence_ids = ["intervention-source"];
  }
  for (const id of [
    "original-goal",
    "brief-1",
    "brief-2",
    "brief-3",
    "brief-4",
    "assessment-citation",
    "condition-source",
    "intervention-source",
  ])
    preview.data.evidence[id] = {
      evidence_id: id,
      kind: "event",
      content: `Synthetic source: ${id}`,
      source_locator: `preview://${id}`,
      source_item_key: id,
      source_created_at: null,
      recorded_at: "2026-10-17T12:00:00Z",
    };
  start();
  await user.selectOptions(
    await screen.findByRole("combobox", { name: "Filter company goals" }),
    "all",
  );
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await screen.findByRole("button", {
    name: /^Required for\s*Turn enterprise trials into customers/,
  });
  await user.click(screen.getByText("How we know"));
  const originals = screen.getByRole("region", {
    name: "Original Goal sources",
  });
  expect(within(originals).getAllByRole("button")).toHaveLength(1);
  const assessment = screen.getByRole("region", {
    name: "Full saved assessment",
  });
  await user.click(
    within(assessment).getByRole("button", {
      name: "Source 4",
    }),
  );
  const source = await screen.findByRole("dialog", { name: "Original source" });
  expect(
    await within(source).findByText("Synthetic source: brief-4", {
      selector: "p",
    }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.some(([path]) =>
      String(path).endsWith("/evidence/brief-4"),
    ),
  ).toBe(true);
  await user.click(
    within(source).getByRole("button", { name: "Close source" }),
  );
  const buttons = within(assessment).getAllByRole("button");
  expect(buttons).toHaveLength(7);
  for (const button of buttons) {
    await user.click(button);
    const opened = await screen.findByRole("dialog", {
      name: "Original source",
    });
    await within(opened).findByText(/^Synthetic source:/, { selector: "p" });
    await user.click(
      within(opened).getByRole("button", { name: "Close source" }),
    );
  }
  const openedIds = new Set(
    fetch.mock.calls
      .map(([path]) => /\/evidence\/([^/?]+)/.exec(String(path))?.[1])
      .filter(Boolean),
  );
  expect(openedIds).toEqual(
    new Set([
      "brief-1",
      "brief-2",
      "brief-3",
      "brief-4",
      "assessment-citation",
      "condition-source",
      "intervention-source",
    ]),
  );
});

it("keeps required Goal navigation once with its relationship meaning", async () => {
  const { user, start } = app();
  useUI.setState({ section: "goals" });
  start();
  await user.selectOptions(
    await screen.findByRole("combobox", { name: "Filter company goals" }),
    "all",
  );
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  const related = await screen.findByRole("button", {
    name: /^Required for\s*Turn enterprise trials into customers/,
  });
  const toolbar = document.querySelector(".goal-quick-actions")!;
  expect(within(toolbar as HTMLElement).getAllByRole("button")).toHaveLength(1);
  expect(
    within(toolbar as HTMLElement).getByRole("button", {
      name: "Conversations",
    }),
  ).toBeVisible();
  expect(related).toHaveAccessibleName(
    "Required for Turn enterprise trials into customers",
  );
  await user.click(screen.getByText("How we know"));
  expect(document.querySelector(".goal-brief-meta")).toHaveTextContent(
    "Required for Turn enterprise trials into customers",
  );
  await user.click(related);
  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Turn enterprise trials into customers",
    }),
  ).toBeVisible();
});

it("opens a focused follow-up instead of an empty assessment disclosure and preserves writing", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.text = focus.gap.brief!.position;
  focus.gap.answer!.segments = [];
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  renderProduct(
    <GoalConversationDock
      goal={focus.goal}
      gap={focus.gap}
      canAsk
      onOpenEvidence={vi.fn()}
      onRefresh={vi.fn()}
    />,
  );
  await user.click(screen.getByRole("button", { name: "Ask Fyralis" }));
  const input = screen.getByRole("textbox", {
    name: "Ask Fyralis",
  });
  expect(input).toHaveFocus();
  expect(
    screen.getByRole("group", { name: "Explore this goal" }),
  ).toBeVisible();
  expect(screen.queryByText(/More context/)).toBeNull();
  await user.type(input, "Keep my question for Noah.");
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  await user.click(screen.getByRole("button", { name: "Ask Fyralis" }));
  const resumed = screen.getByRole("textbox", {
    name: "Ask Fyralis",
  });
  expect(resumed).toHaveValue("Keep my question for Noah.");
  expect(resumed).toHaveFocus();
  expect(
    fetch.mock.calls.every(
      ([, init]) => !init?.method || init.method === "GET",
    ),
  ).toBe(true);
});

it("keeps real assessment detail readable before the follow-up field", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.text = "A fuller recorded assessment with the original wording.";
  focus.gap.answer!.segments = [];
  const user = userEvent.setup();
  renderProduct(
    <GoalConversation
      goal={focus.goal}
      gap={focus.gap}
      canAsk
      onOpenEvidence={vi.fn()}
      onRefresh={vi.fn()}
    />,
  );
  const open = screen.getByText("How we know", { exact: true });
  await user.click(open);
  expect(screen.getByText(focus.gap.text)).toBeVisible();
  expect(open).toHaveFocus();
});

it("preserves a private work-request form across main-view navigation", async () => {
  const { user, start } = requestsApp();
  start();
  await user.click(
    await screen.findByRole("button", { name: "Delivery requests" }),
  );
  await screen.findByText("No requests yet.");
  await user.click(screen.getByRole("button", { name: "New request" }));
  await user.type(
    screen.getByRole("textbox", { name: "Requested outcome" }),
    "Prepare the private board packet.",
  );
  await user.click(screen.getByRole("button", { name: "Today" }));
  await user.click(screen.getByRole("button", { name: "Delivery requests" }));
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue("Prepare the private board packet.");
});

it("shows one foreground Ask answer and returns to the work-request draft", async () => {
  const { user, start, fetch } = requestsApp();
  start();
  await user.click(
    await screen.findByRole("button", { name: "Delivery requests" }),
  );
  await screen.findByText("No requests yet.");
  await user.click(screen.getByRole("button", { name: "New request" }));
  await user.type(
    screen.getByRole("textbox", { name: "Requested outcome" }),
    "Keep these request terms.",
  );
  const requests = document.querySelector<HTMLElement>(
    "main.capability-workspace",
  )!;
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  await user.type(
    screen.getByRole("textbox", { name: "Ask Fyralis" }),
    "Tell me about Atlas.{Enter}",
  );
  const answer = await findAskSurface();
  await within(answer).findByText("Tell me about Atlas.", {
    selector: ".conversation-question",
  });
  expect(requests).not.toBeVisible();
  expect(within(answer).getByRole("button", { name: /^← / })).toHaveTextContent(
    "Your company",
  );
  await user.click(within(answer).getByRole("button", { name: /^← / }));
  expect(requests).toBeVisible();
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue("Keep these request terms.");
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

it("does not classify an unknown source kind as a document", () => {
  expect(
    sourceReading({
      evidence_id: "event",
      kind: "event",
      content: "A recorded update.",
      source_locator: "preview://event",
      source_item_key: "event",
      source_created_at: null,
      recorded_at: "2026-10-17T12:00:00Z",
    }).title,
  ).toBe("Source");
});

it("omits an empty conversation when there is neither more detail nor permission to ask", () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.text = focus.gap.brief!.position;
  focus.gap.answer!.segments = [];
  renderProduct(
    <GoalConversation
      goal={focus.goal}
      gap={focus.gap}
      canAsk={false}
      onOpenEvidence={vi.fn()}
      onRefresh={vi.fn()}
    />,
  );
  expect(screen.queryByRole("button")).toBeNull();
});

it("retains private writing when Ask becomes unavailable and makes it usable again when restored", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.text = focus.gap.brief!.position;
  focus.gap.answer!.segments = [];
  const element = (canAsk: boolean) => (
    <GoalConversationDock
      goal={focus.goal}
      gap={focus.gap}
      canAsk={canAsk}
      onOpenEvidence={vi.fn()}
      onRefresh={vi.fn()}
    />
  );
  const view = renderProduct(element(true));
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Ask Fyralis" }));
  await user.type(screen.getByRole("textbox"), "Keep this thought.");
  view.rerender(element(false));
  expect(screen.getByRole("textbox")).toHaveValue("Keep this thought.");
  expect(screen.getByRole("textbox")).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  await user.click(screen.getByRole("button", { name: "Ask Fyralis" }));
  expect(screen.getByRole("textbox")).toHaveValue("Keep this thought.");
  view.rerender(element(true));
  expect(screen.getByRole("textbox")).toBeEnabled();
  expect(screen.getByRole("button", { name: "Send follow-up" })).toBeEnabled();
});

it("preserves a prepared handoff for an accept-only actor and requires restored request access before creation", async () => {
  const roles = ["accept"];
  const { user, fetch, start } = requestsApp(roles);
  start();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", { name: /Review blocker: Review Maya/ }),
  );
  await user.click(
    screen.getByRole("button", { name: "Prepare work request" }),
  );
  expect(
    await screen.findByText(/Creating a request requires request permission/),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "New request" })).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Review request" })).toBeNull();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).startsWith("/api/capability-requests") &&
        init?.method === "POST",
    ),
  ).toHaveLength(0);
  roles.push("request");
  await user.click(screen.getByRole("button", { name: "Check access again" }));
  expect(
    await screen.findByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue(
    "Review Maya’s recovery commitments before the October 20 renewal call.",
  );
  expect(screen.getByRole("button", { name: "Review request" })).toBeVisible();
});

it("keeps private writing visible and focused while background access is checked", async () => {
  const { user, fetch, start } = requestsApp();
  const { client } = start();
  await user.click(
    await screen.findByRole("button", { name: "Delivery requests" }),
  );
  await screen.findByText("No requests yet.");
  await user.click(screen.getByRole("button", { name: "New request" }));
  const input = screen.getByRole("textbox", { name: "Requested outcome" });
  fireEvent.change(input, {
    target: { value: "Keep this private specification. 東京" },
  });
  input.focus();
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const base = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (url, init) => {
    if (
      new URL(String(url), location.origin).pathname ===
      "/api/capability-requests"
    )
      await held;
    return base(url, init);
  });
  const refresh = client.invalidateQueries({ queryKey: ["operations"] });
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Review request" }),
    ).toBeDisabled(),
  );
  expect(input).toBeVisible();
  expect(input).toHaveFocus();
  expect(input).toHaveValue("Keep this private specification. 東京");
  release();
  await refresh;
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Review request" }),
    ).toBeEnabled(),
  );
  expect(input).toHaveFocus();
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("prepares work from the exact goal and protects an existing request draft on a second handoff", async () => {
  const { user, fetch, start } = requestsApp();
  start();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", { name: /Review blocker: Review Maya/ }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Prepare work request" }),
  );
  const outcome = await screen.findByRole("textbox", {
    name: "Requested outcome",
  });
  expect(outcome).toHaveValue(
    "Review Maya’s recovery commitments before the October 20 renewal call.",
  );
  await user.click(screen.getByText("Delivery details", { exact: true }));
  expect(
    (
      screen.getByRole("textbox", {
        name: "Specification",
      }) as HTMLTextAreaElement
    ).value,
  ).toContain("Keep Acme’s renewal on track");
  expect(
    (
      screen.getByRole("textbox", {
        name: "Specification",
      }) as HTMLTextAreaElement
    ).value,
  ).toContain("\n\n");
  fireEvent.change(outcome, {
    target: { value: "Keep my exact private request." },
  });
  await user.click(screen.getByRole("button", { name: "Return to goal" }));
  await screen.findByRole("main", { name: "Goal detail" });
  expect(
    screen.getByRole("button", { name: "Back to work requests" }),
  ).toBeVisible();
  await user.click(
    await screen.findByRole("button", { name: /Review blocker: Review Maya/ }),
  );
  await user.click(
    screen.getByRole("button", { name: "Prepare work request" }),
  );
  await user.click(await screen.findByRole("button", { name: "Keep editing" }));
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue("Keep my exact private request.");
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("names provider agreements Delivery requests and keeps them available without Work execution", async () => {
  const { user, start } = requestsApp();
  start();
  await user.click(
    await screen.findByRole("button", { name: "Delivery requests" }),
  );
  expect(
    await screen.findByRole("heading", { name: "Delivery requests", level: 1 }),
  ).toBeVisible();
  expect(
    screen.getByText(
      "Agree on what will be delivered and how you’ll accept it.",
    ),
  ).toBeVisible();
  expect(screen.queryByRole("button", { name: "Work" })).toBeNull();
  expect(window.location.search).toBe("?view=requests");
});

it("protects private Work-request writing from refresh and sign-out while keeping it usable", async () => {
  const { user, fetch, start } = requestsApp();
  start();
  await user.click(
    await screen.findByRole("button", { name: "Delivery requests" }),
  );
  await screen.findByText("No requests yet.");
  await user.click(screen.getByRole("button", { name: "New request" }));
  await user.type(
    screen.getByRole("textbox", { name: "Requested outcome" }),
    "Keep my unsent board packet request.",
  );
  const unload = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(unload);
  expect(unload.defaultPrevented).toBe(true);
  await user.click(screen.getByText("Account", { exact: true }));
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  const guard = await screen.findByRole("dialog", { name: "Unsent drafts" });
  await user.click(
    within(guard).getByRole("button", { name: "Return to Work requests" }),
  );
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue("Keep my unsent board packet request.");
  expect(
    fetch.mock.calls.filter(
      ([path, init]) =>
        String(path) === "/api/session" && init?.method === "DELETE",
    ),
  ).toHaveLength(0);
  await user.clear(screen.getByRole("textbox", { name: "Requested outcome" }));
  const cleanUnload = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(cleanUnload);
  expect(cleanUnload.defaultPrevented).toBe(false);
});

it("keeps request writing when a provider switch is corrected, then allows explicit discard", async () => {
  const { user, fetch, start } = requestsApp();
  const base = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (input, init) => {
    const response = await base(input, init);
    if (new URL(String(input), location.origin).pathname !== "/api/session")
      return response;
    const session = await response.json();
    return new Response(
      JSON.stringify({
        ...session,
        capability_provider_options: [
          { object_id: "rook", name: "Rook Systems" },
          { object_id: "other", name: "Other provider" },
        ],
      }),
      { headers: { "Content-Type": "application/json" } },
    );
  });
  start();
  await user.click(
    await screen.findByRole("button", { name: "Delivery requests" }),
  );
  await screen.findByText("No requests yet.");
  await user.click(screen.getByRole("button", { name: "New request" }));
  await user.type(
    screen.getByRole("textbox", { name: "Requested outcome" }),
    "Keep the exact request.",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Provider" }),
    "other",
  );
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue("Keep the exact request.");
  await user.clear(screen.getByRole("textbox", { name: "Requested outcome" }));
  expect(
    screen.queryByText("You have unsaved changes to this request."),
  ).toBeNull();
  expect(screen.getByRole("combobox", { name: "Provider" })).toHaveValue(
    "rook",
  );
  await user.type(
    screen.getByRole("textbox", { name: "Requested outcome" }),
    "Keep the exact request.",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Provider" }),
    "other",
  );
  await user.click(screen.getByRole("button", { name: "Keep editing" }));
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveFocus();
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Provider" }),
    "other",
  );
  await user.click(
    screen.getByRole("button", { name: "Discard changes and switch" }),
  );
  expect(screen.getByRole("combobox", { name: "Provider" })).toHaveValue(
    "other",
  );
  const unload = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(unload);
  expect(unload.defaultPrevented).toBe(false);
});

it("fences request editing while saving and clears protection only after successful native acknowledgement", async () => {
  const { user, fetch, start } = requestsApp();
  const base = fetch.getMockImplementation()!;
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  let saved: any;
  let submitted: any;
  const json = (data: unknown) =>
    new Response(JSON.stringify(data), {
      headers: { "Content-Type": "application/json" },
    });
  fetch.mockImplementation(async (input, init) => {
    const path = new URL(String(input), location.origin).pathname;
    if (path === "/api/capabilities")
      return json({
        items: [
          {
            record: {
              capability_id: "packet",
              version: 1,
              status: "active",
              definition: { name: "Prepare a packet" },
            },
            needs_review: false,
          },
        ],
      });
    if (path === "/api/capability-requests" && init?.method === "POST") {
      submitted = JSON.parse(String(init.body));
      await held;
      saved = {
        request_id: "created-packet",
        version: 1,
        status: "requested",
        terms: submitted.terms,
        requester_object_id: "synthetic-alex",
        created_at: new Date().toISOString(),
        evidence_ids: [],
      };
      return json({ request: saved, replayed: false });
    }
    if (path === "/api/capability-requests")
      return json({
        actor_object_id: "synthetic-alex",
        roles: ["request"],
        items: saved ? [saved] : [],
      });
    if (path === "/api/capability-requests/created-packet/commands") {
      saved = { ...saved, version: saved.version + 1 };
      return json({ request: saved, replayed: false });
    }
    if (path === "/api/capability-requests/created-packet")
      return json({
        actor_object_id: "synthetic-alex",
        roles: ["request"],
        request: saved,
        names: {},
        sources: [],
        work_available: false,
        work: [],
      });
    return base(input, init);
  });
  start();
  await user.click(
    await screen.findByRole("button", { name: "Delivery requests" }),
  );
  await screen.findByText("No requests yet.");
  await user.click(screen.getByRole("button", { name: "New request" }));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Capability" }),
    "packet",
  );
  await user.click(screen.getByText("Delivery details", { exact: true }));
  for (const [label, text] of [
    ["Requested outcome", "Prepare the board packet."],
    ["Exact unit", "packet"],
    ["Destination", "Local review"],
    ["Specification", "Original sources"],
    ["Acceptance criteria (one per line)", "Sources included"],
  ])
    await user.type(screen.getByRole("textbox", { name: label }), text);
  await user.type(screen.getByRole("spinbutton", { name: "Quantity" }), "1");
  const outcome = screen.getByRole("textbox", { name: "Requested outcome" });
  await user.click(screen.getByRole("button", { name: "Review request" }));
  expect(submitted).toBeUndefined();
  expect(
    screen.getByRole("region", { name: "Review work request" }),
  ).toHaveTextContent("Prepare the board packet.");
  await user.click(screen.getByRole("button", { name: "Create request" }));
  expect(outcome).toBeDisabled();
  await user.type(outcome, " A newer edit");
  expect(outcome).toHaveValue("Prepare the board packet.");
  expect(submitted.terms.outcome).toBe("Prepare the board packet.");
  release();
  await screen.findByRole("heading", { name: "Prepare the board packet." });
  await waitFor(() =>
    expect(
      screen.getByRole("heading", { name: "Prepare the board packet." }),
    ).toHaveFocus(),
  );
  await waitFor(() => {
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(false);
  });
  await user.click(
    await screen.findByText("Add information from a person or record", {
      exact: true,
    }),
  );
  const note = screen.getByRole("textbox", { name: "Attributed information" });
  await user.type(note, "The board packet is ready for review.");
  await user.type(
    screen.getByRole("textbox", {
      name: "Person / paper / voice recording reference",
    }),
    "Alex",
  );
  fireEvent.change(screen.getByLabelText("Observed at (your local time)"), {
    target: { value: "2026-11-02T18:00" },
  });
  await user.click(
    screen.getByRole("button", { name: "Save attributed information" }),
  );
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Save attributed information" }),
    ).toBeEnabled(),
  );
  await user.type(note, " A new edit");
  await user.clear(note);
  await user.type(note, "The board packet is ready for review.");
  const unchanged = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(unchanged);
  expect(unchanged.defaultPrevented).toBe(false);
});

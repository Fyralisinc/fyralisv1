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
  await user.click(await screen.findByRole("button", { name: "All goals" }));
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await screen.findByRole("button", {
    name: /^Required for\s*Turn enterprise trials into customers/,
  });
  await user.click(screen.getByText("Goal record & sources"));
  const originals = screen.getByRole("region", {
    name: "Original Goal sources",
  });
  expect(within(originals).getAllByRole("button")).toHaveLength(1);
  await user.click(screen.getByText("Assessment & sources", { exact: true }));
  const assessment = screen.getByRole("region", {
    name: "Full saved assessment",
  });
  await user.click(
    within(assessment).getByRole("button", {
      name: "Source 4 ↗",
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
  await user.click(await screen.findByRole("button", { name: "All goals" }));
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  const related = await screen.findByRole("button", {
    name: /^Required for\s*Turn enterprise trials into customers/,
  });
  expect(
    document.querySelectorAll(".goal-quick-actions > button"),
  ).toHaveLength(0);
  expect(related).toHaveAccessibleName(
    "Required for Turn enterprise trials into customers",
  );
  await user.click(screen.getByText("Goal record & sources"));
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
  expect(fetch.mock.calls.every(([, init]) => !init?.method || init.method === "GET")).toBe(true);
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
  const open = screen.getByText("Assessment & sources", { exact: true });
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
  await user.click(screen.getByRole("button", { name: "Home" }));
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
  const answer = await screen.findByRole("main", { name: "Ask result" });
  await within(answer).findByRole("heading", {
    level: 1,
    name: "Tell me about Atlas.",
  });
  expect(requests).not.toBeVisible();
  expect(
    within(answer).getByRole("button", { name: /^Back from Ask result:/ }),
  ).toHaveTextContent("Delivery requests");
  await user.click(
    within(answer).getByRole("button", { name: /^Back from Ask result:/ }),
  );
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

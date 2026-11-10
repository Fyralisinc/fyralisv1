import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { PersonalGoalHome } from "./PersonalGoalHome";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  HTMLElement.prototype.scrollIntoView = vi.fn();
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
function setup(component?: ReactNode) {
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
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      {component ?? <App />}
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), fetch };
}
it("names the sole Home goal action and keeps its exact request navigation", async () => {
  const { user } = setup();
  const row = await screen.findByRole("article", {
    name: "Keep Acme’s renewal on track",
  });
  const open = within(row).getByRole("button", {
    name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
  });
  expect(within(open).getByText("Open goal")).toBeVisible();
  expect(within(row).getAllByRole("button")).toHaveLength(1);
  await user.click(open);
  expect(
    await screen.findByRole("button", { name: /Review blocker: Review Maya/ }),
  ).toBeVisible();
});
it("gives known empty Home one honest starting action without empty filters", async () => {
  const browse = vi.fn();
  const { user } = setup(
    <PersonalGoalHome
      data={{ configured: true, person_id: "founder", view: null }}
      loading={false}
      failed={false}
      waiting={[]}
      onRetry={vi.fn()}
      onOpenGoal={vi.fn()}
      onOpenDecision={vi.fn()}
      onBrowseCompany={browse}
    />,
  );
  expect(screen.queryByRole("group", { name: "Filter Home" })).toBeNull();
  await user.click(
    screen.getByRole("button", { name: "Browse company goals" }),
  );
  expect(browse).toHaveBeenCalledOnce();
  expect(
    screen.queryByText(/all clear|nothing needs your attention/i),
  ).toBeNull();
});

it("keeps a known empty Home stable while rereading its personal view", () => {
  setup(
    <PersonalGoalHome
      data={{ configured: true, person_id: "founder", view: null }}
      loading
      failed={false}
      waiting={[]}
      onRetry={vi.fn()}
      onOpenGoal={vi.fn()}
      onOpenDecision={vi.fn()}
      onBrowseCompany={vi.fn()}
    />,
  );
  expect(
    screen.getByRole("heading", { name: "Start with a goal" }),
  ).toBeVisible();
  expect(screen.queryByRole("group", { name: "Filter Home" })).toBeNull();
  expect(
    screen.getByRole("button", { name: "Browse company goals" }),
  ).toBeEnabled();
});
it("puts the answer before a named goal action and retains an unsent follow-up through the goal detour", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "What prevents Atlas launch?" },
  });
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const result = await screen.findByRole("main", { name: "Ask result" });
  const goal = await within(result).findByRole("button", {
    name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
  });
  expect(
    result.querySelector(".query-answer")!.compareDocumentPosition(goal) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(within(goal).getByText("Open goal")).toBeVisible();
  expect(within(result).getByText("Continue this conversation")).toBeVisible();
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "What still needs my decision?\nKeep this draft." } },
  );
  await user.click(goal);
  await screen.findByRole("main", { name: "Goal detail" });
  await user.click(screen.getByRole("button", { name: /Return to answer/ }));
  expect(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
  ).toHaveValue("What still needs my decision?\nKeep this draft.");
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(1);
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(result).findByRole("heading", {
    name: "What still needs my decision?",
  });
  const posts = fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );
  expect(posts).toHaveLength(2);
  const body = JSON.parse(String(posts[1][1]?.body));
  expect(body.message_context).toContain("What prevents Atlas launch?");
  expect(body.message_context).toContain("certification route");
});

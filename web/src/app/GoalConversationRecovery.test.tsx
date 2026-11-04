import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { fixtureFocus } from "../data/fixture";
import type { AskResponse } from "../model";
import { GoalConversation } from "./GoalConversation";
import { GoalDraftProvider } from "./GoalDrafts";
import { api } from "../api/client";

const goal = fixtureFocus("atlas").goal;
const gap = { ...fixtureFocus("atlas").gap, assessment_id: "assessment-atlas" };
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const reply = (id: string, question: string): AskResponse => ({
  conversation_id: id,
  status: "completed",
  mode: "quick_answer",
  query: question,
  goal_id: goal.goal_id,
  answer: `Authorized reply to ${question}`,
  segments: [
    { text: `Authorized reply to ${question}`, factual: false, citations: [] },
  ],
});

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  sessionStorage.clear();
});
afterEach(() => vi.unstubAllGlobals());

function mount(selected = goal) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  const element = (current = selected) => (
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        <GoalConversation
          key={`${current.goal_id}:${current.version_id}`}
          goal={current}
          gap={{ ...gap, goal_version_id: current.version_id }}
          canAsk
          onOpenEvidence={vi.fn()}
          onRefresh={vi.fn()}
        />
      </GoalDraftProvider>
    </QueryClientProvider>
  );
  const view = render(element());
  return {
    ...view,
    client,
    show: (current: typeof goal) => view.rerender(element(current)),
  };
}

it("restores completed replies after another Goal reload from protected native IDs, without resubmission", async () => {
  const secondGoal = { ...goal, goal_id: "beta", version_id: "beta-v1" };
  const journal = new Map([
    ["saved-a1", reply("saved-a1", "What remains unverified?")],
    ["saved-a2", reply("saved-a2", "What is the next useful question?")],
    [
      "saved-b",
      { ...reply("saved-b", "Other Goal question"), goal_id: "beta" },
    ],
  ]);
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), window.location.origin);
    if (url.pathname === "/api/ask/history") {
      const isA = url.searchParams.get("goal_id") === goal.goal_id;
      expect(url.searchParams.get("goal_version_id")).toBe(
        isA ? goal.version_id : secondGoal.version_id,
      );
      return json({
        request_ids: isA ? ["saved-a2", "saved-a1"] : ["saved-b"],
        next_cursor: null,
      });
    }
    const saved = journal.get(
      decodeURIComponent(url.pathname.slice("/api/ask/".length)),
    );
    return saved ? json(saved) : json({ error: "not_found" }, 404);
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  const first = mount();
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByText("Authorized reply to What remains unverified?");
  first.show(secondGoal);
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByText("Authorized reply to Other Goal question");
  first.unmount(); // Reload B, then return to A in the fresh app lifetime.
  const afterReload = mount(secondGoal);
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByText("Authorized reply to Other Goal question");
  afterReload.show(goal);
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByText(
    "Authorized reply to What is the next useful question?",
  );
  expect(screen.getAllByRole("article")).toHaveLength(2);
  expect(
    fetch.mock.calls.every(
      ([, init]) => !init?.method || init.method === "GET",
    ),
  ).toBe(true);
  expect(JSON.stringify({ ...sessionStorage })).not.toContain(
    "Authorized reply",
  );
  expect(JSON.stringify({ ...sessionStorage })).not.toContain(
    "What remains unverified",
  );
});

it("authorizes only eight recent replies at a time and follows issued history cursors", async () => {
  const all = Array.from({ length: 33 }, (_, i) => `saved-${33 - i}`);
  const fetch = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), window.location.origin);
    if (url.pathname === "/api/ask/history")
      return json({
        request_ids: url.searchParams.has("cursor")
          ? [all[32]]
          : all.slice(0, 32),
        next_cursor: url.searchParams.has("cursor") ? null : all[31],
      });
    const id = decodeURIComponent(url.pathname.slice("/api/ask/".length));
    return json(reply(id, id));
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  mount();
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByText("Authorized reply to saved-33");
  expect(screen.getAllByRole("article")).toHaveLength(8);
  expect(
    fetch.mock.calls.filter(([url]) =>
      String(url).startsWith("/api/ask/saved-"),
    ),
  ).toHaveLength(8);
  for (const count of [16, 24, 32, 33]) {
    await user.click(
      screen.getByRole("button", { name: "Load earlier replies" }),
    );
    await waitFor(() =>
      expect(screen.getAllByRole("article")).toHaveLength(count),
    );
  }
  expect(
    screen.queryByRole("button", { name: "Load earlier replies" }),
  ).not.toBeInTheDocument();
  const pages = fetch.mock.calls.filter(([url]) =>
    String(url).includes("/history"),
  );
  expect(pages).toHaveLength(2);
  expect(
    new URL(String(pages[1][0]), window.location.origin).searchParams.get(
      "cursor",
    ),
  ).toBe("saved-2");
});

it("withholds a withdrawn saved reply on return and isolates a changed Goal version", async () => {
  let available = true;
  const fetch = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), window.location.origin);
    if (url.pathname === "/api/ask/history")
      return json({
        request_ids:
          url.searchParams.get("goal_version_id") === goal.version_id
            ? ["saved-secret"]
            : [],
        next_cursor: null,
      });
    return available
      ? json(reply("saved-secret", "Secret source question"))
      : json({ error: "answer_unavailable" }, 422);
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  const view = mount();
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByText("Authorized reply to Secret source question");
  view.show({ ...goal, version_id: "changed-version" });
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await waitFor(() =>
    expect(screen.queryByRole("status")).not.toBeInTheDocument(),
  );
  expect(
    screen.queryByText("Authorized reply to Secret source question"),
  ).not.toBeInTheDocument();
  available = false;
  view.show(goal);
  await screen.findByText("Some earlier replies are not currently available.");
  expect(
    screen.queryByText("Authorized reply to Secret source question"),
  ).not.toBeInTheDocument();
  available = true;
  await user.click(
    screen.getByRole("button", { name: "Retry saved conversation" }),
  );
  await screen.findByText("Authorized reply to Secret source question");
});

it("does not duplicate a completed reply while recovering its pending native ID", async () => {
  sessionStorage.setItem(
    `fyralis.pendingAskRequest:goal-reading:${goal.goal_id}:${goal.version_id}`,
    "pending-native",
  );
  const fetch = vi.fn(async (input: RequestInfo | URL) =>
    String(input).includes("/history")
      ? json({ request_ids: ["pending-native"], next_cursor: null })
      : json(reply("pending-native", "Recovered original question")),
  );
  vi.stubGlobal("fetch", fetch);
  mount();
  await screen.findByText("Authorized reply to Recovered original question");
  await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(1));
  expect(
    sessionStorage.getItem(
      `fyralis.pendingAskRequest:goal-reading:${goal.goal_id}:${goal.version_id}`,
    ),
  ).toBeNull();
});

it("preserves an unsent draft when history is denied and retries only protected reads", async () => {
  let denied = true;
  const fetch = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) =>
    String(input).includes("/history")
      ? denied
        ? json({ error: "navigation_denied" }, 403)
        : json({ request_ids: ["saved"], next_cursor: null })
      : json(reply("saved", "Restored after permission grant")),
  );
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  mount();
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByRole("button", { name: "Retry saved conversation" });
  fireEvent.change(
    screen.getByRole("textbox", { name: "Follow up about this goal" }),
    { target: { value: "Keep my unsubmitted question" } },
  );
  denied = false;
  await user.click(
    screen.getByRole("button", { name: "Retry saved conversation" }),
  );
  await screen.findByText(
    "Authorized reply to Restored after permission grant",
  );
  expect(
    screen.getByRole("textbox", { name: "Follow up about this goal" }),
  ).toHaveValue("Keep my unsubmitted question");
  expect(
    fetch.mock.calls.every(
      ([, init]) => !init?.method || init.method === "GET",
    ),
  ).toBe(true);
});

it("discards a previous session's late history response before reading any answer", async () => {
  let resolve!: (r: Response) => void;
  const pending = new Promise<Response>((done) => {
    resolve = done;
  });
  const fetch = vi.fn(async (input: RequestInfo | URL) =>
    String(input).includes("/history") ? pending : json({}),
  );
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  mount();
  await user.click(screen.getByRole("button", { name: /Explain more/ }));
  await screen.findByText("Reading saved conversation…");
  await api.logout();
  await act(async () => {
    resolve(
      json({ request_ids: ["previous-session-private"], next_cursor: null }),
    );
    await pending;
  });
  expect(
    fetch.mock.calls.some(([url]) =>
      String(url).includes("/ask/previous-session-private"),
    ),
  ).toBe(false);
});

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
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";
import { AnswerProgress } from "./AnswerProgress";

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  sessionStorage.clear();
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.getSelection()?.removeAllRanges();
});

function setup(recovery = false) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn((input: RequestInfo | URL, init?: RequestInit) =>
    recovery && String(input) === "/api/ask/owned-recovery"
      ? Promise.resolve(
          new Response(
            JSON.stringify({
              status: "completed",
              conversation_id: "owned-recovery",
              mode: "quick_answer",
              query: "What remains?",
              goal_id: "atlas",
              answer: "Earlier saved reply",
              segments: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        )
      : preview.fetch(input, init),
  );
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
      <App />
    </QueryClientProvider>,
  );
  return { fetch, client, user: userEvent.setup() };
}

async function openAsk(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    await screen.findByRole("button", { name: /Ask about this goal/ }),
  );
  return screen.getByRole("dialog", { name: "Ask Fyralis" });
}

describe("respect the founder's writing and attention", () => {
  it("keeps an oversized question intact, gives an available correction, and sends the corrected question", async () => {
    const { user, fetch } = setup();
    const dialog = await openAsk(user);
    const input = within(dialog).getByRole("textbox", { name: "Ask Fyralis" });
    const writing = "A".repeat(4100);
    fireEvent.change(input, { target: { value: writing } });
    expect(input).toHaveValue(writing);
    expect(within(dialog).getByRole("alert")).toHaveTextContent(
      "Shorten this message by 100 characters.",
    );
    expect(within(dialog).getByRole("alert")).not.toHaveTextContent(
      "remove the reading context",
    );
    expect(
      within(dialog).getByRole("button", { name: "Send to Fyralis" }),
    ).toBeDisabled();
    fireEvent.change(input, { target: { value: "What prevents launch?" } });
    expect(within(dialog).queryByRole("alert")).toBeNull();
    await user.click(
      within(dialog).getByRole("button", { name: "Send to Fyralis" }),
    );
    expect(
      await screen.findByRole("main", { name: "Ask result" }),
    ).toBeVisible();
    expect(
      fetch.mock.calls.filter(
        ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
      ),
    ).toHaveLength(1);
  });
  it("keeps private writing through same-person session refresh and clears it for another person", async () => {
    const { user, client } = setup();
    await screen.findByRole("region", { name: "Where things stand" });
    const dialog = await openAsk(user);
    fireEvent.change(within(dialog).getByRole("textbox"), {
      target: { value: "Keep my unfinished thought." },
    });
    const current = client.getQueryData<Record<string, unknown>>(["session"])!;
    act(() =>
      client.setQueryData(["session"], {
        ...current,
        csrf_token: "refreshed-same-person",
        operations: { ask: false },
      }),
    );
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Send to Fyralis" }),
      ).toBeDisabled(),
    );
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
      "Keep my unfinished thought.",
    );
    act(() =>
      client.setQueryData(["session"], {
        ...current,
        actor_object_id: "another-person",
        csrf_token: "different-session",
      }),
    );
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
        "",
      ),
    );
  });
  it("preserves a multiline unsent thought when opening contextual Ask from its original source, and protects sign-out", async () => {
    const { user, fetch } = setup();
    await screen.findByRole("region", { name: "Where things stand" });
    let dialog = await openAsk(user);
    const message = "Before we decide:\nWhat risk remains, and what changed?";
    fireEvent.change(within(dialog).getByRole("textbox"), {
      target: { value: message },
    });
    await user.click(
      within(dialog).getByRole("button", { name: "Close Ask Fyralis" }),
    );
    expect(
      screen.getAllByRole("button", { name: "Unsent writing" })[0],
    ).toBeVisible();
    const position = screen.getByRole("region", { name: "Where things stand" });
    await user.click(
      within(position).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    await user.click(within(position).getByText(/Assessment details/));
    await user.click(
      within(position).getAllByRole("button", { name: /Source 1/ })[0],
    );
    const source = await screen.findByRole("dialog", {
      name: "Original source",
    });
    await user.click(
      await within(source).findByRole("button", {
        name: "Ask about this source",
      }),
    );
    dialog = screen.getByRole("dialog", { name: "Ask Fyralis" });
    expect(within(dialog).getByRole("textbox")).toHaveValue(message);
    expect(within(dialog).getByText("Original source excerpt")).toBeVisible();
    expect(
      fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
    ).toHaveLength(0);
    await user.click(
      within(dialog).getByRole("button", { name: "Close Ask Fyralis" }),
    );
    await user.click(
      screen.getByText("Account", { selector: ".account-label" }),
    );
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(screen.getByRole("dialog", { name: "Unsent drafts" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Keep working" }));
    dialog = await openAsk(user);
    expect(within(dialog).getByRole("textbox")).toHaveValue(message);
  });

  it("does not erase a newer thought when an older reply arrives", async () => {
    const { user, fetch } = setup();
    await screen.findByRole("region", { name: "Where things stand" });
    const original = fetch.getMockImplementation()!;
    let complete!: () => void;
    fetch.mockImplementation(async (url, init) => {
      const response = await original(url, init);
      if (String(url) === "/api/ask")
        await new Promise<void>((resolve) => {
          complete = resolve;
        });
      return response;
    });
    let dialog = await openAsk(user);
    fireEvent.change(within(dialog).getByRole("textbox"), {
      target: { value: "What remains?" },
    });
    await user.click(
      within(dialog).getByRole("button", { name: "Send to Fyralis" }),
    );
    await within(dialog).findByRole("status");
    fireEvent.change(within(dialog).getByRole("textbox"), {
      target: { value: "My next thought must survive." },
    });
    await user.click(within(dialog).getByRole("textbox"));
    await act(async () => complete());
    await within(dialog).findByRole("button", { name: "Read reply" });
    expect(within(dialog).getByRole("textbox")).toHaveFocus();
    expect(screen.queryByRole("main", { name: "Ask result" })).toBeNull();
    await user.click(
      within(dialog).getByRole("button", { name: "Read reply" }),
    );
    const result = await screen.findByRole("main", { name: "Ask result" });
    await user.click(screen.getByRole("button", { name: /Ask a follow-up/ }));
    expect(
      within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    ).toHaveValue("My next thought must survive.");
  });

  it("lets the founder browse another Goal while a reply finishes, then return deliberately", async () => {
    const { user, fetch } = setup();
    await screen.findByRole("region", { name: "Where things stand" });
    const original = fetch.getMockImplementation()!;
    let complete!: () => void;
    fetch.mockImplementation(async (url, init) => {
      const response = await original(url, init);
      if (String(url) === "/api/ask")
        await new Promise<void>((resolve) => {
          complete = resolve;
        });
      return response;
    });
    const dialog = await openAsk(user);
    fireEvent.change(within(dialog).getByRole("textbox"), {
      target: { value: "What remains?" },
    });
    await user.click(
      within(dialog).getByRole("button", { name: "Send to Fyralis" }),
    );
    await within(dialog).findByRole("status");
    await user.click(
      within(dialog).getByRole("button", { name: "Close Ask Fyralis" }),
    );
    act(() => useUI.getState().selectGoal("growth"));
    await screen.findByRole("heading", {
      name: "Turn enterprise trials into customers",
    });
    await act(async () => complete());
    await screen.findByRole("complementary", { name: "Your saved answer" });
    expect(screen.queryByRole("main", { name: "Ask result" })).toBeNull();
    expect(
      screen.getByRole("heading", {
        name: "Turn enterprise trials into customers",
      }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: /Return to answer/ }));
    expect(
      await screen.findByRole("main", { name: "Ask result" }),
    ).toBeVisible();
  });

  it("recovers an owned pending reply quietly and lets the founder open it", async () => {
    sessionStorage.setItem("fyralis.pendingAskRequest", "owned-recovery");
    const { user } = setup(true);
    await screen.findByRole("complementary", { name: "Your saved answer" });
    expect(screen.queryByRole("main", { name: "Ask result" })).toBeNull();
    await user.click(screen.getByRole("button", { name: /Return to answer/ }));
    expect(
      await screen.findByRole("main", { name: "Ask result" }),
    ).toHaveTextContent("Earlier saved reply");
  });

  it("keeps pasted writing intact and explains the length limit instead of truncating it", async () => {
    const { user, fetch } = setup();
    const position = await screen.findByRole("region", {
      name: "Where things stand",
    });
    await user.click(
      within(position).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    const inline = within(position).getByRole("textbox");
    const long = "Unfinished company update. ".repeat(240);
    fireEvent.change(inline, { target: { value: long } });
    expect(inline).toHaveValue(long);
    expect(within(position).getByRole("alert")).toHaveTextContent(
      "Your writing is intact",
    );
    expect(
      within(position).getByRole("button", { name: "Send follow-up" }),
    ).toBeDisabled();
    const dialog = await openAsk(user);
    fireEvent.change(within(dialog).getByRole("textbox"), {
      target: { value: long },
    });
    expect(within(dialog).getByRole("textbox")).toHaveValue(long);
    expect(
      within(dialog).getByRole("button", { name: "Send to Fyralis" }),
    ).toBeDisabled();
    expect(
      fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
    ).toHaveLength(0);
  });

  it("opens only the workspaces the founder requests", async () => {
    const { user, fetch } = setup();
    await screen.findByRole("region", { name: "Where things stand" });
    for (const path of [
      "/api/scenarios",
      "/api/delegations",
      "/api/company/personal-goals",
    ])
      expect(fetch.mock.calls.some(([url]) => String(url) === path)).toBe(
        false,
      );
    await user.click(screen.getByText("Goal record & sources"));
    await user.click(
      screen.getByRole("button", { name: "Routes for this goal" }),
    );
    await waitFor(() =>
      expect(
        fetch.mock.calls.some(([url]) => String(url) === "/api/scenarios"),
      ).toBe(true),
    );
    expect(
      fetch.mock.calls.some(([url]) => String(url) === "/api/delegations"),
    ).toBe(false);
  });

  it("finds a topic in updates and keeps that view after a source or conversation visit", async () => {
    const { user } = setup();
    await screen.findByRole("region", { name: "Where things stand" });
    await user.click(
      screen.getAllByRole("button", { name: "Company updates" })[0],
    );
    const feed = await screen.findByRole("feed", {
      name: "Company updates feed",
    });
    await waitFor(() =>
      expect(within(feed).getAllByRole("article").length).toBeGreaterThan(0),
    );
    await user.click(screen.getByRole("button", { name: "Company records" }));
    fireEvent.change(
      screen.getByRole("textbox", { name: "Find company updates" }),
      { target: { value: "Atlas" } },
    );
    await user.click(
      screen.getByRole("button", { name: "Close notifications workspace" }),
    );
    await user.click(
      screen.getAllByRole("button", { name: "Company updates" })[0],
    );
    expect(
      screen.getByRole("textbox", { name: "Find company updates" }),
    ).toHaveValue("Atlas");
    expect(
      screen.getByRole("button", { name: "Company records" }),
    ).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "Clear search" }));
    expect(
      screen.getByRole("textbox", { name: "Find company updates" }),
    ).toHaveFocus();
  });

  it("reassures during a long wait without inventing a stage or remaining-time estimate", () => {
    vi.useFakeTimers();
    render(<AnswerProgress />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Checking your message",
    );
    act(() => vi.advanceTimersByTime(20000));
    expect(screen.getByRole("status")).toHaveTextContent("Still working");
    act(() => vi.advanceTimersByTime(30000));
    expect(screen.getByRole("status")).toHaveTextContent(
      "Your message is kept here",
    );
    expect(screen.getByText(/50s/)).toHaveAttribute("aria-hidden", "true");
  });
});

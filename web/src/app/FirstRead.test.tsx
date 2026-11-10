import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, it, expect, vi } from "vitest";
import { App } from "./App";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState({}, "", "/?ask=saved-fast-answer");
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
    selectedDecisionId: undefined,
  });
  HTMLElement.prototype.scrollIntoView = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());
function setup(askAvailable = true) {
  const preview = createPreviewApi();
  preview.delay(0);
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input), location.origin).pathname;
    if (path === "/api/session" && !askAvailable) {
      const original = await preview.fetch(input, init);
      const session = await original.json();
      return new Response(
        JSON.stringify({
          ...session,
          operations: { ...session.operations, ask: false },
        }),
        { status: original.status, headers: original.headers },
      );
    }
    if (path === "/api/ask/saved-fast-answer") {
      await held;
      return new Response(
        JSON.stringify({
          conversation_id: "saved-fast-answer",
          status: "completed",
          mode: "quick_answer",
          query: "What is the latest saved company position?",
          answer: "Readiness still needs verification.",
          segments: [],
          semantic_calls: 0,
        }),
        { headers: { "Content-Type": "application/json" } },
      );
    }
    return preview.fetch(input, init);
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  return { fetch, release, user: userEvent.setup() };
}

it("reads an existing answer when new Ask generation is disabled", async () => {
  const { fetch, release } = setup(false);
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([url]) => String(url) === "/api/ask/saved-fast-answer",
      ),
    ).toBe(true),
  );
  release();
  expect(await screen.findByRole("main", { name: "Ask result" })).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(0);
});
it("opens an explicit saved answer without waiting for Home or issuing another question", async () => {
  const { fetch, release, user } = setup();
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([url]) => String(url) === "/api/ask/saved-fast-answer",
      ),
    ).toBe(true),
  );
  expect(
    fetch.mock.calls.some(([url]) => String(url).includes("personal-goals")),
  ).toBe(false);
  release();
  expect(await screen.findByRole("main", { name: "Ask result" })).toBeVisible();
  expect(screen.getByText("Readiness still needs verification.")).toBeVisible();
  expect(fetch.mock.calls.some(([, init]) => init?.method === "POST")).toBe(
    false,
  );
  await user.click(
    screen.getByRole("button", { name: /^Back from Ask result:/ }),
  );
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(([url]) => String(url).includes("personal-goals")),
    ).toBe(true),
  );
});
it("does not take over a new private thought while its saved answer is opening", async () => {
  const { fetch, release, user } = setup();
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([url]) => String(url) === "/api/ask/saved-fast-answer",
      ),
    ).toBe(true),
  );
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  const input = await screen.findByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(input, {
    target: { value: "Keep this newer thought exactly. 東京" },
  });
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  release();
  await screen.findByRole("button", { name: /Return to answer/ });
  expect(screen.queryByRole("main", { name: "Ask result" })).toBeNull();
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep this newer thought exactly. 東京",
  );
});
it("opens a direct goal through its own read without fetching the company catalog", async () => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
  });
  const { fetch } = setup();
  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Launch Atlas for enterprise customers",
    }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.some(
      ([url]) =>
        String(url).startsWith("/api/company/cards") ||
        String(url).startsWith("/api/goals?"),
    ),
  ).toBe(false);
});

it("keeps an explicit navigation choice while the saved answer finishes", async () => {
  const { fetch, release, user } = setup();
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([url]) => String(url) === "/api/ask/saved-fast-answer",
      ),
    ).toBe(true),
  );
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  release();
  await screen.findByRole("button", { name: /Return to answer/ });
  expect(
    screen.getByRole("main", { name: "Your company goals" }),
  ).toBeVisible();
  expect(screen.queryByRole("main", { name: "Ask result" })).toBeNull();
});

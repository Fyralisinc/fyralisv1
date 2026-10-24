import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

const id = "product-ask:original-work";
const work = {
  request: {
    command_id: "work-a",
    outcome: "Prepare the current audit packet",
  },
  status: "waiting",
  version: 7,
  wait: {
    key: "reviewer",
    reason: "external_event",
    question: "Waiting for the reviewer",
  },
  pending: null,
  messages: [],
  results: [],
};
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
beforeEach(() => {
  window.history.replaceState({}, "", `/?ask=${encodeURIComponent(id)}`);
  sessionStorage.clear();
  useUI.setState({
    section: "home",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function setup(initiallyAllowed = true) {
  let allowed = initiallyAllowed;
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input) === `/api/ask/${encodeURIComponent(id)}`)
      return Promise.resolve(
        allowed
          ? json({
              status: "completed",
              conversation_id: id,
              mode: "quick_answer",
              query: "Prepare the current audit packet",
              goal_id: null,
              message_receipt: { work },
            })
          : json({ error: "source_read_denied" }, 403),
      );
    if (String(input) === "/api/work/work-a")
      return Promise.resolve(json({ work }));
    return preview.fetch(input, init);
  });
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
  return {
    fetch,
    restore: () => {
      allowed = true;
    },
  };
}
it("reopens a bookmarked work quietly, retains it across navigation and dismisses without native control", async () => {
  const { fetch } = setup();
  await screen.findByRole("complementary", { name: "Your saved answer" });
  fireEvent.click(screen.getByRole("button", { name: /Return to answer/ }));
  await screen.findByText("Waiting for the reviewer");
  fireEvent.click(screen.getByRole("button", { name: "Company goals" }));
  await screen.findByRole("complementary", { name: "Your saved answer" });
  expect(new URLSearchParams(window.location.search).get("ask")).toBe(id);
  fireEvent.click(screen.getByRole("button", { name: "Dismiss saved answer" }));
  expect(new URLSearchParams(window.location.search).get("ask")).toBeNull();
  expect(
    fetch.mock.calls.some(
      ([url, init]) =>
        String(url) === "/api/ask" ||
        String(url).endsWith("/control") ||
        init?.method === "POST",
    ),
  ).toBe(false);
});
it("recovers an initially denied bookmark through explicit same-ID GET retry after access restoration", async () => {
  const { fetch, restore } = setup(false);
  await screen.findByRole("alert", { name: "Saved work unavailable" });
  expect(
    screen.queryByText("Prepare the current audit packet"),
  ).not.toBeInTheDocument();
  expect(new URLSearchParams(window.location.search).get("ask")).toBe(id);
  restore();
  fireEvent.click(screen.getByRole("button", { name: "Retry saved work" }));
  await screen.findByRole("complementary", { name: "Your saved answer" });
  expect(
    fetch.mock.calls.filter(
      ([url]) => String(url) === `/api/ask/${encodeURIComponent(id)}`,
    ),
  ).toHaveLength(2);
  expect(fetch.mock.calls.some(([url]) => String(url) === "/api/ask")).toBe(
    false,
  );
  await waitFor(() =>
    expect(
      screen.queryByRole("alert", { name: "Saved work unavailable" }),
    ).not.toBeInTheDocument(),
  );
});

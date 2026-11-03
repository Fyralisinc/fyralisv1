import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";
import type { WorkflowProjection } from "../api/workflows";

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
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function setup(
  initiallyAllowed = true,
  workflow?: WorkflowProjection,
  selectedWorkContext = false,
) {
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
              ...(selectedWorkContext
                ? {
                    message_work_id: work.request.command_id,
                    answer: "The original R2 packet was waiting for tests.",
                  }
                : {}),
              message_receipt: workflow ? { workflow } : { work },
            })
          : json({ error: "source_read_denied" }, 403),
      );
    if (String(input) === "/api/work/work-a")
      return Promise.resolve(json({ work }));
    if (
      workflow &&
      String(input) ===
        `/api/workflows/authoring/${encodeURIComponent(workflow.authoring_id)}`
    )
      return Promise.resolve(json({ workflow }));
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
  expect(screen.getByText("Follow-up · your company")).toBeVisible();
  expect(useUI.getState().selectedWorkId).toBeUndefined();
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

it.each(["bookmark", "pending"] as const)(
  "reads a %s teaching receipt without starting another proposal",
  async (origin) => {
    const workflow: WorkflowProjection = {
      format_version: 1,
      authoring_id: "workflow:saved-draft",
      revision: 1,
      phase: "drafting",
      instruction: "Prepare a source packet.",
      feedback: [],
      values: {},
      can_author: true,
      can_promote: false,
      sources: [],
    };
    if (origin === "pending") {
      window.history.replaceState({}, "", "/");
      sessionStorage.setItem("fyralis.pendingAskRequest", id);
    }
    const { fetch } = setup(true, workflow);
    await screen.findByRole("complementary", { name: "Your saved answer" });
    fireEvent.click(screen.getByRole("button", { name: /Return to answer/ }));
    await screen.findByRole("button", { name: "Create plan" });
    expect(
      fetch.mock.calls.some(
        ([url, init]) =>
          String(url).endsWith("/commands") || init?.method === "POST",
      ),
    ).toBe(false);
    expect(
      fetch.mock.calls.filter(
        ([url]) => String(url) === `/api/ask/${encodeURIComponent(id)}`,
      ),
    ).toHaveLength(1);
    expect(new URLSearchParams(window.location.search).get("ask")).toBe(id);
  },
);

it("restores only server-issued selected Work context on saved recovery and retains it in a follow-up", async () => {
  window.history.replaceState(
    {},
    "",
    `/?view=work&ask=${encodeURIComponent(id)}`,
  );
  useUI.setState({ section: "work" });
  const { fetch } = setup(true, undefined, true);
  await screen.findByRole("complementary", { name: "Your saved answer" });
  expect(
    screen.queryByRole("dialog", { name: "Ask Fyralis" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Return to answer/ }));
  expect(await screen.findByText("Follow-up · this work")).toBeVisible();
  expect(
    screen.getByText("The original R2 packet was waiting for tests."),
  ).toBeVisible();
  expect(
    screen.getByText(
      /Saved answer based on records at the time of this question/,
    ),
  ).toBeVisible();
  expect(screen.getByText("Waiting for the reviewer")).toBeVisible();
  expect(useUI.getState().selectedWorkId).toBe(work.request.command_id);
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "What does this work need now?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Home" }));
  fireEvent.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  fireEvent.click(screen.getByRole("button", { name: /Return to answer/ }));
  expect(await screen.findByText("Follow-up · this work")).toBeVisible();
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "What does this work need now?",
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "What does this work need now?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
      ),
    ).toBe(true),
  );
  const submitted = fetch.mock.calls.find(
    ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
  );
  expect(JSON.parse(String(submitted?.[1]?.body))).toMatchObject({
    work_id: work.request.command_id,
    message_text: "What does this work need now?",
  });
});

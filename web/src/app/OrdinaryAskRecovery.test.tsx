import { findAskSurface } from "../test/askSurface";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

beforeEach(() => {
  window.history.replaceState({}, "", "/?ask=product-ask%3Asaved-goal");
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

it("restores the server-issued goal for an ordinary saved answer and its explicit follow-up", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input) === "/api/ask/product-ask%3Asaved-goal")
      return Promise.resolve(
        new Response(
          JSON.stringify({
            status: "completed",
            conversation_id: "product-ask:saved-goal",
            mode: "quick_answer",
            query: "What needs my decision?",
            goal_id: "acme",
            answer: "Confirm the revised launch scope.",
            segments: [
              {
                text: "Confirm the revised launch scope.",
                factual: false,
                citations: [],
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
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
  await findAskSurface();
  expect(
    await screen.findByRole("button", { name: /^← (?:.*Acme|.*this goal)/ }),
  ).toBeVisible();
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Why is that the next useful step?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
      ),
    ).toBe(true),
  );
  const posts = fetch.mock.calls.filter(
    ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
  );
  expect(posts).toHaveLength(1);
  const body = JSON.parse(String(posts[0][1]?.body));
  expect(body.goal_id).toBe("acme");
  expect(body.parent_request_id).toBe("product-ask:saved-goal");
  expect(body.thread_id).toBeTruthy();
});

it("starts a new answer with its supporting sources closed after the previous answer was inspected", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  const reply = (id: string, query: string, text: string) => ({
    status: "completed",
    conversation_id: id,
    mode: "quick_answer",
    query,
    goal_id: "acme",
    answer: text,
    segments: [
      {
        text,
        factual: false,
        citations: [
          { evidence_id: "source-1" },
          { evidence_id: "source-2" },
          { evidence_id: "source-3" },
        ],
      },
    ],
  });
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input) === "/api/ask/product-ask%3Asaved-goal")
        return Promise.resolve(
          new Response(
            JSON.stringify(
              reply(
                "product-ask:saved-goal",
                "What needs my decision?",
                "Confirm the revised launch scope.",
              ),
            ),
            { headers: { "Content-Type": "application/json" } },
          ),
        );
      if (String(input) === "/api/ask" && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        return Promise.resolve(
          new Response(
            JSON.stringify(
              reply(
                `product-ask:${body.request_id}`,
                body.question,
                "Lena checks security for the revised scope.",
              ),
            ),
            { headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return preview.fetch(input, init);
    }),
  );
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
  const chat = await findAskSurface();
  const summary = await within(chat).findByText("How we know · 3 sources");
  fireEvent.click(summary);
  expect(summary.closest("details")).toHaveAttribute("open");
  expect(screen.queryByText("3 supporting sources")).toBeNull();
  expect(chat.querySelectorAll(".answer-source-inventory")).toHaveLength(1);
  expect(
    within(summary.closest("details")!).getAllByRole("button", {
      name: "Read original source ↗",
    }),
  ).toHaveLength(3);
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "What should Lena confirm?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  expect(
    await screen.findByText("Lena checks security for the revised scope.", {
      selector: ".conversation-answer p",
    }),
  ).toBeVisible();
  const latest = document.querySelectorAll(".conversation-turn");
  const last = latest[latest.length - 1] as HTMLElement;
  expect(
    within(last).getByText("How we know · 3 sources").closest("details"),
  ).not.toHaveAttribute("open");
  expect(within(last).queryByText("3 supporting sources")).toBeNull();
  expect(last.querySelectorAll(".answer-source-inventory")).toHaveLength(1);
  expect(summary.closest("details")).toHaveAttribute("open"); // Earlier reading remains as left.
});

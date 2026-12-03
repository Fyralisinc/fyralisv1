import { findAskSurface } from "../test/askSurface";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  sessionStorage.clear();
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
    askOpen: false,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());

it("sends readable prose and the depth preference through two actual follow-up submissions", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  let count = 0;
  const fetch = vi.fn(async (path: RequestInfo | URL, init?: RequestInit) => {
    if (String(path) !== "/api/ask" || init?.method !== "POST")
      return preview.fetch(path, init);
    const body = JSON.parse(String(init.body));
    const text =
      ++count === 1
        ? "An offer exists. " +
          "Prior detail. ".repeat(250) +
          " An active policy is not established."
        : "The records show an offer, not active insurance.";
    return new Response(
      JSON.stringify({
        conversation_id: `clarity-${count}`,
        query: body.message_text,
        status: "completed",
        goal_id: "atlas",
        answer_origin: "synthesis",
        semantic_calls: 1,
        answer:
          text + "\nCITATION_SERIALIZATION_DO_NOT_SEND\nINTERNAL_DIAGNOSTICS",
        coverage_statement: "INTERNAL_DIAGNOSTICS",
        segments: [
          {
            text,
            factual: true,
            citations: [
              {
                evidence_id: "original",
                document_title: "A lengthy source title",
              },
            ],
          },
        ],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    );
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
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  let surface = await findAskSurface();
  for (const q of [
    "What is established about insurance?",
    "Explain it in two simple sentences.",
    "So are we insured?",
  ]) {
    fireEvent.change(
      within(surface).getByRole("textbox", { name: "Ask Fyralis" }),
      { target: { value: q } },
    );
    await user.click(
      within(surface).getByRole("button", { name: "Send to Fyralis" }),
    );
    surface = await findAskSurface();
    await within(surface).findByText(q, { selector: ".conversation-question" });
    await import("@testing-library/react").then(({ waitFor }) =>
      waitFor(() =>
        expect(within(surface).getByRole("textbox")).toHaveValue(""),
      ),
    );
  }
  const bodies = fetch.mock.calls
    .filter(([p]) => String(p) === "/api/ask")
    .map(([, init]) => JSON.parse(String(init?.body)));
  expect(bodies).toHaveLength(3);
  expect(bodies[1].thread_id).toBe(bodies[0].thread_id);
  expect(bodies[2].parent_request_id).toBe("clarity-2");
  expect(bodies[1].parent_request_id).toBe("clarity-1");
  for (const body of bodies.slice(1)) {
    expect(body.message_context).toBeUndefined();
    expect(body.question).not.toContain("CITATION_SERIALIZATION");
    expect(body.question).not.toContain("INTERNAL_DIAGNOSTICS");
  }
  expect(
    within(surface).getByText("An active policy is not established.", {
      exact: false,
    }),
  ).toBeVisible();
});

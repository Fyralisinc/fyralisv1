import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { findAskSurface } from "../test/askSurface";
import { App } from "./App";

afterEach(() => vi.unstubAllGlobals());

it("starts a new Ask conversation when opening a different analytics selection", async () => {
  window.history.replaceState({}, "", "/?view=analytics");
  sessionStorage.clear();
  useUI.setState({
    section: "analytics",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
  });
  const preview = createPreviewApi();
  preview.delay(0);
  const received: {
    thread_id: string;
    parent_request_id?: string;
    analytics_context: { filters: { supplier_id: string } };
  }[] = [];
  const source = {
    resource_id: "erp-procurement",
    artifact_id: "erp-export-accepted",
    logical_revision: 1,
    sha256: "a".repeat(64),
    byte_count: 98,
    media_type: "text/csv",
  };
  const json = (data: unknown) =>
    new Response(JSON.stringify(data), {
      headers: { "Content-Type": "application/json" },
    });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      if (path === "/api/session") {
        const session = await (await preview.fetch(input, init)).json();
        return json({
          ...session,
          operations: {
            ...session.operations,
            analytics: true,
            analytics_procurement: true,
          },
        });
      }
      if (path.startsWith("/api/analytics/procurement")) {
        const { searchParams } = new URL(path, window.location.origin);
        const supplier = searchParams.get("supplier_id") ?? "All suppliers";
        return json({
          domain: "procurement",
          snapshot: source,
          original: source,
          sheet: null,
          source_as_of: "2026-12-02T06:15:00Z",
          as_of: "2026-12-02T06:15:00Z",
          stale: false,
          data: { rows: [{ supplier_id: supplier, source_rows: [2] }] },
          findings: [],
        });
      }
      if (path === "/api/ask" && init?.method === "POST")
        received.push(JSON.parse(String(init.body)));
      return preview.fetch(input, init);
    }),
  );
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  async function ask(supplier: string) {
    const field = await screen.findByLabelText("Supplier ID");
    if (!(field.closest("details") as HTMLDetailsElement).open)
      await user.click(screen.getByText("More filters"));
    await user.clear(field);
    await user.type(field, supplier);
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(await screen.findByRole("cell", { name: supplier })).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Ask about this view" }),
    );
    const surface = await findAskSurface();
    const question = `Which landed costs apply to ${supplier}?`;
    fireEvent.change(
      within(surface).getByRole("textbox", { name: "Ask Fyralis" }),
      {
        target: { value: question },
      },
    );
    await user.click(
      within(surface).getByRole("button", { name: "Send to Fyralis" }),
    );
    await within(surface).findByText(question, {
      selector: ".conversation-question",
    });
    await waitFor(() =>
      expect(within(surface).getByRole("textbox")).toHaveValue(""),
    );
  }

  await ask("Alpha");
  await user.click(screen.getByRole("button", { name: "Analytics" }));
  await ask("Beta");

  expect(received).toHaveLength(2);
  expect(received[0].analytics_context.filters.supplier_id).toBe("Alpha");
  expect(received[1].analytics_context.filters.supplier_id).toBe("Beta");
  expect(received[1].thread_id).not.toBe(received[0].thread_id);
  expect(received[1].parent_request_id).toBeUndefined();
});

it("restores the follow-up workspace and preview parent when confirming from a saved Ask conversation", async () => {
  window.history.replaceState({}, "", "/");
  sessionStorage.clear();
  useUI.setState({
    section: "home",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
  });
  const preview = createPreviewApi();
  preview.delay(0);
  const send = vi.fn();
  const json = (data: unknown) =>
    new Response(JSON.stringify(data), {
      headers: { "Content-Type": "application/json" },
    });
  const thread = {
    thread_id: "saved-follow-up",
    goal_id: null,
    title: "Teach a warehouse follow-up",
    updated_at: "2026-12-02T06:15:00Z",
    draft: "",
    draft_revision: 0,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const { pathname } = new URL(String(input), window.location.origin);
      if (pathname === "/api/ask/threads" && init?.method !== "POST") {
        return json({
          threads: [thread],
          next_cursor: null,
          older_answers: [],
        });
      }
      if (pathname === `/api/ask/threads/${thread.thread_id}`) {
        return json({
          ...thread,
          messages: [
            {
              conversation_id: "product-ask:draft-transfer",
              query: thread.title,
              mode: "quick_answer",
              status: "completed",
              answer: "Draft warehouse follow-up ready to review.",
              follow_up: { domain: "inventory" },
            },
          ],
        });
      }
      if (pathname === "/api/ask" && init?.method === "POST") {
        send(JSON.parse(String(init.body)));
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
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", { name: "Conversations" }),
  );
  await user.click(
    await screen.findByRole("button", { name: /Teach a warehouse follow-up/ }),
  );
  const surface = await findAskSurface();
  await within(surface).findByText(
    "Draft warehouse follow-up ready to review.",
  );
  fireEvent.change(
    within(surface).getByRole("textbox", { name: "Ask Fyralis" }),
    {
      target: { value: "Publish follow-up workflow" },
    },
  );
  await user.click(
    within(surface).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith(
      expect.objectContaining({
        thread_id: thread.thread_id,
        parent_request_id: "product-ask:draft-transfer",
        analytics_context: { domain: "inventory" },
        message_text: "Publish follow-up workflow",
      }),
    ),
  );
});

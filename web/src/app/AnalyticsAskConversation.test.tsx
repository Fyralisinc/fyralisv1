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
  await user.click(
    screen.getByRole("button", { name: "Analytics", exact: true }),
  );
  await ask("Beta");

  expect(received).toHaveLength(2);
  expect(received[0].analytics_context.filters.supplier_id).toBe("Alpha");
  expect(received[1].analytics_context.filters.supplier_id).toBe("Beta");
  expect(received[1].thread_id).not.toBe(received[0].thread_id);
  expect(received[1].parent_request_id).toBeUndefined();
});

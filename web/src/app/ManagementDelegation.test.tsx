import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { App } from "./App";
import { ManagementDelegation } from "./ManagementDelegation";

afterEach(() => vi.unstubAllGlobals());

it("opens exact personal Work and instruction and invokes the explicit delegation entry", async () => {
  const row = {
    id: "work-own-waiting",
    kind: "work",
    title: "Check the scope of the audit",
    instruction: "Audit the signed records for case B.",
    status: "waiting",
    work_id: "work-own-waiting",
    goal_id: null,
    request_id: "original-request",
    thread_id: "original-thread",
    deadline: "2026-12-04T18:00:00Z",
    updated_at: "2026-12-03T17:00:00Z",
    wait_kind: "human",
    next_action: "Which case should this audit cover?",
    needs_my_input: true,
    verified: false,
  };
  const fetch = vi.fn(async () =>
    Response.json({
      scope: "personal",
      as_of: "2026-12-03T18:00:00Z",
      items: [
        row,
        {
          ...row,
          id: "goal-pursuit:root",
          work_id: "active-child",
          kind: "goal_assignment",
          status: "achieved",
          title: "Verify the dispatch record",
          request_id: null,
          wait_kind: null,
          next_action: null,
          needs_my_input: false,
          verified: true,
        },
      ],
      next_work_cursor: null,
      next_goal_cursor: null,
    }),
  );
  vi.stubGlobal("fetch", fetch);
  const onStartWork = vi.fn();
  const onOpenWork = vi.fn();
  const onOpenConversation = vi.fn();
  const openRelated = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ManagementDelegation
        actorId="test-owner"
        onOpenWork={onOpenWork}
        onStartWork={onStartWork}
        onOpenConversation={onOpenConversation}
        relatedWork={(id) =>
          id === row.work_id
            ? { label: "Open electricity investigation", open: openRelated }
            : undefined
        }
      />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  const filter = await screen.findByRole("combobox", {
    name: "Show assignments",
  });
  expect(
    screen.getByRole("option", { name: "Needs my input (1)" }),
  ).toBeVisible();
  await user.selectOptions(filter, "input");
  expect(screen.getByText("Which case should this audit cover?")).toBeVisible();
  expect(screen.queryByText("Verify the dispatch record")).toBeNull();
  expect(screen.getByText("Waiting · Needs your input")).toBeVisible();
  await user.click(
    screen.getByRole("button", {
      name: "Open work for Check the scope of the audit",
    }),
  );
  expect(onOpenWork).toHaveBeenCalledWith("work-own-waiting");
  await user.click(screen.getByRole("button", { name: "Open conversation" }));
  expect(onOpenConversation).toHaveBeenCalledWith(
    "original-request",
    "original-thread",
  );
  await user.click(screen.getByText("Assignment details"));
  expect(screen.getByText(row.instruction)).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Open electricity investigation" }),
  );
  expect(openRelated).toHaveBeenCalledOnce();
  await user.selectOptions(filter, "verified");
  await user.click(
    screen.getByRole("button", {
      name: "Open assignment for Verify the dispatch record",
    }),
  );
  expect(onOpenWork).toHaveBeenCalledWith("goal-pursuit:root");
  await user.click(screen.getByRole("button", { name: "Delegate work" }));
  expect(onStartWork).toHaveBeenCalledOnce();
  expect(fetch).toHaveBeenCalledWith(
    "/api/work/management-delegations",
    expect.objectContaining({
      credentials: "same-origin",
    }),
  );
});

it("keeps partial assignment results honest and loads the next authorized page", async () => {
  const page = {
    scope: "personal",
    as_of: "2026-12-03T18:00:00Z",
    next_goal_cursor: null,
  };
  const row = {
    id: "work-own-complete",
    title: "Summarize closed orders",
    instruction: "Summarize closed orders",
    kind: "work",
    status: "completed",
    work_id: "work-own-complete",
    goal_id: null,
    request_id: null,
    thread_id: null,
    deadline: null,
    created_at: null,
    updated_at: null,
    wait_kind: null,
    next_action: null,
    needs_my_input: false,
    verified: false,
  };
  const fetch = vi.fn(async (url: string) => {
    const cursor = new URL(url, location.origin).searchParams.get(
      "work_cursor",
    );
    if (cursor === "next-authorized-work") {
      return Response.json({
        ...page,
        next_work_cursor: "last-page",
        items: [row],
      });
    }
    if (cursor === "last-page") {
      return Response.json({ ...page, next_work_cursor: null, items: [] });
    }
    return Response.json({
      ...page,
      next_work_cursor: "next-authorized-work",
      items: [],
    });
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ManagementDelegation actorId="reader" onOpenWork={vi.fn()} />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  const loadMore = await screen.findByRole("button", {
    name: "Load more assignments",
  });
  expect(screen.queryByText("No assignments yet.")).toBeNull();
  expect(
    screen.queryByRole("combobox", { name: "Show assignments" }),
  ).toBeNull();
  expect(screen.queryByRole("button", { name: "Delegate work" })).toBeNull();
  await user.click(loadMore);
  expect(
    await screen.findByRole("heading", { name: "Summarize closed orders" }),
  ).toBeVisible();
  expect(screen.getByRole("option", { name: "All assignments" })).toBeVisible();
  expect(fetch).toHaveBeenLastCalledWith(
    "/api/work/management-delegations?work_cursor=next-authorized-work",
    expect.anything(),
  );
  await user.click(
    screen.getByRole("button", { name: "Load more assignments" }),
  );
  expect(
    await screen.findByRole("option", { name: "All assignments (1)" }),
  ).toBeVisible();
});

it("submits an instruction from the Management route through the existing Start work composer", async () => {
  window.history.replaceState({}, "", "/?view=workflow&workflow=management");
  window.dispatchEvent(new PopStateEvent("popstate"));
  const preview = createPreviewApi();
  preview.delay(0);
  const workflow = {
    kind: "management",
    label: "Management delegation",
    status: "unavailable",
    scope_label: "Personal assignments",
    setup_available: false,
    management_delegation_available: true,
    subscriptions: [],
  };
  const fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const pathname = new URL(String(url), "http://localhost").pathname;
    if (pathname === "/api/session") {
      const session = await (await preview.fetch(url, init)).json();
      return Response.json({
        ...session,
        company_name: "Private Management fixture",
        operations: {
          ...session.operations,
          shaurya_workspace: true,
          ask: true,
          work: true,
        },
      });
    }
    if (pathname === "/api/work/staff-cases/workspace")
      return Response.json({ workflows: [workflow] });
    if (pathname === "/api/work/staff-cases/workspace/management")
      return Response.json({
        ...workflow,
        subscription_id: null,
        snapshot_id: null,
        as_of: null,
        source_revision: null,
        stale: false,
        coverage: "unknown",
        sources: [],
        active_case_ids: [],
        cases: [],
        selected_case: null,
        selected_record: null,
        selection_id: null,
        offset: 0,
        next_offset: null,
        domain: null,
        reporting_timezone: "UTC",
        local_date: null,
        monitor: null,
        analytics: null,
      });
    if (pathname === "/api/work/management-delegations")
      return Response.json({
        scope: "personal",
        as_of: "2026-12-03T18:00:00Z",
        items: [],
        next_work_cursor: null,
        next_goal_cursor: null,
      });
    if (pathname === "/api/ask" && init?.method === "POST") {
      return Response.json({ error: "test_transport_only" }, { status: 503 });
    }
    return preview.fetch(url, init);
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const user = userEvent.setup();
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  try {
    expect(await screen.findByText("No assignments yet.")).toBeVisible();
    const reads = () =>
      fetch.mock.calls.filter(
        ([url]) => String(url) === "/api/work/management-delegations",
      ).length;
    const originalReads = reads();
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(reads()).toBeGreaterThan(originalReads));
    expect(
      screen.getByText("Select Delegate work to give Fyralis an assignment."),
    ).toBeVisible();
    await user.click(
      await screen.findByRole("button", { name: "Delegate work" }),
    );
    expect(screen.getByText("Assign work to Fyralis")).toBeVisible();
    expect(
      fetch.mock.calls.some(
        ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
      ),
    ).toBe(false);
    const text =
      "Reconcile the recorded operating costs and show the supporting entries.";
    fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
      target: { value: text },
    });
    await user.click(screen.getByRole("button", { name: "Start work" }));
    await waitFor(() => {
      const sent = fetch.mock.calls.find(
        ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
      );
      expect(sent).toBeDefined();
      expect(JSON.parse(String(sent?.[1]?.body))).toMatchObject({
        message_text: text,
        message_intent: "start_work",
      });
    });
  } finally {
    window.history.replaceState({}, "", "/");
  }
});

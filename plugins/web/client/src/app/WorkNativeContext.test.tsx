import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import native from "../api/fixtures/native-goal-work-queued.json";
import { WorkHub } from "./WorkHub";

afterEach(() => vi.unstubAllGlobals());

it("keeps the real Work view recoverable across incomplete context, then opens the existing native Goal job", async () => {
  let corrected = false;
  const json = (value: unknown) =>
    new Response(JSON.stringify(value), {
      headers: { "Content-Type": "application/json" },
    });
  const fetch = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/work/context")
      return json(
        corrected
          ? {
              actor_object_id: "operator",
              provider_object_id: "company",
              workspace_ids: ["company-files"],
            }
          : { improvement_available: false },
      );
    if (url.pathname === "/api/work")
      return json({ items: [native.work], next_cursor: null });
    if (url.pathname === "/api/work/tools") return json({ tools: [] });
    if (url.pathname === `/api/work/${native.work.request.command_id}`)
      return json(native);
    if (url.pathname === "/api/artifacts")
      return json({
        index: {
          resource_id: "company-files",
          artifacts: [],
          next_offset: null,
          complete: true,
        },
      });
    throw new Error("Unexpected native route " + url.pathname);
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <WorkHub selectedWorkId={native.work.request.command_id} />
    </QueryClientProvider>,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Work context is incomplete",
  );
  corrected = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Refresh work" }));
  const receipt = await screen.findByRole("region", { name: "Work progress" });
  expect(
    screen.getByRole("heading", { name: native.work.request.outcome }),
  ).toBeVisible();
  expect(within(receipt).getByRole("status")).toHaveTextContent(/queued/i);
  expect(
    fetch.mock.calls.every(
      ([, init]) =>
        !init ||
        !(init as RequestInit).method ||
        (init as RequestInit).method === "GET",
    ),
  ).toBe(true);
});

it("opens authorized saved Work without a capability provider on a read-only host", async () => {
  const json = (value: unknown) =>
    new Response(JSON.stringify(value), {
      headers: { "Content-Type": "application/json" },
    });
  let showSaved = false;
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    expect(init?.method ?? "GET").toBe("GET");
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/work/context")
      return json({
        actor_object_id: "operator",
        provider_object_id: null,
        workspace_ids: [],
        improvement_available: false,
      });
    if (url.pathname === "/api/work")
      return json({ items: showSaved ? [native.work] : [], next_cursor: null });
    if (url.pathname === `/api/work/${native.work.request.command_id}`)
      return json(native);
    if (url.pathname === "/api/work/tools") return json({ tools: [] });
    throw new Error("Unexpected native route " + url.pathname);
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <WorkHub
        readOnly
        onAsk={vi.fn()}
        onOpenGoal={vi.fn()}
        onOpenEvidence={vi.fn()}
      />
    </QueryClientProvider>,
  );

  expect(await screen.findByText("No saved work yet")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Ask Fyralis to start work" }),
  ).not.toBeInTheDocument();
  showSaved = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Refresh work" }));
  const saved = await screen.findByRole("button", { name: /queued/i });
  await userEvent.setup().click(saved);
  const progress = await screen.findByRole("region", { name: "Work progress" });
  expect(within(progress).getByRole("status")).toHaveTextContent(/queued/i);
  expect(
    screen.getByRole("heading", { name: native.work.request.outcome }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Start an assignment" }),
  ).not.toBeInTheDocument();
});

it("reads Work on return without polling its context or history while hidden", async () => {
  vi.useFakeTimers();
  try {
    const fetch = vi.fn(async (input: RequestInfo | URL) => {
      const path = new URL(String(input), "http://localhost").pathname;
      const data =
        path === "/api/work/context"
          ? {
              actor_object_id: "operator",
              provider_object_id: null,
              workspace_ids: [],
            }
          : path === "/api/work/tools"
            ? { tools: [] }
            : { items: [], next_cursor: null };
      return new Response(JSON.stringify(data), {
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetch);
    const client = new QueryClient();
    const work = (active: boolean) => (
      <QueryClientProvider client={client}>
        <WorkHub readOnly active={active} />
      </QueryClientProvider>
    );
    const view = render(work(true));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByText("No saved work yet")).toBeVisible();
    const contextReads = () =>
      fetch.mock.calls.filter(([url]) => String(url) === "/api/work/context");
    expect(contextReads()).toHaveLength(1);

    view.rerender(work(false));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(15_000);
    });
    expect(contextReads()).toHaveLength(1);

    view.rerender(work(true));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(contextReads()).toHaveLength(2);
    expect(screen.getByText("No saved work yet")).toBeVisible();
    view.unmount();
    client.clear();
  } finally {
    vi.useRealTimers();
  }
});

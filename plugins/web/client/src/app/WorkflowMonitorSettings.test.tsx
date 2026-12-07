import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import {
  WorkflowMonitorActivity,
  WorkflowMonitorSettings,
} from "./WorkflowMonitorSettings";

const path = "/api/work/staff-cases/workspace/monitor/subscription-1";
const checkedAt = "2026-12-03T08:00:00Z";
const rule = { operation: "difference", comparison: "gt", threshold: "5" };
const settings = {
  authoring_id: "collections-method",
  method: {
    capability_id: "published-collections",
    capability_version: 1,
    binding_version: 2,
  },
  ends_at: "2026-12-04T08:00:00Z",
  follow_up_seconds: 86400,
  max_cases: 5,
  max_runs: 10,
  source_resource_ids: ["finance-exports"],
  opening: rule,
  settlement: { ...rule, comparison: "le", threshold: "0" },
  run_now_available: false,
  next_check_at: null,
};

function mount(children: ReactNode) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      {children}
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

it("requires explicit confirmation again following a changed monitor revision", async () => {
  let revision = 0;
  const commands: Record<string, unknown>[] = [];
  const onChanged = vi.fn();
  const view = () => ({
    state: revision === 3 ? "paused" : "active",
    revision,
    available_actions: revision === 3 ? ["resume"] : ["pause"],
    last_checked_at: checkedAt,
    last_successful_input_at: checkedAt,
    settings,
    activity: [],
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, request: RequestInit) => {
      expect(url).toBe(path);
      if (request.method !== "POST") return Response.json(view());
      commands.push(JSON.parse(String(request.body)));
      if (commands.length === 1) {
        revision = 2;
        return Response.json(
          { error: "case_monitor_changed" },
          { status: 409 },
        );
      }
      revision = 3;
      return Response.json({
        ...view(),
        receipt: {
          revision,
          action: "pause",
          actor_id: "finance",
          occurred_at: checkedAt,
        },
      });
    }),
  );
  const user = userEvent.setup();
  mount(
    <WorkflowMonitorSettings
      identity="finance"
      subscriptionId="subscription-1"
      onChanged={onChanged}
    />,
  );

  await user.click(
    await screen.findByRole("button", { name: "Pause monitoring" }),
  );
  expect(commands).toHaveLength(0);
  expect(screen.getByText(/Existing Work can continue/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Confirm pause" }));
  expect(await screen.findByText(/monitor changed/i)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Confirm pause" })).toBeNull();
  expect(commands).toHaveLength(1);
  await user.click(
    await screen.findByRole("button", { name: "Pause monitoring" }),
  );
  await user.click(screen.getByRole("button", { name: "Confirm pause" }));
  expect(
    await screen.findByRole("button", { name: "Resume monitoring" }),
  ).toBeVisible();
  expect(commands.map((item) => item.expected_revision)).toEqual([0, 2]);
  expect(commands[0].command_id).not.toEqual(commands[1].command_id);
  expect(onChanged).toHaveBeenCalledTimes(2);
  expect(screen.getByText("Unavailable for this subscription")).toBeVisible();
});

it("reads native monitor activity without scheduling a check", async () => {
  const fetch = vi.fn(async (url: string, request: RequestInit) => {
    expect(url).toBe(path);
    expect(request.method ?? "GET").toBe("GET");
    return Response.json({
      state: "paused",
      revision: 1,
      available_actions: [],
      last_checked_at: checkedAt,
      last_successful_input_at: checkedAt,
      settings,
      activity: [
        {
          revision: 1,
          action: "pause",
          actor_id: "finance",
          occurred_at: checkedAt,
        },
      ],
    });
  });
  vi.stubGlobal("fetch", fetch);
  mount(
    <WorkflowMonitorActivity
      identity="finance"
      subscriptionId="subscription-1"
    />,
  );
  expect(await screen.findByText("Monitoring paused")).toBeVisible();
  expect(screen.getByText("finance")).toBeVisible();
  expect(fetch).toHaveBeenCalledTimes(1);
});

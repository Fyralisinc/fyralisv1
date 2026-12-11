import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import type { AnalyticsWorkflowSummary } from "../api/workflowWorkspaceAnalytics";
import { WorkflowAnalyticsPane } from "./WorkflowAnalyticsPane";

const snapshotId = "a".repeat(64);
const recordId = "c".repeat(64);
const metric: AnalyticsWorkflowSummary["metrics"][number] = {
  id: "erp-sales-net",
  label: "Net sales for comparable dealers",
  formula: "Posted sales less returns.",
  unit: "t",
  value: "9007199254740993.004",
  status: "partial",
  time_basis: "period_flow",
  period: "2026-11",
  reason: "One dealer lacks a comparable month.",
  record_count: 1,
};
const summary: AnalyticsWorkflowSummary = {
  scope: { domain: "sales", dealer_ids: ["NORTH"], routes: [] },
  timezone: "Asia/Kathmandu",
  status: "current",
  source_revision: 5,
  snapshot_id: snapshotId,
  as_of: "2026-12-03T10:00:00Z",
  metrics: [metric],
};
const base = `/api/work/staff-cases/workspace/lost_sales/metrics/${metric.id}/records`;
const pinned = `subscription_id=north&snapshot_id=${snapshotId}`;

afterEach(() => vi.unstubAllGlobals());

it("opens exact metric records and original rows through signed snapshot-bound reads", async () => {
  const fetch = vi.fn(async (path: string) => {
    if (path === `${base}?${pinned}&offset=0`)
      return Response.json({
        snapshot_id: snapshotId,
        source_revision: 5,
        metric,
        previous_offset: null,
        next_offset: null,
        records: [
          {
            id: recordId,
            type: "sales_comparison",
            label: "North dealer",
            amount: metric.value,
            values: { dealer_id: "NORTH" },
            source_rows: [4],
          },
        ],
      });
    if (path === `${base}/${recordId}/original?${pinned}`)
      return Response.json({
        snapshot_id: snapshotId,
        source_revision: 5,
        sheet: "Sales",
        rows: [
          { number: 4, cells: { dealer_id: "NORTH", tonnes: metric.value } },
        ],
      });
    return Response.json({ error: "unexpected" }, { status: 404 });
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <WorkflowAnalyticsPane
        analytics={summary}
        kind="lost_sales"
        subscriptionId="north"
        identity="finance"
      />
    </QueryClientProvider>,
  );
  expect(fetch).not.toHaveBeenCalled();
  expect(screen.getByText("9,007,199,254,740,993.004 t")).toBeVisible();
  await user.click(screen.getByRole("button", { name: metric.label }));
  expect(await screen.findByText(metric.formula)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "View original" }));
  expect(await screen.findByText("Row 4")).toBeVisible();
  expect(screen.getByText("Export revision 5 · Sales")).toBeVisible();
  expect(screen.getByText("NORTH")).toBeVisible();
  expect(fetch.mock.calls).toEqual([
    [
      `${base}?${pinned}&offset=0`,
      expect.objectContaining({
        credentials: "same-origin",
        cache: "no-store",
      }),
    ],
    [
      `${base}/${recordId}/original?${pinned}`,
      expect.objectContaining({
        credentials: "same-origin",
        cache: "no-store",
      }),
    ],
  ]);
});

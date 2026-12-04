import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { MorningBrief } from "./MorningBrief";
import { useShauryaIndex } from "./ShauryaNavigation";

const identity = "signed-operator";
const indexPath = "/api/work/staff-cases/workspace";
const attentionPath = "/api/workspace/attention";
const day = "2026-12-03T08:00:00+05:45";
const collection = {
  kind: "collections",
  label: "Payment collections",
  status: "available",
  setup_available: false,
};
const workflowCase = {
  case_id: "invoice-case",
  key: ["Amber Metals", "NPR", "INV-42"],
  status: "open",
  due_at: null,
  work_ids: [],
  work_links: [],
  evidence: [],
  reports: [],
  measures: [],
  next_actor: null,
  reply_review_available: false,
  reply_waiting_for_source_refresh: false,
  understanding: null,
};
const projection = {
  ...collection,
  scope_label: "My workflow subscriptions",
  management_delegation_available: false,
  subscriptions: [
    { subscription_id: "flow-a", status: "active" },
    { subscription_id: "flow-b", status: "active" },
  ],
  subscription_id: "flow-a",
  snapshot_id: "flow-a-head",
  as_of: day,
  source_revision: "rev-1",
  stale: false,
  coverage: "unknown",
  sources: [],
  active_case_ids: [workflowCase.case_id],
  cases: [workflowCase],
  selected_case: null,
  selected_record: null,
  selection_id: null,
  offset: 0,
  next_offset: 25,
  domain: null,
  reporting_timezone: "Asia/Kathmandu",
  local_date: "2026-12-03",
  monitor: null,
  analytics: null,
};
const pendingDecision = {
  item_id: "actual-decision",
  target: { kind: "decision", decision_id: "actual-decision-id" },
  title: "Approve the revised limit",
  detail: "Pending your decision",
  due_at: null,
  state: "unresolved",
  unread: true,
};
const reviewedInvoiceMetric = {
  id: "tracked-overdue-balance",
  label: "Remaining overdue in reviewed invoices",
  unit: "NPR",
  status: "known",
  value: "0",
  as_of: day,
  definition_version: "preset-v1",
  time_basis: "snapshot",
  case_ids: [],
  denominator_case_ids: [],
};

function mount(actorId?: string) {
  const onNavigate = vi.fn();
  const onOpenDecision = vi.fn();
  function Route() {
    const index = useShauryaIndex(true, identity);
    return (
      <MorningBrief
        identity={identity}
        actorId={actorId}
        index={index}
        onNavigate={onNavigate}
        onOpenDecision={onOpenDecision}
      />
    );
  }
  const ui = render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { staleTime: 15_000 } } })
      }
    >
      <Route />
    </QueryClientProvider>,
  );
  return { ...ui, onNavigate, onOpenDecision };
}

afterEach(() => vi.unstubAllGlobals());

it("uses exact installations and keeps addressed decisions separate from workflow cases during recovery", async () => {
  let denied = true;
  let revokeFirst = false;
  const reads: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string, init: RequestInit) => {
      expect(init.method ?? "GET").toBe("GET");
      const url = new URL(raw, "http://localhost");
      if (url.pathname === indexPath) {
        return Response.json({
          workflows: [
            { ...collection, subscriptions: projection.subscriptions },
          ],
        });
      }
      if (url.pathname === attentionPath) {
        return Response.json({
          items: [
            pendingDecision,
            {
              ...pendingDecision,
              item_id: "already-answered",
              title: "Past decision",
              state: "decision_recorded",
            },
            {
              ...pendingDecision,
              item_id: "not-a-decision",
              title: "Workflow follow-up from inbox",
              target: {
                kind: "case",
                workflow: "collections",
                subscription_id: "flow-a",
                case_id: "invoice-case",
              },
            },
          ],
        });
      }
      expect(url.pathname).toBe(indexPath + "/collections");
      const subscriptionId = url.searchParams.get("subscription_id");
      reads.push(subscriptionId ?? "unqualified");
      if (subscriptionId === "flow-a")
        return revokeFirst
          ? Response.json({}, { status: 403 })
          : Response.json(projection);
      expect(subscriptionId).toBe("flow-b");
      return denied
        ? Response.json({}, { status: 403 })
        : Response.json({
            ...projection,
            subscription_id: "flow-b",
            snapshot_id: "flow-b-head",
            active_case_ids: [],
            cases: [],
            next_offset: null,
          });
    }),
  );

  const user = userEvent.setup();
  const { onNavigate, onOpenDecision } = mount();
  await user.click(
    await screen.findByRole("button", { name: /Approve the revised limit/ }),
  );
  expect(onOpenDecision).toHaveBeenCalledWith("actual-decision-id");
  expect(screen.queryByText("Past decision")).toBeNull();
  expect(screen.queryByText("Workflow follow-up from inbox")).toBeNull();

  await user.click(await screen.findByText("Other cases and visibility"));
  expect(await screen.findByText("Access unavailable.")).toBeVisible();
  expect(screen.getByText(/more cases in the workflow/)).toBeVisible();
  await user.click(
    screen.getByRole("link", { name: /Browse payment collections · 1 cases/i }),
  );
  expect(onNavigate).toHaveBeenCalledWith({
    section: "workflow",
    workflow: "collections",
    subscriptionId: "flow-a",
    tab: "overview",
  });
  const firstCase = screen.getByRole("link", { name: /INV-42/ });
  const href = new URL(firstCase.getAttribute("href")!);
  expect(href.searchParams.get("subscription")).toBe("flow-a");
  expect(href.searchParams.get("case")).toBe("invoice-case");
  await user.click(firstCase);
  expect(onNavigate).toHaveBeenCalledWith({
    section: "workflow",
    workflow: "collections",
    subscriptionId: "flow-a",
    caseId: "invoice-case",
  });
  expect(reads).toEqual(["flow-a", "flow-b"]);

  denied = false;
  await user.click(
    screen.getByRole("button", { name: /Retry payment collections/i }),
  );
  await screen.findByRole("link", { name: /Open payment collections · 2/i });
  expect(reads).toEqual(["flow-a", "flow-b", "flow-b"]);

  revokeFirst = true;
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  expect(await screen.findByText("Access unavailable.")).toBeVisible();
  expect(screen.queryByRole("link", { name: /INV-42/ })).toBeNull();
});

it("revalidates a newly restored installation before showing its previously cached cases", async () => {
  let visible = true;
  let detailReads = 0;
  let finishRead!: () => void;
  const renewedRead = new Promise<void>((resolve) => {
    finishRead = resolve;
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) => {
      const url = new URL(raw, "http://localhost");
      if (url.pathname === indexPath) {
        const workflows = visible
          ? [{ ...collection, subscriptions: [projection.subscriptions[0]] }]
          : [];
        return Response.json({ workflows });
      }
      if (url.pathname === attentionPath) return Response.json({ items: [] });
      expect(url.searchParams.get("subscription_id")).toBe("flow-a");
      detailReads += 1;
      if (detailReads === 1) return Response.json(projection);
      expect(visible).toBe(true);
      await renewedRead;
      return Response.json({
        ...projection,
        snapshot_id: "flow-a-new-head",
        source_revision: "rev-2",
        active_case_ids: ["new-invoice-case"],
        cases: [
          {
            ...workflowCase,
            case_id: "new-invoice-case",
            key: ["Cobalt Metals", "NPR", "INV-61"],
          },
        ],
      });
    }),
  );

  const user = userEvent.setup();
  mount("accountable-actor");
  await user.click(screen.getByText("Other cases and visibility"));
  expect(await screen.findByRole("link", { name: /INV-42/ })).toBeVisible();

  visible = false;
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  expect(
    await screen.findByText(
      "This account has no readable workflow installations.",
    ),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: /INV-42/ })).toBeNull();
  expect(detailReads).toBe(1);

  visible = true;
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  await waitFor(() => expect(detailReads).toBe(2));
  expect(screen.queryByRole("link", { name: /INV-42/ })).toBeNull();
  expect(
    screen.getByText("Reading authorized workflow records…"),
  ).toBeVisible();
  finishRead();
  expect(await screen.findByRole("link", { name: /INV-61/ })).toBeVisible();
});

it("shows a reviewed zero without turning stale figures or a missing decision identity into zeros", async () => {
  let stale = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) => {
      const url = new URL(raw, "http://localhost");
      if (url.pathname === indexPath) {
        return Response.json({
          workflows: [
            { ...collection, subscriptions: [projection.subscriptions[0]] },
          ],
        });
      }
      if (url.pathname === attentionPath) {
        return Response.json({
          items: [
            {
              ...pendingDecision,
              target: { kind: "work", work_id: "direct-work" },
              title: "Confirm a corrected export",
            },
          ],
        });
      }
      return Response.json({
        ...projection,
        coverage: stale ? "stale" : "current",
        stale,
        active_case_ids: [],
        cases: [],
        next_offset: null,
        domain: {
          coverage_label: "Reviewed invoices",
          inspected_count: 1,
          eligible_count: 1,
          excluded_count: 0,
          records: [],
          views: [],
          metrics: [reviewedInvoiceMetric],
        },
      });
    }),
  );
  const user = userEvent.setup();
  const { onNavigate } = mount();
  const reviewed = await screen.findByRole("region", {
    name: "Reviewed position",
  });
  expect(within(reviewed).getByText("NPR 0")).toBeVisible();
  expect(
    screen.getByText("Personal decisions are unavailable for this session."),
  ).toBeVisible();
  await user.click(
    screen.getByRole("link", { name: "Open Needs my attention" }),
  );
  expect(onNavigate).toHaveBeenCalledWith({ section: "alerts" });

  stale = true;
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  await user.click(screen.getByText("Other cases and visibility"));
  expect(await screen.findByText("Stale source snapshot.")).toBeVisible();
  expect(
    screen.queryByRole("region", { name: "Reviewed position" }),
  ).toBeNull();
  expect(screen.queryByText("NPR 0")).toBeNull();
  expect(screen.queryByText("No decisions are waiting for you.")).toBeNull();
});

it.each([false, true])(
  "opens the largest reviewed invoice and discloses absent follow-up only when verified (active: %s)",
  async (active) => {
    const sourceId = "source-row:reed-f71";
    const largestId = active ? "reed-case" : sourceId;
    const overdue = active ? "75000" : "275000";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (raw: string) => {
        const url = new URL(raw, "http://localhost");
        if (url.pathname === indexPath) {
          return Response.json({
            workflows: [
              { ...collection, subscriptions: [projection.subscriptions[0]] },
            ],
          });
        }
        if (url.pathname === attentionPath) return Response.json({ items: [] });
        return Response.json({
          ...projection,
          coverage: "current",
          active_case_ids: active ? [largestId] : [],
          cases: [],
          next_offset: null,
          domain: {
            coverage_label: "Reviewed invoices",
            inspected_count: 1,
            eligible_count: 1,
            excluded_count: 0,
            views: [],
            metrics: [
              {
                ...reviewedInvoiceMetric,
                value: overdue,
                case_ids: [largestId],
              },
            ],
            records: [
              {
                id: largestId,
                source_record_id: sourceId,
                native_case_id: active ? largestId : null,
                in_current_cohort: true,
                key: ["Reed", "F-71"],
                label: "Reed / F-71",
                status: "outstanding",
                cells: [
                  {
                    id: "overdue_balance",
                    label: "Remaining overdue",
                    value: overdue,
                    unit: "NPR",
                  },
                  {
                    id: "net_posted",
                    label: "Posted",
                    value: "0",
                    unit: "NPR",
                  },
                ],
                source_refs: [
                  {
                    resource_id: "erp-receivables",
                    artifact_id: "ar-original",
                    logical_revision: 1,
                    evidence_id: "finance-ar-original",
                    row_numbers: [7],
                  },
                ],
                work_ids: [],
                reason: null,
                reports: [],
              },
            ],
          },
        });
      }),
    );
    const user = userEvent.setup();
    const { onNavigate } = mount("signed-executive");
    const largestBalance = await screen.findByRole("link", {
      name: /Open largest reviewed balance.*Reed/,
    });
    expect(largestBalance).toHaveTextContent(
      active ? "NPR 75,000" : "NPR 275,000",
    );
    const note = screen.queryByText(
      "Outside automatic collections follow-up.",
    );
    if (active) expect(note).toBeNull();
    else expect(note).toBeVisible();
    await user.click(largestBalance);
    expect(onNavigate).toHaveBeenCalledWith({
      section: "workflow",
      workflow: "collections",
      subscriptionId: "flow-a",
      caseId: largestId,
    });
  },
);

it("identifies the exact yard and cutoff in the visible evidence gap", async () => {
  const daily = { ...collection, kind: "daily", label: "Stock reconciliation" };
  const gapId = "source-row:rewa-d8";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) => {
      const { pathname } = new URL(raw, "http://localhost");
      if (pathname === indexPath)
        return Response.json({
          workflows: [
            { ...daily, subscriptions: [projection.subscriptions[0]] },
          ],
        });
      if (pathname === attentionPath) return Response.json({ items: [] });
      return Response.json({
        ...projection,
        ...daily,
        active_case_ids: [],
        cases: [],
        next_offset: null,
        domain: {
          coverage_label: "Reviewed yard cutoffs",
          inspected_count: 1,
          eligible_count: 1,
          excluded_count: 0,
          views: [],
          metrics: [],
          records: [
            {
              id: gapId,
              source_record_id: gapId,
              native_case_id: null,
              in_current_cohort: true,
              key: ["Rewa", "D8"],
              label: "Rewa / D8",
              status: "unknown",
              cells: [
                {
                  id: "expected_ledger",
                  label: "Expected",
                  value: "500",
                  unit: "tonnes",
                },
              ],
              source_refs: [
                {
                  resource_id: "yard-records",
                  artifact_id: "stock-ledger",
                  logical_revision: 1,
                  evidence_id: "stock-original",
                  row_numbers: [8],
                },
              ],
              work_ids: [],
              reason: null,
              reports: [],
            },
          ],
        },
      });
    }),
  );
  const user = userEvent.setup();
  const { onNavigate } = mount("signed-executive");
  expect(await screen.findByRole("link", { name: "Missing evidence" })).toBeVisible();
  const region = screen.getByRole("region", { name: "Visibility limits" });
  expect(
    await within(region).findByText("Rewa · D8 — Stock difference is unknown."),
  ).toBeVisible();
  await user.click(
    within(region).getByRole("link", { name: "Open Rewa · D8" }),
  );
  expect(onNavigate).toHaveBeenCalledWith({
    section: "workflow",
    workflow: "daily",
    subscriptionId: "flow-a",
    caseId: gapId,
  });
});

it("limits parallel installation reads and aborts them when the brief is left", async () => {
  const started: AbortSignal[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string, init: RequestInit) => {
      const url = new URL(raw, "http://localhost");
      if (url.pathname === indexPath) {
        const subscriptions = Array.from({ length: 5 }, (_, index) => ({
          subscription_id: `flow-${index}`,
        }));
        return Response.json({ workflows: [{ ...collection, subscriptions }] });
      }
      if (url.pathname === attentionPath) return Response.json({ items: [] });
      const signal = init.signal!;
      started.push(signal);
      return await new Promise<Response>((_, reject) =>
        signal.addEventListener("abort", () => reject(signal.reason), {
          once: true,
        }),
      );
    }),
  );
  const { unmount } = mount("accountable-actor");
  await waitFor(() => expect(started).toHaveLength(3));
  expect(
    screen.getByText("Reading authorized workflow records…"),
  ).toBeVisible();
  expect(
    await screen.findByText("No decisions are waiting for you."),
  ).toBeVisible();
  unmount();
  await waitFor(() =>
    expect(started.every((signal) => signal.aborted)).toBe(true),
  );
  expect(started).toHaveLength(3);
});

it("lets the CEO reopen an accepted request from the brief", async () => {
  vi.stubGlobal("fetch", vi.fn(async (raw: string) => {
    const path = new URL(raw, "http://localhost").pathname;
    if (path === indexPath) return Response.json({ workflows: [] });
    if (path === attentionPath) return Response.json({ items: [{
      ...pendingDecision, item_id: "accepted-71", title: "Reed · F-71",
      detail: "Accepted by Sales", state: "follow_up_accepted",
      target: { kind: "record_follow_up", workflow: "collections", follow_up_id: "request-71", due_date: "2026-12-10", direction: "sent" },
    }] });
    return Response.json({}, { status: 404 });
  }));
  const { onNavigate } = mount("signed-executive");
  const section = await screen.findByRole("region", { name: "Follow-ups you requested" });
  expect(within(section).getByText("Accepted by Sales")).toBeVisible();
  await userEvent.click(within(section).getByRole("link", { name: "Reed · F-71" }));
  expect(onNavigate).toHaveBeenCalledWith({ section: "alerts", followUpId: "request-71" });
});

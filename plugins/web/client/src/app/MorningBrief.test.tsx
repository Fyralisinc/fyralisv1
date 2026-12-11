import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { MorningBrief } from "./MorningBrief";
import { useShauryaIndex } from "./ShauryaNavigation";

const identity = "signed-operator";
const indexPath = "/api/work/staff-cases/workspace";
const attentionPath = "/api/workspace/attention";
const sharedFollowUpsPath = "/api/workspace/follow-ups/shared";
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
  const onOpenSource = vi.fn();
  function Route() {
    const index = useShauryaIndex(true, identity);
    return (
      <MorningBrief
        identity={identity}
        actorId={actorId}
        index={index}
        onNavigate={onNavigate}
        onOpenDecision={onOpenDecision}
        onOpenSource={onOpenSource}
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
  return { ...ui, onNavigate, onOpenDecision, onOpenSource };
}

afterEach(() => vi.unstubAllGlobals());

it("carries a linked dealer order from Finance review to the new invoice and removes its details on refresh when access is withdrawn", async () => {
  const journey = {
    dealer: "Amber Metals",
    origin_invoice_number: "INV-42",
    origin_invoice_balance: "500000",
    origin_invoice_net_posted: "1500000",
    disputed_balance: "300000",
    undisputed_balance: "200000",
    order_number: "SO-53",
    order_line: "1",
    status: "ready_for_finance",
    hold_reason: "Overdue invoice INV-42",
    owner_label: "Finance desk",
    due_date: "2026-12-04",
    next_action: "Decide whether to release the order.",
    signed_delivery_reference: null,
    issued_invoice_number: null,
    issued_invoice_balance: null,
    currency: "NPR",
    evidence_ids: ["approved-order-register"],
    origin_invoice_record: {
      subscription_id: "flow-a",
      case_id: "invoice-case",
    },
    order_record: { subscription_id: "orders-a", case_id: "order-case" },
    issued_invoice_record: null,
  };
  let stage: "review" | "invoiced" | "paid" | "revoked" = "review";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) => {
      const url = new URL(raw, "http://localhost");
      if (url.pathname === sharedFollowUpsPath)
        return Response.json({ items: [] });
      if (url.pathname === indexPath) {
        return Response.json({
          workflows: [
            { ...collection, subscriptions: [projection.subscriptions[0]] },
          ],
        });
      }
      if (url.pathname === attentionPath) {
        return Response.json({
          items: [],
          dealer_order_journeys:
            stage === "revoked"
              ? []
              : [
                  stage === "review"
                    ? journey
                    : {
                        ...journey,
                        status: stage === "paid" ? "collected" : "invoiced",
                        next_action:
                          stage === "paid"
                            ? "Payment is posted."
                            : "Track payment against the new invoice.",
                        signed_delivery_reference: "POD-53",
                        issued_invoice_number: "INV-67",
                        issued_invoice_amount: "700000",
                        issued_invoice_balance: stage === "paid" ? "0" : null,
                        issued_invoice_record: {
                          subscription_id: "flow-a",
                          case_id: "next-invoice-case",
                        },
                      },
                ],
        });
      }
      expect(url.pathname).toBe(indexPath + "/collections");
      if (url.searchParams.has("case_id")) {
        expect(url.searchParams.get("case_id")).toBe("invoice-case");
        expect(url.searchParams.get("subscription_id")).toBe("flow-a");
        return Response.json({
          ...projection,
          selected_case: workflowCase,
          selection_id: workflowCase.case_id,
          latest_inquiry_reply: {
            investigation_id: "damaged-bag-inquiry",
            evidence_id:
              stage === "review" ? "signed-inspection" : "signed-correction",
            question_id: "signed-inspection-request",
            author: "Sita",
            reported_at: day,
            text:
              stage === "review"
                ? "Receiving confirmed three damaged bags."
                : "Receiving corrected the total to two damaged bags.",
          },
        });
      }
      return Response.json({ ...projection, cases: [], active_case_ids: [] });
    }),
  );
  const user = userEvent.setup();
  const { onNavigate, onOpenSource } = mount("signed-chief-executive");
  const section = await screen.findByRole("region", {
    name: "Collections and dealer orders",
  });
  expect(within(section).getByText("Ready for Finance review")).toBeVisible();
  expect(within(section).getByText("NPR 500,000")).toBeVisible();
  expect(within(section).getByText("NPR 300,000")).toBeVisible();
  expect(within(section).getByText("NPR 200,000")).toBeVisible();
  expect(within(section).getByText(/Finance desk/)).toBeVisible();
  expect(
    within(section).getByText("Decide whether to release the order."),
  ).toBeVisible();
  expect(
    await within(section).findByText("Receiving confirmed three damaged bags."),
  ).toBeVisible();
  const originalReply = within(section).getByRole("button", {
    name: "Open original reply",
  });
  expect(originalReply).toHaveAttribute(
    "data-question-id",
    "signed-inspection-request",
  );
  await user.click(originalReply);
  expect(onOpenSource).toHaveBeenCalledWith("signed-inspection", {
    title: "Signed staff reply",
  });
  await user.click(
    within(section).getByRole("link", { name: "Open original invoice INV-42" }),
  );
  expect(onNavigate).toHaveBeenCalledWith({
    section: "workflow",
    workflow: "collections",
    subscriptionId: "flow-a",
    caseId: "invoice-case",
  });

  stage = "invoiced";
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  expect(await screen.findByText("POD-53")).toBeVisible();
  const invoiceLink = screen.getByRole("link", {
    name: "Open new invoice INV-67",
  });
  await user.click(invoiceLink);
  expect(onNavigate).toHaveBeenCalledWith({
    section: "workflow",
    workflow: "collections",
    subscriptionId: "flow-a",
    caseId: "next-invoice-case",
  });
  expect(screen.getByText("NPR 700,000")).toBeVisible();
  expect(screen.getByText("Awaiting bank verification")).toBeVisible();
  expect(
    await screen.findByText(
      "Receiving corrected the total to two damaged bags.",
    ),
  ).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Open original reply" }),
  ).toHaveAttribute("data-question-id", "signed-inspection-request");

  stage = "paid";
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  expect(await screen.findByText("Paid")).toBeVisible();
  expect(screen.getByText("NPR 0")).toBeVisible();

  stage = "revoked";
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Refresh brief" })).toBeEnabled(),
  );
  expect(
    screen.queryByRole("region", { name: "Collections and dealer orders" }),
  ).toBeNull();
  expect(screen.queryByText("POD-53")).toBeNull();
});

it("uses exact installations and keeps addressed decisions separate from workflow cases during recovery", async () => {
  let denied = true;
  let revokeFirst = false;
  const reads: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string, init: RequestInit) => {
      expect(init.method ?? "GET").toBe("GET");
      const url = new URL(raw, "http://localhost");
      if (url.pathname === sharedFollowUpsPath)
        return Response.json({ items: [] });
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
      if (url.searchParams.has("case_id")) {
        expect(subscriptionId).toBe("flow-a");
        expect(url.searchParams.get("case_id")).toBe(workflowCase.case_id);
        if (revokeFirst) return Response.json({}, { status: 403 });
        return Response.json({
          ...projection,
          selection_id: workflowCase.case_id,
          selected_record: {
            ...workflowCase,
            id: workflowCase.case_id,
            source_record_id: "amber-invoice-source",
            native_case_id: workflowCase.case_id,
            in_current_cohort: true,
            label: "Amber Metals / INV-42",
            status: "outstanding",
            reason: null,
            source_refs: [],
            cells: [
              {
                id: "remaining_promise",
                label: "Unfulfilled reviewed promise",
                value: "1000000",
                unit: "NPR",
              },
            ],
          },
          selected_case: {
            ...workflowCase,
            understanding: {
              subject_object_id: "amber-invoice",
              subject_name: "Amber Metals invoice",
              status: "current",
              entries: [],
              history: [],
              original_evidence_ids: [],
              report_owner_object_id: null,
              latest_inquiry_reply: {
                investigation_id: "invoice-inquiry",
                evidence_id: "original-staff-reply",
                author: "Finance desk",
                reported_at: day,
                text: "Finance has logged a ticket for the late file.",
              },
            },
          },
        });
      }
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
  const { onNavigate, onOpenDecision, onOpenSource } = mount();
  await user.click(
    await screen.findByRole("button", { name: /Approve the revised limit/ }),
  );
  expect(onOpenDecision).toHaveBeenCalledWith("actual-decision-id");
  const decisions = screen.getByRole("region", { name: "Decisions for you" });
  const agenda = screen.getByRole("region", { name: "Meeting agenda" });
  expect(
    decisions.compareDocumentPosition(agenda) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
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
  expect(
    await screen.findByText("Finance has logged a ticket for the late file."),
  ).toBeVisible();
  expect(
    screen.getByText("NPR 1,000,000 remaining on the reviewed promise"),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Open original reply" }));
  expect(onOpenSource).toHaveBeenCalledWith("original-staff-reply", {
    title: "Signed staff reply",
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
  expect(
    screen.queryByText("Finance has logged a ticket for the late file."),
  ).toBeNull();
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
      if (url.pathname === sharedFollowUpsPath)
        return Response.json({ items: [] });
      if (url.pathname === indexPath) {
        const workflows = visible
          ? [{ ...collection, subscriptions: [projection.subscriptions[0]] }]
          : [];
        return Response.json({ workflows });
      }
      if (url.pathname === attentionPath) return Response.json({ items: [] });
      expect(url.searchParams.get("subscription_id")).toBe("flow-a");
      if (url.searchParams.has("case_id"))
        return Response.json({}, { status: 403 });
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
      if (url.pathname === sharedFollowUpsPath)
        return Response.json({ items: [] });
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
        if (url.pathname === sharedFollowUpsPath)
          return Response.json({ items: [] });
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
    const note = screen.queryByText("Outside automatic collections follow-up.");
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
      if (pathname === sharedFollowUpsPath) return Response.json({ items: [] });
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
              record_coverage: "unknown",
              cells: [
                {
                  id: "expected_ledger",
                  label: "Expected",
                  value: null,
                  unit: "tonnes",
                },
                {
                  id: "net_recorded_movement",
                  label: "Net recorded movement",
                  value: "-10",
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
  expect(
    await screen.findByRole("link", { name: "Missing evidence" }),
  ).toBeVisible();
  const region = screen.getByRole("region", { name: "Visibility limits" });
  expect(
    await within(region).findByText("Rewa · D8 — Stock difference is unknown."),
  ).toBeVisible();
  expect(
    within(region).getByText(/The opening balance is missing/),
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
      if (url.pathname === sharedFollowUpsPath)
        return Response.json({ items: [] });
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
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) => {
      const path = new URL(raw, "http://localhost").pathname;
      if (path === sharedFollowUpsPath) return Response.json({ items: [] });
      if (path === indexPath) return Response.json({ workflows: [] });
      if (path === attentionPath)
        return Response.json({
          items: [
            {
              ...pendingDecision,
              item_id: "accepted-71",
              title: "Reed · F-71",
              detail: "Accepted by Sales",
              state: "follow_up_accepted",
              target: {
                kind: "record_follow_up",
                workflow: "collections",
                follow_up_id: "request-71",
                due_date: "2026-12-10",
                direction: "sent",
              },
            },
          ],
        });
      return Response.json({}, { status: 404 });
    }),
  );
  const { onNavigate } = mount("signed-executive");
  const section = await screen.findByRole("region", {
    name: "Follow-ups you requested",
  });
  expect(within(section).getByText("Accepted by Sales")).toBeVisible();
  await userEvent.click(
    within(section).getByRole("link", { name: "Reed · F-71" }),
  );
  expect(onNavigate).toHaveBeenCalledWith({
    section: "alerts",
    followUpId: "request-71",
  });
});

const matchedBank = {
  evidence_id: "bank-evidence",
  resource_id: "bank-postings",
  artifact_id: "bank-export",
  logical_revision: 2,
  row_numbers: [7],
  subscription_id: "flow-a",
  snapshot_id: "flow-a-bank-revised",
  case_id: "reed-71",
};
const reedFollowUp = {
  item_id: "updated-reed",
  target: {
    kind: "record_follow_up",
    workflow: "collections",
    follow_up_id: "request-71",
    latest_update_id: "rita-update",
    due_date: "2026-12-09",
    direction: "sent",
  },
  title: "Reed · F-71",
  detail: "Update from Rita Shah (Sales)",
  state: "follow_up_updated",
  unread: true,
  due_at: null,
  follow_up: {
    owner_label: "Rita Shah (Sales)",
    local_date: "2026-12-08",
    days_overdue: 0,
    accepted_at: "2026-12-07T09:00:00+05:45",
    accepted_local_date: "2026-12-07",
    reporting_timezone: "Asia/Kathmandu",
    latest_update: {
      id: "rita-update",
      author_id: "rita",
      author_label: "Rita Shah (Sales)",
      posted_at: "2026-12-07T18:30:00Z",
      text: "The clerk promised a callback. No payment date or amount agreed.",
    },
    finance: {
      currency: "NPR",
      overdue_balance: "200000",
      net_posted_since_request: "75000",
      bank_source: matchedBank,
      balance_source: { ...matchedBank, evidence_id: "aging-evidence" },
    },
  },
};

function stubFollowUpAttention(read: () => Response | Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) => {
      const path = new URL(raw, "http://localhost").pathname;
      if (path === sharedFollowUpsPath) return Response.json({ items: [] });
      if (path === indexPath) return Response.json({ workflows: [] });
      expect(path).toBe(attentionPath);
      return read();
    }),
  );
}

it("shows requested follow-ups loading at the front door and jumps to them once they arrive", async () => {
  let finish!: (response: Response) => void;
  const read = new Promise<Response>((resolve) => {
    finish = resolve;
  });
  stubFollowUpAttention(() => read);
  mount("signed-executive");

  const title = screen.getByRole("heading", { name: "Morning brief" });
  const header = within(title.closest("header")!);
  expect(header.getByRole("status")).toHaveTextContent(
    "Checking follow-ups you requested…",
  );
  expect(screen.getByText("Checking your decision inbox…")).toBeVisible();
  expect(
    header.queryByRole("link", { name: "Follow-ups you requested" }),
  ).toBeNull();
  expect(screen.queryByText("Reed · F-71")).toBeNull();
  expect(screen.queryByText(/still overdue|day overdue/)).toBeNull();

  finish(Response.json({ items: [pendingDecision, reedFollowUp] }));
  const jump = await header.findByRole("link", {
    name: "Follow-ups you requested",
  });
  expect(header.queryByRole("status")).toBeNull();
  const heading = screen.getByRole("heading", {
    name: "Follow-ups you requested",
  });
  expect(jump).toHaveAttribute("href", `#${heading.id}`);
  await userEvent.click(jump);
  expect(heading).toHaveFocus();
  expect(
    screen.getByRole("button", { name: /Approve the revised limit/ }),
  ).toBeVisible();
});

it("prioritizes missed unaccepted requests before limiting the list and opens the matched bank original beside the staff report", async () => {
  const awaitingCount = {
    ...reedFollowUp,
    item_id: "requested-count",
    title: "Rewa D8",
    detail: "Waiting for Mina Thapa (Stores)",
    state: "follow_up_requested",
    target: {
      ...reedFollowUp.target,
      workflow: "daily",
      follow_up_id: "request-d8",
      latest_update_id: null,
      due_date: "2026-12-07",
    },
    follow_up: {
      ...reedFollowUp.follow_up,
      owner_label: "Mina Thapa (Stores)",
      days_overdue: 1,
      accepted_at: null,
      accepted_local_date: null,
      latest_update: null,
      finance: null,
    },
  };
  let lateAcceptance = false;
  stubFollowUpAttention(() =>
    Response.json({
      items: [
        {
          ...reedFollowUp,
          item_id: "received",
          title: "A request made to me",
          target: { ...reedFollowUp.target, direction: "received" },
        },
        reedFollowUp,
        {
          ...reedFollowUp,
          item_id: "second",
          title: "Second request",
          follow_up: null,
        },
        {
          ...reedFollowUp,
          item_id: "third",
          title: "Third request",
          follow_up: null,
        },
        lateAcceptance
          ? {
              ...awaitingCount,
              state: "follow_up_accepted",
              follow_up: {
                ...awaitingCount.follow_up,
                accepted_at: "2026-12-08T03:15:00Z",
                accepted_local_date: "2026-12-08",
              },
            }
          : awaitingCount,
      ],
    }),
  );
  const user = userEvent.setup();
  const { onOpenSource } = mount("signed-executive");
  const section = await screen.findByRole("region", {
    name: "Follow-ups you requested",
  });
  const [first, second] = within(section).getAllByRole("listitem");
  expect(first).toHaveTextContent("Rewa D8");
  expect(first).toHaveTextContent("Mina Thapa (Stores)");
  expect(first).toHaveTextContent(
    /Due Dec 7, 2026.*1 day overdue.*Awaiting acceptance/,
  );
  expect(within(section).queryByText("A request made to me")).toBeNull();
  expect(within(section).queryByText("Third request")).toBeNull();
  expect(second).toHaveTextContent("NPR 75,000 net posted since the request");
  expect(second).toHaveTextContent("NPR 200,000 still overdue");
  expect(second).toHaveTextContent(
    /Staff report.*Rita Shah \(Sales\).*Dec 8, 2026/,
  );
  expect(second).toHaveTextContent(
    "The clerk promised a callback. No payment date or amount agreed.",
  );
  const bank = within(second).getByRole("link", {
    name: "Open matched bank evidence for Reed · F-71",
  });
  const url = new URL(bank.getAttribute("href")!);
  expect(Object.fromEntries(url.searchParams)).toMatchObject({
    view: "morning-brief",
    source: "bank-evidence",
    sourceWorkflow: "collections",
    sourceSubscription: "flow-a",
    sourceSnapshot: "flow-a-bank-revised",
    sourceCase: "reed-71",
  });
  await user.click(bank);
  expect(onOpenSource).toHaveBeenCalledWith("bank-evidence", {
    workflowEvidence: {
      kind: "collections",
      subscriptionId: "flow-a",
      snapshotId: "flow-a-bank-revised",
      caseId: "reed-71",
    },
  });

  lateAcceptance = true;
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  const refreshed = await screen.findByRole("region", {
    name: "Follow-ups you requested",
  });
  expect(within(refreshed).queryByText("Rewa D8")).toBeNull();
  expect(within(refreshed).getByText("Third request")).toBeVisible();
});

it("keeps a late acceptance distinct while refreshing corrected, stale and withdrawn payment evidence", async () => {
  let hasAccess = true;
  const verified = reedFollowUp.follow_up.finance;
  let finance:
    | (Omit<typeof verified, "net_posted_since_request"> & {
        net_posted_since_request: string | null;
      })
    | null = verified;
  stubFollowUpAttention(() =>
    !hasAccess
      ? Response.json({}, { status: 403 })
      : Response.json({
          items: [
            {
              ...reedFollowUp,
              target: { ...reedFollowUp.target, due_date: "2026-12-06" },
              follow_up: {
                ...reedFollowUp.follow_up,
                days_overdue: 2,
                finance,
              },
            },
          ],
        }),
  );
  const user = userEvent.setup();
  mount("signed-executive");
  const region = () =>
    screen.findByRole("region", { name: "Follow-ups you requested" });
  expect(await region()).toHaveTextContent("Accepted late");
  expect(await region()).toHaveTextContent("Due Dec 6, 2026");
  expect(await region()).not.toHaveTextContent("Awaiting acceptance");

  finance = {
    ...verified,
    overdue_balance: "280000.25",
    net_posted_since_request: "-5000.25",
    bank_source: { ...matchedBank, evidence_id: "corrected-bank-evidence" },
  };
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  const corrected = await region();
  expect(corrected).toHaveTextContent(
    "NPR 5,000.25 net reduction in postings since the request",
  );
  expect(corrected).toHaveTextContent("NPR 280,000.25 still overdue");
  expect(
    within(corrected).getByRole("link", { name: /bank evidence/ }),
  ).toHaveAttribute(
    "href",
    expect.stringContaining("source=corrected-bank-evidence"),
  );

  finance = { ...verified, net_posted_since_request: null };
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  expect(await region()).toHaveTextContent("NPR 200,000 still overdue");
  expect(await region()).toHaveTextContent(
    "Change since the request unavailable",
  );
  expect(await region()).toHaveTextContent("The clerk promised a callback.");
  expect(await region()).not.toHaveTextContent(/net (change|posted|reduction)/);

  finance = null;
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  expect(await region()).not.toHaveTextContent("NPR 75,000");
  expect(await region()).not.toHaveTextContent("NPR 5,000.25");
  expect(await region()).toHaveTextContent("The clerk promised a callback.");
  expect(
    within(await region()).queryByRole("link", { name: /bank evidence/ }),
  ).toBeNull();

  hasAccess = false;
  await user.click(screen.getByRole("button", { name: "Refresh brief" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Decision inbox access is unavailable.",
  );
  expect(
    screen.queryByRole("region", { name: "Follow-ups you requested" }),
  ).toBeNull();
  await user.click(
    screen.getByRole("link", { name: "Follow-ups unavailable" }),
  );
  expect(
    screen.getByRole("heading", { name: "Decisions for you" }),
  ).toHaveFocus();

  hasAccess = true;
  finance = verified;
  await user.click(
    screen.getByRole("button", { name: "Retry decision inbox" }),
  );
  expect(await region()).toHaveTextContent(
    "NPR 75,000 net posted since the request",
  );
});

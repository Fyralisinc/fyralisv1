import { useState } from "react";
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
import {
  WorkflowWorkspace,
  type WorkflowWorkspaceProps,
} from "./WorkflowWorkspace";

const root = "/api/work/staff-cases";
const path = root + "/workspace/collections";
const time = "2026-12-07T18:30:00Z";
const entry = {
  case_id: "invoice-case",
  key: ["INV-032"],
  status: "open",
  due_at: time,
  work_ids: ["work-32"],
  work_links: [{ work_id: "work-32" }],
  evidence: [
    {
      evidence_id: "finance-original",
      artifact_id: "aging.csv",
      revision: 2,
      rows: [8, 10],
    },
  ],
  reports: [
    { text: "Pay on Friday", recipient: "Salesperson", received_at: time },
  ],
  measures: [
    { label: "Invoice balance", value: "195000.00100000000001", unit: "NPR" },
    { label: "Posted cash", value: null, unit: "NPR" },
  ],
  next_actor: "Finance",
  reply_review_available: false,
  reply_waiting_for_source_refresh: true,
  understanding: null,
};
const page = {
  kind: "collections",
  label: "Collections",
  status: "available",
  scope_label: "My workflow subscriptions",
  setup_available: true,
  management_delegation_available: false,
  subscriptions: [{ subscription_id: "personal-flow", status: "active" }],
  subscription_id: "personal-flow",
  snapshot_id: "overview-snapshot",
  as_of: time,
  source_revision: "rev-2",
  reporting_timezone: "Asia/Kathmandu",
  local_date: "2026-12-08",
  stale: false,
  coverage: "current",
  sources: [
    { evidence_id: "finance-original", artifact_id: "aging.csv", revision: 2 },
  ],
  active_case_ids: [entry.case_id],
  cases: [entry],
  selection_id: null,
  selected_record: null,
  selected_case: null,
  offset: 0,
  next_offset: null,
  domain: null,
  monitor: null,
  analytics: null,
};

function mount(callbacks: Partial<WorkflowWorkspaceProps> = {}) {
  function Router() {
    const [caseId, select] = useState(callbacks.caseId ?? null);
    return (
      <WorkflowWorkspace
        identity="finance"
        kind="collections"
        onOpenAsk={() => {}}
        onOpenWork={() => {}}
        onOpenEvidence={() => {}}
        {...callbacks}
        caseId={caseId}
        onSelectCase={select}
      />
    );
  }
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <Router />
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

it("shows only the dealer order whose source selector belongs to this exact invoice", async () => {
  const linked: NonNullable<
    WorkflowWorkspaceProps["dealerOrderJourneys"]
  >[number] = {
    dealer: "Amber Metals",
    origin_invoice_number: "INV-032",
    origin_invoice_balance: "500000",
    origin_invoice_net_posted: "1500000",
    disputed_balance: "300000",
    undisputed_balance: "200000",
    order_number: "SO-32",
    order_line: "4",
    status: "ready_for_finance",
    hold_reason: "Overdue invoice INV-032",
    owner_label: "Finance desk",
    due_date: null,
    next_action: "Review the credit hold.",
    signed_delivery_reference: null,
    issued_invoice_number: null,
    issued_invoice_balance: null,
    currency: "NPR",
    evidence_ids: ["finance-original"],
    origin_invoice_record: {
      subscription_id: page.subscription_id,
      case_id: entry.case_id,
    },
    order_record: { subscription_id: "orders-flow", case_id: "order-case-32" },
  };
  let stale = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      Response.json({
        ...page,
        stale,
        selection_id: entry.case_id,
        selected_case: entry,
      }),
    ),
  );
  const onNavigateLinkedRecord = vi.fn();
  const user = userEvent.setup();
  mount({
    subscriptionId: page.subscription_id,
    caseId: entry.case_id,
    dealerOrderJourneys: [
      linked,
      {
        ...linked,
        order_number: "SO-39",
        origin_invoice_record: {
          subscription_id: page.subscription_id,
          case_id: "different-invoice",
        },
      },
      {
        ...linked,
        order_number: "SO-67",
        origin_invoice_record: {
          subscription_id: "different-installation",
          case_id: entry.case_id,
        },
      },
    ],
    onNavigateLinkedRecord,
  });
  const linkedOrders = await screen.findByRole("region", {
    name: "Linked dealer orders",
  });
  expect(
    within(linkedOrders).getByText("Ready for Finance review"),
  ).toBeVisible();
  expect(within(linkedOrders).queryByText("Order SO-39")).toBeNull();
  expect(within(linkedOrders).queryByText("Order SO-67")).toBeNull();
  await user.click(
    within(linkedOrders).getByRole("link", { name: "Open order SO-32" }),
  );
  expect(onNavigateLinkedRecord).toHaveBeenCalledWith({
    section: "workflow",
    workflow: "orders",
    subscriptionId: "orders-flow",
    caseId: "order-case-32",
  });

  stale = true;
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect(
    await screen.findByText(/These figures may be out of date/),
  ).toBeVisible();
  expect(
    screen.queryByRole("region", { name: "Linked dealer orders" }),
  ).toBeNull();
});

it("reads the exact workflow through same-origin transport and recovers from a transient failure", async () => {
  let attempts = 0;
  const fetch = vi.fn(async (_url: string, _init: RequestInit) =>
    ++attempts === 1
      ? Response.json({ error: "unavailable" }, { status: 503 })
      : Response.json(page),
  );
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  mount();
  await user.click(await screen.findByRole("button", { name: "Retry read" }));
  expect(await screen.findByRole("link", { name: "INV-032" })).toBeVisible();
  const row = screen.getByRole("link", { name: "INV-032" });
  expect(row).toHaveTextContent("Staff follow-up due Dec 8, 2026");
  expect(
    screen.getByText("Next follow-up").closest("[aria-hidden=true]"),
  ).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(2);
  for (const call of fetch.mock.calls) {
    expect(call).toEqual([
      path,
      expect.objectContaining({
        credentials: "same-origin",
        cache: "no-store",
      }),
    ]);
  }
});

it("opens a pinned Larch link with just its signed case read and hides it when access is withdrawn", async () => {
  const subscriptionId = "larch-flow";
  const caseId = "larch-case";
  const overview = {
    ...page,
    kind: "management",
    subscription_id: subscriptionId,
  };
  const exactUrl = `${root}/workspace/management?subscription_id=${subscriptionId}&case_id=${caseId}`;
  let revoked = false;
  const fetch = vi.fn(async (url: string) => {
    if (url !== exactUrl) return Response.json(overview);
    if (revoked) return Response.json({}, { status: 403 });
    return Response.json({
      ...overview,
      snapshot_id: "larch-snapshot",
      selection_id: caseId,
      selected_case: { ...entry, case_id: caseId, key: ["Larch"] },
    });
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  mount({ kind: "management", subscriptionId, caseId });

  const inspector = await screen.findByRole("region", { name: "Larch" });
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([exactUrl]);

  revoked = true;
  await user.click(within(inspector).getByRole("button", { name: "Refresh" }));
  expect(await screen.findByText("This case is unavailable.")).toBeVisible();
  expect(screen.queryByRole("region", { name: "Larch" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Refresh case" })).toBeNull();
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([exactUrl, exactUrl]);
});

it("restarts a stalled initial case read when Refresh case is clicked", async () => {
  const reads: AbortSignal[] = [];
  const selectedUrl = `${path}?subscription_id=${page.subscription_id}&case_id=${entry.case_id}`;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      if (url === path) return Response.json(page);
      expect(url).toBe(selectedUrl);
      reads.push(init.signal!);
      if (reads.length === 1) {
        return new Promise<Response>((_, reject) => {
          init.signal!.addEventListener("abort", () =>
            reject(init.signal!.reason),
          );
        });
      }
      return Response.json({
        ...page,
        selection_id: entry.case_id,
        selected_case: entry,
      });
    }),
  );
  const user = userEvent.setup();
  mount({ caseId: entry.case_id });
  await waitFor(() => expect(reads).toHaveLength(1));
  expect(screen.getByText("Loading case…")).toBeVisible();

  await user.click(screen.getByRole("button", { name: "Refresh case" }));
  await waitFor(() => expect(reads).toHaveLength(2));
  expect(reads[0].aborted).toBe(true);
  expect(await screen.findByRole("region", { name: "INV-032" })).toBeVisible();
});

it("leads with overdue follow-ups and keeps records and source settings on their own pages", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(page)),
  );
  const user = userEvent.setup();
  mount();
  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Payment collections",
    }),
  ).toBeVisible();
  const queue = await screen.findByRole("heading", {
    name: "Invoices to follow up",
  });
  expect(queue).toBeVisible();
  expect(
    screen.getByText(
      "Track overdue invoices and check whether promised payments arrive.",
    ),
  ).toBeVisible();
  expect(screen.queryByText("Reporting timezone")).toBeNull();
  await user.click(screen.getByRole("link", { name: "Invoices" }));
  expect(
    screen.queryByRole("heading", { name: "Invoices to follow up" }),
  ).toBeNull();
  expect(screen.getByRole("link", { name: "Invoices" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await user.click(screen.getByRole("link", { name: "Settings" }));
  expect(screen.getByText("Reporting timezone")).toBeVisible();
});

it("opens the exact case with keyboard, uses its own Ask snapshot and restores focus", async () => {
  let revoked = false;
  const onOpenAsk = vi.fn();
  const onOpenWork = vi.fn();
  const onOpenEvidence = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const request = new URL(url, "http://localhost");
      expect(request.pathname).toBe(path);
      if (revoked)
        return Response.json(
          { error: "case_subscription_denied" },
          { status: 403 },
        );
      const id = request.searchParams.get("case_id");
      if (!id) return Response.json(page);
      expect(request.searchParams.get("subscription_id")).toBe(
        page.subscription_id,
      );
      expect(id).toBe(entry.case_id);
      return Response.json({
        ...page,
        snapshot_id: "case-snapshot",
        selection_id: entry.case_id,
        selected_case: entry,
        selected_record: {
          id: entry.case_id,
          native_case_id: entry.case_id,
          source_record_id: "source-row:invoice-032",
          label: "INV-032",
          key: entry.key,
          in_current_cohort: true,
          status: "partial",
          reason: null,
          cells: [
            {
              id: "balance",
              label: "Invoice balance",
              value: "195000.00100000000001",
              unit: "NPR",
            },
            {
              id: "remaining_promise",
              label: "Remaining promise",
              value: "130000.25",
              unit: "NPR",
            },
            { id: "posted", label: "Posted cash", value: null, unit: "NPR" },
          ],
          source_refs: [
            {
              resource_id: "erp",
              artifact_id: "aging.csv",
              logical_revision: 2,
              evidence_id: "finance-original",
              row_numbers: [10, 12],
            },
          ],
          work_ids: entry.work_ids,
          reports: [],
        },
      });
    }),
  );
  const user = userEvent.setup();
  mount({ onOpenAsk, onOpenWork, onOpenEvidence });
  await screen.findByRole("link", { name: "INV-032" });
  await user.click(screen.getByRole("link", { name: "Settings" }));
  await user.click(screen.getByText("Coverage details"));
  await user.click(
    screen.getByRole("button", { name: "View aging.csv details" }),
  );
  expect(onOpenEvidence).toHaveBeenCalledWith("finance-original", {
    workflowEvidence: {
      kind: "collections",
      subscriptionId: "personal-flow",
      snapshotId: "overview-snapshot",
      coverage: true,
    },
  });
  await user.click(screen.getByRole("link", { name: "Follow-ups" }));
  const restoredRow = await screen.findByRole("link", { name: "INV-032" });
  restoredRow.focus();
  await user.keyboard("{Enter}");
  const inspector = await screen.findByRole("region", { name: "INV-032" });
  expect(
    within(inspector).getByRole("heading", { name: "INV-032", level: 1 }),
  ).toHaveFocus();
  expect(within(inspector).getByText("Finance")).toBeVisible();
  expect(
    screen.queryByRole("navigation", { name: "Workflow views" }),
  ).toBeNull();
  expect(
    within(inspector).getByText("195,000.00100000000001 NPR"),
  ).toBeVisible();
  expect(within(inspector).getByText("130,000.25 NPR")).toBeVisible();
  expect(
    within(inspector).getByText("Unknown", { exact: true }),
  ).not.toBeVisible();
  await user.click(
    within(inspector).getByText("More figures", { selector: "summary" }),
  );
  expect(within(inspector).getByText("Unknown", { exact: true })).toBeVisible();
  expect(
    within(inspector).getByText(/Reply received\. The source changed/),
  ).toBeVisible();
  expect(within(inspector).getAllByText(/Dec 8, 2026/).length).toBeGreaterThan(
    0,
  );
  expect(within(inspector).getByText("Open aging.csv")).not.toBeVisible();
  await user.click(
    within(inspector).getByText("Sources", { selector: "summary" }),
  );
  await user.click(
    within(inspector).getByRole("button", {
      name: "Open aging.csv",
    }),
  );
  expect(onOpenEvidence).toHaveBeenCalledWith("finance-original", {
    claim: "INV-032",
    workflowEvidence: {
      kind: "collections",
      subscriptionId: "personal-flow",
      snapshotId: "case-snapshot",
      caseId: "invoice-case",
    },
  });
  expect(
    within(inspector).getByText("Revision 2 · rows 8, 10, 12"),
  ).toBeVisible();
  await user.click(
    within(inspector).getByRole("button", { name: "Open work" }),
  );
  expect(onOpenWork).toHaveBeenCalledWith("work-32");
  await user.click(
    within(inspector).getByRole("button", { name: "Ask about this case" }),
  );
  expect(onOpenAsk).toHaveBeenCalledWith(
    {
      subscription_id: "personal-flow",
      snapshot_id: "case-snapshot",
      case_id: "invoice-case",
    },
    "INV-032",
  );
  await user.keyboard("{Escape}");
  expect(restoredRow).toHaveFocus();
  expect(screen.queryByRole("region", { name: "INV-032" })).toBeNull();
  revoked = true;
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This workflow is unavailable.",
  );
  expect(screen.queryByText("INV-032")).toBeNull();
});

it("shows the prior assignment as closed and only the current question as waiting", async () => {
  const subscription = `${root}/personal-flow`;
  const caseId = "dispatch-case";
  const route = `${root}/workspace/dispatch?subscription_id=personal-flow&case_id=${caseId}`;
  const unanswered = {
    ...entry,
    key: ["Shipment A", "2"],
    case_id: caseId,
    reports: [],
    next_actor: "dispatch",
    reply_review_available: true,
    reply_waiting_for_source_refresh: false,
  };
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    expect(init.method).toBeUndefined();
    if (url === route)
      return Response.json({
        ...page,
        kind: "dispatch",
        cases: [unanswered],
        selection_id: caseId,
        selected_case: unanswered,
      });
    if (url === subscription) return Response.json({ cases: [unanswered] });
    expect(url).toBe(`${subscription}/${caseId}/questions`);
    return Response.json({
      questions: [
        {
          question_id: "q-prior-dispatch",
          case_id: caseId,
          owner_id: "finance",
          recipient: "dispatch",
          sent_at: time,
          question: "Can you confirm the previous quantity?",
          replies: [],
          closed: true,
        },
        {
          question_id: "q-dispatch",
          case_id: caseId,
          owner_id: "finance",
          recipient: "dispatch",
          sent_at: time,
          question: "Can you confirm the missing signed quantity?",
          replies: [],
        },
      ],
    });
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  mount({ kind: "dispatch", subscriptionId: "personal-flow", caseId });
  const action = await screen.findByRole("button", {
    name: "Staff questions and replies",
  });
  expect(
    screen.queryByRole("button", { name: "Review staff reply" }),
  ).toBeNull();
  await user.click(action);
  expect(
    await screen.findByText("Can you confirm the missing signed quantity?"),
  ).toBeVisible();
  expect(
    screen.getByText("Can you confirm the previous quantity?"),
  ).toBeVisible();
  expect(screen.getByText("This assignment has ended.")).toBeVisible();
  expect(screen.getByText("Waiting for a reply.")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Record this reply" }),
  ).toBeNull();
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    route,
    subscription,
    `${subscription}/${caseId}/questions`,
  ]);
});

it.each([true, false])(
  "keeps a rejected native reply edit and rereads the corrected case (pinned: %s)",
  async (pinned) => {
    const subscription = root + "/personal-flow";
    const reviewPath = `${subscription}/${entry.case_id}/reply-review`;
    const message = {
      message_id: "reply-1",
      text: "Promised on Friday",
      received_at: time,
    };
    const question = {
      question_id: "q1",
      case_id: entry.case_id,
      owner_id: "finance",
      recipient: "salesper",
      question: "When is the balance due?",
      sent_at: time,
      replies: [message],
    };
    const native = {
      case_id: entry.case_id,
      status: "open",
      reports: [] as Record<string, unknown>[],
      commitments: [],
    };
    const commands: Record<string, unknown>[] = [];
    let overviewReads = 0;
    let exactReads = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init: RequestInit) => {
        const request = new URL(url, "http://localhost");
        if (request.pathname === path) {
          if (!request.searchParams.has("case_id")) {
            overviewReads += 1;
            return Response.json(page);
          }
          exactReads += 1;
          return Response.json({
            ...page,
            snapshot_id: "case-snapshot",
            selection_id: entry.case_id,
            selected_case: {
              ...entry,
              reply_review_available: true,
              reports: native.reports.length
                ? [{ ...message, recipient: "salesper" }]
                : [],
            },
          });
        }
        if (url === subscription) return Response.json({ cases: [native] });
        if (url === `${subscription}/${entry.case_id}/questions`)
          return Response.json({ questions: [question] });
        expect(url).toBe(reviewPath);
        expect(init.method).toBe("POST");
        const command = JSON.parse(String(init.body));
        commands.push(command);
        if (commands.length === 1)
          return Response.json(
            {
              error: "case_subscription_needs_correction",
              detail: "Enter the corrected positive amount.",
            },
            { status: 422 },
          );
        native.reports = [{ ...command, ...message, recipient: "salesper" }];
        return Response.json({ case: native });
      }),
    );
    const user = userEvent.setup();
    mount({
      caseId: entry.case_id,
      subscriptionId: pinned ? page.subscription_id : undefined,
    });
    const review = await screen.findByRole("button", {
      name: "Staff questions and replies",
    });
    expect(review).toHaveAttribute("aria-expanded", "false");
    await user.click(review);
    const date = await screen.findByLabelText("Follow-up date and time");
    fireEvent.change(date, { target: { value: "2026-12-11T11:30" } });
    const amount = screen.getByLabelText("Reported amount (optional)");
    await user.type(amount, "-2");
    await user.click(screen.getByRole("button", { name: "Record this reply" }));
    expect(
      await screen.findByText("Enter the corrected positive amount."),
    ).toBeVisible();
    expect(amount).toHaveValue("-2");
    await user.click(review);
    expect(amount).not.toBeVisible();
    await user.click(review);
    expect(amount).toHaveValue("-2");
    await user.clear(amount);
    await user.type(amount, "200");
    await user.click(screen.getByRole("button", { name: "Record this reply" }));
    await user.click(
      await screen.findByText("Staff reports", { selector: "summary" }),
    );
    expect(
      await within(
        await screen.findByRole("region", { name: "Staff reports" }),
      ).findByText(message.text),
    ).toBeVisible();
    expect(
      commands.map(({ question_id, message_id, amount }) => [
        question_id,
        message_id,
        amount,
      ]),
    ).toEqual([
      ["q1", "reply-1", "-2"],
      ["q1", "reply-1", "200"],
    ]);
    expect(exactReads).toBe(2);
    expect(overviewReads).toBe(pinned ? 0 : 2);
  },
);

it.each(["current", "unknown"])(
  "opens exact record rows with %s coverage and scopes Ask to complete coverage",
  async (coverage) => {
    const recordId = "source-row:stable-record";
    const onOpenAsk = vi.fn();
    const onOpenEvidence = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const request = new URL(url, "http://localhost");
        expect(request.pathname).toBe(path);
        const selector = request.searchParams.get("case_id");
        if (!selector) return Response.json({ ...page, coverage });
        expect(selector).toBe(recordId);
        expect(request.searchParams.get("subscription_id")).toBe(
          page.subscription_id,
        );
        return Response.json({
          ...page,
          coverage,
          selection_id: recordId,
          snapshot_id: "record-snapshot",
          selected_record: {
            id: recordId,
            source_record_id: recordId,
            native_case_id: null,
            key: ["INV-ONLY"],
            label: "INV-ONLY",
            status: "settled",
            in_current_cohort: true,
            reason: null,
            work_ids: [],
            reports: [],
            cells: [
              { id: "balance", label: "Balance", value: "0", unit: "NPR" },
            ],
            source_refs: [
              {
                resource_id: "erp",
                artifact_id: "aging.csv",
                logical_revision: 2,
                evidence_id: "finance-original",
                row_numbers: [14],
              },
            ],
          },
        });
      }),
    );
    const user = userEvent.setup();
    mount({ caseId: recordId, onOpenAsk, onOpenEvidence });
    const inspector = await screen.findByRole("region", { name: "INV-ONLY" });
    expect(
      within(inspector).getByRole("heading", { name: "INV-ONLY", level: 1 }),
    ).toHaveFocus();
    expect(
      within(inspector).getByRole("button", {
        name: "Back to Payment collections",
      }),
    ).toBeVisible();
    expect(
      screen.queryByRole("heading", { name: "Invoices to follow up" }),
    ).toBeNull();
    expect(within(inspector).getByText("0 NPR")).toBeVisible();
    expect(within(inspector).getByText("Open aging.csv")).not.toBeVisible();
    await user.click(
      within(inspector).getByText("Sources", { selector: "summary" }),
    );
    await user.click(
      within(inspector).getByRole("button", { name: "Open aging.csv" }),
    );
    expect(onOpenEvidence).toHaveBeenCalledWith("finance-original", {
      claim: "INV-ONLY",
      workflowEvidence: {
        kind: "collections",
        subscriptionId: "personal-flow",
        snapshotId: "record-snapshot",
        caseId: recordId,
      },
    });
    expect(
      within(inspector).queryByRole("button", { name: "Open work" }),
    ).toBeNull();
    if (coverage !== "current") {
      expect(
        within(inspector).queryByRole("button", {
          name: "Ask about this record",
        }),
      ).toBeNull();
      return;
    }
    await user.click(
      within(inspector).getByRole("button", { name: "Ask about this record" }),
    );
    expect(onOpenAsk).toHaveBeenCalledWith(
      {
        subscription_id: page.subscription_id,
        snapshot_id: "record-snapshot",
        case_id: recordId,
      },
      "INV-ONLY",
    );
  },
);

it("discloses stale source coverage and restores exact case actions after refresh", async () => {
  let current = false;
  const onOpenAsk = vi.fn();
  const selectedUrl = `${path}?subscription_id=${page.subscription_id}&case_id=${entry.case_id}`;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      expect([path, selectedUrl]).toContain(url);
      const shared = {
        ...page,
        coverage: current ? "current" : "stale",
        stale: !current,
        source_revision: current ? "rev-3" : "rev-2",
      };
      return Response.json(
        url === path
          ? shared
          : {
              ...shared,
              snapshot_id: current
                ? "fresh-case-snapshot"
                : "stale-case-snapshot",
              selection_id: entry.case_id,
              selected_case: current
                ? entry
                : {
                    ...entry,
                    status: "unknown",
                    measures: [],
                    reply_waiting_for_source_refresh: false,
                  },
            },
      );
    }),
  );
  const user = userEvent.setup();
  mount({ caseId: entry.case_id, onOpenAsk });
  const inspector = await screen.findByRole("region", { name: "INV-032" });
  expect(
    within(inspector).getByText(/Figures may be out of date/i),
  ).toBeVisible();
  expect(
    within(inspector).queryByRole("button", { name: "Ask about this case" }),
  ).toBeNull();
  await user.click(
    within(inspector).getByText("Sources", { selector: "summary" }),
  );
  expect(
    within(inspector).getByText(
      "No accessible source is linked to this record.",
    ),
  ).toBeVisible();
  expect(
    within(inspector).queryByRole("button", { name: "Open aging.csv" }),
  ).toBeNull();

  current = true;
  await user.click(within(inspector).getByRole("button", { name: "Refresh" }));
  await user.click(
    await screen.findByRole("button", { name: "Ask about this case" }),
  );
  expect(onOpenAsk).toHaveBeenCalledWith(
    {
      subscription_id: page.subscription_id,
      snapshot_id: "fresh-case-snapshot",
      case_id: entry.case_id,
    },
    "INV-032",
  );
});

const reviewedTerm = {
  id: "invoice-case:promise:0",
  label: "INV-032",
  status: "pending",
  case_ids: [entry.case_id],
  cells: [
    { id: "due", label: "Promise due", value: "2026-12-11T06:00:00Z" },
    {
      id: "promised",
      label: "Reported commitment",
      value: "160000.25",
      unit: "NPR",
    },
    {
      id: "remaining",
      label: "Unfulfilled reviewed promise",
      value: "130000.25",
      unit: "NPR",
    },
  ],
};
const unquantifiedTerm = {
  ...reviewedTerm,
  cells: reviewedTerm.cells.map((cell) => ({
    ...cell,
    value: cell.id === "due" ? cell.value : null,
  })),
};
const unrelatedTerm = { ...reviewedTerm, case_ids: ["another-invoice"] };

it.each([
  {
    reason: "another invoice's term",
    terms: [unrelatedTerm],
    answer: "No payment promise recorded",
  },
  { reason: "an unknown calendar", terms: undefined, answer: "Unknown" },
  {
    reason: "incomplete coverage",
    terms: [],
    coverage: "unknown",
    answer: "Unknown",
  },
  {
    reason: "an out-of-cohort invoice",
    terms: [],
    inCohort: false,
    answer: "Unknown",
  },
  {
    reason: "an unquantified term",
    terms: [unquantifiedTerm],
    answer: "Unknown",
    hasTerm: true,
  },
  {
    reason: "a quantified term",
    terms: [reviewedTerm],
    amount: "130000.25",
    answer: "130,000.25 NPR",
    hasTerm: true,
  },
])(
  "reads payment promise evidence for $reason",
  async ({
    terms,
    answer,
    hasTerm,
    amount = null,
    coverage = "current",
    inCohort = true,
  }) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const request = new URL(url, "http://localhost");
        expect(request.pathname).toBe(path);
        expect(request.searchParams.get("case_id")).toBe(entry.case_id);
        return Response.json({
          ...page,
          coverage,
          selection_id: entry.case_id,
          selected_case: {
            ...entry,
            next_actor: "sales",
            reports: [],
            reply_review_available: true,
            reply_waiting_for_source_refresh: false,
          },
          selected_record: {
            id: entry.case_id,
            native_case_id: entry.case_id,
            source_record_id: "source-row:invoice-032",
            label: "INV-032",
            key: entry.key,
            in_current_cohort: inCohort,
            status: "outstanding",
            reason: null,
            cells: [
              {
                id: "overdue_balance",
                label: "Remaining overdue invoice balance",
                value: "195000",
                unit: "NPR",
              },
              {
                id: "remaining_promise",
                label: "Unfulfilled reviewed promise",
                value: amount,
                unit: "NPR",
              },
            ],
            source_refs: [],
            work_ids: entry.work_ids,
            reports: [],
          },
          domain: {
            coverage_label: "Authorized source rows",
            inspected_count: 1,
            eligible_count: 1,
            excluded_count: 0,
            metrics: [],
            views: terms
              ? [
                  {
                    kind: "payment_calendar",
                    label: "Reviewed payment promises",
                    rows: terms,
                  },
                ]
              : [],
            records: [],
          },
        });
      }),
    );
    const user = userEvent.setup();
    mount({ caseId: entry.case_id, subscriptionId: page.subscription_id });
    const inspector = await screen.findByRole("region", { name: "INV-032" });
    const figures = within(inspector).getByLabelText("Key figures");
    expect(within(figures).getByText(answer, { exact: true })).toBeVisible();
    expect(within(inspector).getByText("Staff follow-up due")).toBeVisible();
    const review = within(inspector).getByRole("button", {
      name: "Staff questions and replies",
    });
    const work = within(inspector).getByRole("button", { name: "Open work" });
    expect(
      review.compareDocumentPosition(work) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(review).toHaveClass("workflow-workspace__button--primary");
    const promises = within(inspector).queryByText(
      "Reviewed payment promises",
      { selector: "summary" },
    );
    if (hasTerm) {
      expect(promises).toBeVisible();
      await user.click(promises!);
      const due = within(inspector).getByText("Promise due").parentElement!;
      expect(within(due).getByText(/Dec 11, 2026/)).toBeVisible();
      if (amount) {
        expect(within(inspector).getByText("160,000.25 NPR")).toBeVisible();
      }
    } else {
      expect(promises).toBeNull();
    }
  },
);

it.each([
  {
    status: "shortage",
    expected: "500.125",
    count: "470.125",
    difference: "30",
  },
  {
    status: "surplus",
    expected: "470.125",
    count: "500.125",
    difference: "-30",
  },
  { status: "matched", expected: "500.125", count: "500.125", difference: "0" },
])(
  "leads with the exact stock count and $status under incomplete workflow coverage",
  async ({ status, expected, count, difference }) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const request = new URL(url, "http://localhost");
        expect(request.pathname).toBe(root + "/workspace/daily");
        expect(request.searchParams.get("case_id")).toBe(entry.case_id);
        return Response.json({
          ...page,
          kind: "daily",
          label: "Stock reconciliation",
          coverage: "unknown",
          selection_id: entry.case_id,
          selected_case: { ...entry, key: ["West yard", "2026-12-07"] },
          selected_record: {
            id: entry.case_id,
            native_case_id: entry.case_id,
            source_record_id: "source-row:west-yard",
            label: "West yard",
            key: ["West yard", "2026-12-07"],
            in_current_cohort: true,
            status,
            reason: null,
            cells: [
              {
                id: "expected_ledger",
                label: "Expected closing stock (posted ledger)",
                value: expected,
                unit: "tonnes",
              },
              {
                id: "reported_count",
                label: "Reported physical count",
                value: count,
                unit: "tonnes",
              },
              {
                id: "ledger_less_count",
                label: "Ledger less physical count",
                value: difference,
                unit: "tonnes",
              },
              {
                id: "tolerance",
                label: "Comparison tolerance",
                value: "0",
                unit: "tonnes",
              },
            ],
            source_refs: [],
            work_ids: entry.work_ids,
            reports: [],
          },
        });
      }),
    );
    const user = userEvent.setup();
    mount({
      kind: "daily",
      caseId: entry.case_id,
      subscriptionId: page.subscription_id,
    });
    const inspector = await screen.findByRole("region", {
      name: "West yard · 2026-12-07",
    });
    const figures = within(inspector).getByLabelText("Key figures");
    const expectedFigure = within(figures).getByText(
      "Expected closing stock (posted ledger)",
    ).parentElement!;
    const countFigure = within(figures).getByText(
      "Reported physical count",
    ).parentElement!;
    expect(
      within(expectedFigure).getByText(expected + " tonnes"),
    ).toBeVisible();
    expect(within(countFigure).getByText(count + " tonnes")).toBeVisible();
    expect(within(figures).getByText(difference + " tonnes")).toBeVisible();
    expect(within(figures).getByText(status, { exact: false })).toBeVisible();
    expect(
      within(inspector).getByText(
        /The reported count below is available for this yard/,
      ),
    ).toBeVisible();
    await user.click(
      within(inspector).getByText("More figures", { selector: "summary" }),
    );
    const extra = within(inspector)
      .getByText("Comparison tolerance")
      .closest("details")!;
    expect(within(extra).queryByText("Reported physical count")).toBeNull();
    expect(
      within(extra).queryByText("Expected closing stock (posted ledger)"),
    ).toBeNull();
  },
);

it.each([
  {
    kind: "orders",
    figures: [
      ["remaining_demand", "Original demand still unfulfilled", "240", "bags"],
      ["requested", "Original demand", "720", "bags"],
      ["cleared", "Finance cleared", "510", "bags"],
      ["accepted", "Signed acceptance", "480", "bags"],
      ["arrived", "Physically arrived", "500", "bags"],
    ],
    supporting: ["stock", "Available stock in export", "260", "bags"],
  },
  {
    kind: "lost_sales",
    figures: [
      ["volume_decline", "Baseline less review volume", "84.25", "tonnes"],
      ["baseline_volume", "Six-period mean volume", "178.5", "tonnes"],
      ["review_volume", "Recorded review volume", "94.25", "tonnes"],
      ["later_posted", "Later posted volume", "0", "tonnes"],
    ],
    supporting: [
      "recovery_threshold",
      "Recovery threshold",
      "133.875",
      "tonnes",
    ],
  },
  {
    kind: "dispatch",
    figures: [
      ["awaiting_acceptance", "Shipped less signed acceptance", null, "bags"],
      ["shipped", "Gate load dispatched", "58", "bags"],
      ["unloaded", "Receiver notes unloaded", "39", "bags"],
      ["accepted", "Signed acceptance", null, null],
    ],
    supporting: [
      "signed_variance",
      "Signed acceptance less dispatch",
      null,
      "bags",
    ],
  },
  {
    kind: "management",
    figures: [
      ["current_intensity", "Current electricity per tonne", "89.5", "kWh/t"],
      ["prior_intensity", "Prior electricity per tonne", "71.5", "kWh/t"],
      ["billed_change", "Change in billed amount", "120.5", "NPR"],
      ["tariff_effect", "Tariff effect at current use", "67.25", "NPR"],
      [
        "remaining_bill_change",
        "Remaining change in billed amount",
        "53.25",
        "NPR",
      ],
    ],
    supporting: null,
  },
] as const)(
  "keeps $kind exact comparison figures together with their own units",
  async ({ kind, figures, supporting }) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const request = new URL(url, "http://localhost");
        expect(request.pathname).toBe(root + "/workspace/" + kind);
        expect(request.searchParams.get("case_id")).toBe(entry.case_id);
        const cells = supporting ? [...figures, supporting] : figures;
        return Response.json({
          ...page,
          kind,
          selection_id: entry.case_id,
          selected_case: entry,
          selected_record: {
            id: entry.case_id,
            native_case_id: entry.case_id,
            source_record_id: "source-row:record",
            label: entry.key[0],
            key: entry.key,
            in_current_cohort: true,
            status: "partial",
            reason: null,
            cells: cells.map(([id, label, value, unit]) => ({
              id,
              label,
              value,
              unit,
            })),
            source_refs: [],
            work_ids: entry.work_ids,
            reports: [],
          },
        });
      }),
    );
    const user = userEvent.setup();
    mount({
      kind,
      caseId: entry.case_id,
      subscriptionId: page.subscription_id,
    });
    const inspector = await screen.findByRole("region", { name: "INV-032" });
    const leading = within(inspector).getByLabelText("Key figures");
    for (const [id, label, value, unit] of figures) {
      const displayed =
        kind === "orders" && id === "remaining_demand"
          ? "Awaiting signed acceptance"
          : label;
      const field = within(leading).getByText(displayed).parentElement!;
      expect(
        within(field).getByText(
          value === null ? "Unknown" : `${value} ${unit}`,
        ),
      ).toBeVisible();
    }
    if (kind === "orders") {
      const labels = Array.from(
        leading.querySelectorAll("dt"),
        (field) => field.textContent,
      );
      expect(labels).toEqual([
        "Awaiting signed acceptance",
        "Original demand",
        "Finance cleared",
        "Physically arrived",
        "Signed acceptance",
      ]);
    }
    const more = within(inspector).queryByText("More figures", {
      selector: "summary",
    });
    if (supporting) {
      await user.click(more!);
      const disclosure = within(more!.closest("details")!);
      expect(disclosure.getByText(supporting[1])).toBeVisible();
      for (const [, label] of figures)
        expect(disclosure.queryByText(label)).toBeNull();
    } else {
      expect(more).toBeNull();
    }
  },
);

it.each([
  {
    label: "an authorized operator",
    available: true,
    mayDraft: true,
    expected: true,
  },
  {
    label: "a read-only assignment reader",
    available: true,
    mayDraft: false,
    expected: false,
  },
  {
    label: "a restricted electricity reader",
    available: false,
    mayDraft: true,
    expected: false,
  },
])(
  "distinguishes drafting from existing Work for $label",
  async ({ available, mayDraft, expected }) => {
    const onOpenWork = vi.fn();
    const onStartWork = vi.fn();
    const existing = expected
      ? [entry.work_links[0]]
      : [...entry.work_links, { work_id: "work-33" }];
    const fetch = vi.fn(async (url: string, init?: RequestInit) => {
      const request = new URL(url, "http://localhost");
      expect(request.pathname).toBe(root + "/workspace/management");
      expect(request.searchParams.get("case_id")).toBe(entry.case_id);
      expect(init?.method ?? "GET").toBe("GET");
      return Response.json({
        ...page,
        kind: "management",
        management_delegation_available: available,
        selection_id: entry.case_id,
        selected_case: {
          ...entry,
          work_links: existing,
          work_ids: existing.map(({ work_id }) => work_id),
        },
      });
    });
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    mount({
      kind: "management",
      caseId: entry.case_id,
      subscriptionId: page.subscription_id,
      onOpenWork,
      onStartWork: mayDraft ? onStartWork : undefined,
    });
    const inspector = within(
      await screen.findByRole("region", { name: "INV-032" }),
    );
    const draft = inspector.queryByRole("button", { name: "Draft assignment" });
    if (expected) {
      expect(draft).toBeVisible();
      await user.click(draft!);
      expect(onStartWork).toHaveBeenCalledOnce();
      expect(onOpenWork).not.toHaveBeenCalled();
    } else {
      expect(draft).toBeNull();
      expect(
        inspector.getByRole("button", { name: "View existing work 1" }),
      ).toBeVisible();
      expect(onStartWork).not.toHaveBeenCalled();
    }
    await user.click(
      inspector.getByRole("button", {
        name: expected ? "View existing work" : "View existing work 2",
      }),
    );
    expect(onOpenWork).toHaveBeenCalledWith(existing.at(-1)!.work_id);
    expect(fetch).toHaveBeenCalledOnce();
  },
);

it.each(["collections", "daily"] as const)(
  "issues a %s record follow-up and rereads the owner's acceptance",
  async (workflow) => {
    const native = workflow === "collections";
    const caseId = native ? entry.case_id : "source-row:yard-west";
    const recordLabel = native ? "INV-032" : "Rewa Yard";
    const record = {
      workflow,
      subscription_id: page.subscription_id,
      case_id: caseId,
    };
    const issued = {
      ...record,
      id: "fu-32",
      record_label: recordLabel,
      owner_id: "collector",
      owner_label: "Kiran Shrestha",
      requester_id: "finance",
      requester_label: "CEO",
      due_date: "2026-12-10",
      instruction: "Confirm the figures",
      requested_at: time,
      accepted_at: null as string | null,
      status: "requested",
      can_accept: false,
    };
    let receipt: typeof issued | null = null;
    const writes: Record<string, unknown>[] = [];
    let denied = false;
    let loadOwners!: () => void;
    const waitingForContext = () =>
      new Promise<void>((resolve) => {
        loadOwners = resolve;
      });
    let contextReady = waitingForContext();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (raw: string, init: RequestInit) => {
        const url = new URL(raw, "http://localhost");
        if (url.pathname === "/api/workspace/follow-ups/record") {
          if (init.method === "POST") {
            const body = JSON.parse(String(init.body));
            writes.push(body);
            if (writes.length === 1)
              return Response.json(
                { error: "invalid_due_date" },
                { status: 422 },
              );
            receipt = issued;
            return Response.json(receipt);
          }
          expect(Object.fromEntries(url.searchParams)).toEqual(record);
          await contextReady;
          if (denied)
            return Response.json({ error: "denied" }, { status: 403 });
          return Response.json({
            eligible: true,
            owners: [{ id: "collector", label: "Kiran Shrestha" }],
            follow_up: receipt,
            snapshot_id: "case-snapshot",
          });
        }
        expect(url.pathname).toBe(root + "/workspace/" + workflow);
        return Response.json({
          ...page,
          kind: workflow,
          coverage: native ? "current" : "unknown",
          snapshot_id: "case-snapshot",
          selection_id: caseId,
          selected_case: native ? entry : null,
          selected_record: {
            id: caseId,
            native_case_id: native ? caseId : null,
            source_record_id: "source-row:yard-west",
            key: [recordLabel],
            label: recordLabel,
            status: "unknown",
            in_current_cohort: true,
            reason: null,
            work_ids: [],
            reports: [],
            cells: [],
            source_refs: [
              {
                resource_id: "stock",
                artifact_id: "stock.csv",
                logical_revision: 1,
                evidence_id: "stock-source",
                row_numbers: [3],
              },
            ],
          },
        });
      }),
    );
    const user = userEvent.setup();
    const onOpenFollowUp = vi.fn();
    const options = {
      onOpenFollowUp,
      canRequestFollowUp: true,
      kind: workflow,
      caseId,
      subscriptionId: page.subscription_id,
    };
    const mounted = mount(options);
    const check = await screen.findByRole("button", {
      name: "Check follow-up",
    });
    expect(
      screen.queryByRole("button", { name: "Request follow-up" }),
    ).toBeNull();
    await user.click(check);
    expect(screen.getByText("Checking follow-up availability…")).toBeVisible();
    expect(screen.queryByRole("combobox", { name: "Owner" })).toBeNull();
    expect(writes).toHaveLength(0);
    loadOwners();
    const ownerSelect = await screen.findByRole<HTMLSelectElement>("combobox", {
      name: "Owner",
    });
    expect(ownerSelect).toHaveFocus();
    if (native) {
      expect(
        Array.from(ownerSelect.labels ?? [], (label) => label.textContent),
      ).toEqual(["Owner"]);
    }
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Request follow-up" }));
    await user.selectOptions(
      screen.getByLabelText("Owner", { exact: true }),
      screen.getByRole("option", { name: "Kiran Shrestha" }),
    );
    const due = screen.getByLabelText("Due date");
    fireEvent.change(due, { target: { value: "2026-12-09" } });
    await user.type(
      screen.getByLabelText(/instruction/i),
      "Confirm the figures",
    );
    await user.click(screen.getByRole("button", { name: "Send request" }));
    await screen.findByRole("alert");
    expect(screen.getByLabelText("Owner")).toHaveValue("collector");
    fireEvent.change(due, { target: { value: "2026-12-10" } });
    await user.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByText(/awaiting acceptance/i)).toBeVisible();
    const pendingLink = screen.getByRole("link", { name: "View follow-up" });
    expect(
      new URL(pendingLink.getAttribute("href")!).searchParams.get("followUp"),
    ).toBe(issued.id);
    await user.click(pendingLink);
    expect(onOpenFollowUp).toHaveBeenLastCalledWith(issued.id);
    expect(writes[1]).toEqual({
      ...record,
      owner_id: "collector",
      due_date: "2026-12-10",
      instruction: issued.instruction,
      snapshot_id: "case-snapshot",
      command_id: expect.any(String),
    });
    expect(
      screen.queryByRole("button", { name: "Request follow-up" }),
    ).toBeNull();
    mounted.unmount();
    const reopened = mount(options);
    expect(await screen.findByText(/awaiting acceptance/i)).toBeVisible();
    receipt = {
      ...issued,
      accepted_at: "2026-12-09T02:00:00Z",
      status: "accepted",
    };
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    expect(
      await screen.findByText(/accepted by kiran shrestha/i),
    ).toBeVisible();
    expect(
      document.querySelector('time[datetime="2026-12-09T02:00:00Z"]'),
    ).toBeVisible();
    reopened.unmount();
    contextReady = waitingForContext();
    mount(options);
    await user.click(
      await screen.findByRole("button", { name: "Check follow-up" }),
    );
    expect(
      screen.queryByRole("button", { name: "Request follow-up" }),
    ).toBeNull();
    loadOwners();
    const existing = within(
      await screen.findByRole("region", { name: "Requested follow-up" }),
    );
    expect(
      existing.getByRole("heading", { name: "Accepted by Kiran Shrestha" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("form", { name: "Request follow-up" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Request follow-up" }),
    ).toBeNull();
    const original = existing.getByText("Original instruction").parentElement!;
    expect(within(original).getByText(issued.instruction)).toBeVisible();
    expect(
      original.querySelector(`time[datetime="${time}"]`),
    ).toHaveTextContent(/Dec 8, 2026/);
    await user.click(screen.getByRole("link", { name: "View follow-up" }));
    expect(onOpenFollowUp).toHaveBeenCalledTimes(2);
    expect(onOpenFollowUp).toHaveBeenLastCalledWith(issued.id);
    denied = true;
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() =>
      expect(screen.queryByText(/accepted by kiran shrestha/i)).toBeNull(),
    );
    expect(writes).toHaveLength(2);
  },
);

it("reopens an accepted request directly from the workflow Follow-ups tab when no cases are flagged", async () => {
  const onOpenFollowUp = vi.fn();
  const item = {
    item_id: "fu-event",
    state: "follow_up_accepted",
    title: "Reed Cement · F-71",
    target: {
      kind: "record_follow_up",
      follow_up_id: "fu-71",
      workflow: "collections",
      direction: "sent",
      due_date: "2026-12-10",
    },
    detail: "Accepted by Kiran Shrestha",
    due_at: null,
    unread: true,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) =>
      new URL(raw, "http://localhost").pathname === "/api/workspace/attention"
        ? Response.json({
            items: [
              item,
              {
                ...item,
                item_id: "different",
                title: "Rewa Yard",
                target: { ...item.target, workflow: "daily" },
              },
            ],
          })
        : Response.json({ ...page, cases: [], active_case_ids: [] }),
    ),
  );
  const user = userEvent.setup();
  mount({ onOpenFollowUp });
  const list = await screen.findByRole("region", {
    name: "Follow-up requests",
  });
  expect(within(list).getByText(/accepted by kiran/i)).toBeVisible();
  expect(within(list).queryByText("Rewa Yard")).toBeNull();
  const link = within(list).getByRole("link", { name: /Reed Cement/ });
  expect(new URL(link.getAttribute("href")!).searchParams.get("followUp")).toBe(
    "fu-71",
  );
  await user.click(link);
  expect(onOpenFollowUp).toHaveBeenCalledWith("fu-71");
  expect(screen.queryByText(/no open follow-ups/i)).toBeNull();
});

it("refreshes the signed record when its follow-up context has changed", async () => {
  let snapshotReads = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (raw: string) => {
      if (raw.startsWith("/api/workspace/follow-ups/record")) {
        if (snapshotReads === 1)
          return Response.json(
            { error: "follow_up_conflict" },
            { status: 409 },
          );
        return Response.json({
          eligible: true,
          owners: [{ id: "collector", label: "Kiran" }],
          follow_up: null,
          snapshot_id: "fresh",
        });
      }
      snapshotReads += 1;
      return Response.json({
        ...page,
        selection_id: entry.case_id,
        selected_case: entry,
        snapshot_id: snapshotReads === 1 ? "old" : "fresh",
      });
    }),
  );
  const user = userEvent.setup();
  mount({
    canRequestFollowUp: true,
    caseId: entry.case_id,
    subscriptionId: page.subscription_id,
  });
  const refresh = await screen.findByRole("button", { name: "Refresh record" });
  expect(
    screen.queryByRole("button", { name: "Request follow-up" }),
  ).toBeNull();
  await user.click(refresh);
  expect(
    await screen.findByRole("button", { name: "Request follow-up" }),
  ).toBeVisible();
  expect(snapshotReads).toBe(2);
});

it.each(["unknown", "matched"])(
  "waits for server eligibility before opening the owner picker on a %s stock record",
  async (status) => {
    const caseId = "source-row:yard-d8";
    let finish!: () => void;
    const waiting = new Promise<void>((resolve) => {
      finish = resolve;
    });
    const fetch = vi.fn(async (raw: string, init: RequestInit) => {
      expect(init.method ?? "GET").toBe("GET");
      if (raw.startsWith("/api/workspace/follow-ups/record")) {
        await waiting;
        return Response.json({
          eligible: false,
          owners: [],
          follow_up: null,
          snapshot_id: "snap",
        });
      }
      return Response.json({
        ...page,
        kind: "daily",
        snapshot_id: "snap",
        selection_id: caseId,
        selected_record: {
          id: caseId,
          native_case_id: null,
          source_record_id: caseId,
          key: ["Yard D8"],
          label: "Yard D8",
          status,
          in_current_cohort: true,
          reason: null,
          work_ids: [],
          reports: [],
          cells: [],
          source_refs: [
            {
              resource_id: "yard",
              artifact_id: "yard.csv",
              logical_revision: 1,
              evidence_id: "yard-1",
              row_numbers: [3],
            },
          ],
        },
      });
    });
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    mount({
      kind: "daily",
      caseId,
      subscriptionId: page.subscription_id,
      canRequestFollowUp: true,
    });
    await screen.findByRole("heading", { name: "Yard D8" });
    if (status === "unknown")
      await user.click(screen.getByRole("button", { name: "Check follow-up" }));
    else
      expect(
        screen.queryByRole("button", { name: "Check follow-up" }),
      ).toBeNull();
    finish();
    if (status === "unknown")
      expect(
        await screen.findByText("Follow-up unavailable for this record."),
      ).toBeVisible();
    expect(screen.queryByRole("combobox", { name: "Owner" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Send request" })).toBeNull();
  },
);

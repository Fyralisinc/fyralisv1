import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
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

it("leads with overdue follow-ups and keeps records and source settings on their own pages", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json(page)));
  const user = userEvent.setup();
  mount();
  expect(await screen.findByRole("heading", { level: 1, name: "Payment collections" })).toBeVisible();
  const queue = await screen.findByRole("heading", { name: "Invoices to follow up" });
  expect(queue).toBeVisible();
  expect(screen.getByText("Track overdue invoices and check whether promised payments arrive.")).toBeVisible();
  expect(screen.queryByText("Reporting timezone")).toBeNull();
  await user.click(screen.getByRole("link", { name: "Invoices" }));
  expect(screen.queryByRole("heading", { name: "Invoices to follow up" })).toBeNull();
  expect(screen.getByRole("link", { name: "Invoices" })).toHaveAttribute("aria-current", "page");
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
  expect(screen.queryByRole("navigation", { name: "Workflow views" })).toBeNull();
  expect(
    within(inspector).getByText("195,000.00100000000001 NPR"),
  ).toBeVisible();
  expect(within(inspector).getByText("130,000.25 NPR")).toBeVisible();
  expect(within(inspector).getByText("Unknown", { exact: true })).not.toBeVisible();
  await user.click(within(inspector).getByText("More figures", { selector: "summary" }));
  expect(within(inspector).getByText("Unknown", { exact: true })).toBeVisible();
  expect(
    within(inspector).getByText(/Reply received\. The source changed/),
  ).toBeVisible();
  expect(within(inspector).getAllByText(/Dec 8, 2026/).length).toBeGreaterThan(
    0,
  );
  expect(within(inspector).getByText("Open aging.csv")).not.toBeVisible();
  await user.click(within(inspector).getByText("Sources", { selector: "summary" }));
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

it("keeps a rejected reply edit in the native form and rereads the projection after the correction", async () => {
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
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      const request = new URL(url, "http://localhost");
      if (request.pathname === path) {
        if (!request.searchParams.has("case_id")) {
          overviewReads += 1;
          return Response.json(page);
        }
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
  mount({ caseId: entry.case_id });
  const review = await screen.findByRole("button", { name: "Review staff reply" });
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
  await user.click(await screen.findByText("Staff reports", { selector: "summary" }));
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
  expect(overviewReads).toBe(2);
});

it("reopens source-only records through the signed selector and passes that exact Ask scope", async () => {
  const recordId = "source-row:stable-record";
  const onOpenAsk = vi.fn();
  const onOpenEvidence = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const request = new URL(url, "http://localhost");
      expect(request.pathname).toBe(path);
      const selector = request.searchParams.get("case_id");
      if (!selector) return Response.json(page);
      expect(selector).toBe(recordId);
      expect(request.searchParams.get("subscription_id")).toBe(
        page.subscription_id,
      );
      return Response.json({
        ...page,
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
          cells: [{ id: "balance", label: "Balance", value: "0", unit: "NPR" }],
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
  expect(within(inspector).getByRole("heading", { name: "INV-ONLY", level: 1 })).toHaveFocus();
  expect(within(inspector).getByRole("button", { name: "Back to Payment collections" })).toBeVisible();
  expect(screen.queryByRole("heading", { name: "Invoices to follow up" })).toBeNull();
  expect(within(inspector).getByText("0 NPR")).toBeVisible();
  expect(within(inspector).getByText("Open aging.csv")).not.toBeVisible();
  await user.click(within(inspector).getByText("Sources", { selector: "summary" }));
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
});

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

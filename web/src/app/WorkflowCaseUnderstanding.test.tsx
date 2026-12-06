import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import {
  WorkflowCaseUnderstanding,
  WorkflowContributionUnderstanding,
} from "./WorkflowCaseUnderstanding";
import type { CaseUnderstanding } from "../api/workflowUnderstanding";
import type { SourceContext } from "./SourceReading";
import { useEvidence } from "./useProductData";

const updated_at = "2026-12-10T09:00:00+05:45";
const earlier = {
  entry_version_id: "entry-paid",
  statement: "Attributed report: Finance previously recorded full payment.",
  formation: "observed" as const,
  updated_at,
  effective_at: null,
  evidence_ids: ["source-paid"],
};
const information = {
  subject_object_id: "invoice-1",
  subject_name: "Invoice I-1 for Dealer D-1 in NPR",
  status: "current",
  entries: [
    {
      ...earlier,
      entry_version_id: "entry-corrected",
      statement: "Attributed report: Finance corrected the posting.",
      evidence_ids: ["source-corrected"],
    },
  ],
  history: [earlier],
  original_evidence_ids: ["source-paid", "source-corrected"],
  report_owner_object_id: null,
} satisfies CaseUnderstanding;

afterEach(() => vi.unstubAllGlobals());

it("keeps an earlier statement behind history and opens its exact original", async () => {
  const user = userEvent.setup();
  const open = vi.fn();
  const { rerender } = render(
    <WorkflowCaseUnderstanding
      understanding={information}
      onOpenEvidence={open}
    />,
  );
  const panel = screen.getByRole("region", { name: "Business understanding" });
  expect(
    within(panel).getByText(
      "Attributed report: Finance corrected the posting.",
    ),
  ).toBeVisible();
  expect(within(panel).getByText(earlier.statement)).not.toBeVisible();
  await user.click(within(panel).getByText("Earlier statements"));
  expect(within(panel).getByText(earlier.statement)).toBeVisible();
  await user.click(
    within(panel).getAllByRole("button", {
      name: "Open original statement",
    })[1],
  );
  expect(open).toHaveBeenCalledWith("source-paid");

  rerender(
    <WorkflowCaseUnderstanding understanding={null} onOpenEvidence={open} />,
  );
  expect(screen.queryByText(earlier.statement)).not.toBeInTheDocument();
  expect(
    screen.queryByText("Attributed report: Finance corrected the posting."),
  ).not.toBeInTheDocument();
});

it("reads Understanding through the signed Finance record and clears it on a fresh denial", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ understanding: information }))
    .mockResolvedValueOnce(
      Response.json({ error: "workspace_unavailable" }, { status: 403 }),
    );
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <WorkflowContributionUnderstanding
        identity="finance-profile"
        kind="collections"
        subscriptionId="subscription-1"
        metricId="erp-outstanding-NPR"
        snapshotId="snapshot-1"
        recordId="invoice-record-1"
      />
    </QueryClientProvider>,
  );
  expect(await screen.findByText(information.subject_name)).toBeVisible();
  expect(fetch).toHaveBeenCalledWith(
    "/api/work/staff-cases/workspace/collections/metrics/erp-outstanding-NPR/records/invoice-record-1/understanding?subscription_id=subscription-1&snapshot_id=snapshot-1",
    expect.objectContaining({ credentials: "same-origin", cache: "no-store" }),
  );
  await client.invalidateQueries({
    queryKey: ["workflow-contribution-understanding"],
  });
  expect(
    await screen.findByText(
      "Business understanding is unavailable for this record.",
    ),
  ).toBeVisible();
  expect(screen.queryByText(information.subject_name)).not.toBeInTheDocument();
});

it("saves an attributed update only when the operator confirms the invoice report", async () => {
  const fetch = vi.fn().mockImplementation(async (url: string) => {
    if (url.startsWith("/api/human-reports/context")) {
      return Response.json({
        owners: [{ object_id: "shaurya", name: "Shaurya" }],
        subjects: [{ object_id: "invoice-t940", name: "Tamarind T-940" }],
      });
    }
    return Response.json({
      evidence_id: "report-t940",
      status: "saved_for_processing",
    });
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  const text =
    "I spoke to Tamarind about T-940. They expect a Monday transfer.";
  render(
    <WorkflowCaseUnderstanding
      understanding={{
        ...information,
        subject_object_id: "invoice-t940",
        subject_name: "Tamarind T-940",
        report_owner_object_id: "shaurya",
      }}
    />,
  );
  const reportCalls = () =>
    fetch.mock.calls.filter(
      ([path, request]) =>
        path === "/api/ask/feedback" && request?.method === "POST",
    );
  await user.click(screen.getByText("Provide evidence or a correction"));
  await user.type(
    await screen.findByRole("textbox", { name: "Your explanation" }),
    text,
  );
  expect(reportCalls()).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Save explanation" }));
  expect(await screen.findByText(/saved for review/)).toBeVisible();
  expect(reportCalls()).toHaveLength(1);
  expect(JSON.parse(String(reportCalls()[0][1].body))).toMatchObject({
    text,
    kind: "update",
    owner_object_id: "shaurya",
    subject_object_ids: ["invoice-t940"],
  });
});

it("opens the shared evidence reader with the precise contribution scope", async () => {
  const source = {
    evidence_id: "source-corrected",
    content: "Original QA source: Finance corrected the posting to NPR 25.",
    kind: "document",
    source_locator: "safe-test-locator",
    source_item_key: "invoice-correction",
    source_created_at: updated_at,
    recorded_at: updated_at,
  };
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ understanding: information }))
    .mockResolvedValueOnce(Response.json(source))
    .mockResolvedValueOnce(
      Response.json({ error: "case_subscription_changed" }, { status: 409 }),
    );
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient();

  function Inspector() {
    const [selection, select] = useState<{
      id: string;
      context?: SourceContext;
    }>();
    const result = useEvidence(
      selection?.id,
      selection?.context?.workflowEvidence,
    );
    return (
      <>
        <WorkflowContributionUnderstanding
          identity="finance-profile"
          kind="collections"
          subscriptionId="subscription-1"
          metricId="erp-outstanding-NPR"
          snapshotId="snapshot-1"
          recordId="invoice-record-1"
          onOpenEvidence={(id, context) => select({ id, context })}
        />
        {result.data && <p>{result.data.content}</p>}
      </>
    );
  }

  render(
    <QueryClientProvider client={client}>
      <Inspector />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", { name: "Open original statement" }),
  );
  expect(await screen.findByText(source.content)).toBeVisible();
  expect(fetch).toHaveBeenLastCalledWith(
    "/api/work/staff-cases/workspace/collections/metrics/erp-outstanding-NPR/records/invoice-record-1/understanding/evidence/source-corrected?subscription_id=subscription-1&snapshot_id=snapshot-1",
    expect.objectContaining({ credentials: "same-origin", cache: "no-store" }),
  );
  await client.invalidateQueries({ queryKey: ["evidence"] });
  await waitFor(() =>
    expect(screen.queryByText(source.content)).not.toBeInTheDocument(),
  );
});

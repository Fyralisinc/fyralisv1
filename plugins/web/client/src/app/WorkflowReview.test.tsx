import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { useState } from "react";
import { ApiError } from "../api/client";
import { workflowsApi, type WorkflowProjection } from "../api/workflows";
import { workApi, type ArtifactRef } from "../api/work";
import { invoicesApi } from "../api/invoices";
import { WorkflowReview } from "./WorkflowReview";
import { GoalDraftProvider } from "./GoalDrafts";

const session = vi.hoisted(() => ({ version: 0 }));
vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  currentSessionVersion: () => session.version,
}));
vi.mock("../api/workflows", () => ({
  workflowsApi: { read: vi.fn(), command: vi.fn() },
}));
vi.mock("../api/invoices", () => ({ invoicesApi: { list: vi.fn() } }));
vi.mock("../api/work", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/work")>()),
  workApi: { context: vi.fn(), index: vi.fn(), preview: vi.fn() },
}));
vi.mock("./WorkReceipt", () => ({
  WorkReceipt: ({
    initial,
  }: {
    initial: { request: { outcome: string }; status: string };
  }) => (
    <section aria-label="Work progress">
      {initial.request.outcome}: {initial.status}
    </section>
  ),
}));

const source = {
  reference: "native-teaching-1",
  kind: "instruction" as const,
  passage: "Use accepted quantities.",
};
const ready: WorkflowProjection = {
  format_version: 1,
  authoring_id: "workflow/1",
  revision: 2,
  phase: "review",
  instruction: "Prepare the supplier exceptions report.",
  draft: {
    format_version: 1,
    draft_id: "draft-1",
    digest: "d".repeat(64),
    name: "Supplier exceptions",
    provider_object_id: "alpen",
    outcome: {
      description: "Find overdue unaccepted quantities.",
      outputs: ["Exceptions report"],
    },
    context: {
      applicability: ["Supplier orders with receipts and a reporting time"],
      exclusions: [],
      required_roles: [],
      unknowns: ["Missing due dates remain unknown."],
      sources: [source],
    },
    method: {
      steps: [
        {
          key: "reconcile",
          action: "Compare accepted receipts with the orders.",
          role: "operator",
          inputs: [],
          outputs: [],
          tools: [{ tool_id: "table.reconcile", version: 1 }],
          depends_on: [],
        },
        {
          key: "verify",
          action: "Verify every row against the original sources.",
          role: "operator",
          inputs: [],
          outputs: [],
          tools: [{ tool_id: "table.verify_reconciliation", version: 1 }],
          depends_on: ["reconcile"],
        },
      ],
      rules: [
        {
          key: "accepted",
          description: "Count accepted stock only.",
          enforcement: "argument",
          target: "reconcile:/received_column",
          explanation: "Use the accepted column.",
        },
      ],
    },
    checks: {
      coverage: [
        {
          rule_key: "accepted",
          check_key: "complete",
          profile_id: "reconcile-v1",
        },
      ],
    },
    limits: {
      scope: "Local supplier reports only.",
      effects: ["read", "write"],
      stop_conditions: ["Stop if a source changes."],
      escalations: [],
    },
    preparation: {
      slots: [{ key: "orders", type: "reference", required: true }],
      checks: [
        {
          key: "complete",
          description: "Independent full-row reconciliation.",
        },
      ],
    },
  },
  review: {
    draft_id: "draft-1",
    draft_digest: "d".repeat(64),
    name: "Supplier exceptions",
    outcome: "Find overdue unaccepted quantities.",
    actions: [
      "Compare accepted receipts with the orders.",
      "Verify every row against the original sources.",
    ],
    boundary: "Create a local report. No supplier is contacted.",
    sources: [source],
  },
  review_digest: "r".repeat(64),
  feedback: [],
  values: { orders: "orders-R3", as_of: "2026-10-26T12:00:00+00:00" },
  can_author: true,
  can_promote: true,
  sources: [source],
};
const report: ArtifactRef = {
  resource_id: "shared",
  artifact_id: "accepted-example.csv",
  logical_revision: 3,
  sha256: "a".repeat(64),
  media_type: "text/csv",
  byte_count: 77,
};

beforeEach(() => {
  vi.resetAllMocks();
  session.version = 0;
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: ready });
  vi.mocked(workApi.context).mockResolvedValue({
    actor_object_id: "employee-1",
    provider_object_id: "alpen",
    workspace_ids: [],
  });
  vi.mocked(workApi.index).mockResolvedValue({
    index: {
      resource_id: "shared",
      artifacts: [],
      next_offset: null,
      complete: true,
    },
  });
});

function availableReport() {
  vi.mocked(workApi.context).mockResolvedValue({
    actor_object_id: "employee-1",
    provider_object_id: "alpen",
    workspace_ids: ["shared"],
  });
  vi.mocked(workApi.index).mockResolvedValue({
    index: {
      resource_id: "shared",
      artifacts: [report],
      next_offset: null,
      complete: true,
    },
  });
}

async function mount(initial = ready) {
  const view = render(
    <WorkflowReview initial={initial} actorId="employee-1" />,
  );
  await screen.findByRole("heading", { name: "Supplier exceptions" });
  return view;
}

it("keeps a proposal validation failure calm and explicitly revises the same saved plan", async () => {
  const detail =
    "Correct the workflow proposal: preparation: reference slot 'workspace' requires field native_id";
  const blocked: WorkflowProjection = {
    ...ready,
    phase: "blocked",
    draft: null,
    message: `The proposal needs correction: ${detail}`,
    feedback: [
      {
        path: "provider.proposal",
        code: "proposal_failed",
        message: detail,
        correction: "Correct the declared slot within the original allowance.",
      },
    ],
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: blocked });
  vi.mocked(workflowsApi.command).mockResolvedValue({ workflow: ready });
  render(<WorkflowReview initial={blocked} actorId="employee-1" />);
  expect(
    await screen.findByText(
      "Fyralis needs to revise this plan. Your request and files are saved.",
    ),
  ).toBeVisible();
  expect(screen.getByText(detail)).not.toBeVisible();
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Revise the plan" }));
  await screen.findByRole("button", { name: "Run this plan" });
  expect(workflowsApi.command).toHaveBeenCalledWith(
    ready.authoring_id,
    expect.objectContaining({
      operation: "advance",
      expected_revision: blocked.revision,
    }),
  );
});

it("continues an approved trial whose admission was interrupted without approving or planning again", async () => {
  const pending: WorkflowProjection = {
    ...ready,
    phase: "trial",
    revision: 4,
    trial_work_id: "trial-1",
    trial_work: null,
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: pending });
  vi.mocked(workflowsApi.command).mockResolvedValue({ workflow: pending });
  render(<WorkflowReview initial={pending} actorId="employee-1" />);
  const resume = await screen.findByRole("button", {
    name: "Continue starting this work",
  });
  await waitFor(() => expect(resume).toBeEnabled());
  expect(
    screen.queryByRole("button", { name: "Run this plan" }),
  ).not.toBeInTheDocument();
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(resume);
  await waitFor(() => expect(workflowsApi.command).toHaveBeenCalledTimes(1));
  expect(workflowsApi.command).toHaveBeenCalledWith(
    pending.authoring_id,
    expect.objectContaining({
      operation: "advance",
      expected_revision: pending.revision,
      payload: {},
    }),
  );
});

it("reads the native method without advancing and shows concise review, five parts and original sources", async () => {
  const open = vi.fn();
  render(<WorkflowReview initial={ready} onOpenEvidence={open} />);
  await screen.findByRole("heading", { name: "Supplier exceptions" });
  expect(workflowsApi.command).not.toHaveBeenCalled();
  const summary = screen.getByRole("button", { name: "Run this plan" });
  expect(summary).toBeEnabled();
  fireEvent.click(screen.getByText("Full method and sources"));
  for (const part of ["Outcome", "Context", "Method", "Checks", "Limits"])
    expect(screen.getByRole("heading", { name: part })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Read source 1" }));
  expect(open).toHaveBeenCalledWith("native-teaching-1");
  fireEvent.click(screen.getByRole("button", { name: "Refresh method" }));
  await waitFor(() => expect(workflowsApi.read).toHaveBeenCalledTimes(2));
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

it("creates a proposal only from an explicit advance and runs the exact reviewed values", async () => {
  const drafting: WorkflowProjection = {
    ...ready,
    phase: "drafting",
    revision: 1,
    draft: null,
    review: null,
    review_digest: null,
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: drafting });
  vi.mocked(workflowsApi.command)
    .mockResolvedValueOnce({ workflow: ready })
    .mockResolvedValueOnce({
      workflow: { ...ready, phase: "trial", revision: 3 },
    });
  render(<WorkflowReview initial={drafting} />);
  const create = await screen.findByRole("button", { name: "Create plan" });
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(create);
  await screen.findByRole("button", { name: "Run this plan" });
  expect(workflowsApi.command).toHaveBeenNthCalledWith(
    1,
    "workflow/1",
    expect.objectContaining({
      expected_revision: 1,
      operation: "advance",
      payload: {},
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Run this plan" }));
  await screen.findByText("Trying the reviewed method");
  expect(workflowsApi.command).toHaveBeenNthCalledWith(
    2,
    "workflow/1",
    expect.objectContaining({
      expected_revision: 2,
      target_digest: ready.review_digest,
      operation: "approve_trial",
      payload: { values: ready.values },
    }),
  );
});

it("requires explicit case or future scope before an ordinary text correction", async () => {
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...ready, revision: 3 },
  });
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Change the approach" }));
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
    { target: { value: "Use accepted_quantity and only overdue orders." } },
  );
  expect(
    screen.getByRole("button", { name: "Review the revised plan" }),
  ).toBeDisabled();
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("radio", { name: "Future cases in this scope" }),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        expected_revision: 2,
        operation: "revise_method",
        target_digest: ready.review_digest,
        payload: { message: "Use accepted_quantity and only overdue orders." },
      }),
    ),
  );
});

it("answers the current decision without inventing future scope", async () => {
  const needs: WorkflowProjection = {
    ...ready,
    phase: "needs_input",
    question: "Who owns this handoff?",
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: needs });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...ready, revision: 3 },
  });
  await mount(needs);
  expect(screen.getByText("Who owns this handoff?")).toBeInTheDocument();
  fireEvent.change(screen.getByRole("textbox", { name: "Your answer" }), {
    target: { value: "Maya owns this case." },
  });
  fireEvent.click(screen.getByRole("button", { name: "Answer question" }));
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "answer",
        payload: { message: "Maya owns this case." },
      }),
    ),
  );
  expect(screen.queryByRole("radio")).not.toBeInTheDocument();
});

it("reopens a clarification without presenting an empty proposed method", async () => {
  const saved: WorkflowProjection = {
    ...ready,
    phase: "drafting",
    revision: 1,
    draft: null,
    review: null,
    review_digest: null,
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({
    workflow: {
      ...saved,
      phase: "needs_input",
      revision: 4,
      question: "Which launch-readiness document is current?",
      message: "A current source is needed before work can start.",
    },
  });
  render(<WorkflowReview initial={saved} />);

  expect(
    await screen.findByRole("heading", {
      name: "Which launch-readiness document is current?",
    }),
  ).toBeInTheDocument();
  expect(
    screen.getByText("A current source is needed before work can start."),
  ).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Your answer" })).toBeEnabled();
  const response = screen.getByRole("button", { name: "Answer question" });
  const optional = screen.getByRole("button", { name: "Refresh method" });
  expect(
    response.compareDocumentPosition(optional) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(screen.queryByText("Proposed method")).not.toBeInTheDocument();
  expect(
    screen.queryByText("Update the approach shown above."),
  ).not.toBeInTheDocument();
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

it("preserves unsent correction on stale review, then completes an explicitly reviewed current correction", async () => {
  const newer = { ...ready, revision: 4, review_digest: "n".repeat(64) };
  vi.mocked(workflowsApi.read)
    .mockResolvedValueOnce({ workflow: ready })
    .mockResolvedValueOnce({ workflow: newer });
  vi.mocked(workflowsApi.command)
    .mockRejectedValueOnce(new ApiError(409, "authoring_revision_conflict"))
    .mockResolvedValueOnce({ workflow: { ...newer, revision: 5 } });
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Change the approach" }));
  const input = screen.getByRole("textbox", {
    name: "What should Fyralis do differently?",
  });
  fireEvent.change(input, {
    target: { value: "This case uses the finance owner's cutoff." },
  });
  fireEvent.click(screen.getByRole("radio", { name: "This case only" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await screen.findByText(/This method changed before your action/);
  expect(input).toHaveValue("This case uses the finance owner's cutoff.");
  expect(
    screen.getByRole("button", { name: "Review the revised plan" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Refresh method" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Review the revised plan" }),
    ).toBeEnabled(),
  );
  expect(input).toHaveValue("This case uses the finance owner's cutoff.");
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await waitFor(() => expect(workflowsApi.command).toHaveBeenCalledTimes(2));
  const first = vi.mocked(workflowsApi.command).mock.calls[0][1];
  const second = vi.mocked(workflowsApi.command).mock.calls[1][1];
  expect(second.command_id).not.toBe(first.command_id);
  expect(second).toMatchObject({
    expected_revision: 4,
    target_digest: newer.review_digest,
    operation: "revise_case",
    payload: { message: "This case uses the finance owner's cutoff." },
  });
});

it("retries an unconfirmed effect with the same command rather than creating another trial", async () => {
  vi.mocked(workflowsApi.command)
    .mockRejectedValueOnce(new TypeError("Network interrupted"))
    .mockResolvedValueOnce({
      workflow: { ...ready, revision: 3, phase: "trial" },
    });
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Run this plan" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Retry the same action" }),
  );
  await screen.findByText("Trying the reviewed method");
  const calls = vi.mocked(workflowsApi.command).mock.calls;
  expect(calls).toHaveLength(2);
  expect(calls[1]).toEqual(calls[0]);
});

it("hides denied custody and reads restored access without executing anything", async () => {
  vi.mocked(workflowsApi.read)
    .mockRejectedValueOnce(new ApiError(403, "source_access_denied"))
    .mockResolvedValueOnce({ workflow: ready });
  render(<WorkflowReview initial={ready} />);
  await screen.findByText(
    "This method is unavailable under your current access.",
  );
  expect(screen.queryByText(ready.review!.outcome)).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Read the current method" }),
  );
  await screen.findByRole("button", { name: "Run this plan" });
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

it("rejects a late read after an actor change", async () => {
  let complete!: (value: { workflow: WorkflowProjection }) => void;
  vi.mocked(workflowsApi.read)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        complete = resolve;
      }),
    )
    .mockRejectedValueOnce(new ApiError(403, "source_access_denied"));
  const view = render(<WorkflowReview initial={ready} actorId="employee-1" />);
  view.rerender(<WorkflowReview initial={ready} actorId="employee-2" />);
  await screen.findByText(
    "This method is unavailable under your current access.",
  );
  await act(async () => {
    complete({ workflow: ready });
  });
  expect(screen.queryByText(ready.review!.outcome)).not.toBeInTheDocument();
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

it("clears a late command response after the authenticated session changes", async () => {
  let complete!: (value: { workflow: WorkflowProjection }) => void;
  vi.mocked(workflowsApi.command).mockReturnValueOnce(
    new Promise((resolve) => {
      complete = resolve;
    }),
  );
  const changed = vi.fn();
  render(
    <WorkflowReview initial={ready} actorId="employee-1" onChange={changed} />,
  );
  fireEvent.click(await screen.findByRole("button", { name: "Run this plan" }));
  session.version += 1;
  vi.mocked(workflowsApi.read).mockRejectedValue(
    new ApiError(403, "source_access_denied"),
  );
  await act(async () => {
    complete({ workflow: { ...ready, phase: "trial", revision: 3 } });
  });
  await screen.findByText(
    "This method is unavailable under your current access.",
  );
  expect(screen.queryByText(ready.review!.outcome)).not.toBeInTheDocument();
  expect(changed).not.toHaveBeenCalledWith(
    expect.objectContaining({ phase: "trial" }),
  );
});

it("separates a verified case from explicit future-use scope and consent", async () => {
  const completed: WorkflowProjection = {
    ...ready,
    revision: 7,
    phase: "save_review",
    trial_work_id: "trial-1",
    trial_work: {
      request: { command_id: "trial-1", outcome: "Prepare the report" },
      status: "completed",
      version: 9,
      wait: null,
      pending: null,
      messages: [],
      results: [],
    },
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: completed });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...completed, phase: "reusable", revision: 8 },
  });
  await mount(completed);
  expect(
    within(screen.getByRole("region", { name: "Work progress" })).getByText(
      /completed/,
    ),
  ).toBeInTheDocument();
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Use this method next time" }),
  );
  await screen.findByText(/This exact method is available/);
  expect(workflowsApi.command).toHaveBeenCalledWith(
    "workflow/1",
    expect.objectContaining({
      expected_revision: 7,
      target_digest: completed.review_digest,
      operation: "save_method",
      payload: {
        scope: ready.draft!.limits.scope,
        trial_work_id: "trial-1",
      },
    }),
  );
});

it("records a fresh input and independent output before enabling publication", async () => {
  const completed: WorkflowProjection = {
    ...ready,
    revision: 7,
    phase: "save_review",
    requires_qualification_case: true,
    policy: {
      scope: ["old-workspace", "shared"],
      expires_at: "2026-12-31T00:00:00Z",
    },
    trial_work_id: "trial-1",
    trial_work: {
      request: {
        command_id: "trial-1",
        outcome: "Prepare the report",
        resource_ids: ["shared"],
      },
      status: "completed",
      version: 9,
      wait: null,
      pending: null,
      messages: [],
      results: [],
    },
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: completed });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...completed, revision: 8, qualification_status: "queued" },
  });
  await mount(completed);
  expect(
    screen.getByRole("button", { name: "Use this method next time" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByText("Set up an independent case"));
  expect(screen.getByLabelText("Output workspace")).toHaveValue("shared");
  fireEvent.change(screen.getByLabelText("Expected output filename"), {
    target: { value: "case-2.csv" },
  });
  fireEvent.change(screen.getByLabelText("Expected output", { exact: true }), {
    target: { value: "order,quantity\no4,5" },
  });
  fireEvent.change(screen.getByLabelText("orders"), {
    target: { value: "orders-R4" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Run independent case" }));
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "qualify_case",
        expected_revision: 7,
        target_digest: completed.review_digest,
        payload: {
          values: { orders: "orders-R4" },
          expected_artifacts: [
            {
              resource_id: "shared",
              artifact_id: "case-2.csv",
              format: "csv",
              expected_json: JSON.stringify("order,quantity\no4,5"),
            },
          ],
        },
      }),
    ),
  );
  expect(
    screen.getByRole("button", { name: "Use this method next time" }),
  ).toBeDisabled();
});

it("submits independent invoice rows, shows a blocked save, and retries the saved expectation", async () => {
  const completed: WorkflowProjection = {
    ...ready,
    revision: 7,
    phase: "save_review",
    requires_qualification_case: true,
    invoice_qualification: {
      invoice_slot: "invoice",
      output_slot: "output_id",
      resource_id: "invoice-reports",
    },
    values: { invoice: "accepted-A" },
    trial_work_id: "trial-1",
    trial_work: {
      request: { command_id: "trial-1", outcome: "Prepare the report" },
      status: "completed",
      version: 1,
      wait: null,
      pending: null,
      messages: [],
      results: [],
    },
  };
  const invoice = {
    key: "synthetic/supplier/B",
    invoice_id: "INV-B",
    supplier_id: "Supplier",
    plant_id: "Plant",
    revision: {
      ...report,
      resource_id: "erp-invoices",
      artifact_id: "accepted-B",
    },
  };
  const expected = {
    line_id: "B-1",
    gap: "2.0",
    unit: "t",
    receipt_ids: ["B-R1", "B-R2"],
  };
  const extra = {
    ...expected,
    line_id: "B-2",
    gap: "1.0",
    receipt_ids: ["B-R3"],
  };
  const reviewed: WorkflowProjection = {
    ...completed,
    revision: 8,
    qualification_status: "completed",
    qualification_expectation: {
      evidence_id: "expectation-B",
      digest: "b".repeat(64),
      invoice_key: invoice.key,
      rows: [expected],
    },
  };
  const compared: WorkflowProjection = {
    ...reviewed,
    revision: 9,
    qualification_differences: [
      { line_id: "B-2", expected: null, actual: extra },
    ],
  };
  const afterCorrection: WorkflowProjection = {
    ...completed,
    revision: 10,
    review_digest: "corrected-digest",
    qualification_expectation: reviewed.qualification_expectation,
  };
  const teachingInvoice = {
    ...invoice,
    key: "synthetic/supplier/A",
    invoice_id: "INV-A",
    revision: { ...invoice.revision, artifact_id: "accepted-A" },
  };
  vi.mocked(invoicesApi.list).mockResolvedValue({
    invoices: [teachingInvoice],
    next_offset: null,
  });
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: completed });
  vi.mocked(workflowsApi.command)
    .mockResolvedValueOnce({ workflow: reviewed })
    .mockResolvedValueOnce({ workflow: compared })
    .mockResolvedValueOnce({
      workflow: {
        ...afterCorrection,
        revision: 11,
        qualification_status: "completed",
      },
    })
    .mockResolvedValueOnce({
      workflow: {
        ...afterCorrection,
        revision: 12,
        phase: "reusable",
        method: {
          capability_id: "invoice-exceptions",
          capability_version: 1,
          binding_version: 1,
        },
      },
    });
  const view = await mount(completed);
  expect(
    screen.getByRole("button", { name: "Use this method next time" }),
  ).toBeDisabled();
  const setup = screen.getByText("Set up an independent case");
  fireEvent.click(setup);
  await screen.findByRole("option", { name: "INV-A · Supplier · Plant" });
  fireEvent.click(setup);
  vi.mocked(invoicesApi.list).mockResolvedValue({
    invoices: [teachingInvoice, invoice],
    next_offset: null,
  });
  fireEvent.click(setup);
  await screen.findByRole("option", { name: "INV-B · Supplier · Plant" });
  fireEvent.change(screen.getByLabelText("Independent invoice"), {
    target: { value: invoice.key },
  });
  fireEvent.change(screen.getByLabelText("Expected invoice line"), {
    target: { value: "B-1" },
  });
  fireEvent.change(screen.getByLabelText("Expected quantity"), {
    target: { value: "2.0" },
  });
  fireEvent.change(screen.getByLabelText("Expected receipt IDs"), {
    target: { value: "B-R1, B-R2" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Run independent case" }));
  await screen.findByRole("region", { name: "Saved independent expectation" });
  const issued = vi.mocked(workflowsApi.command).mock.calls[0][1];
  expect(issued.operation).toBe("qualify_case");
  expect(issued.payload.invoice_revision).toBe(
    invoice.revision.logical_revision,
  );
  expect(issued.payload.values?.invoice).toBe("accepted-B");
  expect(issued.payload.expected_artifacts).toEqual([
    {
      resource_id: "invoice-reports",
      artifact_id: issued.payload.values?.output_id,
      format: "json",
      expected_json: JSON.stringify([expected]),
    },
  ]);
  fireEvent.click(
    screen.getByRole("button", { name: "Use this method next time" }),
  );
  const comparison = await screen.findByRole("region", {
    name: "Independent case comparison",
  });
  expect(within(comparison).getByText("Line B-2")).toBeVisible();
  expect(within(comparison).getByText("No expected line")).toBeVisible();
  expect(within(comparison).getByText("1.0 t · B-R3")).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Use this method next time" }),
  ).toBeDisabled();

  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: afterCorrection });
  // A fresh saved review after the corrected A trial must still have the same B expectation.
  view.unmount();
  await mount(afterCorrection);
  fireEvent.click(
    screen.getByRole("button", { name: "Rerun independent case" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenLastCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "qualify_case",
        target_digest: "corrected-digest",
        payload: {},
      }),
    ),
  );
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Use this method next time" }),
    ).toBeEnabled(),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Use this method next time" }),
  );
  expect(
    await screen.findByText(
      "Version 1 is available for future invoice requests.",
    ),
  ).toBeVisible();
});

it("requires a new review for changed future scope instead of saving beyond the trial", async () => {
  const completed: WorkflowProjection = {
    ...ready,
    revision: 7,
    phase: "save_review",
    trial_work_id: "trial-1",
    trial_work: {
      request: { command_id: "trial-1", outcome: "Prepare the report" },
      status: "completed",
      version: 9,
      wait: null,
      pending: null,
      messages: [],
      results: [],
    },
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: completed });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...completed, phase: "drafting", revision: 8 },
  });
  await mount(completed);
  fireEvent.change(
    screen.getByRole("textbox", { name: "Use this method when" }),
    { target: { value: "Alpen purchasing only." } },
  );
  expect(
    screen.getByRole("button", { name: "Use this method next time" }),
  ).toBeDisabled();
  fireEvent.click(
    screen.getByRole("button", { name: "Review this future scope" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "revise_method",
        payload: { message: "Alpen purchasing only." },
        target_digest: completed.review_digest,
      }),
    ),
  );
});

it("shares exact selected file revisions as a future-method example", async () => {
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...ready, revision: 3 },
  });
  availableReport();
  render(<WorkflowReview initial={ready} />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Use this example" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
    { target: { value: "Use this accepted stock report as the example." } },
  );
  fireEvent.click(
    await screen.findByRole("checkbox", {
      name: "accepted-example.csv · revision 3",
    }),
  );
  fireEvent.click(
    screen.getByRole("radio", { name: "Future cases in this scope" }),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "revise_method",
        payload: {
          message: "Use this accepted stock report as the example.",
          artifacts: [report],
        },
      }),
    ),
  );
});

it("does not offer execution under an unanswered decision, mismatched review or absent author role", async () => {
  const unresolved = { ...ready, question: "Which cutoff?", can_author: false };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: unresolved });
  await mount(unresolved);
  expect(screen.getByRole("button", { name: "Run this plan" })).toBeDisabled();
  expect(
    screen.getByRole("button", { name: "Change the approach" }),
  ).toBeDisabled();
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

it("continues an explicitly recorded conversation instruction only when the employee acts", async () => {
  const pending = { ...ready, pending_control: true };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: pending });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: {
      ...pending,
      revision: 3,
      pending_control: false,
      phase: "trial",
    },
  });
  await mount(pending);
  expect(workflowsApi.command).not.toHaveBeenCalled();
  expect(
    screen.queryByRole("button", { name: "Run this plan" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Change the approach" }),
  ).toBeDisabled();
  fireEvent.click(
    screen.getByRole("button", { name: "Continue recorded instruction" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "advance",
        expected_revision: pending.revision,
        target_digest: pending.review_digest,
        payload: {},
      }),
    ),
  );
});

it("lets a use-only employee find and clarify a saved method without enabling authoring", async () => {
  const useOnly: WorkflowProjection = {
    ...ready,
    phase: "drafting",
    draft: null,
    review: null,
    can_author: false,
    can_promote: false,
    can_continue: true,
    selection_only: true,
  };
  const clarify: WorkflowProjection = {
    ...useOnly,
    revision: 3,
    phase: "needs_input",
    question: "Which current source packet should I prepare?",
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: useOnly });
  vi.mocked(workflowsApi.command)
    .mockResolvedValueOnce({ workflow: clarify })
    .mockResolvedValueOnce({
      workflow: { ...clarify, revision: 4, phase: "drafting", question: null },
    });
  render(<WorkflowReview initial={useOnly} />);
  const find = await screen.findByRole("button", { name: "Find saved method" });
  expect(find).toBeEnabled();
  fireEvent.click(find);
  const answer = await screen.findByRole("textbox", { name: "Your answer" });
  fireEvent.change(answer, {
    target: { value: "Use the current repository snapshot." },
  });
  expect(
    screen.getByRole("button", { name: "Change the approach" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Answer question" }));
  await waitFor(() => expect(workflowsApi.command).toHaveBeenCalledTimes(2));
  expect(vi.mocked(workflowsApi.command).mock.calls[1][1]).toMatchObject({
    operation: "answer",
    expected_revision: 3,
    payload: { message: "Use the current repository snapshot." },
  });
});

it("recovers partially saved verification through the same explicit native advance", async () => {
  const partial = {
    ...ready,
    phase: "verification" as const,
    can_continue: true,
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: partial });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...partial, revision: 3, phase: "reusable" },
  });
  await mount(partial);
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Finish saving the method" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "advance",
        expected_revision: 2,
        payload: {},
      }),
    ),
  );
});

it("lets a use-only employee explicitly retry a restored selected method", async () => {
  const blocked: WorkflowProjection = {
    ...ready,
    phase: "blocked",
    draft: null,
    review: null,
    can_author: false,
    can_promote: false,
    can_continue: true,
    selection_only: true,
    method: {
      capability_id: "saved",
      capability_version: 1,
      binding_version: 2,
    },
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: blocked });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...blocked, revision: 3, phase: "trial" },
  });
  render(<WorkflowReview initial={blocked} actorId="employee-1" />);
  await screen.findByRole("heading", { name: "Use a saved company method" });
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Recover the recorded step" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({ operation: "advance", expected_revision: 2 }),
    ),
  );
  expect(
    screen.getByRole("button", { name: "Change the approach" }),
  ).toBeDisabled();
});

it.each([null, "completed", "cancelled"] as const)(
  "labels a teacher's reused method correctly with Work status %s",
  async (status) => {
    const reused: WorkflowProjection = {
      ...ready,
      phase: "trial",
      draft: null,
      review: null,
      method: {
        capability_id: "saved",
        capability_version: 1,
        binding_version: 1,
      },
      trial_work: status
        ? {
            request: { command_id: "reused-1", outcome: "Prepare the report" },
            status,
            version: 9,
            wait: null,
            pending: null,
            messages: [],
            results: [],
          }
        : null,
    };
    vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: reused });
    render(<WorkflowReview initial={reused} actorId="employee-1" />);
    await screen.findByText("Saved company method");
    expect(
      screen.queryByRole("button", { name: "Check the result" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      status ? `Work ${status}` : "Trying the reviewed method",
    );
    expect(workflowsApi.command).not.toHaveBeenCalled();
  },
);

it("records one correction then creates its revised review without another employee action", async () => {
  const revised = { ...ready, revision: 4 };
  vi.mocked(workflowsApi.command)
    .mockResolvedValueOnce({
      workflow: {
        ...ready,
        phase: "drafting",
        revision: 3,
        review: null,
        review_digest: null,
      },
    })
    .mockResolvedValueOnce({ workflow: revised });
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Change the approach" }));
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
    { target: { value: "Use accepted quantities." } },
  );
  fireEvent.click(
    screen.getByRole("radio", { name: "Future cases in this scope" }),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await waitFor(() => expect(workflowsApi.command).toHaveBeenCalledTimes(2));
  expect(vi.mocked(workflowsApi.command).mock.calls[0][1]).toMatchObject({
    operation: "revise_method",
    expected_revision: 2,
    target_digest: ready.review_digest,
  });
  expect(vi.mocked(workflowsApi.command).mock.calls[1][1]).toMatchObject({
    operation: "advance",
    expected_revision: 3,
    payload: {},
  });
  expect(vi.mocked(workflowsApi.command).mock.calls[1][1]).not.toHaveProperty(
    "target_digest",
  );
  expect(
    await screen.findByRole("button", { name: "Run this plan" }),
  ).toBeEnabled();
  expect(
    screen.queryByRole("button", { name: "Create plan" }),
  ).not.toBeInTheDocument();
  expect(screen.getByText("Your correction:")).toBeInTheDocument();
  expect(workflowsApi.command).not.toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({ operation: "approve_trial" }),
  );
});

it("retries only the unconfirmed proposal after its correction was already recorded", async () => {
  vi.mocked(workflowsApi.command)
    .mockResolvedValueOnce({
      workflow: {
        ...ready,
        phase: "drafting",
        revision: 3,
        review: null,
        review_digest: null,
      },
    })
    .mockRejectedValueOnce(new TypeError("Interrupted proposal response"))
    .mockResolvedValueOnce({ workflow: { ...ready, revision: 4 } });
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Change the approach" }));
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
    { target: { value: "Only flag past-due quantities." } },
  );
  fireEvent.click(screen.getByRole("radio", { name: "This case only" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Retry the same action" }),
  );
  await waitFor(() => expect(workflowsApi.command).toHaveBeenCalledTimes(3));
  const calls = vi.mocked(workflowsApi.command).mock.calls;
  expect(calls[1]).toEqual(calls[2]);
  expect(calls[0][1].operation).toBe("revise_case");
  expect(
    calls.filter(([, command]) => command.operation === "revise_case"),
  ).toHaveLength(1);
  expect(
    await screen.findByRole("button", { name: "Run this plan" }),
  ).toBeEnabled();
});

it("does not turn a selected-method case answer into automatic execution", async () => {
  const selected: WorkflowProjection = {
    ...ready,
    phase: "needs_input",
    question: "Which orders file?",
    draft: null,
    review: null,
    selection_only: true,
    method: { capability_id: "cap", capability_version: 1, binding_version: 1 },
    can_author: false,
    can_continue: true,
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: selected });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...selected, phase: "drafting", revision: 3, question: null },
  });
  render(<WorkflowReview initial={selected} actorId="employee-1" />);
  fireEvent.change(
    await screen.findByRole("textbox", { name: "Your answer" }),
    { target: { value: "Use the current orders file." } },
  );
  fireEvent.click(screen.getByRole("button", { name: "Answer question" }));
  await screen.findByRole("button", { name: "Find saved method" });
  expect(workflowsApi.command).toHaveBeenCalledTimes(1);
  expect(vi.mocked(workflowsApi.command).mock.calls[0][1].operation).toBe(
    "answer",
  );
});

it("loads authorized examples directly and previews the exact revision before attaching it", async () => {
  vi.mocked(workApi.context).mockResolvedValue({
    actor_object_id: "employee-1",
    provider_object_id: "alpen",
    workspace_ids: ["shared"],
  });
  vi.mocked(workApi.index).mockResolvedValue({
    index: {
      resource_id: "shared",
      artifacts: [report],
      next_offset: null,
      complete: true,
    },
  });
  vi.mocked(workApi.preview).mockResolvedValue({
    preview: {
      text: "Accepted stock: 4 kg",
      offset: 0,
      next_offset: null,
      preview_complete: true,
      processing_complete: true,
    },
  });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...ready, revision: 3 },
  });
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Use this example" }));
  const select = await screen.findByRole("checkbox", {
    name: "accepted-example.csv · revision 3",
  });
  expect(workApi.index).toHaveBeenCalledWith("shared", 0);
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Preview accepted-example.csv revision 3",
    }),
  );
  const preview = await screen.findByRole("region", {
    name: "Example preview",
  });
  expect(within(preview).getByText("Accepted stock: 4 kg")).toBeInTheDocument();
  expect(workApi.preview).toHaveBeenCalledWith(report);
  expect(
    within(preview).getByRole("button", { name: "Download original file" }),
  ).toHaveAttribute("title", "accepted-example.csv");
  expect(
    screen.getByRole("heading", { name: "accepted-example.csv · revision 3" }),
  ).toBeVisible();
  fireEvent.click(select);
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
    { target: { value: "Follow this accepted stock example." } },
  );
  fireEvent.click(
    screen.getByRole("radio", { name: "Future cases in this scope" }),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        payload: {
          message: "Follow this accepted stock example.",
          artifacts: [report],
        },
      }),
    ),
  );
});

it("clears example previews when the authenticated session changes during the read", async () => {
  let complete!: (value: Awaited<ReturnType<typeof workApi.preview>>) => void;
  vi.mocked(workApi.preview).mockReturnValue(
    new Promise((resolve) => {
      complete = resolve;
    }),
  );
  availableReport();
  render(<WorkflowReview initial={ready} actorId="employee-1" />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Use this example" }),
  );
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Preview accepted-example.csv revision 3",
    }),
  );
  session.version += 1;
  vi.mocked(workflowsApi.read).mockRejectedValue(
    new ApiError(403, "source_access_denied"),
  );
  await act(async () =>
    complete({
      preview: {
        text: "Private late example",
        offset: 0,
        next_offset: null,
        preview_complete: true,
        processing_complete: true,
      },
    }),
  );
  await screen.findByText(
    "This method is unavailable under your current access.",
  );
  expect(screen.queryByText("Private late example")).not.toBeInTheDocument();
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
});

it("puts completed work before its collapsed method and ends a one-off without saving it", async () => {
  const completed: WorkflowProjection = {
    ...ready,
    revision: 7,
    phase: "save_review",
    message: "Trial started. The saved work plan controls execution.",
    trial_work_id: "trial-1",
    trial_work: {
      request: { command_id: "trial-1", outcome: "Prepare the report" },
      status: "completed",
      version: 9,
      wait: null,
      pending: null,
      messages: [],
      results: [],
    },
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: completed });
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...completed, phase: "cancelled", revision: 8 },
  });
  await mount(completed);
  expect(screen.queryByText(/Trial started/)).not.toBeInTheDocument();
  const work = screen.getByRole("region", { name: "Work progress" });
  const method = screen.getByText("Reviewed approach");
  expect(
    work.compareDocumentPosition(method) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(method.closest("details")).not.toHaveAttribute("open");
  fireEvent.click(screen.getByRole("button", { name: "Keep this one-off" }));
  await screen.findByText("Work finished");
  expect(
    screen.getByRole("region", { name: "Work progress" }),
  ).toHaveTextContent("completed");
  expect(workflowsApi.command).toHaveBeenCalledWith(
    "workflow/1",
    expect.objectContaining({ operation: "cancel" }),
  );
  expect(workflowsApi.command).not.toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({ operation: "save_method" }),
  );
});

it("shows each declared action once in its concise review without changing the sealed review", async () => {
  const boundary = `${ready.draft!.limits.scope} Declared changes: ${ready.draft!.method.steps.map((step) => step.action).join("; ")}`;
  const native = { ...ready, review: { ...ready.review!, boundary } };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: native });
  const { container } = render(<WorkflowReview initial={native} />);
  await screen.findByRole("button", { name: "Run this plan" });
  const concise = container.querySelector(".workflow-approach")!;
  expect(concise).not.toHaveTextContent("Declared changes:");
  for (const action of ready.review!.actions)
    expect(within(concise as HTMLElement).getAllByText(action)).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Run this plan" }));
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({ target_digest: ready.review_digest }),
    ),
  );
  expect(native.review.boundary).toBe(boundary);
});

it("keeps the correction while recovering example reads and loading later native pages", async () => {
  const later = { ...report, artifact_id: "later-example.csv" };
  vi.mocked(workApi.context)
    .mockRejectedValueOnce(new TypeError("Index unavailable"))
    .mockResolvedValue({
      actor_object_id: "employee-1",
      provider_object_id: "alpen",
      workspace_ids: ["shared"],
    });
  vi.mocked(workApi.index)
    .mockResolvedValueOnce({
      index: {
        resource_id: "shared",
        artifacts: [report],
        next_offset: 100,
        complete: false,
      },
    })
    .mockResolvedValueOnce({
      index: {
        resource_id: "shared",
        artifacts: [later],
        next_offset: null,
        complete: true,
      },
    });
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Use this example" }));
  const input = screen.getByRole("textbox", {
    name: "What should Fyralis do differently?",
  });
  fireEvent.change(input, {
    target: { value: "Follow the accepted stock example." },
  });
  await screen.findByText(/Examples could not be loaded/);
  expect(
    screen.queryByText(/No files are available here yet/),
  ).not.toBeInTheDocument();
  expect(input).toHaveValue("Follow the accepted stock example.");
  fireEvent.click(screen.getByRole("button", { name: "Reload examples" }));
  await screen.findByRole("checkbox", {
    name: "accepted-example.csv · revision 3",
  });
  fireEvent.click(screen.getByRole("button", { name: "More examples" }));
  await screen.findByRole("checkbox", {
    name: "later-example.csv · revision 3",
  });
  expect(
    screen.getByRole("checkbox", { name: "accepted-example.csv · revision 3" }),
  ).toBeInTheDocument();
  expect(workApi.index).toHaveBeenNthCalledWith(2, "shared", 100);
  expect(input).toHaveValue("Follow the accepted stock example.");
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

it("keeps all detailed rules available in counted disclosures and places plan actions before the review", async () => {
  const expanded: WorkflowProjection = {
    ...ready,
    draft: {
      ...ready.draft!,
      method: {
        ...ready.draft!.method,
        rules: Array.from({ length: 14 }, (_, index) => ({
          ...ready.draft!.method.rules[0],
          key: `rule-${index}`,
          description: `Detailed exception rule ${index + 1}.`,
        })),
      },
      limits: {
        ...ready.draft!.limits,
        stop_conditions: [
          "Stop on source change.",
          "Stop on missing owner.",
          "Stop on failed checks.",
        ],
        escalations: ["Ask the reviewer about an unknown result."],
      },
    },
  };
  vi.mocked(workflowsApi.read).mockResolvedValue({ workflow: expanded });
  const { container } = render(<WorkflowReview initial={expanded} />);
  const run = await screen.findByRole("button", { name: "Run this plan" });
  const controls = screen.getByRole("group", { name: "Actions for this plan" });
  const concise = container.querySelector(".workflow-approach")!;
  expect(
    controls.compareDocumentPosition(concise) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  const rules = screen
    .getByText("Rules and exceptions (14)")
    .closest("details")!;
  const stops = screen
    .getByText("When to stop or escalate (4)")
    .closest("details")!;
  expect(rules).not.toHaveAttribute("open");
  expect(stops).not.toHaveAttribute("open");
  for (let index = 1; index <= 14; index++)
    expect(
      within(rules).getByText(`Detailed exception rule ${index}.`),
    ).not.toBeVisible();
  fireEvent.click(within(rules).getByText("Rules and exceptions (14)"));
  for (let index = 1; index <= 14; index++)
    expect(
      within(rules).getByText(`Detailed exception rule ${index}.`),
    ).toBeVisible();
  fireEvent.click(within(stops).getByText("When to stop or escalate (4)"));
  for (const value of [
    ...expanded.draft!.limits.stop_conditions,
    ...expanded.draft!.limits.escalations,
  ])
    expect(within(stops).getByText(value)).toBeVisible();
  expect(run).toBeEnabled();
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Change the approach" }));
  const correction = screen.getByRole("textbox", {
    name: "What should Fyralis do differently?",
  });
  expect(
    correction.compareDocumentPosition(concise) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
});

it("keeps the exact original download available when a text preview cannot be produced", async () => {
  availableReport();
  vi.mocked(workApi.preview).mockRejectedValue(
    new ApiError(422, "invalid_artifact_request"),
  );
  await mount();
  fireEvent.click(screen.getByRole("button", { name: "Use this example" }));
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Preview accepted-example.csv revision 3",
    }),
  );
  await screen.findByText(/This example could not be previewed/);
  expect(
    within(screen.getByRole("region", { name: "Example preview" })).getByRole(
      "button",
      { name: "Download original file" },
    ),
  ).toHaveAttribute("title", "accepted-example.csv");
  expect(
    screen.getByRole("heading", { name: "accepted-example.csv · revision 3" }),
  ).toBeVisible();
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

it("preserves a correction, its scope and exact examples across an intervening answer remount", async () => {
  availableReport();
  function Conversation() {
    const [visible, setVisible] = useState(true);
    return (
      <GoalDraftProvider>
        <button onClick={() => setVisible((value) => !value)}>
          Switch answer
        </button>
        {visible && (
          <WorkflowReview
            initial={ready}
            actorId="employee-1"
            conversationId="ask-original"
          />
        )}
      </GoalDraftProvider>
    );
  }
  render(<Conversation />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Use this example" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
    { target: { value: "Keep accepted quantities and the finance cutoff." } },
  );
  fireEvent.click(
    screen.getByRole("radio", { name: "Future cases in this scope" }),
  );
  fireEvent.click(
    await screen.findByRole("checkbox", {
      name: "accepted-example.csv · revision 3",
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Switch answer" }));
  // The current head moved while this answer was closed. The selected exact example
  // must not silently become revision 4 or disappear from the recovered form.
  vi.mocked(workApi.index).mockResolvedValue({
    index: {
      resource_id: "shared",
      artifacts: [{ ...report, logical_revision: 4, sha256: "b".repeat(64) }],
      next_offset: null,
      complete: true,
    },
  });
  fireEvent.click(screen.getByRole("button", { name: "Switch answer" }));
  expect(
    await screen.findByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
  ).toHaveValue("Keep accepted quantities and the finance cutoff.");
  expect(
    screen.getByRole("radio", { name: "Future cases in this scope" }),
  ).toBeChecked();
  expect(
    await screen.findByRole("checkbox", {
      name: "accepted-example.csv · revision 3",
    }),
  ).toBeChecked();
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...ready, revision: 3 },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        operation: "revise_method",
        payload: {
          message: "Keep accepted quantities and the finance cutoff.",
          artifacts: [report],
        },
      }),
    ),
  );
});

it("requires explicit review before applying recovered writing to a newer native method", async () => {
  function Conversation() {
    const [visible, setVisible] = useState(true);
    return (
      <GoalDraftProvider>
        <button onClick={() => setVisible((value) => !value)}>
          Switch answer
        </button>
        {visible && <WorkflowReview initial={ready} />}
      </GoalDraftProvider>
    );
  }
  render(<Conversation />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Change the approach" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What should Fyralis do differently?",
    }),
    { target: { value: "Keep this case's cutoff." } },
  );
  fireEvent.click(screen.getByRole("radio", { name: "This case only" }));
  fireEvent.click(screen.getByRole("button", { name: "Switch answer" }));
  vi.mocked(workflowsApi.read).mockResolvedValue({
    workflow: { ...ready, revision: 5 },
  });
  fireEvent.click(screen.getByRole("button", { name: "Switch answer" }));
  const review = await screen.findByRole("button", {
    name: "Use this version and keep my correction",
  });
  expect(
    screen.getByRole("button", { name: "Review the revised plan" }),
  ).toBeDisabled();
  expect(workflowsApi.command).not.toHaveBeenCalled();
  fireEvent.click(review);
  vi.mocked(workflowsApi.command).mockResolvedValue({
    workflow: { ...ready, revision: 6 },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Review the revised plan" }),
  );
  await waitFor(() =>
    expect(workflowsApi.command).toHaveBeenCalledWith(
      "workflow/1",
      expect.objectContaining({
        expected_revision: 5,
        operation: "revise_case",
        payload: { message: "Keep this case's cutoff." },
      }),
    ),
  );
});

it("reveals writing only for an explicit recovery request and leaves focus alone on journal refresh", async () => {
  const scroll = vi.fn();
  HTMLElement.prototype.scrollIntoView = scroll;
  const resumed = vi.fn();
  const view = (revision: number, resumeRequest?: number) => (
    <>
      <button>Other work</button>
      <WorkflowReview
        initial={{ ...ready, revision }}
        resumeRequest={resumeRequest}
        onResumeHandled={resumed}
      />
    </>
  );
  const { rerender } = render(view(2));
  fireEvent.click(
    await screen.findByRole("button", { name: "Change the approach" }),
  );
  const writing = screen.getByRole("textbox", {
    name: "What should Fyralis do differently?",
  });
  fireEvent.change(writing, { target: { value: "Keep the finance cutoff." } });
  screen.getByRole("button", { name: "Other work" }).focus();
  rerender(view(2, 1));
  await waitFor(() => expect(writing).toHaveFocus());
  expect(scroll.mock.contexts.at(-1)).toBe(writing);
  expect(resumed).toHaveBeenCalledWith(1);
  const other = screen.getByRole("button", { name: "Other work" });
  other.focus();
  vi.mocked(workflowsApi.read).mockResolvedValue({
    workflow: { ...ready, revision: 3 },
  });
  rerender(view(3, 1));
  await screen.findByRole("button", {
    name: "Use this version and keep my correction",
  });
  expect(other).toHaveFocus();
  expect(resumed).toHaveBeenCalledTimes(1);
  expect(scroll).toHaveBeenCalledTimes(1);
  expect(workflowsApi.command).not.toHaveBeenCalled();
});

import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { workflowsApi, type WorkflowProjection } from "../api/workflows";
import type { ArtifactRef } from "../api/work";
import { WorkflowReview } from "./WorkflowReview";

const session = vi.hoisted(() => ({ version: 0 }));
vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  currentSessionVersion: () => session.version,
}));
vi.mock("../api/workflows", () => ({
  workflowsApi: { read: vi.fn(), command: vi.fn() },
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
});

async function mount(initial = ready) {
  render(<WorkflowReview initial={initial} actorId="employee-1" />);
  await screen.findByRole("heading", { name: "Supplier exceptions" });
}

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
  fireEvent.click(screen.getByRole("button", { name: "Read source 1 ↗" }));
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
  render(<WorkflowReview initial={ready} artifacts={[report]} />);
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
    screen.getByRole("checkbox", { name: "accepted-example.csv · revision 3" }),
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

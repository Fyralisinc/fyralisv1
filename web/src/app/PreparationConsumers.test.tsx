import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { api, request } from "../api/client";
import { workApi } from "../api/work";
import { workflowsApi, type WorkflowProjection } from "../api/workflows";
import type { GoalNextRun, WorkFrame } from "../model";
import { GoalWorkLaunch } from "./GoalWorkLaunch";
import { GoalDraftProvider } from "./GoalDrafts";
import type { PreparationFeedback } from "./PreparationFields";
import { useSession } from "./useProductData";
import { WorkflowReview } from "./WorkflowReview";

vi.mock("../api/client", async (original) => ({
  ...(await original<typeof import("../api/client")>()),
  api: { readWork: vi.fn() },
  request: vi.fn(),
}));
vi.mock("../api/work", () => ({
  workApi: { list: vi.fn(), context: vi.fn() },
}));
vi.mock("../api/workflows", () => ({
  workflowsApi: { read: vi.fn(), command: vi.fn() },
}));
vi.mock("./useProductData", () => ({ useSession: vi.fn() }));
vi.mock("./WorkReceipt", () => ({
  WorkReceipt: ({ initial }: { initial: WorkFrame }) => (
    <p>Issued Work: {initial.request.command_id}</p>
  ),
}));

const feedback: PreparationFeedback = {
  status: "needs_clarification",
  message: "Choose a current source and bounded sample.",
  slot: "source_scope",
  alternatives: ["Original orders"],
  inputs: {
    slots: [
      {
        key: "source_scope",
        description: "Original company records to inspect.",
        type: "reference",
        reference_kind: "resource",
        required: true,
      },
      {
        key: "sample_limit",
        description: "Number of source records to inspect.",
        type: "integer",
        required: true,
        minimum: "1",
        maximum: "5",
      },
    ],
    values: {},
    locked_values: {},
    unknown_keys: [],
  },
};
const action = {
  type: "action" as const,
  statement: "Inspect current orders",
  intended_effect: "Current reviewed source records",
  rationale: "Use the recorded source",
  execution: {
    capability_id: "method-1",
    capability_version: 1,
    binding_version: 1,
  },
};
const next: GoalNextRun = {
  goal_id: "goal-1",
  goal_version_id: "goal-v1",
  gap_assessment_id: "gap-1",
  run_id: "next-1",
  status: "completed",
  freshness: "current",
  proposal_digest: "proposal-1",
  replayed: false,
  answer: {
    goal_next: {
      status: "ready",
      recommendation: action,
    },
  },
};
const issued: WorkFrame = {
  request: {
    command_id: "issued-current-work",
    outcome: "Inspect current orders",
  },
  status: "queued",
  version: 1,
  pending: null,
  wait: null,
  messages: [],
  results: [],
};

beforeEach(() => {
  vi.resetAllMocks();
  sessionStorage.clear();
  vi.mocked(useSession).mockReturnValue({
    data: {
      authenticated: true,
      actor_object_id: "actor-1",
      operations: { work: true },
    },
    isError: false,
  } as ReturnType<typeof useSession>);
  vi.mocked(workApi.list).mockResolvedValue({ items: [], next_cursor: null });
});

function correctVisibleFields() {
  const scope = screen.getByRole("textbox", { name: "source scope" });
  expect(scope).toHaveAccessibleDescription(
    /Original company records to inspect/,
  );
  expect(scope).toHaveAccessibleDescription(/current resource name or ID/);
  fireEvent.change(scope, { target: { value: "Original orders" } });
  const sample = screen.getByRole("spinbutton", { name: "sample limit" });
  expect(sample).toHaveAccessibleDescription(/Maximum: 5/);
  fireEvent.change(sample, { target: { value: "6" } });
  fireEvent.submit(scope.closest("form")!);
  expect(screen.getByRole("alert")).toHaveTextContent("Use at most 5");
  expect(scope).toHaveValue("Original orders");
  fireEvent.change(sample, { target: { value: "3" } });
  fireEvent.submit(scope.closest("form")!);
}

it("Goal launch displays native meaning and corrects literal values before issued Work", async () => {
  vi.mocked(request)
    .mockResolvedValueOnce({ preparation: feedback })
    .mockResolvedValueOnce({ work: issued });
  render(<GoalWorkLaunch next={next} />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Start this work" }),
  );
  await screen.findByRole("textbox", { name: "source scope" });
  correctVisibleFields();
  fireEvent.click(await screen.findByText("Details and controls"));
  expect(
    await screen.findByText("Issued Work: issued-current-work"),
  ).toBeVisible();
  expect(request).toHaveBeenCalledTimes(2);
  const corrected = JSON.parse(
    String(vi.mocked(request).mock.calls[1][1]?.body),
  );
  expect(corrected.values).toEqual({
    source_scope: "Original orders",
    sample_limit: 3,
  });
  expect(corrected.proposal_digest).toBe(next.proposal_digest);
  expect(api.readWork).not.toHaveBeenCalled();
});

it("use-only workflow correction retains declared field meaning and sends case values explicitly", async () => {
  const initial: WorkflowProjection = {
    format_version: 1,
    authoring_id: "workflow-inputs",
    revision: 1,
    phase: "needs_input",
    instruction: "Inspect the current source",
    feedback: [],
    values: {},
    sources: [],
    can_author: false,
    can_continue: true,
    can_promote: false,
    selection_only: true,
    preparation_feedback: feedback,
  };
  let current = initial;
  vi.mocked(workflowsApi.read).mockImplementation(async () => ({
    workflow: current,
  }));
  vi.mocked(workflowsApi.command).mockImplementation(async () => {
    current = {
      ...initial,
      revision: 2,
      phase: "trial",
      preparation_feedback: null,
      trial_work: issued,
    };
    return { workflow: current };
  });
  render(
    <GoalDraftProvider>
      <WorkflowReview initial={initial} actorId="actor-1" />
    </GoalDraftProvider>,
  );
  await screen.findByRole("textbox", { name: "source scope" });
  correctVisibleFields();
  await waitFor(() => expect(workflowsApi.command).toHaveBeenCalledTimes(1));
  expect(workflowsApi.command).toHaveBeenCalledWith(
    "workflow-inputs",
    expect.objectContaining({
      operation: "answer",
      payload: {
        message: "Use the supplied case inputs.",
        values: { source_scope: "Original orders", sample_limit: 3 },
      },
    }),
  );
  expect(
    await screen.findByText("Issued Work: issued-current-work"),
  ).toBeVisible();
  expect(current.can_author).toBe(false);
});

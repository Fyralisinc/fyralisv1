import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import type { WorkFrame } from "../model";
import { WorkReceipt } from "./WorkReceipt";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  api: { readWork: vi.fn(), controlWork: vi.fn() },
}));
const waiting: WorkFrame = {
  request: {
    command_id: "review/123",
    outcome: "Prepare the current audit review",
  },
  status: "waiting",
  version: 7,
  wait: {
    key: "reviewer",
    question: "Who is the reviewer?",
    reason: "human_decision",
  },
  pending: null,
  messages: [],
  results: [],
};
beforeEach(() => vi.resetAllMocks());
it("reopens the committed clarification while the next question is waiting", async () => {
  const next: WorkFrame = {
    ...waiting,
    version: 11,
    wait: { ...waiting.wait!, key: "date", question: "When is the review?" },
  };
  vi.mocked(api.readWork).mockResolvedValue({
    work: next,
    last_reply: { message: "Mira is the reviewer.", committed_version: 8 },
  });
  render(<WorkReceipt initial={next} />);
  fireEvent.click(await screen.findByText("Your last reply"));
  expect(screen.getByText("Mira is the reviewer.")).toBeVisible();
  expect(screen.getByText("When is the review?")).toBeVisible();
});

it("keeps a named company approval out of requester reply controls", async () => {
  const native = {
    ...waiting,
    wait: {
      ...waiting.wait!,
      native_decision_id: "work-decision:exact-action",
    },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: native });
  render(<WorkReceipt initial={native} />);
  await screen.findByText(
    "This action is waiting for the authorized approver in Decisions.",
  );
  expect(
    screen.queryByRole("button", { name: "Send reply" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Approve this change" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
});
it("replies to the exact native wait and renders the confirmed work receipt", async () => {
  vi.mocked(api.readWork).mockResolvedValue({ work: waiting });
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "work",
    work: { ...waiting, status: "completed", wait: null, version: 8 },
  });
  render(<WorkReceipt initial={waiting} />);
  await waitFor(() => expect(api.readWork).toHaveBeenCalledWith("review/123"));
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "The named auditor" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
  await screen.findByText("completed");
  expect(api.controlWork).toHaveBeenCalledWith(
    "review/123",
    expect.objectContaining({
      expected_version: 7,
      kind: "reply",
      wait_key: "reviewer",
      message: "The named auditor",
    }),
  );
});
it("shows current completed text as the work result and keeps invalidated text historical", async () => {
  const completed: WorkFrame = {
    ...waiting,
    status: "completed",
    wait: null,
    version: 8,
    invalidated_commands: ["older"],
    results: ["older", "current"].map((command_id) => ({
      command_id,
      tool: { tool_id: "artifact.write", version: 1 },
      status: "completed",
      feedback: null,
      data_json: JSON.stringify({
        text:
          command_id === "current"
            ? "The current review is ready."
            : "Superseded review.",
      }),
    })),
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: completed });
  render(<WorkReceipt initial={completed} />);
  await waitFor(() =>
    expect(
      screen.getByRole("region", { name: "Work result" }),
    ).toHaveTextContent("The current review is ready."),
  );
  expect(
    screen.getByRole("region", { name: "Work result" }),
  ).not.toHaveTextContent("Superseded review.");
  fireEvent.click(screen.getByText("Activity and source receipts (2)"));
  expect(screen.getByText(/Historical result/)).toBeVisible();
});
it("promotes admitted completion output without presenting source reads or intermediate work as the result", async () => {
  const completed: WorkFrame = {
    ...waiting,
    status: "completed",
    wait: null,
    version: 8,
    completion_commands: ["source", "final"],
    results: ["source", "intermediate", "final"].map((command_id) => ({
      command_id,
      tool: { tool_id: "fixture.operation", version: 1 },
      status: "completed",
      feedback: null,
      resources:
        command_id === "source"
          ? [{ resource_id: "files", role: "input" }]
          : [],
      data_json: JSON.stringify({ text: command_id + " text" }),
    })),
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: completed });
  render(<WorkReceipt initial={completed} />);
  const result = screen.getByRole("region", { name: "Work result" });
  expect(result).toHaveTextContent("final text");
  expect(result).not.toHaveTextContent("source text");
  expect(result).not.toHaveTextContent("intermediate text");
  fireEvent.click(screen.getByText("Activity and source receipts (3)"));
  expect(screen.getAllByText("View confirmed result")).toHaveLength(3);
});
it("keeps uncertain effects visible after cancellation", async () => {
  const uncertain: WorkFrame = {
    ...waiting,
    status: "needs_attention",
    wait: null,
    pending: {},
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: uncertain });
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "work",
    work: { ...uncertain, status: "cancelled", version: 8 },
  });
  render(<WorkReceipt initial={uncertain} />);
  fireEvent.click(screen.getByRole("button", { name: "Stop work" }));
  await screen.findByText("cancelled");
  expect(
    screen.getByText(/Cancellation does not undo effects/),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Check the recorded operation" }),
  ).toBeInTheDocument();
});

it("waits for provider evidence while keeping steering available", async () => {
  const external: WorkFrame = {
    ...waiting,
    wait: {
      key: "provider-report",
      question: "Waiting for the Slack reviewer's report",
      reason: "external_event",
    },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: external });
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "work",
    work: { ...external, status: "queued", wait: null, version: 8 },
  });
  render(<WorkReceipt initial={external} />);
  await waitFor(() => expect(api.readWork).toHaveBeenCalledWith("review/123"));
  expect(
    screen.queryByRole("button", { name: "Send reply" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByText("Waiting for the Slack reviewer's report"),
  ).toBeInTheDocument();
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Use the existing review thread" },
  });
  fireEvent.click(screen.getByText("Change the approach", { exact: true }));
  fireEvent.click(screen.getByRole("button", { name: "Update direction" }));
  await waitFor(() =>
    expect(api.controlWork).toHaveBeenCalledWith(
      "review/123",
      expect.objectContaining({
        kind: "steer",
        expected_version: 7,
        wait_key: null,
        message: "Use the existing review thread",
      }),
    ),
  );
});

it("renders the confirmed artifact and reconciles stopped work without resuming", async () => {
  const stopped: WorkFrame = {
    ...waiting,
    status: "cancelled",
    wait: waiting.wait,
    pending: {},
    results: [
      {
        command_id: "packet",
        tool: { tool_id: "artifact.write", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({
          path: "review-packet.json",
          text: "Current revision R3; acceptance pending",
        }),
      },
    ],
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: stopped });
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "work",
    work: { ...stopped, pending: null, version: 8 },
  });
  render(<WorkReceipt initial={stopped} />);
  expect(
    screen.getByText("Current revision R3; acceptance pending"),
  ).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("cancelled");
  expect(screen.queryByText(waiting.wait!.question)).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Check the recorded operation" }),
  );
  await waitFor(() =>
    expect(api.controlWork).toHaveBeenCalledWith(
      "review/123",
      expect.objectContaining({ kind: "reconcile", expected_version: 7 }),
    ),
  );
  expect(
    screen.queryByRole("button", { name: "Resume with remaining allowance" }),
  ).not.toBeInTheDocument();
});

it("keeps stopped reconciliation feedback visible and permits explicit recovery of the same command", async () => {
  const stopped: WorkFrame = {
    ...waiting,
    status: "cancelled",
    wait: null,
    pending: {},
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: stopped });
  vi.mocked(api.controlWork)
    .mockRejectedValueOnce(new Error("Temporary read failure"))
    .mockResolvedValueOnce({
      kind: "work",
      work: { ...stopped, pending: null, version: 8 },
    });
  render(<WorkReceipt initial={stopped} />);
  fireEvent.click(
    screen.getByRole("button", { name: "Check the recorded operation" }),
  );
  expect(
    await screen.findByText(/The change could not be confirmed/),
  ).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Check the recorded operation" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Retry reading work" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Recover previous change" }),
    ).toBeEnabled(),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Recover previous change" }),
  );
  await waitFor(() =>
    expect(
      screen.queryByRole("button", { name: "Check the recorded operation" }),
    ).not.toBeInTheDocument(),
  );
  expect(api.controlWork).toHaveBeenNthCalledWith(
    2,
    "review/123",
    expect.objectContaining({ kind: "reconcile", expected_version: 7 }),
  );
  expect(screen.getByRole("status")).toHaveTextContent("cancelled");
  expect(
    screen.queryByRole("button", { name: "Resume with remaining allowance" }),
  ).not.toBeInTheDocument();
});

const savedPlan = {
  version: 1,
  reason: "Obtain current execution evidence and ask the reviewer",
  steps: [
    {
      key: "evidence",
      action: "Check the R3 execution report",
      depends_on: [],
    },
    {
      key: "review",
      action: "Obtain reviewer disposition",
      depends_on: ["evidence"],
    },
  ],
  completion_keys: ["actual-review"],
  unknowns: ["Whether the reviewer accepts the packet"],
};

it("hides cached work after source permission denial and restores it only through a read retry", async () => {
  const cached: WorkFrame = {
    ...waiting,
    plan_history: [savedPlan],
    messages: ["Private reviewer context"],
    results: [
      {
        command_id: "private-result",
        tool: { tool_id: "alpen.review.source.read", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({ text: "Private packet content" }),
      },
    ],
  };
  let denyRead!: (error: Error) => void;
  vi.mocked(api.readWork).mockReturnValueOnce(
    new Promise((_resolve, reject) => {
      denyRead = reject;
    }),
  );
  render(<WorkReceipt initial={cached} />);
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Keep my unfinished direction" },
  });
  await act(async () => {
    denyRead(new ApiError(403, "work_denied"));
  });
  expect(screen.getByRole("alert")).toHaveTextContent(
    "unavailable under your current access",
  );
  expect(screen.queryByText(cached.request.outcome)).not.toBeInTheDocument();
  expect(
    screen.queryByText("Private reviewer context"),
  ).not.toBeInTheDocument();
  expect(screen.queryByText("Private packet content")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("region", { name: "Saved work plan" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Stop work" }),
  ).not.toBeInTheDocument();
  vi.mocked(api.readWork).mockResolvedValue({
    work: { ...cached, version: 8 },
  });
  fireEvent.click(screen.getByRole("button", { name: "Retry reading work" }));
  await screen.findByText(cached.request.outcome);
  expect(screen.getByRole("textbox")).toHaveValue(
    "Keep my unfinished direction",
  );
  expect(api.readWork).toHaveBeenLastCalledWith("review/123");
  expect(api.controlWork).not.toHaveBeenCalled();
});

it("keeps offline progress clearly stale and a read retry preserves the draft", async () => {
  vi.mocked(api.readWork).mockRejectedValueOnce(new TypeError("offline"));
  render(<WorkReceipt initial={waiting} />);
  await screen.findByText(
    "Showing last known progress. Refresh it before changing work.",
  );
  expect(screen.getByText(waiting.request.outcome)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Send reply" })).toBeDisabled();
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Unfinished reply" },
  });
  vi.mocked(api.readWork).mockResolvedValue({ work: waiting });
  fireEvent.click(screen.getByRole("button", { name: "Retry reading work" }));
  await waitFor(() =>
    expect(
      screen.queryByText(/Showing last known progress/),
    ).not.toBeInTheDocument(),
  );
  expect(screen.getByRole("textbox")).toHaveValue("Unfinished reply");
  expect(screen.getByRole("button", { name: "Send reply" })).toBeEnabled();
  expect(api.controlWork).not.toHaveBeenCalled();
});

it("continues bounded polling after a transient read failure", async () => {
  vi.useFakeTimers();
  vi.mocked(api.readWork)
    .mockRejectedValueOnce(new TypeError("offline"))
    .mockResolvedValue({ work: waiting });
  const { unmount } = render(<WorkReceipt initial={waiting} />);
  try {
    await act(async () => {
      await Promise.resolve();
    });
    expect(api.readWork).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/Showing last known progress/)).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });
    expect(api.readWork).toHaveBeenCalledTimes(2);
    expect(
      screen.queryByText(/Showing last known progress/),
    ).not.toBeInTheDocument();
    expect(api.controlWork).not.toHaveBeenCalled();
  } finally {
    unmount();
    vi.useRealTimers();
  }
});

it("keeps a newer same-work control receipt when an older read or Ask snapshot arrives", async () => {
  const steered: WorkFrame = {
    ...waiting,
    version: 8,
    messages: ["Direction recorded at version 8"],
  };
  const completed: WorkFrame = {
    ...steered,
    version: 9,
    status: "completed",
    wait: null,
  };
  let finishOldRead!: (value: { work: WorkFrame }) => void;
  vi.mocked(api.readWork)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        finishOldRead = resolve;
      }),
    )
    .mockResolvedValue({ work: completed });
  vi.mocked(api.controlWork)
    .mockResolvedValueOnce({ kind: "work", work: steered })
    .mockResolvedValueOnce({ kind: "work", work: completed });
  const { rerender } = render(<WorkReceipt initial={waiting} />);
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Keep the exact current reviewer" },
  });
  fireEvent.click(screen.getByText("Change the approach", { exact: true }));
  fireEvent.click(screen.getByRole("button", { name: "Update direction" }));
  await screen.findByText("Direction recorded at version 8");
  await act(async () => {
    finishOldRead({
      work: { ...waiting, messages: ["Outdated version 7 progress"] },
    });
  });
  rerender(<WorkReceipt initial={{ ...waiting }} />);
  expect(
    screen.getByText("Direction recorded at version 8"),
  ).toBeInTheDocument();
  expect(
    screen.queryByText("Outdated version 7 progress"),
  ).not.toBeInTheDocument();
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "The named auditor" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
  await screen.findByText("completed");
  expect(api.controlWork).toHaveBeenLastCalledWith(
    "review/123",
    expect.objectContaining({
      expected_version: 8,
      kind: "reply",
      wait_key: "reviewer",
      message: "The named auditor",
    }),
  );
});

it("corrects a version conflict through a read retry before explicitly resubmitting the control", async () => {
  const onWork = vi.fn();
  const paused: WorkFrame = {
    ...waiting,
    status: "needs_attention",
    wait: null,
  };
  const refreshed: WorkFrame = { ...paused, version: 8 };
  const resumed: WorkFrame = { ...refreshed, version: 9, status: "queued" };
  vi.mocked(api.readWork)
    .mockResolvedValueOnce({ work: paused })
    .mockResolvedValueOnce({ work: refreshed })
    .mockResolvedValue({ work: resumed });
  vi.mocked(api.controlWork)
    .mockRejectedValueOnce(new ApiError(409, "work_version_conflict"))
    .mockResolvedValueOnce({ kind: "work", work: resumed });
  render(<WorkReceipt initial={paused} onWork={onWork} />);
  await waitFor(() => expect(api.readWork).toHaveBeenCalledTimes(1));
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Use the remaining original allowance" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Resume with remaining allowance" }),
  );
  await screen.findByText(/The change could not be confirmed/);
  expect(onWork).not.toHaveBeenCalled();
  expect(
    screen.getByRole("button", { name: "Resume with remaining allowance" }),
  ).toBeDisabled();
  expect(screen.getByRole("textbox")).toHaveValue(
    "Use the remaining original allowance",
  );
  fireEvent.click(screen.getByRole("button", { name: "Retry reading work" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Resume with remaining allowance" }),
    ).toBeEnabled(),
  );
  expect(api.controlWork).toHaveBeenCalledTimes(1);
  expect(
    screen.queryByText(/The change could not be confirmed/),
  ).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Resume with remaining allowance" }),
  );
  await screen.findByText("queued");
  expect(onWork).toHaveBeenCalledExactlyOnceWith(resumed);
  expect(api.controlWork).toHaveBeenLastCalledWith(
    "review/123",
    expect.objectContaining({
      expected_version: 8,
      kind: "resume",
      message: "Use the remaining original allowance",
    }),
  );
});

it("hides cached work on control permission denial and restores the draft through an authorized read", async () => {
  const paused: WorkFrame = {
    ...waiting,
    status: "needs_attention",
    wait: null,
    messages: ["Private saved work context"],
  };
  vi.mocked(api.readWork)
    .mockResolvedValueOnce({ work: paused })
    .mockResolvedValue({ work: { ...paused, version: 8 } });
  vi.mocked(api.controlWork).mockRejectedValueOnce(
    new ApiError(403, "work_denied"),
  );
  render(<WorkReceipt initial={paused} />);
  await waitFor(() => expect(api.readWork).toHaveBeenCalledTimes(1));
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Preserve this unfinished direction" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Resume with remaining allowance" }),
  );
  await screen.findByText(
    "Work details are unavailable under your current access.",
  );
  expect(screen.queryByText(paused.request.outcome)).not.toBeInTheDocument();
  expect(
    screen.queryByText("Private saved work context"),
  ).not.toBeInTheDocument();
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Resume with remaining allowance" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Retry reading work" }));
  await screen.findByText(paused.request.outcome);
  expect(screen.getByRole("textbox")).toHaveValue(
    "Preserve this unfinished direction",
  );
  expect(api.controlWork).toHaveBeenCalledTimes(1);
});

it("shows the saved plan and distinguishes packet readiness from reviewer acceptance", async () => {
  const readyForReview: WorkFrame = {
    ...waiting,
    wait: {
      key: "actual-review",
      reason: "external_event",
      question: "Waiting for the reviewer's disposition",
    },
    plan_history: [savedPlan],
    active_step_key: "review",
    plan_needs_revision: false,
    invalidated_commands: [],
    outcome: {
      condition: "needs_work",
      reasons: ["Obtain acceptance for the current packet"],
      repair_findings: ["F-77"],
      observations: [
        {
          finding_id: "F-77",
          observed_at: "2026-10-24T10:00:00Z",
          complete: true,
          fix_revision: "R3",
          executed_revision: "R3",
          readiness_status: "satisfied",
          acceptance_status: "unknown",
        },
      ],
    },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: readyForReview });
  render(<WorkReceipt initial={readyForReview} />);
  fireEvent.click(screen.getByText("Plan and open questions", { exact: true }));
  expect(
    screen.getByRole("region", { name: "Saved work plan" }),
  ).toHaveTextContent("Plan 1");
  expect(
    screen.getByText("Current step: Obtain reviewer disposition"),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Recorded packet readiness: Satisfied"),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Recorded reviewer acceptance: Unknown"),
  ).toBeInTheDocument();
  expect(screen.getByText("Assessed outcome: needs work")).toBeInTheDocument();
  expect(screen.getByText(savedPlan.unknowns[0])).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Send reply" }),
  ).not.toBeInTheDocument();
  await waitFor(() => expect(api.readWork).toHaveBeenCalledWith("review/123"));
});

it("marks invalidated R3 evidence historical while R4 needs a revised plan", async () => {
  const revised: WorkFrame = {
    ...waiting,
    status: "queued",
    wait: null,
    plan_history: [savedPlan],
    active_step_key: "review",
    plan_needs_revision: true,
    invalidated_commands: ["verified-r3"],
    outcome: {
      condition: "needs_work",
      reasons: ["Repair the execution evidence for R4"],
      repair_findings: ["F-77"],
      observations: [
        {
          finding_id: "F-77",
          observed_at: "2026-10-24T10:10:00Z",
          complete: true,
          fix_revision: "R4",
          executed_revision: "R3",
          accepted_revision: "R3",
          readiness_status: "unsatisfied",
          acceptance_status: "unsatisfied",
        },
      ],
    },
    results: [
      {
        command_id: "verified-r3",
        tool: { tool_id: "alpen.review.verify", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({ text: "R3 acceptance was confirmed" }),
      },
    ],
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: revised });
  const { rerender } = render(<WorkReceipt initial={revised} />);
  expect(
    screen.getByText("The plan needs revision before work continues."),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Last selected step: Obtain reviewer disposition"),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Fix revision: R4; executed revision: R3"),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Recorded reviewer acceptance: Not satisfied"),
  ).toBeInTheDocument();
  const historical = screen.getByText(/Historical result/).closest("li");
  expect(historical).not.toBeNull();
  expect(
    within(historical!).getByText("R3 acceptance was confirmed"),
  ).toBeInTheDocument();
  const repaired: WorkFrame = {
    ...revised,
    status: "waiting",
    version: revised.version + 1,
    wait: {
      key: "maintained:8",
      reason: "external_event",
      question: "Maintaining the accepted R4 packet until the mandate ends.",
    },
    plan_history: [
      savedPlan,
      { ...savedPlan, version: 2, reason: "Repair and verify the R4 packet" },
    ],
    plan_needs_revision: false,
    outcome: {
      condition: "ready",
      reasons: [],
      repair_findings: [],
      observations: [
        {
          finding_id: "F-77",
          observed_at: "2026-10-24T10:20:00Z",
          complete: true,
          fix_revision: "R4",
          executed_revision: "R4",
          accepted_revision: "R4",
          readiness_status: "satisfied",
          acceptance_status: "satisfied",
        },
      ],
    },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: repaired });
  rerender(<WorkReceipt initial={repaired} />);
  await screen.findByText("Plan 2");
  expect(
    screen.getByText("Recorded accepted revision: R4"),
  ).toBeInTheDocument();
  expect(
    screen.queryByText("The plan needs revision before work continues."),
  ).not.toBeInTheDocument();
  expect(screen.getByText(/Historical result/)).toBeInTheDocument();
});

it("keeps missing or incomplete verification unknown instead of inferring it from revisions", async () => {
  const incomplete: WorkFrame = {
    ...waiting,
    outcome: {
      condition: "unknown",
      reasons: ["Acquire current complete observations for F-77"],
      repair_findings: ["F-77"],
      observations: [
        {
          finding_id: "F-77",
          observed_at: "2026-10-24T10:00:00Z",
          complete: false,
          fix_revision: "R3",
          executed_revision: "R3",
          readiness_status: "satisfied",
          acceptance_status: "satisfied",
        },
      ],
    },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: incomplete });
  const { rerender } = render(<WorkReceipt initial={incomplete} />);
  expect(screen.getByText("Assessed outcome: unknown")).toBeInTheDocument();
  expect(
    screen.getByText("Recorded packet readiness: Unknown"),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Recorded reviewer acceptance: Unknown"),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Source coverage is incomplete."),
  ).toBeInTheDocument();
  const unverified: WorkFrame = {
    ...incomplete,
    outcome: {
      ...incomplete.outcome!,
      observations: [
        {
          ...incomplete.outcome!.observations[0],
          complete: true,
          readiness_status: null,
          acceptance_status: null,
        },
      ],
    },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: unverified });
  rerender(<WorkReceipt initial={unverified} />);
  await waitFor(() =>
    expect(
      screen.queryByText("Source coverage is incomplete."),
    ).not.toBeInTheDocument(),
  );
  expect(
    screen.getByText("Recorded packet readiness: Unknown"),
  ).toBeInTheDocument();
  expect(
    screen.getByText("Recorded reviewer acceptance: Unknown"),
  ).toBeInTheDocument();
});

it("leads with the current created file and verification while keeping history expandable", async () => {
  const packet = {
    resource_id: "files",
    artifact_id: "opaque-case:release-packet",
    logical_revision: 2,
    sha256: "a".repeat(64),
    media_type: "application/json",
    byte_count: 20,
  };
  const completed: WorkFrame = {
    ...waiting,
    request: {
      ...waiting.request,
      checks: [
        {
          key: "ready",
          description: "Verify current release evidence",
          tool: { tool_id: "fixture.release.verify", version: 1 },
          pointer: "/ready",
          equals_json: "true",
        },
      ],
    },
    status: "completed",
    wait: null,
    plan_history: [savedPlan],
    invalidated_commands: ["old-packet"],
    messages: [
      "Source revisions changed. Refresh affected inputs before continuing.",
    ],
    results: [
      {
        command_id: "old-packet",
        tool: { tool_id: "repository.packet", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({
          artifacts: [{ ...packet, logical_revision: 1 }],
        }),
        resources: [{ resource_id: "files", role: "destination" }],
      },
      {
        command_id: "packet",
        tool: { tool_id: "repository.packet", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({ artifacts: [packet] }),
        resources: [{ resource_id: "files", role: "destination" }],
      },
      {
        command_id: "check",
        tool: { tool_id: "fixture.release.verify", version: 1 },
        status: "completed",
        feedback: null,
        data_json:
          '{"ready":true,"current_revision":"R3","reviewer":"Ana","findings":[]}',
      },
    ],
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: completed });
  render(<WorkReceipt initial={completed} />);
  const result = screen.getByRole("region", { name: "Work result" });
  expect(
    within(result).getByRole("button", { name: "Download release packet" }),
  ).toBeVisible();
  expect(
    within(result).getByRole("button", { name: "Download release packet" }),
  ).toHaveAttribute("title", "opaque-case:release-packet");
  expect(within(result).getByText("Revision 2", { exact: true })).toBeVisible();
  expect(within(result).getByText("Recorded checks passed")).toBeVisible();
  expect(within(result).getByText("Revision R3 · Reviewer: Ana")).toBeVisible();
  expect(screen.getByText(/Source revisions changed/)).not.toBeVisible();
  expect(
    screen.getByText("Plan and open questions").closest("details"),
  ).not.toHaveAttribute("open");
  fireEvent.click(screen.getByText("Activity and source receipts (3)"));
  expect(screen.getByText(/Source revisions changed/)).toBeVisible();
  expect(screen.getByText(/Historical result/)).toBeVisible();
});

it("shows a committed acknowledgement while withdrawing inaccessible work details", async () => {
  vi.mocked(api.readWork).mockResolvedValue({ work: waiting });
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "acknowledgement",
    work_id: waiting.request.command_id,
    command_id: "stop",
    operation: "cancel",
    committed_version: 8,
    status: "committed",
    details_available: false,
  });
  render(<WorkReceipt initial={waiting} />);
  await waitFor(() => expect(api.readWork).toHaveBeenCalled());
  fireEvent.click(screen.getByRole("button", { name: "Stop work" }));
  expect(await screen.findByText(/The change is confirmed/)).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Send reply" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Stop work" }),
  ).not.toBeInTheDocument();
});

it("sends a structured choice for the exact current decision without treating prose as approval", async () => {
  const decision = {
    requirement_id: "deliver",
    basis_digest: "a".repeat(64),
    result_commands: ["report"],
    step_key: "send",
    action: {
      command_id: "send-exact",
      tool: { tool_id: "delivery.send", version: 1 },
      arguments_json:
        '{"destination":"private-review","text":"Checked report"}',
    },
    expires_at: "2030-01-01T00:00:00Z",
  };
  const required: WorkFrame = {
    ...waiting,
    pending: decision.action,
    wait: { ...waiting.wait!, question: "Send this exact report?", decision },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: required });
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "work",
    work: { ...required, status: "queued", wait: null, version: 8 },
  });
  render(<WorkReceipt initial={required} />);
  await waitFor(() => expect(api.readWork).toHaveBeenCalled());
  expect(
    screen.queryByRole("button", { name: "Send reply" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByText("Review proposed change"));
  expect(screen.getByText(decision.action.arguments_json)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Approve this change" }));
  await waitFor(() =>
    expect(api.controlWork).toHaveBeenCalledWith(
      "review/123",
      expect.objectContaining({
        kind: "reply",
        wait_key: "reviewer",
        expected_version: 7,
        decision: { choice: "approve", basis_digest: decision.basis_digest },
      }),
    ),
  );
});

it("saves direction from an assignment step with the current native Work version", async () => {
  const step: WorkFrame = { ...waiting, wait: null, status: "running" };
  vi.mocked(api.readWork).mockResolvedValue({ work: step });
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "work",
    work: { ...step, version: 8, plan_needs_revision: true },
  });
  render(<WorkReceipt initial={step} assignmentStep />);
  const update = screen.getByRole("button", { name: "Update direction" });
  expect(update).toBeVisible();
  expect(update).toBeDisabled();
  fireEvent.change(screen.getByRole("textbox", { name: "Steer this work" }), {
    target: { value: "Lead with the release blockers." },
  });
  fireEvent.click(update);
  await screen.findByText(/Direction saved for this step/);
  expect(api.controlWork).toHaveBeenCalledWith(
    "review/123",
    expect.objectContaining({
      kind: "steer",
      expected_version: 7,
      message: "Lead with the release blockers.",
    }),
  );
});

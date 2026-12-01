import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { WorkFrame } from "../model";
import { GoalDraftProvider } from "./GoalDrafts";
import { WorkReceipt } from "./WorkReceipt";

vi.mock("../api/client", async (original) => ({
  ...(await original<typeof import("../api/client")>()),
  api: { readWork: vi.fn(), controlWork: vi.fn() },
}));
const waiting: WorkFrame = {
  request: { command_id: "work:release", outcome: "Prepare release evidence" },
  status: "waiting",
  version: 5,
  wait: {
    key: "reviewer-v1",
    question: "Supply the report and name its reviewer.",
    reason: "human_decision",
  },
  pending: null,
  messages: [],
  results: [],
  plan_history: [
    {
      version: 1,
      reason: "Read and verify",
      steps: [{ key: "verify", action: "Verify the report", depends_on: [] }],
      completion_keys: [],
      unknowns: [],
    },
  ],
};
beforeEach(() => vi.resetAllMocks());

it("places the current input and native reply before supporting plan detail", async () => {
  vi.mocked(api.readWork).mockResolvedValue({ work: waiting });
  render(
    <WorkReceipt
      initial={waiting}
      inputControls={
        <label>
          Requested file
          <input type="file" />
        </label>
      }
    />,
  );
  const input = screen.getByRole("region", {
    name: "Your input for this work",
  });
  const plan = screen.getByText("Plan and open questions").closest("details")!;
  expect(
    input.compareDocumentPosition(plan) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(screen.getByLabelText("Requested file")).toBeVisible();
  expect(plan).not.toHaveAttribute("open");
  expect(screen.getByRole("button", { name: "Send reply" })).toBeDisabled();
});

it("recovers one job's unsent wording across sibling receipt remounts", async () => {
  vi.mocked(api.readWork).mockImplementation(async (id) => ({
    work:
      id === "work:release"
        ? waiting
        : { ...waiting, request: { command_id: id, outcome: "Other work" } },
  }));
  const view = (id: string) => (
    <GoalDraftProvider>
      <WorkReceipt
        key={id}
        initial={
          id === "work:release"
            ? waiting
            : { ...waiting, request: { command_id: id, outcome: "Other work" } }
        }
      />
    </GoalDraftProvider>
  );
  const { rerender } = render(view("work:release"));
  fireEvent.change(screen.getByLabelText("Your reply"), {
    target: { value: "Keep this exact release reply" },
  });
  rerender(view("work:other"));
  expect(screen.getByLabelText("Your reply")).toHaveValue("");
  rerender(view("work:release"));
  expect(screen.getByLabelText("Your reply")).toHaveValue(
    "Keep this exact release reply",
  );
  expect(api.controlWork).not.toHaveBeenCalled();
});

it("requires explicit review of a changed native wait before sending the recovered draft", async () => {
  vi.mocked(api.readWork).mockResolvedValue({ work: waiting });
  const { rerender } = render(<WorkReceipt initial={waiting} />);
  fireEvent.change(screen.getByLabelText("Your reply"), {
    target: { value: "Ana reviewed it" },
  });
  const revised: WorkFrame = {
    ...waiting,
    version: 6,
    wait: {
      ...waiting.wait!,
      key: "reviewer-v2",
      question: "Confirm the R3 reviewer, not the previous packet.",
    },
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: revised });
  rerender(<WorkReceipt initial={revised} />);
  expect(await screen.findByText(/The question changed while/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Send reply" })).toBeDisabled();
  vi.mocked(api.controlWork).mockResolvedValue({
    kind: "work",
    work: { ...revised, version: 7, status: "completed", wait: null },
  });
  fireEvent.click(
    screen.getByRole("button", {
      name: "Use this draft for the current question",
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
  await screen.findByText("completed");
  expect(api.controlWork).toHaveBeenCalledWith(
    "work:release",
    expect.objectContaining({
      kind: "reply",
      expected_version: 6,
      wait_key: "reviewer-v2",
      message: "Ana reviewed it",
    }),
  );
});

it("a successful old submission does not clear text edited while it was pending", async () => {
  vi.mocked(api.readWork).mockResolvedValue({ work: waiting });
  let finish!: (value: { kind: "work"; work: WorkFrame }) => void;
  vi.mocked(api.controlWork).mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  render(<WorkReceipt initial={waiting} />);
  fireEvent.change(screen.getByLabelText("Your reply"), {
    target: { value: "First reply" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
  fireEvent.change(screen.getByLabelText("Your reply"), {
    target: { value: "My newer thought" },
  });
  await act(async () =>
    finish({ kind: "work", work: { ...waiting, version: 6 } }),
  );
  expect(screen.getByLabelText("Your reply")).toHaveValue("My newer thought");
});

it("surfaces current rejection feedback without expanding Activity", async () => {
  const failed = {
    ...waiting,
    results: [
      {
        command_id: "attempt",
        tool: { tool_id: "document.render", version: 1 },
        status: "rejected",
        feedback: {
          code: "revision_conflict",
          message:
            "Read the current artifact head and correct expected_revision.",
        },
      },
    ],
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: failed });
  render(<WorkReceipt initial={failed} />);
  expect(
    screen.getByText(/The last attempt needs a correction:/),
  ).toBeVisible();
  expect(
    screen.getByText(/Activity and source receipts/).closest("details"),
  ).not.toHaveAttribute("open");
});

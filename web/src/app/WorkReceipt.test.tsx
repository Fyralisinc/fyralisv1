import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { WorkFrame } from "../model";
import { WorkReceipt } from "./WorkReceipt";

vi.mock("../api/client", () => ({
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
it("replies to the exact native wait and renders the confirmed work receipt", async () => {
  vi.mocked(api.readWork).mockResolvedValue({ work: waiting });
  vi.mocked(api.controlWork).mockResolvedValue({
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
it("keeps uncertain effects visible after cancellation", async () => {
  const uncertain: WorkFrame = {
    ...waiting,
    status: "needs_attention",
    wait: null,
    pending: {},
  };
  vi.mocked(api.readWork).mockResolvedValue({ work: uncertain });
  vi.mocked(api.controlWork).mockResolvedValue({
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
    wait: null,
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
    work: { ...stopped, pending: null, version: 8 },
  });
  render(<WorkReceipt initial={stopped} />);
  expect(
    screen.getByText("Current revision R3; acceptance pending"),
  ).toBeInTheDocument();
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

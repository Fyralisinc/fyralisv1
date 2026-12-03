import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { WorkFrame } from "../model";
import { WorkReceipt } from "./WorkReceipt";
import { GoalDraftProvider } from "./GoalDrafts";

vi.mock("../api/client", async (original) => ({
  ...(await original<typeof import("../api/client")>()),
  api: { readWork: vi.fn(), controlWork: vi.fn() },
}));

it.each(["committed", "uncommitted", "remounted"])(
  "recovers the original command after a %s lost response",
  async (scenario) => {
    const initial: WorkFrame = {
      request: { command_id: "audit-work", outcome: "Prepare a report" },
      status: "running",
      version: 7,
      pending: null,
      wait: null,
      messages: [],
      results: [],
    };
    let saved = initial;
    const commands = new Map<string, WorkFrame>();
    let first = true;
    vi.mocked(api.controlWork).mockReset();
    vi.mocked(api.readWork)
      .mockReset()
      .mockImplementation(async () => ({ work: saved }));
    vi.mocked(api.controlWork).mockImplementation(async (_, command) => {
      if (first && scenario === "uncommitted") {
        first = false;
        throw new TypeError("Lost before commit");
      }
      if (!commands.has(command.command_id)) {
        saved = {
          ...saved,
          version: saved.version + 1,
          messages: [...saved.messages, `Requester steer: ${command.message}`],
        };
        commands.set(command.command_id, saved);
      }
      if (first) {
        first = false;
        throw new TypeError("Lost after commit");
      }
      return { kind: "work", work: saved };
    });
    const content = (shown: boolean) => (
      <GoalDraftProvider>
        {shown && <WorkReceipt initial={initial} />}
      </GoalDraftProvider>
    );
    const view = render(content(true));
    await waitFor(() => expect(api.readWork).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Use the revised report format" },
    });
    fireEvent.click(screen.getByText("Change the approach", { exact: true }));
    fireEvent.click(screen.getByRole("button", { name: "Update direction" }));
    await screen.findByText(/The change could not be confirmed/);
    if (scenario === "remounted") {
      view.rerender(content(false));
      view.rerender(content(true));
    } else {
      fireEvent.click(
        screen.getByRole("button", { name: "Retry reading work" }),
      );
    }
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Recover previous change" }),
      ).toBeEnabled(),
    );
    expect(api.controlWork).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("textbox")).toHaveValue(
      "Use the revised report format",
    );
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "A newer private thought" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Recover previous change" }),
    );
    await waitFor(() => expect(api.controlWork).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.controlWork).mock.calls[1]).toEqual(
      vi.mocked(api.controlWork).mock.calls[0],
    );
    expect(saved.messages).toEqual([
      "Requester steer: Use the revised report format",
    ]);
    expect(screen.getByRole("textbox")).toHaveValue("A newer private thought");
  },
);

it.each(["approve", "revise"] as const)(
  "recovers the exact %s decision after a lost response",
  async (choice) => {
    const action = {
      command_id: "native-action",
      tool: { tool_id: "delivery.send", version: 1 },
      arguments_json: '{"text":"Current report"}',
    };
    const initial: WorkFrame = {
      request: {
        command_id: "required-decision",
        outcome: "Deliver the report",
      },
      status: "waiting",
      version: 7,
      pending: action,
      messages: [],
      results: [],
      wait: {
        key: "exact-decision",
        reason: "human_decision",
        question: "Send this result?",
        decision: {
          requirement_id: "delivery",
          basis_digest: "b".repeat(64),
          result_commands: ["report"],
          step_key: "deliver",
          action,
          expires_at: "2030-01-01T00:00:00Z",
        },
      },
    };
    let saved = initial;
    let first = true;
    vi.mocked(api.readWork)
      .mockReset()
      .mockImplementation(async () => ({ work: saved }));
    vi.mocked(api.controlWork)
      .mockReset()
      .mockImplementation(async (_, command) => {
        expect(command.decision).toEqual({
          choice,
          basis_digest: "b".repeat(64),
        });
        saved = { ...saved, version: 8, status: "queued", wait: null };
        if (first) {
          first = false;
          throw new TypeError("Committed; acknowledgement lost");
        }
        return { kind: "work", work: saved };
      });
    render(
      <GoalDraftProvider>
        <WorkReceipt initial={initial} />
      </GoalDraftProvider>,
    );
    await waitFor(() => expect(api.readWork).toHaveBeenCalled());
    fireEvent.click(
      screen.getByRole("button", {
        name: choice === "approve" ? "Approve this change" : "Request revision",
      }),
    );
    await screen.findByText(/The change could not be confirmed/);
    fireEvent.click(screen.getByRole("button", { name: "Retry reading work" }));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Recover previous change" }),
      ).toBeEnabled(),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Recover previous change" }),
    );
    await waitFor(() => expect(api.controlWork).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.controlWork).mock.calls[1]).toEqual(
      vi.mocked(api.controlWork).mock.calls[0],
    );
  },
);

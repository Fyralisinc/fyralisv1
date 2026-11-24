import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { workApi, type Assignment, type AssignmentDetail } from "../api/work";
import { api, ApiError } from "../api/client";
import type { AskResponse } from "../model";
import { ConversationReceipt } from "./ConversationReceipt";

const pursuit = {
  pursuit_id: "pursuit-a",
  goal_id: "goal-a",
  goal_version: "v1",
  version: 1,
  phase: "assess" as const,
  status: "active" as const,
  work_id: null,
  wait_reason: null,
  message: null,
};
const answer = {
  conversation_id: "ask-a",
  query: "Complete this goal.",
  message_receipt: { goal_pursuit: pursuit },
} as AskResponse;

function saved(overrides: Partial<Assignment> = {}): AssignmentDetail {
  return {
    assignment: {
      ...pursuit,
      assignment_id: pursuit.pursuit_id,
      title: "Finish handover",
      instruction: answer.query,
      current_goal: true,
      ...overrides,
    },
    jobs: [],
    earlier_runs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
  };
}
beforeEach(() =>
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response(
          JSON.stringify({
            authenticated: true,
            actor_object_id: "bob",
            csrf_token: "native-test",
          }),
          { headers: { "Content-Type": "application/json" } },
        ),
    ),
  ),
);
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function show(onRefresh = vi.fn(), onOpenWork = vi.fn()) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <ConversationReceipt
        answer={answer}
        onOpenEvidence={() => {}}
        onRefresh={onRefresh}
        onOpenWork={onOpenWork}
      />
    </QueryClientProvider>,
  );
}

it("reads current assignment progress using the original saved Ask receipt", async () => {
  const read = vi.spyOn(workApi, "assignment").mockResolvedValue(saved());
  show();
  expect(await screen.findByText("Assessing the goal")).toBeVisible();
  expect(read).toHaveBeenCalledWith(pursuit.pursuit_id);
});

it("withdraws progress on denial and reloads the original assignment without dispatch", async () => {
  const read = vi
    .spyOn(workApi, "assignment")
    .mockRejectedValueOnce(new ApiError(403, "read_denied"))
    .mockResolvedValue(saved({ status: "achieved" }));
  const refresh = vi.fn();
  show(refresh);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "could not be read",
  );
  expect(screen.queryByText("Goal achieved")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Retry goal progress" }));
  expect(await screen.findByText("Goal achieved")).toBeVisible();
  expect(read).toHaveBeenCalledTimes(2);
  expect(refresh).toHaveBeenCalledTimes(1);
});

it("reopens the successor's verified result and always links to the original Work", async () => {
  const result = saved({
    pursuit_id: "pursuit-b",
    version: 2,
    status: "achieved",
  });
  result.earlier_runs = [
    { pursuit_id: pursuit.pursuit_id, number: 1, status: "needs_attention" },
  ];
  result.observation = {
    assessment_id: "checked",
    finding: "The approved handover was read back.",
    evidence_ids: ["source"],
  };
  const read = vi.spyOn(workApi, "assignment").mockResolvedValue(result);
  const first = show();
  expect(await screen.findByText("Goal achieved")).toBeVisible();
  first.unmount();
  const openWork = vi.fn();
  show(vi.fn(), openWork);
  expect(await screen.findByText(result.observation.finding)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "View work" }));
  expect(openWork).toHaveBeenCalledWith(pursuit.pursuit_id);
  expect(read).toHaveBeenCalledTimes(2);
  expect(
    vi
      .mocked(fetch)
      .mock.calls.every(([, init]) => !init?.method || init.method === "GET"),
  ).toBe(true);
});

it.each([
  { goal_id: "foreign" },
  { assignment_id: "other", pursuit_id: "other" },
])(
  "refuses to show progress from a different assignment (%j)",
  async (overrides) => {
    vi.spyOn(workApi, "assignment").mockResolvedValue(
      saved({ ...overrides, status: "achieved" }),
    );
    show();
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(screen.queryByText("Goal achieved")).toBeNull();
  },
);

it.each(["active", "needs_attention", "paused"] as const)(
  "does not separately read a reserved child ID during %s handoff",
  async (status) => {
    vi.spyOn(workApi, "assignment").mockResolvedValue(
      saved({ phase: "handoff", status }),
    );
    const work = vi.spyOn(api, "readWork");
    show();
    expect(
      await screen.findByText(
        {
          active: "Preparing the work",
          needs_attention: "Needs attention",
          paused: "Paused",
        }[status],
      ),
    ).toBeVisible();
    expect(work).not.toHaveBeenCalled();
  },
);

import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { api, request } from "../api/client";
import type { GoalNextRun, WorkFrame } from "../model";
import { GoalWorkLaunch } from "./GoalWorkLaunch";
import { useSession } from "./useProductData";

vi.mock("../api/client", async (original) => ({
  ...(await original<typeof import("../api/client")>()),
  api: { readWork: vi.fn() },
  request: vi.fn(),
}));
vi.mock("./useProductData", () => ({ useSession: vi.fn() }));
vi.mock("./WorkReceipt", () => ({
  WorkReceipt: ({ initial }: { initial: WorkFrame }) => (
    <p>{initial.request.command_id}</p>
  ),
}));

const action = {
  type: "action" as const,
  statement: "Prepare supplier report",
  intended_effect: "Current verified quantities",
  rationale: "Use current company inputs",
  execution: {
    capability_id: "supplier",
    capability_version: 1,
    binding_version: 1,
  },
};
const next: GoalNextRun = {
  goal_id: "supplier-goal",
  goal_version_id: "goal-v1",
  gap_assessment_id: "gap-1",
  run_id: "next-1",
  status: "completed",
  freshness: "current",
  proposal_digest: "proposal-1",
  replayed: false,
  answer: { goal_next: { status: "ready", recommendation: action } },
};
const work = (id: string): WorkFrame => ({
  request: { command_id: id, outcome: "Prepare supplier report" },
  status: "completed",
  version: 1,
  pending: null,
  wait: null,
  messages: [],
  results: [],
});
function actor(id: string) {
  vi.mocked(useSession).mockReturnValue({
    data: { authenticated: true, actor_object_id: id },
    isError: false,
  } as ReturnType<typeof useSession>);
}
function saved(id: string, command: string) {
  sessionStorage.setItem(
    `fyralis.goalWork:${id}:${next.goal_id}:${next.run_id}`,
    JSON.stringify({
      command_id: command,
      proposal_digest: next.proposal_digest,
      values_digest: "values",
    }),
  );
}
beforeEach(() => {
  vi.resetAllMocks();
  sessionStorage.clear();
  actor("actor-a");
});

it("keeps each actor's Goal launch pointer separate and allows another actor's own launch", async () => {
  saved("actor-a", "actor-a-work");
  vi.mocked(api.readWork).mockResolvedValue({ work: work("actor-a-work") });
  const view = render(<GoalWorkLaunch next={next} />);
  await screen.findByText("actor-a-work");
  actor("actor-b");
  view.rerender(<GoalWorkLaunch next={next} />);
  expect(screen.queryByText("actor-a-work")).not.toBeInTheDocument();
  expect(api.readWork).toHaveBeenCalledTimes(1);
  const start = screen.getByRole("button", { name: "Start this work" });
  expect(start).toBeEnabled();
  vi.mocked(request).mockImplementation((async (_path, init) => ({
    work: work(JSON.parse(String(init?.body)).command_id),
  })) as typeof request);
  fireEvent.click(start);
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
  const command = JSON.parse(String(vi.mocked(request).mock.calls[0][1]?.body));
  expect(command.command_id).not.toBe("actor-a-work");
  await screen.findByText(command.command_id);
  expect(
    JSON.parse(
      sessionStorage.getItem(
        `fyralis.goalWork:actor-b:${next.goal_id}:${next.run_id}`,
      )!,
    ),
  ).toMatchObject({ command_id: command.command_id });
  expect(
    JSON.parse(
      sessionStorage.getItem(
        `fyralis.goalWork:actor-a:${next.goal_id}:${next.run_id}`,
      )!,
    ),
  ).toMatchObject({ command_id: "actor-a-work" });
});

it("discards an earlier actor's late saved-work response after switching actors", async () => {
  saved("actor-a", "actor-a-work");
  let complete!: (value: { work: WorkFrame }) => void;
  vi.mocked(api.readWork).mockReturnValue(
    new Promise((resolve) => {
      complete = resolve;
    }),
  );
  const view = render(<GoalWorkLaunch next={next} />);
  await waitFor(() =>
    expect(api.readWork).toHaveBeenCalledWith("actor-a-work"),
  );
  actor("actor-b");
  view.rerender(<GoalWorkLaunch next={next} />);
  await act(async () => complete({ work: work("actor-a-work") }));
  expect(screen.queryByText("actor-a-work")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Start this work" })).toBeEnabled();
  expect(api.readWork).toHaveBeenCalledTimes(1);
});

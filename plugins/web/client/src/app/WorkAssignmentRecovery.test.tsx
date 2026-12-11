import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useDecision, useSession, useWaiting } from "./useProductData";
import type { DecisionVersion, WorkFrame } from "../model";
import { api } from "../api/client";
import { workApi, type AssignmentDetail } from "../api/work";
import { GoalDraftProvider } from "./GoalDrafts";
import { WorkAssignment } from "./WorkAssignment";
import { useUI } from "../state/ui";

vi.mock("./useProductData", () => ({
  useSession: vi.fn(() => ({ data: { actor_object_id: "test-actor" } })),
  useDecision: vi.fn(),
  useOperation: vi.fn(),
  useWaiting: vi.fn(),
}));

afterEach(() => {
  vi.restoreAllMocks();
  useUI.getState().openDecision(undefined);
  sessionStorage.clear();
});

it("resumes the original assessment when its Work access is restored", async () => {
  const id = "goal-pursuit:restored-access";
  const assignment: AssignmentDetail["assignment"] = {
    assignment_id: id,
    pursuit_id: id,
    goal_id: "goal",
    goal_version: "v1",
    title: "Verify routing behavior",
    instruction: "Complete this goal.",
    version: 2,
    status: "needs_attention",
    phase: "assess",
    wait_reason: "pursuit_authority_tools",
    current_goal: true,
  };
  const detail: AssignmentDetail = {
    assignment,
    can_resume: true,
    blocker: {
      reason: "This assignment stopped because its Work access changed.",
      resolution: "Current access checks pass. You can resume this assignment.",
    },
    earlier_runs: [],
    jobs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
  };
  const read = vi.spyOn(workApi, "assignment").mockResolvedValue(detail);
  const resume = vi
    .spyOn(workApi, "controlAssignment")
    .mockImplementation(async () => {
      const active = {
        ...assignment,
        status: "active" as const,
        version: 3,
        wait_reason: null,
      };
      read.mockResolvedValue({
        ...detail,
        assignment: active,
        can_resume: false,
        blocker: undefined,
      });
      return { goal_pursuit: { ...active, work_id: null, message: null } };
    });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GoalDraftProvider>
        <WorkAssignment id={id} onOpenGoal={vi.fn()} onOpenEvidence={vi.fn()} />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Resume assignment" }),
  );
  await waitFor(() =>
    expect(resume).toHaveBeenCalledWith(assignment, {
      command_id: expect.any(String),
      expected_version: 2,
      kind: "resume",
    }),
  );
  await waitFor(() =>
    expect(
      screen.queryByRole("button", { name: "Resume assignment" }),
    ).not.toBeInTheDocument(),
  );
});

it("answers the saved clarification on the current assignment", async () => {
  const id = "goal-pursuit:slack";
  const assignment: AssignmentDetail["assignment"] = {
    assignment_id: id,
    pursuit_id: id,
    goal_id: "goal",
    goal_version: "v1",
    title: "Read the approved Slack thread",
    instruction: "Read the Slack thread.",
    version: 8,
    status: "needs_attention",
    phase: "handoff",
    wait_reason: null,
    current_goal: true,
  };
  const detail = {
    assignment,
    correction_question: "Which Slack channel contains the thread?",
    earlier_runs: [],
    jobs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
  };
  const read = vi.spyOn(workApi, "assignment").mockResolvedValue(detail);
  vi.mocked(useDecision).mockReturnValue({} as ReturnType<typeof useDecision>);
  const send = vi
    .spyOn(workApi, "controlAssignment")
    .mockImplementation(async () => {
      const active = { ...assignment, status: "active" as const, version: 9 };
      read.mockResolvedValue({
        ...detail,
        assignment: active,
        correction_question: undefined,
      });
      return { goal_pursuit: { ...active, work_id: null, message: null } };
    });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GoalDraftProvider>
        <WorkAssignment id={id} onOpenGoal={vi.fn()} onOpenEvidence={vi.fn()} />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  const reply = await screen.findByRole("textbox", {
    name: detail.correction_question,
  });
  const submit = screen.getByRole("button", { name: "Send clarification" });
  expect(submit).toBeDisabled();
  fireEvent.change(reply, { target: { value: "Use channel CPARTNER." } });
  fireEvent.click(submit);
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith(assignment, {
      command_id: expect.any(String),
      expected_version: 8,
      kind: "correct",
      clarification: "Use channel CPARTNER.",
    }),
  );
  await waitFor(() => expect(reply).not.toBeInTheDocument());
});

it("shows the saved export input and result as soon as its row opens", async () => {
  const id = "goal-pursuit:packet";
  const tool = { tool_id: "drive.packet.export.start", version: 1 };
  const poll = { tool_id: "drive.packet.export.status", version: 1 };
  const scope =
    "Verify the packet. Export the exact signed revision, preserve the receipt, wait for the export to finish, and confirm that later reviewers can inspect the verified copy from Work.";
  vi.mocked(useDecision).mockReturnValue({} as ReturnType<typeof useDecision>);
  vi.spyOn(workApi, "assignment").mockResolvedValue({
    assignment: {
      assignment_id: id,
      pursuit_id: id,
      goal_id: "goal",
      goal_version: "v1",
      title: scope,
      instruction: "Complete this goal.",
      version: 1,
      status: "achieved",
      phase: "close",
      wait_reason: null,
      current_goal: true,
    },
    earlier_runs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
    criteria: [
      {
        key: "signed-export",
        statement: "The signed packet is accessible.",
        assessment: "satisfied",
      },
    ],
    jobs: [
      {
        request: {
          command_id: "export-work",
          outcome: "Verify the packet",
          goal_step: { pursuit_id: id, assessment_id: "baseline" },
        },
        version: 1,
        status: "completed",
        wait: null,
        pending: null,
        messages: [],
        invocations: [
          {
            command_id: "start",
            tool,
            arguments_json: '{"resource_id":"packet","revision":"rev-7"}',
          },
        ],
        invocation_sources: {
          check: [
            {
              source_command_id: "start",
              output_pointer: "/job_id",
              target_pointer: "/job_id",
            },
          ],
        },
        results: [
          {
            command_id: "start",
            tool,
            status: "completed",
            feedback: null,
            data_json: '{"resource_id":"packet","job_id":"export-rev-7"}',
          },
          {
            command_id: "check",
            tool: poll,
            status: "completed",
            feedback: null,
            data_json:
              '{"resource_id":"packet","job_id":"export-rev-7","status":"completed","packet_revision":"rev-7","verified":true}',
          },
        ],
      },
    ],
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GoalDraftProvider>
        <WorkAssignment id={id} onOpenGoal={vi.fn()} onOpenEvidence={vi.fn()} />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  const exportRow = await screen.findByRole("button", {
    name: /Start Drive export.*export-rev-7/,
  });
  expect(exportRow).toHaveTextContent(
    "Passed its result to Check Drive export.",
  );
  expect(exportRow).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(exportRow);
  expect(
    screen.getByRole("heading", { name: "Verify the packet.", level: 1 }),
  ).toBeVisible();
  expect(screen.getByText(scope)).not.toBeVisible();
  fireEvent.click(screen.getByText("Full assignment scope"));
  expect(screen.getByText(scope)).toBeVisible();
  const panel = within(
    screen.getByRole("complementary", { name: "Start Drive export" }),
  );
  expect(panel.getByText("Input revision")).toBeVisible();
  expect(panel.getByText("rev-7", { selector: "dd" })).toBeVisible();
  expect(panel.getByText("export-rev-7", { selector: "dd" })).toBeVisible();
  expect(panel.getByText("drive.packet.export.start v1")).toBeVisible();
  expect(
    panel.getByRole("heading", { name: "What used this result" }),
  ).toBeVisible();
  fireEvent.click(
    panel.getByRole("link", { name: "Step 2. Check Drive export" }),
  );
  expect(
    screen.getByRole("complementary", { name: "Check Drive export" }),
  ).toBeVisible();
  expect(
    screen.getByRole("region", { name: "Assignment complete" }),
  ).toBeVisible();
  expect(
    within(
      screen.getByRole("list", { name: "Verified goal requirements" }),
    ).getByText("The signed packet is accessible."),
  ).toBeVisible();
});

it("shows the policy, proposal and approval for the exact saved routing write", async () => {
  const id = "goal-pursuit:routing";
  const workId = "routing-work";
  const digest = "b".repeat(64);
  const decisionId = `work-decision:${digest}`;
  const tool = { tool_id: "synthetic.onboarding_configure", version: 1 };
  const action = {
    command_id: "write-route",
    tool,
    arguments_json: JSON.stringify({
      enterprise_queue: "blue",
      handover_ready: true,
    }),
  };
  const decision: DecisionVersion = {
    decision_id: decisionId,
    question: `Approve this exact ${tool.tool_id} action for Goal goal? Digest ${digest}.`,
    required_scope: "approval",
    blocking_reason: "The routing change needs exact approval.",
    authority_binding_id: "routing-approval",
    related_goal_ids: ["goal"],
    options: [
      { option_id: "approve", description: "Approve the routing change." },
    ],
    status: "committed",
    chosen_option_id: "approve",
    basis_evidence_ids: [],
    constraints: [
      "Exact action and result basis: " +
        JSON.stringify({ work_id: workId, action }),
    ],
    version: 2,
    created_at: "2026-11-19T00:00:00Z",
  };
  const readApproval = vi.spyOn(api, "decision").mockResolvedValue(decision);
  vi.spyOn(workApi, "assignment").mockResolvedValue({
    assignment: {
      assignment_id: id,
      pursuit_id: id,
      goal_id: "goal",
      goal_version: "v1",
      title: "Reduce onboarding failures",
      instruction: "Complete this goal.",
      version: 1,
      status: "achieved",
      phase: "close",
      wait_reason: null,
      current_goal: true,
    },
    earlier_runs: [],
    active_work_id: workId,
    decision_id: null,
    baseline: null,
    history_limited: false,
    jobs: [
      {
        request: {
          command_id: workId,
          outcome: "Correct the retry route",
          goal_step: { pursuit_id: id, assessment_id: "baseline" },
        },
        version: 1,
        status: "completed",
        wait: null,
        pending: null,
        messages: [`Native Decision ${decisionId}: approve`],
        invocations: [action],
        results: [
          {
            command_id: action.command_id,
            tool,
            status: "completed",
            feedback: null,
            data_json: JSON.stringify({
              enterprise_queue: "blue",
              handover_ready: true,
              policy_text:
                "Approved onboarding instructions: enterprise requests use queue blue; A handover-only change does not fix routing.",
              policy_evidence_id: "original-policy",
            }),
          },
        ],
      },
    ],
    observation: {
      assessment_id: "verified",
      finding: "0 of 100 onboarding cases failed.",
      evidence_ids: ["retest-receipt"],
    },
  });
  vi.mocked(useDecision).mockReturnValue({} as ReturnType<typeof useDecision>);
  const openEvidence = vi.fn();
  const client = new QueryClient();
  const page = (
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        <WorkAssignment
          id={id}
          onOpenGoal={vi.fn()}
          onOpenEvidence={openEvidence}
        />
      </GoalDraftProvider>
    </QueryClientProvider>
  );
  const first = render(page);
  const select = await screen.findByRole("button", {
    name: /Routed enterprise onboarding to blue/,
  });
  expect(screen.queryByRole("complementary")).toBeNull();
  fireEvent.click(select);
  const step = within(
    screen.getByRole("complementary", {
      name: "Routed enterprise onboarding to blue",
    }),
  );
  expect(screen.getByRole("region", { name: "Verified result" })).toBeVisible();
  expect(
    await step.findByText("Approved before the settings changed."),
  ).toBeVisible();
  expect(
    step.getByText(
      "Send enterprise cases to the blue queue and mark the handover ready.",
    ),
  ).toBeVisible();
  expect(
    step.getByText("Source linked in the saved settings receipt."),
  ).toBeVisible();
  fireEvent.click(step.getByRole("button", { name: "Open onboarding rule" }));
  expect(openEvidence).toHaveBeenCalledWith("original-policy");
  fireEvent.click(step.getByRole("button", { name: "View exact approval" }));
  expect(useUI.getState().selectedDecisionId).toBe(decisionId);
  fireEvent.click(step.getByText("Open tool receipt"));
  expect(
    step.getByText(/"enterprise_queue": "blue"/, { selector: "pre" }),
  ).toBeVisible();
  fireEvent.click(step.getByRole("button", { name: "Close step details" }));
  expect(screen.queryByRole("complementary")).toBeNull();
  expect(select).toHaveFocus();
  fireEvent.click(select);
  first.unmount();
  render(page);
  expect(
    await screen.findByRole("complementary", {
      name: "Routed enterprise onboarding to blue",
    }),
  ).toBeVisible();

  readApproval.mockResolvedValue({
    ...decision,
    constraints: [
      "Exact action and result basis: " +
        JSON.stringify({
          work_id: workId,
          action: { ...action, command_id: "another-write" },
        }),
    ],
  });
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["recorded-work-approval"] });
  });
  await waitFor(() =>
    expect(
      screen.queryByRole("button", { name: "View exact approval" }),
    ).toBeNull(),
  );
  expect(screen.getByText("Proposed settings")).toBeVisible();
});

it("explains a blocked write and its replacement from their exact approval records", async () => {
  const id = "goal-pursuit:changed-alarm";
  const workId = "handoff-work";
  const alarm = { tool_id: "mcp.cloudwatch.alarm.read", version: 1 };
  const post = { tool_id: "jira.comment.create", version: 1 };
  const reading = (command_id: string, state: string) => ({
    command_id,
    tool: alarm,
    status: "completed",
    feedback: null,
    data_json: JSON.stringify({
      resource_id: "launch-alarm",
      native_id: "launch",
      record: { StateValue: state },
    }),
  });
  const action = (command_id: string, text: string) => ({
    command_id,
    tool: post,
    arguments_json: JSON.stringify({ resource_id: "launch-issue", text }),
  });
  const original = reading("old-alarm", "OK");
  const refreshed = reading("new-alarm", "ALARM");
  const blocked = action("blocked", "Proceed with North only.");
  const saved = action("saved", "Hold all cohorts.");
  const approval = (
    digest: string,
    write: typeof saved,
    observation: typeof original,
  ): DecisionVersion => ({
    decision_id: `work-decision:${digest}`,
    question: `Approve this exact ${post.tool_id} action for Goal goal? Digest ${digest}.`,
    required_scope: "approval",
    blocking_reason: "Review the post.",
    authority_binding_id: "review",
    related_goal_ids: ["goal"],
    options: [
      { option_id: "approve", description: "Approve the exact draft." },
    ],
    status: "committed",
    chosen_option_id: "approve",
    basis_evidence_ids: ["policy"],
    constraints: [
      "Exact action and result basis: " +
        JSON.stringify({
          work_id: workId,
          action: write,
          results: [observation],
          inputs: [
            {
              key: "goal-original:policy",
              kind: "evidence",
              reference: "policy",
            },
          ],
        }),
    ],
    version: 2,
    created_at: "2026-11-19T00:00:00Z",
  });
  const oldDecision = approval("c".repeat(64), blocked, original);
  const newDecision = approval("d".repeat(64), saved, refreshed);
  const readDecision = vi
    .spyOn(api, "decision")
    .mockImplementation(async (key) =>
      key === oldDecision.decision_id ? oldDecision : newDecision,
    );
  vi.mocked(useDecision).mockReturnValue({} as ReturnType<typeof useDecision>);
  vi.spyOn(workApi, "assignment").mockResolvedValue({
    assignment: {
      assignment_id: id,
      pursuit_id: id,
      goal_id: "goal",
      goal_version: "v1",
      title: "Record the release decision",
      instruction: "Complete this goal.",
      version: 1,
      status: "achieved",
      phase: "close",
      wait_reason: null,
      current_goal: true,
    },
    earlier_runs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
    jobs: [
      {
        request: {
          command_id: workId,
          outcome: "Save the approved post",
          goal_step: { pursuit_id: id, assessment_id: "baseline" },
        },
        version: 1,
        status: "completed",
        wait: null,
        pending: null,
        messages: [oldDecision, newDecision].map(
          (decision) => `Native Decision ${decision.decision_id}: approve`,
        ),
        invocations: [blocked, saved],
        invalidated_commands: [original.command_id],
        results: [
          original,
          {
            command_id: blocked.command_id,
            tool: post,
            status: "rejected",
            feedback: {
              code: "live_basis_changed",
              message: "Live evidence changed.",
            },
          },
          refreshed,
          {
            command_id: saved.command_id,
            tool: post,
            status: "completed",
            feedback: null,
            data_json: '{"native_id":"800", "text":"Hold all cohorts."}',
          },
        ],
      },
    ],
  });
  const client = new QueryClient();
  const openEvidence = vi.fn();
  render(
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        <WorkAssignment
          id={id}
          onOpenGoal={vi.fn()}
          onOpenEvidence={openEvidence}
        />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  const change = await screen.findByRole("heading", {
    name: "Why the decision changed",
  });
  expect(change.parentElement).toHaveTextContent(
    "CloudWatch went from OK to ALARM.",
  );
  const refreshedRow = screen.getByRole("button", {
    name: /Read CloudWatch alarm.*State ALARM/,
  });
  expect(refreshedRow).toHaveTextContent(
    "Included in approval for Post Jira comment.",
  );
  expect(refreshedRow).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(
    screen.getByRole("link", { name: "Proceed with North only." }),
  );
  const panel = within(
    screen.getByRole("complementary", { name: "Post Jira comment" }),
  );
  expect(panel.getByText("Proceed with North only.")).toBeVisible();
  fireEvent.click(
    panel.getByRole("button", { name: "Open original instruction" }),
  );
  expect(openEvidence).toHaveBeenCalledWith("policy");
  fireEvent.click(screen.getByRole("link", { name: "ALARM" }));
  expect(
    within(
      screen.getByRole("complementary", { name: "Read CloudWatch alarm" }),
    ).getByRole("heading", { name: "What used this result" }),
  ).toBeVisible();

  const mismatched = approval("d".repeat(64), saved, {
    ...refreshed,
    data_json: original.data_json,
  });
  readDecision.mockImplementation(async (key) =>
    key === oldDecision.decision_id ? oldDecision : mismatched,
  );
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["recorded-work-approval"] });
  });
  await waitFor(() =>
    expect(
      screen.queryByRole("heading", { name: "Why the decision changed" }),
    ).toBeNull(),
  );
  expect(refreshedRow).not.toHaveTextContent("Included in approval");
});

it("explains the closure blocker and reassesses from the original link", async () => {
  const original = "goal-pursuit:closure";
  const assignment: AssignmentDetail["assignment"] = {
    assignment_id: original,
    pursuit_id: original,
    goal_id: "goal",
    goal_version: "v1",
    title: "Reach 25% conversion",
    instruction: "Complete this goal.",
    version: 3,
    status: "needs_attention",
    phase: "close",
    wait_reason: "goal_achievement_evidence_missing",
    current_goal: true,
  };
  const detail: AssignmentDetail = {
    assignment,
    earlier_runs: [],
    jobs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
  };
  const read = vi.spyOn(workApi, "assignment").mockResolvedValue(detail);
  const control = vi
    .spyOn(workApi, "controlAssignment")
    .mockImplementation(async () => {
      const achieved = {
        ...assignment,
        version: 5,
        status: "achieved" as const,
        wait_reason: null,
      };
      read.mockResolvedValue({
        ...detail,
        assignment: achieved,
        observation: {
          assessment_id: "verified",
          finding: "Independent measurement reached 26%.",
          evidence_ids: ["measurement"],
        },
      });
      return { goal_pursuit: { ...achieved, work_id: null, message: null } };
    });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GoalDraftProvider>
        <WorkAssignment
          id={original}
          onOpenGoal={vi.fn()}
          onOpenEvidence={vi.fn()}
        />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  expect(await screen.findByText(/needs an independent result/)).toBeVisible();
  expect(screen.queryByRole("heading", { name: "Verified result" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Reassess goal" }));
  expect(
    await screen.findByRole("heading", { name: "Verified result" }),
  ).toBeVisible();
  expect(
    screen.getByText("Independent measurement reached 26%."),
  ).toBeVisible();
  expect(control).toHaveBeenCalledWith(
    assignment,
    expect.objectContaining({ kind: "replan", expected_version: 3 }),
  );
  expect(read.mock.calls.every(([id]) => id === original)).toBe(true);
});

it("keeps an unanswered control on its original run when the bookmark follows a restart", async () => {
  const bookmark = "goal-pursuit:original";
  const successor = "goal-pursuit:successor";
  const before: AssignmentDetail = {
    assignment: {
      assignment_id: bookmark,
      pursuit_id: bookmark,
      goal_id: "goal",
      goal_version: "v1",
      title: "Verify onboarding",
      instruction: "Complete this goal.",
      version: 1,
      status: "active",
      phase: "assess",
      wait_reason: null,
      current_goal: true,
    },
    earlier_runs: [],
    jobs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
  };
  const after: AssignmentDetail = {
    ...before,
    assignment: { ...before.assignment, pursuit_id: successor },
    earlier_runs: [{ pursuit_id: bookmark, number: 1, status: "cancelled" }],
  };
  const read = vi.spyOn(workApi, "assignment").mockResolvedValue(before);
  const control = vi
    .spyOn(workApi, "controlAssignment")
    .mockRejectedValue(new TypeError("Response interrupted"));
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        <WorkAssignment
          id={bookmark}
          onOpenGoal={vi.fn()}
          onOpenEvidence={vi.fn()}
        />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );

  fireEvent.click(
    await screen.findByRole("button", { name: "Pause assignment" }),
  );
  expect(
    await screen.findByRole("button", { name: "Check previous change" }),
  ).toBeVisible();
  read.mockResolvedValue(after);
  await act(async () => {
    await client.invalidateQueries({
      queryKey: ["assignment", "test-actor", bookmark],
    });
  });
  const pauseSuccessor = await screen.findByRole("button", {
    name: "Pause assignment",
  });
  expect(
    screen.queryByRole("button", { name: "Check previous change" }),
  ).toBeNull();
  fireEvent.click(pauseSuccessor);
  expect(
    await screen.findByRole("button", { name: "Check previous change" }),
  ).toBeVisible();

  expect(
    control.mock.calls.map(([assignment]) => assignment.pursuit_id),
  ).toEqual([bookmark, successor]);
  expect(control.mock.calls[0][1].command_id).not.toBe(
    control.mock.calls[1][1].command_id,
  );
  expect(read.mock.calls.every(([id]) => id === bookmark)).toBe(true);
});

it("leads with the assignment request and exact pending brief, then surfaces verified work on the same link", async () => {
  const book = "goal-pursuit:review";
  const digest = "a".repeat(64);
  const decisionId = `work-decision:${digest}`;
  const instruction =
    "Prepare a release brief, get approval, and verify the published version.";
  const step: WorkFrame = {
    request: {
      command_id: "review-step",
      outcome: "Publish the release brief",
      step_bindings: [
        { key: "publish", tools: [{ tool_id: "artifact.write", version: 1 }] },
        { key: "verify", tools: [{ tool_id: "artifact.read", version: 1 }] },
      ],
      step_requirements: [
        {
          step_key: "verify",
          depends_on: ["publish"],
          readiness_checks: ["verified"],
        },
      ],
      handoffs: [
        {
          source_step: "publish",
          target_step: "verify",
          source_tool: { tool_id: "artifact.write", version: 1 },
          target_tool: { tool_id: "artifact.read", version: 1 },
          output_pointer: "/artifact_id",
          argument_pointer: "/artifact_id",
        },
      ],
      checks: [
        {
          key: "verified",
          description: "Check the published revision.",
          tool: { tool_id: "artifact.read", version: 1 },
          pointer: "/done",
          equals_json: "true",
        },
      ],
    },
    version: 2,
    status: "waiting",
    wait: {
      key: "approval",
      question: "Review publication",
      reason: "human_decision",
      native_decision_id: decisionId,
    },
    pending: null,
    messages: [],
    active_step_key: "publish",
    invocation_steps: {
      inspected: "inspect",
      old_check: "verify",
      failed_check: "verify",
    },
    invocation_sources: {
      failed_check: [
        {
          source_command_id: "inspected",
          output_pointer: "/text",
          target_pointer: "/basis",
        },
      ],
    },
    invalidated_commands: ["old_check"],
    plan_history: [
      {
        version: 2,
        reason: "Adjusted the plan to lead with the release blockers.",
        completion_keys: ["verified"],
        unknowns: [],
        steps: [
          {
            key: "inspect",
            action: "Review the release evidence.",
            depends_on: [],
          },
          {
            key: "publish",
            action: "Publish the release brief.",
            depends_on: ["inspect"],
          },
          {
            key: "verify",
            action: "Check the saved brief against the approved version.",
            depends_on: ["publish"],
          },
        ],
      },
    ],
    results: [
      {
        command_id: "inspected",
        tool: { tool_id: "evidence.read", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({
          text: "The merge checks are still pending.",
        }),
      },
      {
        command_id: "old_check",
        tool: { tool_id: "artifact.read", version: 1 },
        status: "completed",
        feedback: null,
      },
      {
        command_id: "failed_check",
        tool: { tool_id: "artifact.read", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({ done: false }),
      },
    ],
  };
  const detail: AssignmentDetail = {
    assignment: {
      assignment_id: book,
      pursuit_id: book,
      goal_id: "goal",
      goal_version: "goal-v1",
      title: "Publish the release brief",
      instruction,
      version: 2,
      status: "waiting",
      phase: "execute",
      wait_reason: "owner_choice",
      current_goal: true,
    },
    earlier_runs: [],
    jobs: [step],
    active_work_id: "review-step",
    decision_id: decisionId,
    baseline: {
      assessment_id: "before",
      finding: "A brief is still needed.",
      evidence_ids: ["before-source"],
    },
    observation: null,
    history_limited: false,
  };
  const read = vi.spyOn(workApi, "assignment").mockResolvedValue(detail);
  vi.mocked(useSession).mockReturnValue({
    data: {
      actor_object_id: "test-actor",
      operations: { decisions_navigation: true },
    },
  } as ReturnType<typeof useSession>);
  vi.mocked(useWaiting).mockReturnValue({ data: [] } as unknown as ReturnType<
    typeof useWaiting
  >);
  vi.mocked(useDecision).mockReturnValue({
    data: {
      decision_id: decisionId,
      question: `Approve this exact artifact.write action for Goal goal? Digest ${digest}.`,
      required_scope: "approval",
      status: "open",
      constraints: [
        "Exact action and result basis: " +
          JSON.stringify({
            action: {
              tool: { tool_id: "artifact.write" },
              arguments_json: JSON.stringify({
                artifact_id: "release-brief.md",
                resource_id: "company-files",
                text: "# Release brief\n\n**Hold the release pending the merge checks.**",
              }),
            },
          }),
      ],
    },
  } as ReturnType<typeof useDecision>);
  const client = new QueryClient();
  const openEvidence = vi.fn();
  render(
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        <WorkAssignment
          id={book}
          onOpenGoal={vi.fn()}
          onOpenEvidence={openEvidence}
        />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  expect(await screen.findByText(instruction)).toBeVisible();
  const completed = within(screen.getByRole("region", { name: "Completed" }));
  const remaining = within(screen.getByRole("region", { name: "Remaining" }));
  const blocks =
    screen.getByRole("article", { name: "Assignment" }).textContent ?? "";
  expect(blocks.indexOf("Current step")).toBeLessThan(
    blocks.indexOf("Completed"),
  );
  expect(blocks.indexOf("Current step")).toBeLessThan(
    blocks.indexOf("Remaining"),
  );
  expect(
    completed.getByText("Release brief is ready for review."),
  ).toBeVisible();
  expect(
    completed.getByText("The merge checks are still pending.", {
      selector: ".assignment-operation-result",
    }),
  ).toBeVisible();
  expect(completed.getByText("Superseded")).toBeVisible();
  expect(completed.getByText("Check needs attention")).toBeVisible();
  fireEvent.click(
    completed.getByRole("button", { name: /Check needs attention/ }),
  );
  const failedCheck = within(screen.getByRole("complementary"));
  expect(failedCheck.getByText("artifact.read v1")).toBeVisible();
  expect(
    failedCheck.getByRole("link", {
      name: "Step 1. Review the release evidence.",
    }),
  ).toBeVisible();
  expect(
    failedCheck.getByText("/text", {
      selector: ".assignment-operation-method code",
    }),
  ).toBeVisible();
  expect(
    failedCheck.getByText("/basis", {
      selector: ".assignment-operation-method code",
    }),
  ).toBeVisible();
  expect(
    remaining.getByText("Publish to Company files", {
      selector: "summary > span",
    }),
  ).toBeVisible();
  expect(
    remaining.getByText("Check the saved brief against the approved version.", {
      selector: "summary span",
    }),
  ).toBeVisible();
  expect(completed.queryByText("Plan updated")).toBeNull();
  const prepared = completed.getByText("Brief prepared");
  expect(prepared.closest("details")).not.toHaveAttribute("open");
  fireEvent.click(prepared);
  expect(
    within(prepared.closest("details")!).getByText(
      "Hold the release pending the merge checks.",
    ),
  ).toBeVisible();
  fireEvent.click(
    completed.getByRole("button", { name: /Review the release evidence/ }),
  );
  const inspectedStep = within(
    screen.getByRole("complementary", { name: "Review the release evidence." }),
  );
  expect(inspectedStep.getByText("evidence.read v1")).toBeVisible();
  fireEvent.click(inspectedStep.getByText("Open tool receipt"));
  expect(
    inspectedStep.getByText("The merge checks are still pending.", {
      selector: "pre",
    }),
  ).toBeVisible();
  const retest = remaining.getByText(
    "Check the saved brief against the approved version.",
    { selector: "summary span" },
  );
  expect(retest.closest("details")).not.toHaveAttribute("open");
  const closedRetest = retest.closest("summary")!;
  expect(within(closedRetest).getByText("Depends on")).toBeVisible();
  expect(closedRetest).toHaveTextContent("Publish to Company files");
  expect(within(closedRetest).getByText("Done when")).toBeVisible();
  expect(closedRetest).toHaveTextContent("Check the published revision.");
  fireEvent.click(retest);
  const retestDetail = within(
    retest
      .closest("details")!
      .querySelector<HTMLElement>(".assignment-plan-item-detail")!,
  );
  expect(retestDetail.getByText("Check the published revision.")).toBeVisible();
  expect(retestDetail.getByText("Planned inputs")).toBeVisible();
  expect(retestDetail.getByText(/from Publish to Company files/)).toBeVisible();
  expect(retestDetail.getByText("/artifact_id → /artifact_id")).toBeVisible();
  expect(retestDetail.getByText("/done = true")).toBeVisible();
  expect(
    within(retest.closest("details")!).queryByText("View confirmed result"),
  ).toBeNull();
  const current = within(screen.getByRole("region", { name: "Current step" }));
  expect(current.getByText("Waiting for approval")).toBeVisible();
  expect(
    current.getByText("Check the saved brief against the approved version."),
  ).toBeVisible();
  expect(
    within(screen.getByRole("region", { name: "Current step" })).getByText(
      "Hold the release pending the merge checks.",
    ),
  ).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Read the proposed brief" }),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: "Review approval" })).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Review proposed change" }),
  ).toBeNull();
  expect(
    current.getByText(/The approver needs to confirm the proposed change/),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Approve publication" }),
  ).toBeNull();
  expect(completed.getByText("A brief is still needed.")).toBeVisible();

  read.mockResolvedValue({
    ...detail,
    assignment: { ...detail.assignment, status: "active", wait_reason: null },
    decision_id: null,
    jobs: [
      {
        ...step,
        status: "running",
        phase: "tool_reserved",
        wait: null,
        pending: {
          command_id: "verify-release",
          tool: { tool_id: "artifact.read", version: 1 },
        },
        invocation_steps: {
          ...step.invocation_steps,
          "verify-release": "verify",
        },
        invocation_sources: {
          "verify-release": [
            {
              source_command_id: "inspected",
              output_pointer: "/text",
              target_pointer: "/basis",
            },
          ],
        },
      } as WorkFrame,
    ],
  });
  await act(async () => {
    await client.invalidateQueries({
      queryKey: ["assignment", "test-actor", book],
    });
  });
  expect(await screen.findByText("Running")).toBeVisible();
  const running = within(screen.getByRole("region", { name: "Current step" }));
  expect(
    screen.getByRole("complementary", { name: "Review the release evidence." }),
  ).toBeVisible();
  expect(
    running.getByRole("heading", {
      name: "Check the saved brief against the approved version.",
    }),
  ).toBeVisible();
  expect(
    running.getByRole("link", { name: "1. Review the release evidence." }),
  ).toBeVisible();
  expect(
    completed.getByRole("button", { name: /Review the release evidence/ }),
  ).toHaveTextContent("Feeds Current");
  expect(
    running.getByText("The merge checks are still pending.", {
      selector: ".assignment-handoff-finding",
    }),
  ).toBeVisible();
  expect(
    within(screen.getByRole("region", { name: "Remaining" })).queryByText(
      "Check the saved brief against the approved version.",
    ),
  ).toBeNull();

  const file = {
    resource_id: "company-files",
    artifact_id: "release-brief.md",
    logical_revision: 4,
    sha256: digest,
    media_type: "text/markdown",
    byte_count: 120,
  };
  const preview = vi.spyOn(workApi, "preview").mockResolvedValue({
    preview: {
      text: "# Release brief\n\n**Hold the release pending the merge checks.**\n\nCheck the reviewed revision.",
      offset: 0,
      next_offset: null,
      preview_complete: true,
      processing_complete: true,
    },
  });
  const finished = {
    ...detail,
    decision_id: null,
    assignment: {
      ...detail.assignment,
      status: "achieved" as const,
      phase: "close" as const,
      wait_reason: null,
    },
    active_work_id: null,
    jobs: [
      {
        ...step,
        request: {
          ...step.request,
          goal_step: {
            pursuit_id: book,
            step_key: "publish",
            assessment_id: "before",
          } as NonNullable<WorkFrame["request"]["goal_step"]>,
        },
        status: "completed" as const,
        wait: null,
        invocation_steps: { publish: "publish" },
        results: [
          {
            command_id: "publish",
            tool: { tool_id: "artifact.write", version: 1 },
            status: "completed" as const,
            feedback: null,
            data_json: JSON.stringify({ artifacts: [file] }),
            resources: [
              { resource_id: "company-files", role: "destination" as const },
            ],
          },
        ],
      },
    ],
    observation: {
      assessment_id: "after",
      finding: "Independent readback matched the approved brief.",
      evidence_ids: ["verified-source"],
    },
  };
  read.mockResolvedValue(finished);
  await act(async () => {
    await client.invalidateQueries({
      queryKey: ["assignment", "test-actor", book],
    });
  });
  expect(
    await screen.findByRole("heading", { name: "Verified result" }),
  ).toBeVisible();
  const proof = screen.getByRole("region", { name: "Verified result" });
  expect(
    proof.compareDocumentPosition(
      screen.getByRole("heading", { name: "What you asked for" }),
    ) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  const result = await within(proof).findByRole("strong", {
    name: "",
  });
  expect(result).toHaveTextContent(
    "Hold the release pending the merge checks.",
  );
  expect(result).toBeVisible();
  expect(preview).toHaveBeenCalledWith(file);
  const completedWork = within(
    screen.getByRole("region", { name: "Completed" }),
  );
  expect(completedWork.getByText("A brief is still needed.")).toBeVisible();
  fireEvent.click(
    completedWork.getByRole("button", { name: "Open starting point source" }),
  );
  expect(openEvidence).toHaveBeenCalledWith("before-source");
  expect(
    screen
      .getByRole("region", { name: "Completed" })
      .compareDocumentPosition(
        screen.getByRole("region", { name: "Original request" }),
      ) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(
    completedWork.getByText("Saved release-brief.md · revision 4."),
  ).toBeVisible();
  fireEvent.click(
    completedWork.getByRole("button", {
      name: /Saved release-brief.md · revision 4./,
    }),
  );
  expect(
    within(screen.getByRole("complementary")).getByText("Open tool receipt"),
  ).toBeVisible();
  fireEvent.click(within(proof).getByText("How this was verified"));
  fireEvent.click(within(proof).getByRole("button", { name: "Open source" }));
  expect(openEvidence).toHaveBeenCalledWith("verified-source");
  expect(screen.queryByRole("link", { name: "Review approval" })).toBeNull();
  expect(read.mock.calls.every(([id]) => id === book)).toBe(true);

  const approved = vi.mocked(useDecision).getMockImplementation()!();
  vi.mocked(useDecision).mockReturnValue({
    data: {
      ...approved.data!,
      version: 3,
      status: "committed",
      chosen_option_id: "approve",
    },
  } as ReturnType<typeof useDecision>);
  const finishedWithoutFile = {
    ...finished,
    jobs: [],
    completion_approval: { decision_id: decisionId, version: 3 },
  };
  read.mockResolvedValue(finishedWithoutFile);
  await act(async () => {
    await client.invalidateQueries({
      queryKey: ["assignment", "test-actor", book],
    });
  });
  expect(await within(proof).findByText("Read approved brief")).toBeVisible();
  const excerpt = within(proof).getByRole("region", {
    name: "Approved brief excerpt",
  });
  expect(
    within(excerpt).getByText("Hold the release pending the merge checks."),
  ).toBeVisible();
  expect(within(proof).queryByRole("button", { name: /download/i })).toBeNull();
  expect(
    screen.getByRole("heading", { name: "What you asked for" }),
  ).toBeVisible();
  const approvedVersion = vi.mocked(useDecision).getMockImplementation()!();
  vi.mocked(useDecision).mockReturnValue({
    data: { ...approvedVersion.data!, version: 4 },
  } as ReturnType<typeof useDecision>);
  read.mockResolvedValue({
    ...finishedWithoutFile,
    assignment: { ...finishedWithoutFile.assignment, version: 3 },
  });
  await act(async () => {
    await client.invalidateQueries({
      queryKey: ["assignment", "test-actor", book],
    });
  });
  await waitFor(() =>
    expect(within(proof).queryByText("Read approved brief")).toBeNull(),
  );
});

it("separates a saved change from its pending independent check when tool details are unavailable", async () => {
  const id = "goal-pursuit:approved-comment";
  const detail: AssignmentDetail = {
    assignment: {
      assignment_id: id,
      pursuit_id: id,
      goal_id: "goal",
      goal_version: "v1",
      title: "Post the launch notice",
      instruction: "Complete this goal.",
      version: 3,
      status: "needs_attention",
      phase: "execute",
      current_goal: true,
      wait_reason: "pursuit_deadline",
    },
    earlier_runs: [],
    jobs: [],
    active_work_id: null,
    decision_id: null,
    baseline: {
      assessment_id: "before",
      finding: "The notice still needs approval and posting.",
      evidence_ids: [],
    },
    observation: null,
    history_limited: false,
    saved_change_awaiting_check: true,
    blocker: {
      reason: "The independent check is still pending.",
      resolution:
        "An authorized run with current tool access can continue from the saved change.",
    },
  };
  vi.mocked(useDecision).mockReturnValue({} as ReturnType<typeof useDecision>);
  vi.spyOn(workApi, "assignment").mockResolvedValue(detail);
  const onAskAssignment = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GoalDraftProvider>
        <WorkAssignment
          id={id}
          onOpenGoal={vi.fn()}
          onOpenEvidence={vi.fn()}
          onAskAssignment={onAskAssignment}
        />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  const current = within(
    await screen.findByRole("region", { name: "Current step" }),
  );
  const blocker = within(current.getByRole("region", { name: "Blocker" }));
  expect(blocker.getByText(detail.blocker!.reason)).toBeVisible();
  expect(blocker.getByText(detail.blocker!.resolution)).toBeVisible();
  fireEvent.click(
    screen.getByRole("button", { name: "Ask Fyralis about this assignment" }),
  );
  expect(onAskAssignment).toHaveBeenCalledWith(id, detail.assignment.title);
  expect(
    current.queryByRole("button", { name: "Resume verification" }),
  ).toBeNull();
  const completed = within(screen.getByRole("region", { name: "Completed" }));
  expect(completed.getByText("The approved change was saved.")).toBeVisible();
  expect(
    completed.getByText("Tool details require current access."),
  ).toBeVisible();
  expect(completed.getByText("Starting point")).toBeVisible();
  expect(
    completed.queryByText("No tool results are available for this run yet."),
  ).toBeNull();
  const remaining = within(screen.getByRole("region", { name: "Remaining" }));
  expect(
    remaining.getByText(
      "Read the saved change independently and compare it with what was approved.",
    ),
  ).toBeVisible();
  expect(remaining.queryByText(detail.baseline!.finding)).toBeNull();
  expect(screen.queryByRole("region", { name: "Verified result" })).toBeNull();
});

it("names the saved step and who needs to act when the host blocks a handoff", async () => {
  const id = "goal-pursuit:host-blocked";
  const detail: AssignmentDetail = {
    assignment: {
      assignment_id: id,
      pursuit_id: id,
      goal_id: "goal",
      goal_version: "v1",
      title: "Check the issue for the release",
      instruction: "See this through.",
      version: 4,
      status: "needs_attention",
      phase: "handoff",
      wait_reason: "WorkConflict",
      current_goal: true,
    },
    earlier_runs: [],
    jobs: [],
    active_work_id: null,
    decision_id: null,
    baseline: null,
    observation: null,
    history_limited: false,
    handoff_step:
      "Read Jira issue 100 and record its current title and status.",
    blocker: {
      reason: "Your workspace administrator needs to authorize this step.",
      resolution: "No action is needed from you.",
    },
  };
  vi.mocked(useDecision).mockReturnValue({} as ReturnType<typeof useDecision>);
  vi.spyOn(workApi, "assignment").mockResolvedValue(detail);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GoalDraftProvider>
        <WorkAssignment id={id} onOpenGoal={vi.fn()} onOpenEvidence={vi.fn()} />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  const current = within(
    await screen.findByRole("region", { name: "Current step" }),
  );
  expect(
    current.getByRole("heading", { name: detail.handoff_step }),
  ).toBeVisible();
  expect(current.getByRole("status")).toHaveTextContent("Blocked");
  expect(current.getByText(detail.blocker!.reason)).toBeVisible();
  expect(current.getByText(detail.blocker!.resolution)).toBeVisible();
  expect(current.queryByRole("button")).toBeNull();
});

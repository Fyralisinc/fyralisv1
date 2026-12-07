import { screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { replyRequestKey } from "./goalReplies";

const handlers = {
  loading: false,
  failed: false,
  waiting: [],
  personId: founder,
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

it("marks the exact current personal request, without assigning other people's or earlier work", () => {
  const focus = createScenario().focuses.acme;
  const view = render(
    <GoalBrief {...handlers} goal={focus.goal} focus={focus} />,
  );
  const thread = screen.getByRole("article", { name: "Executive commitment" });
  expect(within(thread).getByText("Needs you")).toBeVisible();
  expect(
    within(thread).getByRole("button", { name: /^Review blocker:/ }),
  ).toBeVisible();
  expect(
    within(
      screen.getByRole("article", { name: "Renewal signed", hidden: true }),
    ).queryByText("Needs you"),
  ).toBeNull();

  view.rerender(
    <GoalBrief
      {...handlers}
      personId="another-person"
      goal={focus.goal}
      focus={focus}
    />,
  );
  expect(screen.queryByText("Needs you")).toBeNull();
  const reassurance = screen.getByText(
    "No input requested from you in this assessment.",
  );
  expect(reassurance).toHaveTextContent(
    "No input requested from you in this assessment.",
  );
  expect(
    reassurance.compareDocumentPosition(
      screen.getByRole("article", { name: "Executive commitment" }),
    ) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();

  for (const changed of [
    { ...focus, gap: { ...focus.gap, freshness: "stale" as const } },
    { ...focus, gap: { ...focus.gap, goal_version_id: "earlier" } },
    { ...focus, goal: { ...focus.goal, status: "closed" as const } },
  ]) {
    view.rerender(
      <GoalBrief {...handlers} goal={changed.goal} focus={changed} />,
    );
    expect(screen.queryByText("Needs you")).toBeNull();
  }
  view.rerender(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      decisionAcknowledgements={[
        {
          decisionId: "recorded-choice",
          goalId: focus.goal.goal_id,
          goalVersionId: focus.goal.version_id,
          assessmentId: focus.gap.assessment_id!,
          question: "Executive backing?",
          choice: "Recorded",
        },
      ]}
    />,
  );
  expect(screen.queryByText("Needs you")).toBeNull();
  expect(
    screen.getByRole("heading", { name: "Path to completion" }),
  ).toBeVisible();
});

it("shows a request-scoped saved reply without pretending the blocked check is complete", () => {
  const focus = createScenario().focuses.acme;
  const condition = focus.gap.conditions.find((c) =>
    c.interventions?.some((i) => i.person_id === founder),
  )!;
  focus.gap.inquiry_admission = {
    status: "admitted",
    questions: [
      {
        investigation_id: "commitment",
        question: "What is confirmed?",
        resolution_need: "Executive commitment",
        materiality: "Renewal",
      },
    ],
  };
  focus.gap.clarification_replies = [
    {
      question_id: "commitment",
      text: "The review is scheduled.",
      evidence_id: "saved-reply",
      reported_at: "2026-11-03T10:00:00Z",
      request_key: replyRequestKey(condition.condition_id, 0),
    },
  ];
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  const thread = screen.getByRole("article", { name: "Executive commitment" });
  expect(within(thread).getByText("Reply saved")).toBeVisible();
  expect(within(thread).queryByText("Needs you")).toBeNull();
  expect(
    within(
      screen.getByRole("group", { name: "Goal completion map" }),
    ).getByRole("button", { name: "Reply saved Executive commitment" }),
  ).toBeVisible();
  expect(
    within(
      screen.getByRole("group", { name: "Goal completion map" }),
    ).getByRole("button", { name: "Reply saved Executive commitment" }),
  ).toHaveAccessibleDescription(`Blocked. ${condition.summary}`);
  expect(within(thread).getByText("Blocked")).toBeVisible();
  expect(
    within(thread).getByRole("button", { name: /^Review reply:/ }),
  ).toHaveAttribute(
    "data-goal-request-key",
    replyRequestKey(condition.condition_id, 0),
  );
  expect(within(thread).getByText("Your reply is saved")).toBeVisible();
});

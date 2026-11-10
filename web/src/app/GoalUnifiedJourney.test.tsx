import { screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";

const handlers = {
  loading: false,
  failed: false,
  waiting: [],
  personId: founder,
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

it("arrives with the goal and situation visible and joins native work to its exact request", async () => {
  const focus = createScenario().focuses.atlas;
  const source = vi.fn();
  render(
    <GoalDraftProvider>
      <GoalBrief
        {...handlers}
        goal={focus.goal}
        focus={focus}
        onOpenEvidence={source}
      />
    </GoalDraftProvider>,
  );
  expect(
    screen.getByText(focus.goal.desired_state, { exact: true }),
  ).toBeVisible();
  const position = screen
    .getByRole("region", { name: "Where things stand" })
    .querySelector(".brief-answer");
  expect(position).toBeVisible();
  expect(position).toHaveTextContent(focus.gap.brief!.position);
  const map = screen.getByRole("group", { name: "Goal completion map" });
  await userEvent
    .setup()
    .click(within(map).getByRole("button", { name: /Rollback verification/ }));
  const check = screen.getByRole("article", { name: "Rollback verification" });
  expect(
    within(check).getByText(focus.workstreams[0].summary),
  ).not.toBeVisible();
  expect(within(check).getByText("In progress", { exact: true })).toBeVisible();
  expect(
    within(check).getByRole("button", {
      name: `Review details: ${focus.gap.conditions.find((c) => c.label === "Rollback verification")!.interventions![0].action}`,
    }),
  ).toBeVisible();
  await waitFor(() =>
    expect(
      within(check).getByRole("button", {
        name: `Review details: ${focus.gap.conditions.find((c) => c.label === "Rollback verification")!.interventions![0].action}`,
      }),
    ).toHaveFocus(),
  );
  await userEvent
    .setup()
    .click(within(check).getByText("Work details & sources"));
  await userEvent
    .setup()
    .click(within(check).getByRole("button", { name: "Work source ↗" }));
  expect(source).toHaveBeenCalledWith("synthetic-atlas-source");
  expect(screen.queryByText("Work toward this goal")).not.toBeInTheDocument();
  expect(
    screen.queryByText("Explore next steps for this goal"),
  ).not.toBeInTheDocument();
});

it("gives the literal outcome prominence and preserves every scope sentence, including version numbers and qualifications", async () => {
  const focus = createScenario().focuses.atlas;
  const outcome = "Make Atlas available to enterprise customers.";
  const scope =
    "Validate rollback on version 1.8.0 before launch. A route choice does not approve launch.";
  focus.goal.desired_state = `${outcome} ${scope}`;
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  const description = screen.getByRole("region", { name: "Goal description" });
  expect(within(description).getByText(outcome, { exact: true })).toBeVisible();
  expect(description.querySelector(".goal-reading-points")).not.toBeVisible();
  await userEvent.setup().click(
    within(description).getByText("Scope & success criteria", {
      exact: true,
    }),
  );
  expect(description.querySelector(".goal-reading-points")).toBeVisible();
  expect(description.querySelector(".goal-reading-points")).toHaveTextContent(
    scope,
  );
});

it("uses explicit coverage links and keeps unmatched work at goal scope without repeating every unknown check", async () => {
  const focus = createScenario().focuses.atlas;
  focus.workstreams[0].target_condition_ids = [];
  focus.workstreams.push({
    ...focus.workstreams[0],
    workstream_id: "goal-wide",
    title: "Cross-team release coordination",
    target_condition_ids: ["old-condition"],
    evolution: [],
    evolution_available: false,
  });
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  await userEvent
    .setup()
    .click(
      within(
        screen.getByRole("group", { name: "Goal completion map" }),
      ).getByRole("button", { name: /Rollback verification/ }),
    );
  const check = screen.getByRole("article", { name: "Rollback verification" });
  expect(
    within(check).getByText(focus.workstreams[0].summary),
  ).not.toBeVisible();
  expect(within(check).getByText("In progress", { exact: true })).toBeVisible();
  expect(
    within(check).queryByText("Cross-team release coordination"),
  ).not.toBeInTheDocument();
  await userEvent
    .setup()
    .click(screen.getByText("Other recorded work", { exact: true }));
  expect(screen.getByText("Cross-team release coordination")).toBeVisible();
  expect(
    screen.queryByText("Completion coverage", { exact: true }),
  ).not.toBeInTheDocument();
});

it("shows a real goal-wide suggestion in the working region without attaching it to an arbitrary check or clearing writing", async () => {
  const focus = createScenario().focuses.acme;
  focus.gap.conditions.forEach((c) => {
    c.interventions = [];
  });
  focus.latest_next = {
    goal_id: focus.goal.goal_id,
    goal_version_id: focus.goal.version_id,
    gap_assessment_id: focus.gap.assessment_id!,
    run_id: "suggestion",
    status: "completed",
    freshness: "current",
    replayed: false,
    answer: {
      goal_next: {
        status: "ready",
        recommendation: {
          type: "action",
          statement: "Bring the renewal parties together",
          rationale: "Resolve the open renewal conditions.",
          intended_effect: "Agree the renewal path.",
        },
      },
    },
  };
  render(
    <GoalDraftProvider>
      <GoalBrief {...handlers} goal={focus.goal} focus={focus} />
    </GoalDraftProvider>,
  );
  const path = screen.getByRole("region", { name: "Path to completion" });
  expect(
    within(path).getByText("Bring the renewal parties together"),
  ).toBeVisible();
  const suggestion = within(path).getByRole("region", {
    name: "Suggested next action for this goal",
  });
  expect(suggestion.closest("[data-goal-condition]")).toBeNull();
  const user = userEvent.setup();
  await user.click(
    within(suggestion).getByRole("button", { name: "Review next step" }),
  );
  await user.click(within(suggestion).getByText("Prepare a message to share"));
  await user.clear(within(suggestion).getByRole("textbox"));
  await user.type(
    within(suggestion).getByRole("textbox"),
    "Private recommendation draft",
  );
  await user.click(
    within(
      screen.getByRole("group", { name: "Goal completion map" }),
    ).getByRole("button", { name: /Renewal signed/ }),
  );
  expect(within(suggestion).getByRole("textbox")).toHaveValue(
    "Private recommendation draft",
  );
});

it("keeps a work blocker visible and offers no empty work disclosure when no linked records were returned", () => {
  const focus = createScenario().focuses.acme;
  const condition = focus.gap.conditions.find((c) => c.status === "blocked")!;
  focus.workstreams = [];
  focus.execution_coverage = [
    {
      gap_condition_id: condition.condition_id,
      label: condition.label,
      coverage: "uncovered",
      workstream_ids: [],
      blocker_summary: "The required recovery owner has not been recorded.",
    },
  ];
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  const check = screen.getByRole("article", { name: condition.label });
  expect(
    within(check).getByText(
      "The required recovery owner has not been recorded.",
    ),
  ).toBeVisible();
  expect(
    within(check).queryByText("Work details & sources"),
  ).not.toBeInTheDocument();
});

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { fixtureFocus, fixtureWaiting } from "../data/fixture";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";
import { HomeGoalCard } from "./HomeGoalCard";
import type { HomeAgendaEntry } from "./homeAttention";

it("keeps one primary action and all independent same-worded requests accessible", async () => {
  const focus = fixtureFocus("atlas");
  const checks = focus.gap.conditions
    .filter((c) => c.status !== "satisfied")
    .slice(0, 2);
  const interventions = checks.map((c, index) => ({
    person_id: "founder",
    kind: "confirm" as const,
    action: "Confirm the current review.",
    reason: `Independent request ${index + 1}.`,
    intended_effect: "Confirm this check.",
    priority: "next" as const,
    priority_reason: "Saved priority.",
    evidence_ids: c.evidence_ids,
    conditionId: c.condition_id,
    interventionIndex: 0,
  }));
  const entry: HomeAgendaEntry = {
    goal: focus.goal,
    requests: [fixtureWaiting[0]],
    action: {
      goal: focus.goal,
      gap: focus.gap,
      scope: "personal",
      relationship: "You own this goal",
      relationshipSources: [],
      interventions,
      checks,
      kind: "blocked",
    },
  };
  const onOpenDecision = vi.fn();
  const onOpenGoal = vi.fn();
  const view = render(
    <GoalDraftProvider>
      <HomeGoalCard entry={entry} onOpenGoal={onOpenGoal} />
    </GoalDraftProvider>,
  );
  expect(screen.getAllByRole("button")).toHaveLength(1);
  expect(screen.getByText("3 requests")).toBeVisible();
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", {
      name: `Open goal: ${focus.goal.desired_state}`,
    }),
  );
  expect(onOpenGoal).toHaveBeenCalledWith(focus.goal.goal_id, {
    kind: "decision",
    id: fixtureWaiting[0].item_id,
  });
  focus.gap = {
    ...focus.gap,
    freshness: "current",
    conditions: checks.map((check, index) => ({
      ...check,
      interventions: [interventions[index]],
    })),
  };
  view.rerender(
    <GoalDraftProvider>
      <GoalBrief
        goal={focus.goal}
        focus={focus}
        personId="founder"
        loading={false}
        failed={false}
        waiting={entry.requests}
        onRetry={vi.fn()}
        onOpenEvidence={vi.fn()}
        onOpenDecision={onOpenDecision}
      />
    </GoalDraftProvider>,
  );
  await user.click(
    screen.getByRole("button", {
      name: `Review decision: ${fixtureWaiting[0].title}`,
    }),
  );
  expect(onOpenDecision).toHaveBeenCalledWith(fixtureWaiting[0].item_id);
  const replies = screen.getAllByRole("button", {
    name: "Review confirmation: Confirm the current review.",
  });
  expect(replies).toHaveLength(checks.length);
  for (let i = 0; i < replies.length; i++) {
    await user.click(replies[i]);
    expect(screen.getByLabelText("What to check")).toHaveValue(
      checks[i].condition_id,
    );
    await user.click(screen.getByRole("button", { name: "Close follow-up" }));
  }
});

it("retains an independent next suggestion beside a decision without a second primary action", async () => {
  const focus = fixtureFocus("atlas");
  const entry: HomeAgendaEntry = {
    goal: focus.goal,
    requests: [fixtureWaiting[0]],
    action: {
      goal: focus.goal,
      gap: focus.gap,
      scope: "company",
      relationship: "Company context",
      relationshipSources: [],
      interventions: [],
      checks: [],
      kind: "next",
      next: {
        text: "Review the separate recovery plan.",
        reason: "Saved evidence.",
        sources: [],
        personal: false,
      },
    },
  };
  const onOpenGoal = vi.fn();
  const view = render(<HomeGoalCard entry={entry} onOpenGoal={onOpenGoal} />);
  expect(screen.getAllByRole("button")).toHaveLength(1);
  await userEvent
    .setup()
    .click(
      screen.getByRole("button", {
        name: `Open goal: ${focus.goal.desired_state}`,
      }),
    );
  expect(onOpenGoal).toHaveBeenCalledWith(focus.goal.goal_id, {
    kind: "decision",
    id: fixtureWaiting[0].item_id,
  });
  focus.gap = { ...focus.gap, freshness: "current" };
  view.rerender(
    <GoalBrief
      goal={focus.goal}
      focus={focus}
      personalNext={entry.action!.next}
      loading={false}
      failed={false}
      waiting={entry.requests}
      onRetry={vi.fn()}
      onOpenEvidence={vi.fn()}
      onOpenDecision={vi.fn()}
    />,
  );
  expect(
    screen.getByRole("button", {
      name: `Review decision: ${fixtureWaiting[0].title}`,
    }),
  ).toBeVisible();
  expect(
    screen.getByRole("region", { name: "Suggested next action for this goal" }),
  ).toBeVisible();
  expect(screen.getByText("Review the separate recovery plan.")).toBeVisible();
});

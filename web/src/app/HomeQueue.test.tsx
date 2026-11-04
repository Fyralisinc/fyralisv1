import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { fixtureFocus, fixtureWaiting } from "../data/fixture";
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
  const onFollowUp = vi.fn();
  const view = render(
    <HomeGoalCard
      entry={entry}
      onOpenDecision={onOpenDecision}
      onOpenGoal={vi.fn()}
      onFollowUp={onFollowUp}
    />,
  );
  expect(
    view.container.querySelectorAll(".home-primary-step .home-request-action"),
  ).toHaveLength(1);
  for (const button of screen.queryAllByRole("button", {
    name: "Review confirmation: Confirm the current review.",
  })) {
    expect(button).not.toBeVisible();
  }
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", {
      name: `Review decision: ${fixtureWaiting[0].title}`,
    }),
  );
  expect(onOpenDecision).toHaveBeenCalledWith(fixtureWaiting[0].item_id);
  await user.click(screen.getByText(/Other requests/));
  const replies = screen.getAllByRole("button", {
    name: "Review confirmation: Confirm the current review.",
  });
  expect(replies).toHaveLength(checks.length);
  for (let i = 0; i < replies.length; i++) {
    await user.click(replies[i]);
    expect(onFollowUp).toHaveBeenNthCalledWith(
      i + 1,
      checks[i].condition_id,
      0,
    );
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
  const view = render(
    <HomeGoalCard
      entry={entry}
      onOpenDecision={vi.fn()}
      onOpenGoal={onOpenGoal}
      onFollowUp={vi.fn()}
    />,
  );
  expect(
    view.container.querySelectorAll(".home-primary-step .home-request-action"),
  ).toHaveLength(1);
  const next = view.container.querySelector<HTMLButtonElement>(
    'button[aria-label="Review next move: Review the separate recovery plan."]',
  )!;
  expect(next).not.toBeNull();
  expect(next).not.toBeVisible();
  await userEvent.setup().click(screen.getByText(/More for this goal/));
  expect(screen.getByText("Review the separate recovery plan.")).toBeVisible();
  await userEvent.setup().click(next);
  expect(onOpenGoal).toHaveBeenCalledWith(focus.goal.goal_id);
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, screen } from "@testing-library/react";
import { renderProduct as render } from "../test/render";
import { expect, it, vi } from "vitest";
import { fixtureWaiting } from "../data/fixture";
import { createScenario } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { GoalFollowUp } from "./GoalFollowUp";
import {
  GoalDraftProvider,
  useGoalDraft,
  useUnsavedGoalDrafts,
} from "./GoalDrafts";
import { allGoalChecksMet, currentGoalConditions } from "./goalStructure";

const handlers = {
  loading: false,
  failed: false,
  waiting: [],
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
  findNext: { pending: false, run: vi.fn() },
};
it("all met checks end the work prompt, while an independent decision stays actionable", () => {
  const focus = createScenario().focuses.pipeline;
  const view = render(
    <GoalBrief {...handlers} goal={focus.goal} focus={focus} />,
  );
  expect(screen.getByText("All saved checks are met")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Find next move" }),
  ).not.toBeInTheDocument();
  view.rerender(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      waiting={[
        {
          ...fixtureWaiting[0],
          item_id: "independent",
          title: "Review a new proposal",
          why: "Separate recorded request",
          blocking_goal_ids: [focus.goal.goal_id],
        },
      ]}
    />,
  );
  expect(
    screen.getByRole("button", { name: /^Review decision(?::| →)/ }),
  ).toBeVisible();
});
it("a choice newer than the assessment withdraws current blocked counts and generic follow-ups, then a new assessment restores current checks", () => {
  const focus = createScenario().focuses.atlas;
  const receipts = [
    {
      decisionId: "choice",
      goalId: focus.goal.goal_id,
      goalVersionId: focus.goal.version_id,
      assessmentId: focus.gap.assessment_id!,
      question: "Route?",
      choice: "Standard",
    },
  ];
  expect(
    currentGoalConditions(focus.goal, focus.gap).some(
      (c) => c.status === "blocked",
    ),
  ).toBe(true);
  expect(currentGoalConditions(focus.goal, focus.gap, receipts)).toEqual([]);
  expect(
    currentGoalConditions(
      focus.goal,
      { ...focus.gap, assessment_id: "new" },
      receipts,
    ).length,
  ).toBeGreaterThan(0);
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      decisionAcknowledgements={receipts}
    />,
  );
  expect(
    screen.queryByRole("button", { name: /Follow up on/ }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Find next move" }),
  ).not.toBeInTheDocument();
});
it("team work stays optional, and stale or closed checks cannot establish closure", () => {
  const focus = createScenario().focuses.retention;
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  expect(screen.getByText("No request for you is recorded")).toBeVisible();
  expect(
    screen.queryByRole("region", { name: "Your next move" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("region", { name: "Suggested next action for this goal" }),
  ).toBeVisible();
  const met = createScenario().focuses.pipeline;
  expect(allGoalChecksMet(met.goal, met.gap)).toBe(true);
  expect(allGoalChecksMet(met.goal, { ...met.gap, freshness: "stale" })).toBe(
    false,
  );
  expect(allGoalChecksMet({ ...met.goal, status: "closed" }, met.gap)).toBe(
    false,
  );
});
it("preparation starts with saved context and keeps message drafting optional", () => {
  const focus = createScenario().focuses.acme;
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <GoalFollowUp goal={focus.goal} gap={focus.gap} onClose={vi.fn()} />
    </QueryClientProvider>,
  );
  expect(
    screen.getByRole("region", { name: "Context for this step" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Copy follow-up" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByText("Draft a message"));
  expect(screen.getByLabelText("Follow-up message")).toBeVisible();
});
function DraftProbe() {
  const [value, setValue, saved] = useGoalDraft("test", "", (value) =>
    Boolean(value.trim()),
  );
  const unsaved = useUnsavedGoalDrafts();
  return (
    <>
      <input
        aria-label="Draft"
        value={value}
        onChange={(event) => setValue(event.target.value)}
      />
      <button onClick={saved}>Save</button>
      <span>{unsaved ? "Unsent" : "Saved"}</span>
    </>
  );
}
it("unsent work prevents unload, then successful save releases protection without losing the text", () => {
  const view = render(
    <GoalDraftProvider>
      <DraftProbe />
    </GoalDraftProvider>,
  );
  fireEvent.change(screen.getByLabelText("Draft"), {
    target: { value: "My unfinished thought" },
  });
  const blocked = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(blocked);
  expect(blocked.defaultPrevented).toBe(true);
  fireEvent.click(screen.getByText("Save"));
  const allowed = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(allowed);
  expect(allowed.defaultPrevented).toBe(false);
  expect(screen.getByLabelText("Draft")).toHaveValue("My unfinished thought");
  view.unmount();
  render(
    <GoalDraftProvider>
      <DraftProbe />
    </GoalDraftProvider>,
  );
  expect(screen.getByLabelText("Draft")).toHaveValue("");
});

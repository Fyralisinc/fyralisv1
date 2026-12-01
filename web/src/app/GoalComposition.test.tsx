import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { fixtureFocus } from "../data/fixture";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";

vi.mock("./GoalWorkLaunch", () => ({
  GoalWorkLaunch: () => (
    <section aria-label="Work for this goal">Existing job details</section>
  ),
}));
vi.mock("./GoalConversation", () => ({ GoalConversation: () => null }));

it("puts the human need before execution without Ask and keeps each repeated action's exact check reachable", async () => {
  const data = fixtureFocus("atlas");
  data.gap = {
    ...data.gap,
    goal_version_id: data.goal.version_id,
    assessment_id: "current",
    freshness: "current",
    brief: {
      title: "Review release",
      position: "The current report needs review.",
      evidence_ids: [],
    },
    conditions: [
      {
        condition_id: "tests",
        label: "Matching tests",
        status: "blocked",
        summary: "The tests name the old revision.",
        evidence_ids: [],
        interventions: [
          {
            person_id: "founder",
            kind: "act",
            action: "Prepare the release review",
            reason: "Current tests are missing.",
            intended_effect: "Match code and tests.",
            priority: "now",
            priority_reason: "Review is blocked.",
            evidence_ids: [],
          },
        ],
      },
      {
        condition_id: "reviewer",
        label: "Named reviewer",
        status: "unknown",
        summary: "The reviewer is unknown.",
        evidence_ids: [],
        interventions: [
          {
            person_id: "founder",
            kind: "confirm",
            action: "Prepare the release review",
            reason: "Confirm the reviewer explicitly.",
            intended_effect: "Attribute the review.",
            priority: "now",
            priority_reason: "Review is blocked.",
            evidence_ids: [],
          },
        ],
      },
      {
        condition_id: "independent",
        label: "Separate approval",
        status: "unsatisfied",
        summary: "Independent obligation.",
        evidence_ids: [],
        interventions: [
          {
            person_id: "founder",
            kind: "act",
            action: "Review the separate approval",
            reason: "This is a distinct request.",
            intended_effect: "Resolve its own approval.",
            priority: "next",
            priority_reason: "Separate review.",
            evidence_ids: [],
          },
        ],
      },
    ],
  };
  data.workstreams = [];
  data.latest_next = null;
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        <GoalBrief
          goal={data.goal}
          focus={data}
          personId="founder"
          loading={false}
          failed={false}
          waiting={[]}
          canAsk={false}
          onOpenEvidence={vi.fn()}
          onOpenDecision={vi.fn()}
          onRetry={vi.fn()}
        />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  const need = screen.getByRole("region", { name: "Path to completion" });
  const work = screen.getByRole("region", { name: "Work for this goal" });
  expect(
    need.compareDocumentPosition(work) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(within(need).getAllByText("Prepare the release review")).toHaveLength(
    1,
  );
  const map = screen.getByRole("group", { name: "Goal completion map" });
  await user.click(
    within(map).getByRole("button", { name: /Separate approval/ }),
  );
  expect(
    within(need).getByRole("button", {
      name: "Review details: Review the separate approval",
    }),
  ).toBeVisible();
  await user.click(within(map).getByRole("button", { name: /Matching tests/ }));
  const shared = screen.getByRole("article", {
    name: "Prepare the release review",
  });
  for (const details of within(shared).getAllByText("Details & sources"))
    await user.click(details);
  expect(within(need).getByText("Current tests are missing.")).toBeVisible();
  expect(
    within(need).getByText("Confirm the reviewer explicitly."),
  ).toBeVisible();
  await user.click(
    within(need).getByRole("button", {
      name: "Review blocker: Prepare the release review",
    }),
  );
  expect(screen.getByRole("dialog", { name: "Review details" })).toBeVisible();
  expect(screen.getByLabelText("What to check")).toHaveValue("tests");
  await user.click(screen.getByRole("button", { name: "Done" }));
  await user.click(
    within(need).getByRole("button", {
      name: "Review confirmation: Prepare the release review",
    }),
  );
  expect(
    screen.getByRole("dialog", { name: "Review confirmation" }),
  ).toBeVisible();
  expect(screen.getByLabelText("What to check")).toHaveValue("reviewer");
});

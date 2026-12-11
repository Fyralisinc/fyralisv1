import { screen, within, waitFor } from "@testing-library/react";
import { renderProduct as render } from "../test/render";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fixtureCompany, fixtureFocus, fixtureWaiting } from "../data/fixture";
import { GoalHome } from "./GoalHome";
import { PersonalGoalHome } from "./PersonalGoalHome";
import { DecisionRequests } from "./DecisionRequests";
import { GoalBrief } from "./GoalBrief";
import { currentGoalConditions, savedGoalCondition } from "./goalStructure";

const events = () => ({
  onRetry: vi.fn(),
  onOpenGoal: vi.fn(),
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onAsk: vi.fn(),
});
const assessed = () => {
  const focus = structuredClone(fixtureFocus("atlas"));
  focus.gap.freshness = "current";
  focus.gap.conditions[1].status = "unknown";
  focus.gap.conditions.reverse();
  return focus;
};

describe("attention uses saved facts and leads to action", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/");
    HTMLElement.prototype.scrollIntoView = vi.fn();
  });

  it("reveals a bounded request list and moves focus to the next request", async () => {
    const items = Array.from({ length: 5 }, (_, index) => ({
      ...fixtureWaiting[0],
      item_id: `request-${index}`,
      title: `Request ${index + 1}`,
    }));
    render(<DecisionRequests items={items} onOpen={vi.fn()} />);
    const region = screen.getByRole("region", {
      name: "Decisions requested from you",
    });
    expect(within(region).getAllByRole("article")).toHaveLength(3);
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Show more requests (2)" }));
    expect(within(region).getAllByRole("article")).toHaveLength(5);
    await waitFor(() =>
      expect(
        within(region).getAllByRole("button", {
          name: /^Open decision:/,
        })[3],
      ).toHaveFocus(),
    );
  });
  it("excludes old, mismatched, unassessed and closed checks from current attention", () => {
    const { goal, gap } = assessed();
    expect(currentGoalConditions(goal, gap)).toHaveLength(2);
    expect(currentGoalConditions(goal, { ...gap, freshness: "stale" })).toEqual(
      [],
    );
    expect(
      currentGoalConditions(goal, { ...gap, freshness: "unavailable" }),
    ).toEqual([]);
    expect(
      currentGoalConditions(goal, { ...gap, goal_version_id: "old" }),
    ).toEqual([]);
    expect(
      currentGoalConditions(goal, { ...gap, assessment_id: null }),
    ).toEqual([]);
    expect(currentGoalConditions({ ...goal, status: "closed" }, gap)).toEqual(
      [],
    );
  });
  it("shows assessment processing in lists without reclassifying stale checks as current", () => {
    const { goal, gap } = assessed();
    for (const [refresh_state, expected] of [
      ["pending", "Assessment queued"],
      ["running", "Updating assessment"],
      ["failed", "Assessment stopped"],
    ] as const) {
      const updating = { ...gap, freshness: "stale" as const, refresh_state };
      expect(savedGoalCondition(goal, updating)).toBe(expected);
      expect(currentGoalConditions(goal, updating)).toEqual([]);
      expect(
        savedGoalCondition(goal, { ...updating, goal_version_id: "old" }),
      ).toBe("Progress unknown");
      expect(savedGoalCondition({ ...goal, status: "closed" }, updating)).toBe(
        "Closed",
      );
    }
  });
  it("filters exact blocked goals without inventing parent blockage and preserves the selected filter", async () => {
    const focus = assessed();
    const company = {
      ...fixtureCompany,
      goal_gaps: [{ goal_id: focus.goal.goal_id, gap: focus.gap }],
    };
    const handlers = events();
    render(
      <GoalHome
        company={company}
        waiting={[]}
        loading={false}
        failed={false}
        preview={false}
        {...handlers}
      />,
    );
    const user = userEvent.setup();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Filter company goals" }),
      "blocked",
    );
    const cards = within(
      screen.getByRole("region", { name: "Company goal list" }),
    );
    expect(cards.getAllByRole("article")).toHaveLength(1);
    expect(cards.getByText("Blocked")).toBeVisible();
    expect(new URLSearchParams(location.search).get("filter")).toBe("blocked");
    await user.click(
      cards.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    expect(handlers.onOpenGoal).toHaveBeenCalledWith("atlas");
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Filter company goals" }),
      "verification",
    );
    expect(cards.getAllByRole("article")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent(
      "does not mean the work is blocked",
    );
  });
  it("keeps an independent decision actionable during a personal read and recovers its own failure", async () => {
    const handlers = events();
    const retry = vi.fn();
    const props = {
      ...handlers,
      onBrowseCompany: vi.fn(),
      loading: true,
      failed: false,
      waiting: fixtureWaiting,
      onRetryWaiting: retry,
    };
    const view = render(<PersonalGoalHome {...props} waitingFailed />);
    expect(screen.queryByText(fixtureWaiting[0].title)).not.toBeInTheDocument();
    await userEvent
      .setup()
      .click(
        within(
          screen.getByRole("region", { name: "Decisions requested from you" }),
        ).getByRole("button", { name: "Try again" }),
      );
    expect(retry).toHaveBeenCalledOnce();
    view.rerender(<PersonalGoalHome {...props} />);
    await waitFor(() =>
      expect(
        screen.getByRole("region", { name: "Decisions requested from you" }),
      ).toHaveFocus(),
    );
    expect(screen.getByText(fixtureWaiting[0].title)).toBeVisible();
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: /^Open decision:/ }));
    expect(handlers.onOpenDecision).toHaveBeenCalledWith(
      fixtureWaiting[0].item_id,
    );
  });
  it("goes from overview directly to the blocker and opens its exact follow-up", async () => {
    const focus = assessed();
    render(
      <GoalBrief
        goal={focus.goal}
        focus={focus}
        loading={false}
        failed={false}
        waiting={[]}
        {...events()}
      />,
    );
    const user = userEvent.setup();
    const review = within(
      screen.getByRole("article", { name: "Legal approval" }),
    )
      .getByText("Legal approval", { exact: true })
      .closest("summary")!;
    await user.click(screen.getByRole("button", { name: "1 blocked" }));
    const checks = screen.getByRole("region", { name: "Path to completion" });
    await waitFor(() => expect(review).toHaveFocus());
    expect(review.closest("details")).toHaveAttribute("open");
    expect(within(checks).getAllByRole("listitem")[0]).toHaveTextContent(
      "Legal approval",
    );
    // A private draft is optional; a blocker does not assign work to this viewer.
    expect(
      screen.getByRole("button", {
        name: "Draft follow-up for Legal approval",
      }),
    ).toBeVisible();
    expect(
      screen.getByText("No input requested from you in this assessment."),
    ).toBeVisible();
  });
});

import { screen, within } from "@testing-library/react";
import { renderProduct as render } from "../test/render";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fixtureCompany, fixtureFocus, fixtureWaiting } from "../data/fixture";
import { GoalHome } from "./GoalHome";
import { PersonalGoalHome } from "./PersonalGoalHome";
import { goalStructure, savedGoalCondition } from "./goalStructure";
import type { PersonalGoals } from "../model";

const handlers = () => ({
  onRetry: vi.fn(),
  onOpenGoal: vi.fn(),
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onAsk: vi.fn(),
});

describe("grouped goals and shared personal progress", () => {
  beforeEach(() => window.history.replaceState({}, "", "/"));
  it("filters recorded decision relationships without treating unknown progress as a request", async () => {
    const events = handlers();
    render(
      <GoalHome
        company={fixtureCompany}
        loading={false}
        failed={false}
        waiting={fixtureWaiting}
        preview={false}
        {...events}
      />,
    );
    const user = userEvent.setup();
    await user.click(screen.getByText("More filters", { exact: true }));
    await user.click(
      screen.getByRole("button", { name: "Needs your decision" }),
    );
    expect(new URLSearchParams(window.location.search).get("filter")).toBe(
      "decisions",
    );
    const cards = within(
      screen.getByRole("region", { name: "Company goal list" }),
    ).getAllByRole("article");
    for (const card of cards)
      await user.click(within(card).getByText("More for this goal"));
    expect(
      cards.every(
        (card) =>
          within(card).queryAllByRole("button", {
            name: /Your decision|Decision on supporting work/,
          }).length > 0,
      ),
    ).toBe(true);
    await user.click(
      screen.getAllByRole("button", {
        name: /Your decision|Decision on supporting work/,
      })[0],
    );
    expect(events.onOpenDecision).toHaveBeenCalledWith(
      fixtureWaiting[0].item_id,
    );
  });
  it("groups recorded supporting goals, surfaces child decisions, and searches across levels", async () => {
    const events = handlers();
    const user = userEvent.setup();
    render(
      <GoalHome
        company={fixtureCompany}
        loading={false}
        failed={false}
        waiting={fixtureWaiting}
        preview={false}
        {...events}
      />,
    );
    const cards = screen.getByRole("region", { name: "Company goal list" });
    expect(within(cards).getAllByRole("article")).toHaveLength(7);
    expect(screen.getByRole("button", { name: "All goals" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(screen.getByText("More filters", { exact: true }));
    await user.click(screen.getByRole("button", { name: "Grouped" }));
    expect(new URLSearchParams(window.location.search).get("filter")).toBe(
      "grouped",
    );
    expect(within(cards).getAllByRole("article")).toHaveLength(1);
    expect(
      screen.queryByRole("region", { name: "Decisions requested from you" }),
    ).not.toBeInTheDocument();
    await user.click(within(cards).getByText("More for this goal"));
    expect(
      screen.getByRole("button", { name: /Decision on supporting work/ }),
    ).toBeVisible();
    await user.click(screen.getByText("2 direct supporting goals"));
    await user.click(
      screen.getByRole("button", { name: /Enterprise Growth is repeatable/ }),
    );
    expect(events.onOpenGoal).toHaveBeenLastCalledWith("growth");
    await user.type(screen.getByLabelText("Search Goals"), "Atlas");
    expect(
      screen.getByRole("button", {
        name: "Open Atlas is live for enterprise customers",
      }),
    ).toBeVisible();
    await user.clear(screen.getByLabelText("Search Goals"));
    await user.click(screen.getByRole("button", { name: "All goals" }));
    expect(within(cards).getAllByRole("article")).toHaveLength(7);
  });

  it.each(["search=missing", "filter=pinned"])(
    "keeps recovery after the server returns zero records for %s",
    async (browse) => {
      window.history.replaceState({}, "", `/?${browse}`);
      const events = handlers();
      const empty = {
        ...fixtureCompany,
        goal_index: { goals: [], next_cursor: null },
        goal_gaps: [],
      };
      const view = render(
        <GoalHome
          company={empty}
          loading={false}
          failed={false}
          waiting={[]}
          preview={false}
          {...events}
        />,
      );
      expect(
        screen.queryByText(/No Goals are visible yet/),
      ).not.toBeInTheDocument();
      await userEvent
        .setup()
        .click(screen.getByRole("button", { name: "Show all goals" }));
      expect(
        new URLSearchParams(window.location.search).get("search"),
      ).toBeNull();
      expect(
        new URLSearchParams(window.location.search).get("filter"),
      ).toBeNull();
      view.rerender(
        <GoalHome
          company={fixtureCompany}
          loading={false}
          failed={false}
          waiting={[]}
          preview={false}
          {...events}
        />,
      );
      expect(
        screen.getByRole("button", {
          name: "Open Atlas is live for enterprise customers",
        }),
      ).toBeVisible();
    },
  );

  it("describes a pinned search miss as a search problem without suggesting the pin is missing", () => {
    window.history.replaceState({}, "", "/?filter=pinned&search=missing");
    render(
      <GoalHome
        company={fixtureCompany}
        loading={false}
        failed={false}
        waiting={[]}
        preview={false}
        {...handlers()}
      />,
    );
    expect(
      screen.getByRole("heading", { name: "No goals match “missing”" }),
    ).toBeVisible();
    expect(
      screen.getByText("Try another search or show all company goals."),
    ).toBeVisible();
    expect(
      screen.queryByText("Pin a goal from its details to find it here."),
    ).toBeNull();
  });

  it("keeps an opened assessed Goal reachable while the initial catalog is incomplete", async () => {
    window.history.replaceState({}, "", "/?filter=assessed");
    const events = handlers();
    const opened = fixtureFocus("atlas");
    const partial = {
      ...fixtureCompany,
      goal_index: {
        goals: fixtureCompany.goal_index.goals.filter(
          (goal) => goal.goal_id !== "atlas",
        ),
        next_cursor: "more",
      },
    };
    const view = render(
      <GoalHome
        company={partial}
        lastOpened={opened}
        loading
        failed={false}
        waiting={[]}
        preview={false}
        {...events}
      />,
    );
    const link = screen.getByRole("button", {
      name: "Atlas is live for enterprise customers →",
    });
    await userEvent.setup().click(link);
    expect(events.onOpenGoal).toHaveBeenCalledWith("atlas");
    view.rerender(
      <GoalHome
        company={fixtureCompany}
        lastOpened={opened}
        loading
        failed={false}
        waiting={[]}
        preview={false}
        {...events}
      />,
    );
    expect(screen.queryByText("Last opened ·")).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Checking for updates · your current view stays available.",
      ),
    ).toBeVisible();
  });

  it("does not label or cite an assessment of a different Goal version", async () => {
    const data = fixtureFocus("atlas");
    const goal = {
      ...data.goal,
      version_id: "new-goal-version",
      source_evidence_ids: ["current-goal-source"],
    };
    const events = handlers();
    render(
      <GoalHome
        company={{
          ...fixtureCompany,
          goal_index: { goals: [goal], next_cursor: null },
          goal_gaps: [{ goal_id: goal.goal_id, gap: data.gap }],
        }}
        loading={false}
        failed={false}
        waiting={[]}
        preview={false}
        {...events}
      />,
    );
    expect(screen.getByText("Progress unknown")).toBeVisible();
    expect(screen.queryByText("Earlier assessment")).not.toBeInTheDocument();
    expect(screen.getByText("No progress assessment saved yet.")).toBeVisible();
    const user = userEvent.setup();
    await user.click(screen.getByText("More for this goal"));
    await user.click(screen.getByRole("button", { name: "Read source ↗" }));
    expect(events.onOpenEvidence).toHaveBeenCalledWith("current-goal-source");
  });

  it("keeps a child visible until its parent is loaded and ignores closed relationships", () => {
    const atlas = fixtureCompany.goal_index.goals.find(
      (goal) => goal.goal_id === "atlas",
    )!;
    expect(
      goalStructure([atlas], fixtureCompany.graph).childIds.has("atlas"),
    ).toBe(false);
    const closed = {
      ...fixtureCompany.graph,
      relations: fixtureCompany.graph.relations.map((r) => ({
        ...r,
        status: "closed",
      })),
    };
    expect(
      goalStructure(fixtureCompany.goal_index.goals, closed).childIds.size,
    ).toBe(0);
  });

  it("opens the shared goal directly without a personal review and keeps stale status explicit", async () => {
    const focus = fixtureFocus("atlas");
    const data: PersonalGoals = {
      configured: true,
      view: null,
      person_id: "founder",
      core: {
        person_name: "Founder",
        publication_sequence: 1,
        coverage: "Recorded links only.",
        graph: { relations: [], routes: [] },
        items: [
          {
            goal: focus.goal,
            gap: focus.gap,
            latest_next: focus.latest_next ?? null,
            relevance: [
              {
                kind: "participant",
                related_goal_id: null,
                relation_type: null,
                rationale: null,
              },
            ],
          },
        ],
      },
    };
    const open = vi.fn();
    render(
      <PersonalGoalHome
        data={data}
        loading={false}
        failed={false}
        waiting={[]}
        onRetry={vi.fn()}
        onOpenGoal={open}
        onOpenSource={vi.fn()}
        onOpenDecision={vi.fn()}
        onBrowseCompany={vi.fn()}
      />,
    );
    await userEvent.setup().click(screen.getByText("Other goals"));
    expect(screen.getByText(/Earlier assessment/)).toBeVisible();
    expect(screen.queryByText("Suggested next move")).not.toBeInTheDocument();
    expect(
      screen.getByRole("main", { name: "Your relevant goals" }),
    ).toBeVisible();
    await userEvent.setup().click(
      screen.getByRole("button", {
        name: "Open Atlas is live for enterprise customers",
      }),
    );
    expect(open).toHaveBeenCalledWith("atlas");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("never turns satisfied child conditions into parent achievement or uses another version's assessment", () => {
    const focus = fixtureFocus("atlas");
    const gap = {
      ...focus.gap,
      freshness: "current" as const,
      conditions: [
        {
          condition_id: "c",
          label: "Ready",
          summary: "Ready",
          status: "satisfied" as const,
          evidence_ids: [],
        },
      ],
    };
    expect(savedGoalCondition(focus.goal, gap)).toBe("Conditions met");
    expect(
      savedGoalCondition({ ...focus.goal, version_id: "new-version" }, gap),
    ).toBe("Progress unknown");
  });
});

it("distinguishes an unavailable current assessment from a goal never assessed", () => {
  const data = fixtureFocus("atlas");
  data.gap = {
    goal_version_id: data.goal.version_id,
    freshness: "unavailable",
    refresh_state: "idle",
    text: null,
    conditions: [],
  };
  render(
    <GoalHome
      company={{
        ...fixtureCompany,
        goal_index: { goals: [data.goal], next_cursor: null },
        goal_gaps: [{ goal_id: data.goal.goal_id, gap: data.gap }],
      }}
      loading={false}
      failed={false}
      waiting={[]}
      preview={false}
      {...handlers()}
    />,
  );
  expect(screen.getByText(/A current assessment is unavailable/)).toBeVisible();
  expect(
    screen.queryByText("No progress assessment saved yet."),
  ).not.toBeInTheDocument();
});

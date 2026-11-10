import { useState } from "react";
import { screen, within, waitFor } from "@testing-library/react";
import { renderProduct as render } from "../test/render";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fixtureCompany, fixtureFocus, fixtureWaiting } from "../data/fixture";
import type { PersonalGoals } from "../model";
import { PersonalGoalHome } from "./PersonalGoalHome";
import { GoalDraftProvider } from "./GoalDrafts";
import { GoalBrief } from "./GoalBrief";
import { homeAttention, type GoalAttentionIntent } from "./homeAttention";

function records(): PersonalGoals {
  const focus = structuredClone(fixtureFocus("atlas"));
  focus.gap.freshness = "current";
  focus.gap.conditions[1].status = "unknown";
  focus.gap.conditions.forEach((condition) => {
    condition.interventions = [
      {
        person_id: "founder",
        kind: "confirm",
        reason: `Confirm ${condition.label} with its owner.`,
        action: `Check ${condition.label}.`,
        intended_effect: "Establish the next launch step.",
        priority: "next",
        priority_reason: "Timing needs confirmation.",
        evidence_ids: condition.evidence_ids,
      },
    ];
  });
  focus.gap.conditions.reverse();
  return {
    configured: true,
    person_id: "founder",
    view: null,
    core: {
      person_name: "Founder",
      publication_sequence: 1,
      coverage: "Recorded links only.",
      graph: focus.graph,
      items: [
        {
          goal: focus.goal,
          gap: focus.gap,
          latest_next: focus.latest_next!,
          relevance: [
            {
              kind: "owner",
              related_goal_id: null,
              relation_type: null,
              rationale: null,
            },
          ],
        },
      ],
    },
  };
}
const handlers = () => ({
  loading: false,
  failed: false,
  waiting: [],
  onRetry: vi.fn(),
  onOpenGoal: vi.fn(),
  onOpenSource: vi.fn(),
  onOpenDecision: vi.fn(),
  onBrowseCompany: vi.fn(),
});

// Component proof keeps the native review/draft custody while Home delegates to Goal.
function AttentionJourney({
  data,
  events,
  waiting = [],
}: {
  data: PersonalGoals;
  events: ReturnType<typeof handlers>;
  waiting?: typeof fixtureWaiting;
}) {
  const [opened, setOpened] = useState(false);
  const [attention, setAttention] = useState<GoalAttentionIntent>();
  const item = data.core!.items[0];
  const focus = {
    ...fixtureFocus(item.goal.goal_id),
    goal: item.goal,
    gap: item.gap,
  };
  return opened ? (
    <>
      <button onClick={() => setOpened(false)}>Back to Home</button>
      <GoalBrief
        goal={item.goal}
        focus={focus}
        personId={data.person_id ?? undefined}
        attention={attention}
        onAttentionHandled={() => setAttention(undefined)}
        loading={false}
        failed={false}
        waiting={waiting}
        onRetry={events.onRetry}
        onOpenEvidence={events.onOpenSource}
        onOpenDecision={events.onOpenDecision}
      />
    </>
  ) : (
    <PersonalGoalHome
      data={data}
      {...events}
      waiting={waiting}
      onOpenGoal={(id, target) => {
        events.onOpenGoal(id, target);
        if (target) setAttention({ goalId: id, target, request: Date.now() });
        setOpened(true);
      }}
    />
  );
}

describe("Home makes supported intervention directly available", () => {
  beforeEach(() => {
    HTMLElement.prototype.scrollIntoView = vi.fn();
  });
  it("opens the Goal then its exact saved check, preserving edits and returning focus", async () => {
    const events = handlers();
    const data = records();
    const user = userEvent.setup();
    render(
      <GoalDraftProvider>
        <AttentionJourney data={data} events={events} />
      </GoalDraftProvider>,
    );
    await user.click(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    const open = screen.getByRole("button", {
      name: "Review confirmation: Check Legal approval.",
    });
    await user.click(open);
    await user.click(screen.getByText("More context"));
    expect(
      within(
        screen.getByRole("region", { name: "Context for this step" }),
      ).getByText("The launch exception still needs Legal approval."),
    ).toBeVisible();
    expect(
      within(
        screen.getByRole("dialog", { name: "Review confirmation" }),
      ).getByText("Check Legal approval.", { selector: "strong" }),
    ).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Read original update 1 ↗" }),
    );
    expect(events.onOpenSource).toHaveBeenCalledWith("atlas-legal-review");
    await user.click(screen.getByText("Draft a message"));
    expect(screen.getByLabelText("What to check")).toHaveValue(
      "atlas-gap-1:condition:1",
    );
    expect(
      screen.getByRole("button", { name: "Copy follow-up" }),
    ).toBeEnabled();
    await user.click(screen.getByText("Change check or add a name"));
    await user.type(
      screen.getByRole("textbox", { name: "Who would you like to ask?" }),
      "Alex",
    );
    const draft = screen.getByRole("textbox", { name: "Follow-up message" });
    await user.clear(draft);
    await user.type(draft, "Could you confirm the next Legal review?");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(open).toHaveFocus());
    await user.click(open);
    expect(
      screen.getByRole("textbox", { name: "Follow-up message" }),
    ).toHaveValue("Could you confirm the next Legal review?");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Back to Home" }));
    await user.click(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    await user.click(
      screen.getByRole("button", {
        name: "Review confirmation: Check Legal approval.",
      }),
    );
    expect(
      screen.getByRole("textbox", { name: "Follow-up message" }),
    ).toHaveValue("Could you confirm the next Legal review?");
    expect(events.onOpenGoal).toHaveBeenCalledTimes(2);
  });
  it("withdraws the attention entry after a failed Home read and completes corrected retry", async () => {
    const events = handlers();
    const data = records();
    const user = userEvent.setup();
    const view = render(<PersonalGoalHome data={data} {...events} />);
    expect(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    ).toBeVisible();
    view.rerender(<PersonalGoalHome data={data} {...events} failed />);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(
      screen.queryByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    ).toBeNull();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(events.onRetry).toHaveBeenCalledOnce();
    view.rerender(<PersonalGoalHome data={data} {...events} />);
    await user.click(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    expect(events.onOpenGoal).toHaveBeenCalledWith(
      "atlas",
      expect.objectContaining({
        kind: "condition",
        id: "atlas-gap-1:condition:1",
      }),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("shows decision input and affected goal without hiding other checks on that goal", async () => {
    const events = handlers();
    const data = records();
    const user = userEvent.setup();
    render(
      <AttentionJourney data={data} events={events} waiting={fixtureWaiting} />,
    );
    const requests = within(
      screen.getByRole("article", {
        name: "Atlas is live for enterprise customers",
      }),
    );
    expect(requests.getByText(fixtureWaiting[0].why)).toBeVisible();
    expect(
      requests.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    ).toBeVisible();
    expect(requests.queryByText("Decision context")).toBeNull();
    await user.click(
      requests.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    expect(events.onOpenGoal).toHaveBeenCalledWith("atlas", {
      kind: "decision",
      id: fixtureWaiting[0].item_id,
    });
    await user.click(
      screen.getByRole("button", {
        name: `Review decision: ${fixtureWaiting[0].title}`,
      }),
    );
    expect(events.onOpenDecision).toHaveBeenCalledWith(
      fixtureWaiting[0].item_id,
    );
    await user.click(
      screen.getByRole("button", {
        name: "Review confirmation: Check Rollback verification.",
      }),
    );
    await user.click(screen.getByText("More context"));
    const condition = data.core!.items[0].gap.conditions.find(
      (item) => item.label === "Rollback verification",
    )!;
    expect(condition.status).toBe("unknown");
    expect(
      within(
        screen.getByRole("region", { name: "Context for this step" }),
      ).getByText(condition.summary),
    ).toBeVisible();
    await user.click(screen.getByText("Draft a message"));
    expect(screen.getByLabelText("What to check")).toHaveValue(
      "atlas-gap-1:condition:2",
    );
  });
  it("offers saved company assessments when personal connections are empty without inventing personal actions", async () => {
    const data = records();
    const item = data.core!.items[0];
    const company = {
      ...fixtureCompany,
      goal_gaps: [{ goal_id: item.goal.goal_id, gap: item.gap }],
      goal_index: { ...fixtureCompany.goal_index, next_cursor: "more" },
    };
    const onReadCompanyContext = vi.fn();
    render(
      <PersonalGoalHome
        onReadCompanyContext={onReadCompanyContext}
        data={{ ...data, core: { ...data.core!, items: [] } }}
        companyRecords={company}
        {...handlers()}
      />,
    );
    expect(onReadCompanyContext).not.toHaveBeenCalled();
    await userEvent
      .setup()
      .click(screen.getByText("Browse saved company context", { exact: true }));
    await waitFor(() => expect(onReadCompanyContext).toHaveBeenCalledOnce());
    expect(
      screen.queryByRole("button", { name: /Review confirmation:/ }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("group", { name: "Saved company assessments" }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Explore company goals →" }),
    ).toBeVisible();
    expect(
      screen.getByText(
        "Company records, shown without a personal priority ranking.",
      ),
    ).toBeVisible();
    for (const freshness of ["stale", "unavailable", "unassessed"] as const)
      expect(
        homeAttention({
          ...data,
          core: {
            ...data.core!,
            items: [{ ...item, gap: { ...item.gap, freshness } }],
          },
        }),
      ).toEqual([]);
  });
  it.each(["loading", "failed"])(
    "does not mistake a %s personal read for missing connections",
    (state) => {
      render(
        <PersonalGoalHome
          {...handlers()}
          loading={state === "loading"}
          failed={state === "failed"}
          companyRecords={fixtureCompany}
        />,
      );
      expect(
        screen.queryByRole("region", { name: "Saved company assessments" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByText(
          /Your personal goal connections haven’t been established yet/,
        ),
      ).not.toBeInTheDocument();
      expect(
        screen.getByRole(state === "failed" ? "alert" : "status"),
      ).toHaveTextContent(
        state === "failed"
          ? "Your personal goals couldn’t be loaded"
          : "Reading your goals",
      );
    },
  );
  it("explains an empty company fallback when saved assessments belong to earlier Goal versions", async () => {
    const data = records();
    const item = data.core!.items[0];
    render(
      <PersonalGoalHome
        {...handlers()}
        data={{ ...data, core: { ...data.core!, items: [] } }}
        companyRecords={{
          ...fixtureCompany,
          goal_index: { ...fixtureCompany.goal_index, goals: [item.goal] },
          goal_gaps: [
            {
              goal_id: item.goal.goal_id,
              gap: { ...item.gap, goal_version_id: "earlier-goal-version" },
            },
          ],
        }}
      />,
    );
    await userEvent
      .setup()
      .click(screen.getByText("Browse saved company context", { exact: true }));
    const context = within(
      screen.getByRole("group", { name: "Saved company assessments" }),
    );
    expect(
      context.getByText(
        "No saved assessments are available in these loaded records.",
      ),
    ).toBeVisible();
    expect(context.getAllByRole("button")).toHaveLength(1);
    expect(
      context.getByRole("button", { name: "Explore company goals →" }),
    ).toBeVisible();
  });
  it("keeps owned but unassigned checks out of personal attention and retires resolved interventions", () => {
    const data = records();
    const item = data.core!.items[0];
    for (const condition of item.gap.conditions) condition.interventions = [];
    expect(homeAttention(data)).toEqual([]);
    const resolved = records();
    for (const condition of resolved.core!.items[0].gap.conditions)
      condition.status = "satisfied";
    expect(homeAttention(resolved)).toEqual([]);
  });
  it("bounds Home without losing access and focuses newly revealed work", async () => {
    const data = records();
    const item = data.core!.items[0];
    data.core!.items = Array.from({ length: 8 }, (_, i) => ({
      ...item,
      goal: {
        ...item.goal,
        goal_id: `g${i}`,
        version_id: `v${i}`,
        desired_state: `Controlled goal ${i}`,
      },
      gap: { ...item.gap, goal_version_id: `v${i}`, assessment_id: `a${i}` },
    }));
    render(<PersonalGoalHome data={data} {...handlers()} />);
    const region = screen.getByRole("region", {
      name: "Goals needing your attention",
    });
    expect(within(region).getAllByRole("article")).toHaveLength(3);
    await userEvent.setup().click(
      screen.getByRole("button", {
        name: "Show 3 more",
      }),
    );
    expect(within(region).getAllByRole("article")).toHaveLength(6);
    await waitFor(() =>
      expect(
        within(region).getAllByRole("button", { name: /^Open / })[3],
      ).toHaveFocus(),
    );
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Show 2 more" }));
    expect(within(region).getAllByRole("article")).toHaveLength(8);
  });
});

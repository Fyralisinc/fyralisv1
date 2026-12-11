import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import { renderProduct as render } from "../test/render";
import {
  createScenario,
  personal,
  waiting,
  company,
} from "../preview/scenario";
import { homeAgenda, homeAttention } from "./homeAttention";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";
import { PersonalGoalHome } from "./PersonalGoalHome";
import { GoalBrief } from "./GoalBrief";
import { GoalHome } from "./GoalHome";

const noop = vi.fn();
const s = createScenario();
const receipt: DecisionAcknowledgement = {
  decisionId: "atlas-route",
  goalId: "atlas",
  goalVersionId: "atlas-v1",
  assessmentId: "atlas-assessment-1",
  question: s.decisions[0].question,
  choice: s.decisions[0].options[0].description,
};

describe("a compact Home preserves meaning through a decision", () => {
  it("retains the acknowledgement in company cards and supporting-goal summaries", async () => {
    window.history.replaceState({}, "", "/?filter=all");
    render(
      <GoalHome
        company={company(s)}
        loading={false}
        failed={false}
        waiting={[]}
        preview={false}
        decisionAcknowledgements={[receipt]}
        onRetry={noop}
        onOpenGoal={noop}
        onOpenDecision={noop}
        onOpenEvidence={noop}
        onAsk={noop}
      />,
    );
    const card = within(
      screen.getByRole("article", {
        name: "Launch Atlas for enterprise customers",
      }),
    );
    expect(card.getByText("Decision recorded")).toBeVisible();
    expect(card.queryByText(s.focuses.atlas.gap.brief!.position)).toBeNull();
    expect(card.getByText(/earlier checks remain available/)).not.toBeVisible();
    await userEvent.click(card.getByText("Preview"));
    expect(card.getByText(/earlier checks remain available/)).toBeVisible();
    expect(
      screen.getByText("Decision recorded · overview needs updating"),
    ).toBeInTheDocument();
    window.history.replaceState({}, "", "/");
  });
  it("groups an explicit request with its goal without suppressing a separate intervention", () => {
    const result = homeAgenda(homeAttention(personal(s)), waiting(s), s.goals);
    expect(result.entries).toHaveLength(5);
    const atlas = result.entries.find(
      (entry) => entry.goal.goal_id === "atlas",
    )!;
    expect(atlas.requests.map((request) => request.item_id)).toEqual([
      "atlas-route",
    ]);
    expect(atlas.action?.interventions[0].action).toContain("allocation");
    expect(result.entries.flatMap((entry) => entry.requests)).toHaveLength(2);
  });
  it("keeps unknown-goal requests independent and does not duplicate a multi-goal request", () => {
    const requests = [
      ...waiting(s),
      {
        ...waiting(s)[0],
        item_id: "missing",
        blocking_goal_ids: ["not-readable"],
      },
    ];
    requests[0] = { ...requests[0], blocking_goal_ids: ["atlas", "growth"] };
    const result = homeAgenda(homeAttention(personal(s)), requests, s.goals);
    expect(result.unlinked.map((request) => request.item_id)).toEqual([
      "missing",
    ]);
    expect(
      result.entries
        .flatMap((entry) => entry.requests)
        .filter((request) => request.item_id === "atlas-route"),
    ).toHaveLength(1);
  });
  it("binds acknowledgement to the exact goal version and assessment", () => {
    const { goal, gap } = s.focuses.atlas;
    expect(decisionsAfterAssessment([receipt], goal, gap)).toHaveLength(1);
    expect(
      decisionsAfterAssessment([receipt], { ...goal, version_id: "new" }, gap),
    ).toEqual([]);
    expect(
      decisionsAfterAssessment([receipt], goal, {
        ...gap,
        assessment_id: "new",
      }),
    ).toEqual([]);
    expect(decisionsAfterAssessment([receipt], goal, undefined)).toEqual([]);
    expect(
      decisionsAfterAssessment([receipt], { ...goal, status: "closed" }, gap),
    ).toEqual([]);
  });
  it("qualifies the old assessment while retaining independent guidance and original checks", async () => {
    render(
      <GoalBrief
        goal={s.focuses.atlas.goal}
        focus={s.focuses.atlas}
        personId="synthetic-alex"
        decisionAcknowledgements={[receipt]}
        loading={false}
        failed={false}
        waiting={[]}
        onOpenEvidence={noop}
        onOpenDecision={noop}
        onRetry={noop}
      />,
    );
    expect(
      screen.getByRole("heading", { name: "Your decision is recorded" }),
    ).toBeVisible();
    expect(screen.getByText(receipt.choice)).toBeVisible();
    expect(
      screen.getByText(s.focuses.atlas.gap.brief!.position),
    ).not.toBeVisible();
    expect(
      screen.getByRole("button", {
        name: /Review details: Confirm the release engineer/,
      }),
    ).toBeVisible();
    expect(
      screen.getByText("These requirements predate your recorded decision."),
    ).toBeVisible();
    const checkMap = screen.getByRole("group", { name: "Goal completion map" });
    expect(
      within(checkMap).getByText(s.focuses.atlas.gap.conditions[1].label),
    ).toBeVisible();
    expect(s.focuses.atlas.gap.conditions[1].status).toBe("blocked");
    expect(
      screen.getByText(s.focuses.atlas.gap.conditions[1].summary, {
        selector: "p",
      }),
    ).not.toBeVisible();
    await userEvent.click(
      within(checkMap).getByRole("button", {
        name: "Blocked Certification route chosen",
      }),
    );
    expect(
      screen.getByText(s.focuses.atlas.gap.conditions[1].summary, {
        selector: "p",
      }),
    ).toBeVisible();
  });
  it("keeps other goals behind one disclosure without promoting them to personal actions", async () => {
    render(
      <PersonalGoalHome
        data={personal(s)}
        loading={false}
        failed={false}
        waiting={waiting(s)}
        onRetry={noop}
        onOpenGoal={noop}
        onOpenDecision={noop}
        onBrowseCompany={noop}
      />,
    );
    expect(
      screen.queryByRole("button", {
        name: /^Open (?:goal: )?Keep enterprise retention above 95%$/,
      }),
    ).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("Other goals"));
    expect(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Keep enterprise retention above 95%$/,
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Build 3× qualified pipeline coverage$/,
      }),
    ).toBeVisible();
    const featured = screen
      .getByRole("main", { name: "Your relevant goals" })
      .querySelector<HTMLElement>(".home-brief-reading");
    expect(featured).toBeVisible();
    const needsYou = [
      featured,
      ...within(
        screen.getByRole("region", { name: "Also needs you" }),
      ).getAllByRole("article"),
    ];
    expect(needsYou).toHaveLength(3);
    expect(new Set(needsYou).size).toBe(3);
  });
});

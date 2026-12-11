import { screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { fixtureCompany, fixtureFocus, fixtureWaiting } from "../data/fixture";
import { GoalHome } from "./GoalHome";
import { GoalBrief } from "./GoalBrief";

vi.mock("./GoalWorkLaunch", () => ({ GoalWorkLaunch: () => null }));

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company");
  HTMLElement.prototype.scrollIntoView = vi.fn();
});

it("starts as a directory and reveals each goal's secondary actions deliberately", async () => {
  const onOpenGoal = vi.fn();
  const onOpenDecision = vi.fn();
  render(
    <GoalHome
      company={fixtureCompany}
      loading={false}
      failed={false}
      waiting={fixtureWaiting}
      preview={false}
      onRetry={vi.fn()}
      onOpenGoal={onOpenGoal}
      onOpenDecision={onOpenDecision}
      onOpenEvidence={vi.fn()}
      onAsk={vi.fn()}
    />,
  );
  const user = userEvent.setup();
  const atlas = screen.getByRole("article", {
    name: "Atlas is live for enterprise customers",
  });
  expect(within(atlas).getAllByRole("button")).toHaveLength(1);
  expect(
    screen.getByRole("combobox", { name: "Filter company goals" }),
  ).toBeVisible();
  expect(
    within(
      screen.getByRole("combobox", { name: "Filter company goals" }),
    ).getByRole("option", { name: "Grouped" }),
  ).toBeInTheDocument();
  expect(screen.queryByText("Display")).not.toBeInTheDocument();
  await user.click(within(atlas).getByText("Preview"));
  await user.click(
    within(atlas).getByRole("button", { name: /Your decision/ }),
  );
  expect(onOpenDecision).toHaveBeenCalledWith(fixtureWaiting[0].item_id);
  await user.click(
    within(atlas).getByRole("button", {
      name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
    }),
  );
  expect(onOpenGoal).toHaveBeenCalledWith("atlas");
  expect(onOpenDecision).toHaveBeenCalledTimes(1);
});

it("keeps the known position readable and reveals check evidence through the existing review action", async () => {
  const focus = fixtureFocus("atlas");
  focus.gap = {
    ...focus.gap,
    assessment_id: "calm",
    freshness: "current",
    brief: {
      title: "Launch Atlas",
      position: "The release needs a route choice.",
      evidence_ids: [],
    },
    conditions: [
      {
        condition_id: "route",
        label: "Route chosen",
        status: "blocked",
        summary: "A route must be recorded.",
        evidence_ids: ["route-source"],
      },
    ],
  };
  focus.workstreams = [];
  const onOpenEvidence = vi.fn();
  render(
    <GoalBrief
      goal={focus.goal}
      focus={focus}
      loading={false}
      failed={false}
      waiting={[]}
      onOpenEvidence={onOpenEvidence}
      onOpenDecision={vi.fn()}
      onRetry={vi.fn()}
    />,
  );
  const user = userEvent.setup();
  const route = screen.getByRole("article", { name: "Route chosen" });
  expect(within(route).getByText("Route chosen")).toBeVisible();
  expect(screen.getByText("A route must be recorded.")).toBeVisible();
  await user.click(screen.getByText("How we know", { exact: true }));
  expect(screen.getByText("The release needs a route choice.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "1 blocked" }));
  expect(screen.getByText("A route must be recorded.")).toBeVisible();
  await waitFor(() =>
    expect(
      within(route).getByText("Route chosen").closest("summary"),
    ).toHaveFocus(),
  );
  await user.click(screen.getByRole("button", { name: "Source" }));
  expect(onOpenEvidence).toHaveBeenCalledWith(
    "route-source",
    expect.objectContaining({ claim: "A route must be recorded." }),
  );
});

it("presents a decision as one named request while preserving why and exact decision identity", async () => {
  const focus = fixtureFocus("atlas");
  const decision = fixtureWaiting[0];
  const onOpenDecision = vi.fn();
  render(
    <GoalBrief
      goal={focus.goal}
      focus={focus}
      loading={false}
      failed={false}
      waiting={[decision]}
      onOpenEvidence={vi.fn()}
      onOpenDecision={onOpenDecision}
      onRetry={vi.fn()}
    />,
  );
  const user = userEvent.setup();
  const requests = screen.getByRole("region", { name: "Path to completion" });
  expect(within(requests).queryByText(decision.why)).not.toBeVisible();
  await user.click(within(requests).getByText("Why this needs you"));
  expect(within(requests).getByText(decision.why)).toBeVisible();
  await user.click(
    within(requests).getByRole("button", {
      name: `Review decision: ${decision.title}`,
    }),
  );
  expect(onOpenDecision).toHaveBeenCalledWith(decision.item_id);
});

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, personal, waiting } from "../preview/scenario";
import { GoalConnections } from "./GoalConnections";
import { PersonalGoalHome } from "./PersonalGoalHome";

it("shows recorded downstream goals without merging their independent needs", async () => {
  const scenario = createScenario();
  const data = personal(scenario);
  const graph = data.core!.graph;
  graph.relations.push({
    relation_id: "atlas-supports-retention",
    child_goal_id: "atlas",
    parent_goal_id: "retention",
    relation_type: "contributes_to",
    status: "active",
  });
  graph.relations.push({
    relation_id: "closed-atlas-hiring",
    child_goal_id: "atlas",
    parent_goal_id: "hiring",
    relation_type: "required_for",
    status: "closed",
  });
  graph.relations.push({
    relation_id: "unreadable-atlas-parent",
    child_goal_id: "atlas",
    parent_goal_id: "not-readable",
    relation_type: "required_for",
    status: "active",
  });
  const onOpenGoal = vi.fn();
  const onOpenDecision = vi.fn();
  const view = render(
    <PersonalGoalHome
      data={data}
      loading={false}
      failed={false}
      waiting={waiting(scenario)}
      onRetry={vi.fn()}
      onOpenGoal={onOpenGoal}
      onOpenDecision={onOpenDecision}
      onBrowseCompany={vi.fn()}
    />,
  );
  const user = userEvent.setup();
  const queue = within(
    screen.getByRole("main", { name: "Your relevant goals" }),
  );
  expect(screen.getByRole("region", { name: "Also needs you" })).toBeVisible();
  expect(queue.getAllByRole("article")).toHaveLength(3);
  await user.click(screen.getByRole("button", { name: "Show 2 more" }));
  expect(queue.getAllByRole("article")).toHaveLength(5);
  const atlas = within(
    queue.getByRole("article", {
      name: "Launch Atlas for enterprise customers",
    }),
  );
  expect(atlas.queryByText(/checks met/)).toBeNull();
  expect(atlas.queryByText("Goal context")).toBeNull();
  expect(atlas.getByText("2 requests")).toBeVisible();
  expect(
    queue.getByText("Set the solutions lead’s offer ceiling"),
  ).toBeVisible();
  await user.click(
    atlas.getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  expect(onOpenGoal).toHaveBeenLastCalledWith("atlas", {
    kind: "decision",
    id: "atlas-route",
  });
  expect(onOpenDecision).not.toHaveBeenCalled();
  view.rerender(
    <GoalConnections
      goal={scenario.goals.find((goal) => goal.goal_id === "atlas")!}
      goals={scenario.goals}
      graph={graph}
      personal={data}
      onOpenGoal={onOpenGoal}
      onOpenSource={vi.fn()}
    />,
  );
  const connections = within(
    screen.getByRole("region", { name: "Goal connections" }),
  );
  await user.click(
    connections.getByRole("button", {
      name: "Contributes to Keep enterprise retention above 95%",
    }),
  );
  expect(onOpenGoal).toHaveBeenLastCalledWith("retention");
  expect(
    connections.queryByRole("button", { name: /Required for Hire/ }),
  ).toBeNull();
  expect(connections.queryByText("not-readable")).toBeNull();
});

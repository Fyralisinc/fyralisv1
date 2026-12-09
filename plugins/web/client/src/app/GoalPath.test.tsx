import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";
function setup(stale = false) {
  const data = structuredClone(createScenario().focuses.acme);
  data.gap.assessed_at = "2026-10-13T12:00:00Z";
  if (stale) data.gap.freshness = "stale";
  const source = vi.fn();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const view = render(
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        <GoalBrief
          goal={data.goal}
          focus={data}
          personId={founder}
          loading={false}
          failed={false}
          waiting={[]}
          onOpenEvidence={source}
          onOpenDecision={vi.fn()}
          onRetry={vi.fn()}
        />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  return { data, source, view, user: userEvent.setup() };
}
it("qualifies the saved situation quietly and keeps setup out of the working path", async () => {
  const { user } = setup(true);
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(position.querySelector(".brief-position-qualification")).toBeNull();
  const heading = within(position).getByRole("button", {
    name: "Where things stand",
  });
  expect(heading).toHaveAccessibleDescription(/Last assessed Oct 13/);
  expect(within(position).getByText(/Last assessed/)).not.toBeVisible();
  await user.hover(heading);
  expect(within(position).getByRole("tooltip")).toBeVisible();
  expect(position).not.toHaveTextContent("May be out of date");
  expect(screen.queryByRole("heading", { name: "Earlier checks" })).toBeNull();
  expect(
    screen.getByRole("heading", { name: "Path to completion" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Copy setup request" }),
  ).toBeNull();
  await user.click(screen.getByText("How we know", { exact: true }));
  expect(
    screen.getByRole("button", { name: "Copy setup request" }),
  ).toBeVisible();
});
it("makes the actual request obvious without treating every missing fact as a personal task", () => {
  const { data } = setup();
  const path = screen.getByRole("region", { name: "Path to completion" });
  expect(
    within(path).getByText("Needs your input", { exact: true }),
  ).toBeVisible();
  const map = within(path).getByRole("group", { name: "Goal completion map" });
  const selected = map.querySelector('[aria-pressed="true"]')!;
  expect(selected).toHaveTextContent("Input requested");
  const other = data.gap.conditions.find(
    (c) => !selected.textContent?.includes(c.label),
  )!;
  expect(
    within(map)
      .getByRole("button", { name: new RegExp(other.label) })
      .querySelector(".goal-picker-summary"),
  ).toHaveTextContent(other.summary);
  expect(
    within(path).getByRole("button", { name: /Review blocker:/ }),
  ).toBeVisible();
});
it("retains exact condition identity, source links and historical qualification on selection", async () => {
  const { data, user, source } = setup(true);
  const map = screen.getByRole("group", { name: "Goal completion map" });
  expect(screen.queryByText("Needs your input", { exact: true })).toBeNull();
  expect(screen.queryByText("Current input needs are unconfirmed.")).toBeNull();
  for (const condition of data.gap.conditions) {
    await user.click(
      within(map).getByRole("button", { name: new RegExp(condition.label) }),
    );
    const panel = document.querySelector(
      `[data-goal-condition="${condition.condition_id}"]`,
    )!;
    expect(panel).toBeVisible();
    expect(panel).toHaveTextContent(condition.summary);
  }
  expect(map).toHaveAttribute("data-historical", "true");
  const sourceButton = screen.queryAllByRole("button", {
    name: /^Source(?: \d+)? ↗$/,
  })[0];
  if (sourceButton) {
    await user.click(sourceButton);
    expect(source).toHaveBeenCalled();
  }
});

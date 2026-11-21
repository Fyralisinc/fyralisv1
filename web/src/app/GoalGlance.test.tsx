import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";

const handlers = {
  loading: false,
  failed: false,
  waiting: [],
  personId: founder,
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

it("shows the actual current status before opening provenance and leads to the exact check", async () => {
  const focus = createScenario().focuses.atlas;
  const evidence = vi.fn();
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={evidence}
    />,
  );
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(screen.getByRole("button", { name: "1 blocked" })).toBeVisible();
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "1 blocked" }));
  const check = focus.gap.conditions.find((item) => item.status === "blocked")!;
  const article = screen.getByRole("article", { name: check.label });
  expect(within(article).getByText(check.summary)).toBeVisible();
  await user.click(within(article).getByRole("button", { name: "Source ↗" }));
  expect(evidence).toHaveBeenCalledWith(check.evidence_ids[0]);
});

it("expands the unchanged long situation without changing the assessment or inventing progress", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.conditions.forEach((check) => {
    check.status = "unknown";
    check.interventions = [];
  });
  const literal =
    "The saved records have not established the present release state. ".repeat(
      8,
    );
  focus.gap.brief!.position = literal;
  focus.gap.text = literal;
  focus.gap.answer!.segments = [];
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(
    screen
      .getByRole("group", { name: "Goal completion map" })
      .querySelectorAll("button"),
  ).toHaveLength(4);
  expect(screen.queryByRole("button", { name: "4 unconfirmed" })).toBeNull();
  expect(within(position).queryByRole("img", { name: /0 of/ })).toBeNull();
  const reading = screen.getByRole("region", {
    name: "How we know",
  });
  const expand = within(reading).getByText("How we know", {
    exact: true,
  });
  expect(expand.closest("details")).not.toHaveAttribute("open");
  await userEvent.setup().click(expand);
  expect(expand.closest("details")).toHaveAttribute("open");
  expect(reading.querySelector(".answer-segment")?.textContent).toBe(literal);
  expect(
    screen.getByRole("region", { name: "Path to completion" }),
  ).toHaveTextContent("No input requested from you in this assessment.");
});

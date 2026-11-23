import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";

it("ends an unassigned check with a named private draft action and retains writing on return", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.conditions.forEach((check) => {
    check.interventions = [];
  });
  const check = focus.gap.conditions.find((item) => item.status === "blocked")!;
  render(
    <GoalDraftProvider>
      <GoalBrief
        goal={focus.goal}
        focus={focus}
        personId={founder}
        loading={false}
        failed={false}
        waiting={[]}
        onOpenEvidence={vi.fn()}
        onOpenDecision={vi.fn()}
        onRetry={vi.fn()}
      />
    </GoalDraftProvider>,
  );
  const detail = screen.getByRole("article", { name: check.label });
  const action = within(detail).getByRole("button", {
    name: `Draft follow-up for ${check.label}`,
  });
  expect(action).toHaveClass("brief-primary");
  const source = within(detail).getAllByRole("button", {
    name: /Source|Work source/,
  })[0];
  expect(
    source.compareDocumentPosition(action) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  const user = userEvent.setup();
  await user.click(action);
  const dialog = await screen.findByRole("dialog");
  const writing = within(dialog).getByRole("textbox", {
    name: "Follow-up message",
  });
  await user.clear(writing);
  await user.type(
    writing,
    "Please confirm the latest result before we decide.",
  );
  await user.click(within(dialog).getByRole("button", { name: /Close/ }));
  await user.click(action);
  expect(
    within(await screen.findByRole("dialog")).getByRole("textbox", {
      name: "Follow-up message",
    }),
  ).toHaveValue("Please confirm the latest result before we decide.");
});

it("places an exact personal request before supporting recorded work", () => {
  const focus = createScenario().focuses.atlas;
  render(
    <GoalBrief
      goal={focus.goal}
      focus={focus}
      personId={founder}
      loading={false}
      failed={false}
      waiting={[]}
      onOpenEvidence={vi.fn()}
      onOpenDecision={vi.fn()}
      onRetry={vi.fn()}
    />,
  );
  const check = focus.gap.conditions.find((item) =>
    item.interventions?.some((request) => request.person_id === founder),
  )!;
  const map = screen.getByRole("group", { name: "Goal completion map" });
  expect(
    within(map).getByRole("button", { name: new RegExp(check.label) }),
  ).toHaveAttribute("aria-pressed", "true");
  const detail = screen.getByRole("article", { name: check.label });
  const input = detail.querySelector(".goal-thread-input")!;
  const work = detail.querySelector(".goal-linked-work");
  expect(work).not.toBeNull();
  expect(
    input.compareDocumentPosition(work!) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
});

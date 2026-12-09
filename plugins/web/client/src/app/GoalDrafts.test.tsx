import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { GoalDraftProvider, useGoalDraft } from "./GoalDrafts";

function Editor({ label, basis }: { label: string; basis: string }) {
  const [text, setText] = useGoalDraft(basis, "Saved next move");
  return (
    <input
      aria-label={label}
      value={text}
      onChange={(event) => setText(event.target.value)}
    />
  );
}

it("synchronizes simultaneously mounted Home/detail drafts and isolates a changed assessment", async () => {
  const user = userEvent.setup();
  const view = render(
    <GoalDraftProvider>
      <Editor label="Home" basis="person:goal:assessment:1" />
      <Editor label="Detail" basis="person:goal:assessment:1" />
      <Editor label="New assessment" basis="person:goal:assessment:2" />
    </GoalDraftProvider>,
  );
  await user.clear(screen.getByLabelText("Home"));
  await user.type(screen.getByLabelText("Home"), "First draft");
  expect(screen.getByLabelText("Detail")).toHaveValue("First draft");
  await user.clear(screen.getByLabelText("Detail"));
  await user.type(screen.getByLabelText("Detail"), "Corrected draft");
  expect(screen.getByLabelText("Home")).toHaveValue("Corrected draft");
  expect(screen.getByLabelText("New assessment")).toHaveValue(
    "Saved next move",
  );
  view.unmount();
  render(
    <GoalDraftProvider>
      <Editor label="New session" basis="person:goal:assessment:1" />
    </GoalDraftProvider>,
  );
  expect(screen.getByLabelText("New session")).toHaveValue("Saved next move");
});

import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { GoalUpdates } from "./GoalUpdates";

const account =
  "Authenticated local execution of the reviewed method; draft " +
  "a".repeat(64) +
  "; " +
  "Original checked evidence. ".repeat(20);
let shownAccount = account;
beforeEach(() => {
  shownAccount = account;
});
vi.mock("./useProductData", () => ({
  useOperation: () => true,
  useStateContext: () => ({
    isLoading: false,
    isError: false,
    hasNextPage: false,
    data: {
      state_changes: [
        {
          change_id: "record:1",
          object_id: "alpen",
          object_name: "Alpen",
          current_statement: shownAccount,
          previous_statement: null,
          occurred_at: "2026-10-29T12:00:00Z",
          evidence_ids: ["source:1"],
          goal_impacts: [],
        },
      ],
      capabilities: [],
      complete: true,
    },
  }),
}));

it("labels an attributed State record honestly and preserves the exact account/source/context", async () => {
  const source = vi.fn();
  const ask = vi.fn();
  render(
    <GoalUpdates
      failed={false}
      onOpenGoal={vi.fn()}
      onRead={vi.fn()}
      onOpenEvidence={source}
      onAsk={ask}
    />,
  );
  expect(await screen.findByRole("heading", { name: "Alpen" })).toBeVisible();
  expect(
    screen.queryByRole("heading", { name: /Authenticated local execution/ }),
  ).toBeNull();
  expect(screen.getByText("Saved company record")).toBeVisible();
  fireEvent.click(screen.getByText("Read full update", { exact: true }));
  expect(
    screen.getByText(
      (_, element) =>
        element?.tagName === "P" && element.textContent === account,
    ),
  ).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Read source ↗" }));
  expect(source).toHaveBeenCalledWith("source:1");
  fireEvent.click(screen.getByRole("button", { name: "✦ Ask about this" }));
  expect(ask).toHaveBeenCalledWith(
    expect.objectContaining({ label: "Alpen", text: account }),
  );
});

it("uses the literal business update as its title and labels its recorded date", async () => {
  shownAccount = "Maya confirmed the renewal review for October 20.";
  render(
    <GoalUpdates
      failed={false}
      onOpenGoal={vi.fn()}
      onRead={vi.fn()}
      onOpenEvidence={vi.fn()}
      onAsk={vi.fn()}
    />,
  );
  expect(
    await screen.findByRole("heading", { name: shownAccount }),
  ).toBeVisible();
  expect(
    screen.getByText("Alpen", { selector: ".feed-subject" }),
  ).toBeVisible();
  expect(screen.getByText(/Added to Fyralis/)).toBeVisible();
});

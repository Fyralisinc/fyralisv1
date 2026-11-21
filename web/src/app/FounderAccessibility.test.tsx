import { getAskReturn } from '../test/askSurface';
import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderProduct } from "../test/render";
import { App } from "./App";
import { HomeGoalCard } from "./HomeGoalCard";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";

afterEach(() => vi.unstubAllGlobals());

it("names the single Home action concisely and provides its complete supporting description", () => {
  const open = vi.fn();
  const goal = createPreviewApi().data.focuses.acme.goal;
  renderProduct(
    <HomeGoalCard
      entry={{
        goal,
        requests: [
          {
            item_id: "decision-1",
            user_object_id: "founder",
            type: "decision",
            title: "Review the recovery commitments.",
            why: "The customer is waiting for executive backing.",
            blocking_goal_ids: ["acme"],
            authority_binding_id: "review-authority",
            required_input: "Choose a route",
            created_at: "2026-11-09T00:00:00Z",
          },
        ],
      }}
      onOpenGoal={open}
    />,
  );
  const action = screen.getByRole("button", {
    name: "Open goal: Keep Acme’s renewal on track",
  });
  expect(action).toHaveAccessibleDescription(
    "Review the recovery commitments. The customer is waiting for executive backing.",
  );
  expect(screen.getAllByRole("button")).toHaveLength(1);
  fireEvent.click(action);
  expect(open).toHaveBeenCalledExactlyOnceWith("acme", {
    kind: "decision",
    id: "decision-1",
  });
});

it("keeps Goal Ask's name concise, describes its retained draft and exposes the working shortcut", async () => {
  window.history.replaceState({}, "", "/?goal=acme");
  useUI.setState({
    section: "goals",
    selectedGoalId: "acme",
    inspectorOpen: true,
    askOpen: false,
    utility: undefined,
  });
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", vi.fn(preview.fetch));
  renderProduct(<App />);
  const launcher = await screen.findByRole("button", {
    name: "Ask Fyralis about Keep Acme’s renewal on track",
  });
  fireEvent.click(launcher);
  const input = await screen.findByRole("textbox", {
    name: "Ask Fyralis",
  });
  fireEvent.change(input, {
    target: { value: "Keep my original question for Maya." },
  });
  fireEvent.click(getAskReturn(/^← /));
  expect(launcher).toHaveAccessibleName(
    "Ask Fyralis about Keep Acme’s renewal on track",
  );
  expect(launcher).toBeVisible();
  expect(launcher).toHaveAttribute("aria-keyshortcuts", "Control+K Meta+K");
  fireEvent.click(launcher);
  expect(
    await screen.findByRole("textbox", { name: "Ask Fyralis" }),
  ).toHaveValue("Keep my original question for Maya.");
  expect(
    within(screen.getByRole("main", { name: "Goal detail",hidden:true })).getByRole(
      "heading",
      { level: 1,hidden:true },
    ),
  ).toHaveTextContent("Keep Acme’s renewal on track");
});

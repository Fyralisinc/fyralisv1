import { screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { renderProduct } from "../test/render";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  sessionStorage.clear();
  HTMLElement.prototype.scrollIntoView = vi.fn();
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());

it("keeps a single native next-action path beside requests and returns from optional tools without losing writing", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  const focus = preview.data.focuses.atlas;
  const generated = focus.latest_next;
  focus.latest_next = null;
  const fetch = vi.fn((path: RequestInfo | URL, init?: RequestInit) => {
    if (
      String(path) === "/api/goals/atlas/next/resolve" &&
      init?.method === "POST"
    )
      focus.latest_next = generated;
    return preview.fetch(path, init);
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  renderProduct(<App />);
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await screen.findByRole("region", { name: "Where things stand" });
  const next = screen.getByRole("region", {
    name: "Suggested next action for this goal",
  });
  expect(
    screen.getAllByRole("button", { name: "Find next move" }),
  ).toHaveLength(1);
  await user.click(
    within(next).getByRole("button", { name: "Find next move" }),
  );
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([path, init]) =>
          String(path) === "/api/goals/atlas/next/resolve" &&
          init?.method === "POST",
      ),
    ).toBe(true),
  );
  const [, issued] = fetch.mock.calls.find(
    ([path, init]) =>
      String(path) === "/api/goals/atlas/next/resolve" &&
      init?.method === "POST",
  )!;
  expect(JSON.parse(String(issued?.body))).toMatchObject({
    expected_goal_version_id: focus.goal.version_id,
    expected_gap_assessment_id: focus.gap.assessment_id,
  });
  expect(
    await within(next).findByRole("button", { name: "Review next step" }),
  ).toBeVisible();
  expect(screen.queryByText("Explore next steps")).toBeNull();
  await user.click(
    screen.getByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  );
  let review = await screen.findByRole("dialog");
  await user.click(
    within(review).getByRole("button", { name: "Prepare follow-up" }),
  );
  let writing = within(review).getByRole("textbox", {
    name: "Follow-up message",
  });
  await user.clear(writing);
  await user.type(writing, "Keep the release owner’s exact qualification.");
  await user.click(within(review).getByRole("button", { name: /Close/ }));
  await user.click(screen.getByText("More goal tools"));
  await user.click(
    screen.getByRole("button", { name: "Review proposed approaches" }),
  );
  expect(
    await screen.findByRole("heading", { name: "Proposed approaches" }),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Close scenarios workspace" }),
  );
  await user.click(
    screen.getByRole("button", { name: "Review delegated permissions" }),
  );
  expect(
    await screen.findByRole("heading", { name: "Delegated permissions" }),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Close delegations workspace" }),
  );
  await user.click(
    screen.getByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  );
  review = await screen.findByRole("dialog");
  writing = within(review).getByRole("textbox", { name: "Follow-up message" });
  expect(writing).toHaveValue("Keep the release owner’s exact qualification.");
}, 15000);

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";

it("keeps the goal outcome prominent and reveals the saved assessment date on demand", async () => {
  const focus = structuredClone(createScenario().focuses.atlas);
  focus.goal.standing = "inferred";
  focus.gap.freshness = "stale";
  focus.gap.assessed_at = "2026-10-13T12:00:00Z";
  render(
    <GoalBrief
      goal={focus.goal}
      focus={focus}
      loading={false}
      failed={false}
      waiting={[]}
      onOpenEvidence={vi.fn()}
      onOpenDecision={vi.fn()}
      onRetry={vi.fn()}
    />,
  );
  expect(screen.queryByText("Proposed goal")).not.toBeInTheDocument();
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(position).not.toHaveTextContent("May be out of date");
  const trigger = within(position).getByRole("button", {
    name: "Where things stand",
  });
  const user = userEvent.setup();
  await user.click(trigger);
  const tooltip = within(position).getByRole("tooltip");
  expect(tooltip).toHaveTextContent("Last assessed");
  expect(tooltip).toHaveTextContent("Oct 13");
  await user.keyboard("{Escape}");
  expect(tooltip).not.toBeVisible();
  expect(position).toHaveTextContent("Security is approved.");
});

import { App } from "./App";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { waitFor } from "@testing-library/react";

it("puts history by goal options and keeps assessment, originals and history in one disclosure", async () => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
    askOpen: false,
    utility: undefined,
  });
  const preview = createPreviewApi();
  preview.delay(0);
  const fetcher = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const response = await preview.fetch(input, init);
      if (String(input).includes("/goals/atlas/focus")) {
        const body = await response.json();
        body.history = [{ ...body.goal, version_id: "earlier-goal-version" }];
        return new Response(JSON.stringify(body), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return response;
    },
  );
  vi.stubGlobal("fetch", fetcher);
  try {
    render(<App />);
    const detail = await screen.findByRole("main", { name: "Goal detail" });
    await within(detail).findByRole("region", { name: "Where things stand" });
    const history = within(detail).getByRole("button", {
      name: "Conversations",
    });
    expect(history.closest(".goal-detail-toolbar")).not.toBeNull();
    expect(history.querySelector("svg")).not.toBeNull();
    expect(history).toHaveAttribute("title", "Conversations");
    expect(history).toHaveTextContent("");
    const user = userEvent.setup();
    await user.click(within(detail).getByText("How we know", { exact: true }));
    const proof = within(detail).getByRole("region", { name: "How we know" });
    expect(
      within(proof).getByRole("region", { name: "Full saved assessment" }),
    ).toBeVisible();
    expect(
      within(proof).getByRole("region", { name: "Original Goal sources" }),
    ).toBeVisible();
    expect(within(proof).getByText("Goal history")).toBeVisible();
    await user.click(history);
    expect(
      await screen.findByRole("heading", { name: "Conversations" }),
    ).toBeVisible();
    await waitFor(() =>
      expect(
        fetcher.mock.calls.some(([input]) =>
          String(input).includes("/ask/threads"),
        ),
      ).toBe(true),
    );
    expect(fetcher.mock.calls.some(([, init]) => init?.method === "POST")).toBe(
      false,
    );
  } finally {
    vi.unstubAllGlobals();
  }
});

it("keeps original records reachable when the assessment read fails", async () => {
  const goal = createScenario().focuses.atlas.goal;
  render(
    <GoalBrief
      goal={goal}
      loading={false}
      failed={true}
      waiting={[]}
      goalRecord={<p>Exact original record remains here.</p>}
      onOpenEvidence={vi.fn()}
      onOpenDecision={vi.fn()}
      onRetry={vi.fn()}
    />,
  );
  await userEvent
    .setup()
    .click(screen.getByText("How we know", { exact: true }));
  expect(screen.getByText("Exact original record remains here.")).toBeVisible();
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, it, expect, vi } from "vitest";
import { App } from "./App";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function start() {
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", vi.fn(preview.fetch));
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), preview };
}
it("starts with three compact Goals and keeps the complete list and exact review reachable", async () => {
  const { user } = start();
  const home = await screen.findByRole("main", { name: "Your relevant goals" });
  await within(home).findByText("Choose Atlas’s certification route");
  expect(home.querySelectorAll(".home-action-card")).toHaveLength(3);
  expect(home.querySelector(".home-goal-overview")).toBeNull();
  expect(home.querySelector(".home-action-type")).toBeNull();
  expect(home.querySelector(".home-goal-context")).toBeNull();
  await user.click(within(home).getByRole("button", { name: "Show 2 more" }));
  expect(home.querySelectorAll(".home-action-card")).toHaveLength(5);
  await user.click(
    within(home).getByRole("button", {
      name: /^Open (?:goal: )?Get new customers to value in seven days$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: "Review confirmation: Confirm Birch’s first-value date with Maya, or tell her it is still unknown.",
    }),
  );
  expect(
    await screen.findByRole("dialog", { name: "Record confirmation" }),
  ).toBeVisible();
});

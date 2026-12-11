import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, fireEvent, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { PersonalGoalHome } from "./PersonalGoalHome";
import { createPreviewApi } from "../preview/api";
import type { PersonalGoals } from "../model";
it("UX14 shows partial understanding beside the attention list without reviving stale obligations", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  const data = (await (
    await preview.fetch("/api/company/personal-goals")
  ).json()) as PersonalGoals;
  data.core!.items.find(({ goal }) => goal.goal_id === "atlas")!.gap.freshness =
    "stale";
  const browse = vi.fn();
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <PersonalGoalHome
        data={data}
        loading={false}
        failed={false}
        waiting={[]}
        onRetry={vi.fn()}
        onOpenGoal={vi.fn()}
        onOpenDecision={vi.fn()}
        onBrowseCompany={browse}
      />
    </QueryClientProvider>,
  );
  expect(screen.getByText(/Some goals need a fresh assessment/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Browse company goals" }));
  expect(browse).toHaveBeenCalledOnce();
  const atlas = screen.queryByRole("article", {
    name: "Launch Atlas for enterprise customers",
  });
  expect(atlas).toBeNull();
  const acme = screen.getByRole("article", {
    name: "Keep Acme’s renewal on track",
  });
  const entry = within(acme).getByRole("button", {
    name: "Open goal: Keep Acme’s renewal on track",
  });
  expect(entry).toBeVisible();
  expect(entry).toHaveTextContent("Keep Acme’s renewal on track");
  expect(entry).toHaveAccessibleName("Open goal: Keep Acme’s renewal on track");
});

import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createScenario, founder } from "../preview/scenario";
import { createPreviewApi } from "../preview/api";
import { GoalBrief } from "./GoalBrief";
import { within } from "@testing-library/react";
import { WorkspaceSetupHelp } from "./WorkspaceSetupHelp";
afterEach(() => vi.restoreAllMocks());
it.each(["assessment", "capabilities"] as const)(
  "UX15 gives an actionable %s human handoff without dispatching work",
  async (need) => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    render(<WorkspaceSetupHelp need={need} />);
    expect(screen.getByText(/person who gave you access/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Copy setup request" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Request copied",
    );
    expect(writeText).toHaveBeenCalledOnce();
    expect(writeText.mock.calls[0][0]).toContain(
      need === "assessment" ? "assessment updates" : "delivery capabilities",
    );
  },
);
it("UX15 keeps the handoff copyable when clipboard access is unavailable", async () => {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText: vi.fn().mockRejectedValue(new Error("unavailable")) },
  });
  render(<WorkspaceSetupHelp need="assessment" />);
  fireEvent.click(screen.getByRole("button", { name: "Copy setup request" }));
  expect(
    (
      (await screen.findByRole("textbox", {
        name: "Copy this request",
      })) as HTMLTextAreaElement
    ).value,
  ).toContain("Please enable assessment updates");
});

it("UX15 puts one setup handoff beside an unassessed Goal position, before supporting detail", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", preview.fetch);
  const focus = structuredClone(createScenario().focuses.onboarding);
  focus.gap = {
    ...focus.gap,
    assessment_id: null,
    freshness: "unavailable",
    conditions: [],
    brief: undefined,
    answer: undefined,
    refresh_state: "idle",
    clarification_replies: [],
  };
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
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
    </QueryClientProvider>,
  );
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(
    within(position).getByRole("button", { name: "Copy setup request" }),
  ).toBeVisible();
  expect(
    screen.getAllByRole("button", { name: "Copy setup request", hidden: true }),
  ).toHaveLength(1);
  vi.unstubAllGlobals();
});

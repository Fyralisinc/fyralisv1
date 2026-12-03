import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { goalTitle } from "./goalPresentation";

afterEach(() => vi.unstubAllGlobals());
it("keeps the title-only Ask fallback usable before a direct Goal has loaded", () => {
  // Direct links have no cached catalog record when the private draft is created.
  expect(
    goalTitle({ desired_state: "this goal" } as Parameters<
      typeof goalTitle
    >[0]),
  ).toBe("this goal");
});
it.each([false, true])(
  "keeps the Ask title aligned with the cached visible goal while focus loads, mismatched=%s",
  async (mismatched) => {
    window.history.replaceState({}, "", "/?view=company&goal=acme");
    HTMLElement.prototype.scrollIntoView = vi.fn();
    useUI.setState({
      section: "goals",
      selectedGoalId: "acme",
      inspectorOpen: true,
      askOpen: false,
      selectedDecisionId: undefined,
      selectedWorkId: undefined,
      utility: undefined,
    });
    const preview = createPreviewApi();
    preview.delay(0);
    const goal = preview.data.goals.find((g) => g.goal_id === "acme")!;
    goal.desired_state =
      "Close the Acme renewal after the executive sponsor reviews the recovery plan and agrees the customer call commitments.";
    preview.data.focuses.acme.goal.desired_state = goal.desired_state;
    preview.data.focuses.acme.gap.brief!.title = "Renew Acme";
    if (mismatched)
      preview.data.focuses.acme.gap.goal_version_id = "earlier-version";
    let release!: (response: Response) => void;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      String(input).includes("/goals/acme/focus")
        ? new Promise<Response>((resolve) => {
            release = resolve;
          })
        : preview.fetch(input, init),
    );
    vi.stubGlobal(
      "EventSource",
      class extends EventTarget {
        close() {}
      },
    );
    const client = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    // Navigation can retain an authorized catalog overview; a direct Goal read no
    // longer fetches the full catalog just to populate this fallback.
    client.setQueryData(["company", "", false], {
      pages: [await (await preview.fetch("/api/company/cards")).json()],
      pageParams: [null],
    });
    render(
      <QueryClientProvider client={client}>
        <App />
      </QueryClientProvider>,
    );
    const title = mismatched ? goalTitle(goal) : "Renew Acme";
    expect(
      await screen.findByRole("heading", { name: title, level: 1 }),
    ).toBeVisible();
    const user = userEvent.setup();
    await user.click(
      screen.getByRole("button", {
        name: `Ask Fyralis about ${title}`,
      }),
    );
    await user.type(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
      "Keep my thought while this opens.",
    );
    await act(async () =>
      release(await preview.fetch("/api/goals/acme/focus?context=brief")),
    );
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
      "Keep my thought while this opens.",
    );
  },
);

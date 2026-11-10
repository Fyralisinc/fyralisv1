import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { screen, within, waitFor } from "@testing-library/react";
import { renderProduct as render } from "../test/render";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fixtureCompany, fixtureFocus, fixtureWaiting } from "../data/fixture";
import { useUI } from "../state/ui";
import { App } from "./App";
import { GoalBrief } from "./GoalBrief";
import { GoalFollowUp } from "./GoalFollowUp";
import { GoalUpdates } from "./GoalUpdates";
import { goalDecisions } from "./goalStructure";
import { createPreviewApi } from "../preview/api";

describe("founder orientation, intervention and closure", () => {
  afterEach(() => vi.unstubAllGlobals());
  beforeEach(() => {
    window.history.replaceState({}, "", "/?fixture");
    useUI.setState({
      section: "goals",
      selectedGoalId: undefined,
      inspectorOpen: false,
      askOpen: false,
      selectedDecisionId: undefined,
      utility: undefined,
    });
  });

  it("carries a supporting decision from the parent card into its brief and gives a truthful receipt", async () => {
    const user = userEvent.setup();
    render(
      <QueryClientProvider
        client={
          new QueryClient({ defaultOptions: { queries: { retry: false } } })
        }
      >
        <App />
      </QueryClientProvider>,
    );
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?\$10M ARR by December 2027$/,
      }),
    );
    await user.click(
      await screen.findByRole("button", { name: /^Review decision(?::| →)/ }),
    );
    await user.click(
      await screen.findByRole("button", {
        name: /Request a formal launch exception review/,
      }),
    );
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() =>
      expect(
        screen.getByRole("button", {
          name: /Request a formal launch exception review/,
        }),
      ).toHaveFocus(),
    );
    await user.click(
      screen.getByRole("button", {
        name: /Request a formal launch exception review/,
      }),
    );
    await user.click(screen.getByRole("button", { name: "Confirm choice" }));
    const receipt = await screen.findByRole("status", {
      name: "Decision recorded",
    });
    expect(receipt).toHaveTextContent(
      "Request a formal launch exception review",
    );
    expect(receipt).toHaveTextContent("No message was sent");
    expect(
      within(receipt).getByRole("button", { name: "Copy decision to share" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("dialog", { name: "Decision workspace" }),
    ).not.toBeInTheDocument();
  });

  it("restores an unfinished personal request after returning through the company list", async () => {
    const preview = createPreviewApi();
    preview.delay(0);
    const fetch = vi.fn(preview.fetch);
    vi.stubGlobal("fetch", fetch);
    vi.stubGlobal(
      "EventSource",
      class extends EventTarget {
        close() {}
      },
    );
    window.history.replaceState({}, "", "/");
    useUI.setState({ section: "home" });
    const user = userEvent.setup();
    render(
      <QueryClientProvider
        client={
          new QueryClient({
            defaultOptions: {
              queries: { retry: false },
            },
          })
        }
      >
        <App />
      </QueryClientProvider>,
    );
    const request =
      "Review blocker: Review Maya’s recovery commitments before the October 20 renewal call.";
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
      }),
    );
    await user.click(await screen.findByRole("button", { name: request }));
    await user.click(screen.getByText("Draft a message"));
    await user.click(screen.getByText("Change check or add a name"));
    await user.type(
      screen.getByLabelText("Who would you like to ask?"),
      "Maya",
    );
    await user.clear(screen.getByLabelText("Follow-up message"));
    await user.type(
      screen.getByLabelText("Follow-up message"),
      "Could you confirm the next update?",
    );
    await user.click(screen.getByRole("button", { name: "Done" }));
    await user.click(screen.getByRole("button", { name: "Company goals" }));
    expect(
      await screen.findByRole("main", { name: "Your company goals" }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Home" }));
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
      }),
    );
    await user.click(await screen.findByRole("button", { name: request }));
    expect(screen.getByLabelText("Who would you like to ask?")).toHaveValue(
      "Maya",
    );
    expect(screen.getByLabelText("Follow-up message")).toHaveValue(
      "Could you confirm the next update?",
    );
    expect(
      fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
    ).toHaveLength(0);
  });

  it("leaves an Ask result when navigating to a different main view", async () => {
    const user = userEvent.setup();
    render(
      <QueryClientProvider
        client={
          new QueryClient({
            defaultOptions: {
              queries: { retry: false },
            },
          })
        }
      >
        <App />
      </QueryClientProvider>,
    );
    await user.click(
      (
        await screen.findAllByRole("button", { name: /Ask about your company/ })
      )[0],
    );
    await user.type(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
      "What changed?{Enter}",
    );
    expect(
      await screen.findByRole("main", { name: "Ask result" }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Home" }));
    expect(
      screen.queryByRole("main", { name: "Ask result" }),
    ).not.toBeInTheDocument();
  });

  it("supports an explicit current-step confirmation and blocks the same path for stale assessments", async () => {
    const user = userEvent.setup();
    const data = fixtureFocus("atlas");
    data.gap = { ...data.gap, freshness: "current" };
    const accept = vi.fn();
    const props = {
      goal: data.goal,
      focus: data,
      loading: false,
      failed: false,
      waiting: [],
      onOpenEvidence: vi.fn(),
      onOpenDecision: vi.fn(),
      onRetry: vi.fn(),
      acceptNext: { pending: false, run: accept },
    };
    const view = render(<GoalBrief {...props} />);
    expect(
      screen.queryByRole("button", { name: "Open question" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("region", {
        name: "Suggested next action for this goal",
      }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Review next step" }));
    await user.click(screen.getByRole("button", { name: "Open question" }));
    expect(accept).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Open question" }));
    await user.click(screen.getByRole("button", { name: "Open question" }));
    expect(accept).toHaveBeenCalledOnce();
    view.rerender(
      <GoalBrief
        {...props}
        focus={{ ...data, gap: { ...data.gap, freshness: "stale" } }}
      />,
    );
    expect(
      screen.queryByRole("button", { name: "Open question" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Review next step" }),
    ).not.toBeInTheDocument();
  });

  it("prepares an editable dated follow-up without inventing a recipient or sending", async () => {
    const user = userEvent.setup();
    const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
    const data = fixtureFocus("atlas");
    render(<GoalFollowUp goal={data.goal} gap={data.gap} onClose={vi.fn()} />);
    await user.click(screen.getByText("Draft a message"));
    const button = screen.getByRole("button", { name: "Copy follow-up" });
    expect(button).toBeEnabled();
    expect(
      (screen.getByLabelText("Follow-up message") as HTMLTextAreaElement).value,
    ).toContain("what’s the latest on");
    await user.click(screen.getByText("Change check or add a name"));
    await user.type(
      screen.getByLabelText("Who would you like to ask?"),
      "Maya",
    );
    await user.selectOptions(
      screen.getByLabelText("What to check"),
      data.gap.conditions[1].condition_id,
    );
    expect(
      (screen.getByLabelText("Follow-up message") as HTMLTextAreaElement).value,
    ).toContain(data.gap.conditions[1].label);
    await user.clear(screen.getByLabelText("Follow-up message"));
    await user.type(
      screen.getByLabelText("Follow-up message"),
      "Maya, could you confirm the next update?",
    );
    await user.selectOptions(
      screen.getByLabelText("What to check"),
      data.gap.conditions[0].condition_id,
    );
    await user.selectOptions(
      screen.getByLabelText("What to check"),
      data.gap.conditions[1].condition_id,
    );
    expect(screen.getByLabelText("Follow-up message")).toHaveValue(
      "Maya, could you confirm the next update?",
    );
    await user.click(button);
    expect(copy).toHaveBeenCalledWith(
      "Maya, could you confirm the next update?",
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "delivery and replies aren’t tracked here",
    );
  });

  it("groups updates by goal, keeps the latest and opens its goal instead of creating an endless feed", async () => {
    const user = userEvent.setup();
    const open = vi.fn();
    const read = vi.fn();
    const original = fixtureCompany.material_changes[0];
    const company = {
      ...fixtureCompany,
      material_changes: Array.from({ length: 500 }, (_, index) => ({
        ...original,
        change_id: `change-${index}`,
        summary: "long record ".repeat(100),
        occurred_at: `2026-09-${index % 2 ? "18" : "19"}T00:00:00Z`,
      })),
    };
    render(
      <GoalUpdates
        company={company}
        onOpenGoal={open}
        onRead={read}
        failed={false}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Goal updates" }));
    expect(await screen.findAllByRole("article")).toHaveLength(1);
    expect(screen.getByText(/500 recorded updates/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Open goal →" }));
    expect(open).toHaveBeenCalledWith(original.goal_id);
    await user.click(screen.getByRole("button", { name: "Mark latest read" }));
    expect(read).toHaveBeenCalledOnce();
  });

  it("keeps goal location in the URL and restores native history without losing fixture context", () => {
    useUI.getState().setSection("goals");
    useUI.getState().selectGoal("atlas");
    expect(new URLSearchParams(window.location.search).get("goal")).toBe(
      "atlas",
    );
    expect(new URLSearchParams(window.location.search).has("fixture")).toBe(
      true,
    );
    window.history.replaceState({}, "", "/?fixture&view=company&goal=growth");
    window.dispatchEvent(new PopStateEvent("popstate"));
    expect(useUI.getState().selectedGoalId).toBe("growth");
    expect(useUI.getState().inspectorOpen).toBe(true);
    expect(
      goalDecisions(
        "company",
        fixtureCompany.goal_index.goals,
        fixtureCompany.graph,
        fixtureWaiting,
      ),
    ).toHaveLength(1);
    expect(
      goalDecisions(
        "growth",
        fixtureCompany.goal_index.goals,
        fixtureCompany.graph,
        fixtureWaiting,
      ),
    ).toHaveLength(1);
  });
});

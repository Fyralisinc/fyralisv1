import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useUI } from "../state/ui";
import { App } from "./App";
import { createPreviewApi } from "../preview/api";

async function renderApp() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const result = render(
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>,
  );
  await userEvent
    .setup()
    .click(await screen.findByRole("button", { name: "All goals" }));
  return { ...result, client };
}

describe("Fyralis product shell", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });
  beforeEach(() => {
    window.history.replaceState({}, "", "/?fixture");
    useUI.setState({
      section: "goals",
      homeFilter: "all",
      selectedGoalId: undefined,
      inspectorOpen: false,
      askOpen: false,
      selectedDecisionId: undefined,
      utility: undefined,
    });
  });

  it("starts with Goals, opens a connected finding, and lets the leader inspect its sources", async () => {
    const user = userEvent.setup();
    await renderApp();
    expect(
      await screen.findByRole("main", { name: "Your company goals" }),
    ).toBeVisible();
    const cards = screen.getByRole("region", { name: "Company goal list" });
    expect(within(cards).getAllByRole("article")).toHaveLength(7);
    const companyGoal = within(cards).getByRole("article", {
      name: "$10M ARR by December 2027",
    });
    expect(within(companyGoal).getByRole("heading")).toBeVisible();
    const atlas = within(cards).getByRole("article", {
      name: "Atlas is live for enterprise customers",
    });
    await user.click(within(atlas).getByText("Preview"));
    expect(within(atlas).getByText(/Your decision/)).toBeVisible();
    const growth = within(cards).getByRole("article", {
      name: "Enterprise Growth is repeatable",
    });
    await user.click(within(growth).getByText("Preview"));
    await user.click(
      within(growth).getByRole("button", { name: /Connected finding/ }),
    );
    expect(screen.getByText("Why we are cautious")).toBeVisible();
    expect(screen.getByText("How this view formed over time")).toBeVisible();
    expect(screen.getByText("What would change our mind")).toBeVisible();
    expect(screen.getByText(/Pricing was raised in one deal/i)).toBeVisible();
    await user.click(
      screen.getByRole("button", {
        name: /growth pipeline review/,
      }),
    );
    const source = await screen.findByRole("dialog", {
      name: "Original source",
    });
    expect(
      within(source).getAllByText(
        /Enterprise pipeline is near the planned 3.1x coverage/i,
      )[0],
    ).toBeVisible();
    await waitFor(() =>
      expect(
        within(source).getByRole("button", { name: "Close source" }),
      ).toHaveFocus(),
    );
    await user.keyboard("{Escape}");
    expect(
      screen.queryByRole("dialog", { name: "Original source" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("dialog", { name: "Connected finding" }),
    ).toBeVisible();
    await waitFor(() =>
      expect(
        screen.getByRole("button", {
          name: /growth pipeline review/,
        }),
      ).toHaveFocus(),
    );
  });

  it("connects a recorded goal update to its Goal through the feed without claiming progress", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      (await screen.findAllByRole("button", { name: "Company updates" }))[0],
    );
    await user.click(screen.getByRole("button", { name: "Goal updates" }));
    const feed = await screen.findByRole("feed", {
      name: "Company updates feed",
    });
    const card = within(feed).getAllByRole("article")[0];
    await user.click(within(card).getByRole("button", { name: "Open goal →" }));
    expect(
      await screen.findByRole("region", { name: "Where things stand" }),
    ).toBeVisible();
  });

  it("returns from a Goal to the same search and expanded goal context", async () => {
    const user = userEvent.setup();
    await renderApp();
    const cards = await screen.findByRole("region", {
      name: "Company goal list",
    });
    await user.type(screen.getByLabelText("Search Goals"), "Atlas");
    const atlas = within(cards).getByRole("article", {
      name: "Atlas is live for enterprise customers",
    });
    await user.click(within(atlas).getByText("Preview"));
    await user.click(
      within(cards).getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    expect(
      await screen.findByRole("region", { name: "Where things stand" }),
    ).toBeVisible();
    expect(useUI.getState().section).toBe("goals");
    await user.click(
      screen.getByRole("button", { name: "Back to company goals" }),
    );
    expect(useUI.getState().selectedGoalId).toBeUndefined();
    expect(screen.getByLabelText("Search Goals")).toHaveValue("Atlas");
    expect(
      within(
        screen.getByRole("article", {
          name: "Atlas is live for enterprise customers",
        }),
      ).getByRole("button", { name: /Your decision/ }),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Zoom in Goals" }),
    ).not.toBeInTheDocument();
  });

  it("renders the current Goal projection and Waiting-on-You", async () => {
    const user = userEvent.setup();
    await renderApp();
    expect(
      screen.getByRole("button", { name: "Company goals" }),
    ).toHaveAttribute("aria-current", "page");
    expect(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    ).toBeVisible();
    await user.click(
      within(
        screen.getByRole("article", {
          name: "Atlas is live for enterprise customers",
        }),
      ).getByText("Preview"),
    );
    expect(
      screen.getByText(/Your decision · Choose Atlas certification route/),
    ).toBeVisible();
    await user.click(screen.getByText("About these goals"));
    expect(screen.getByText(/Shown in company record order/)).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Zoom in Goals" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Open decision requests/ }),
    ).toBeNull();
  });

  it("pins a Goal from its contextual view", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Enterprise Growth is repeatable/i,
      }),
    );
    await user.click(screen.getByText("Goal options"));
    await user.click(await screen.findByRole("button", { name: "Pin goal" }));
    expect(
      await screen.findByRole("button", { name: "Unpin goal" }),
    ).toBeVisible();
    expect(screen.getByText("Pinned. Find this goal in Pinned.")).toBeVisible();
    await user.click(screen.getByText("Goal options"));
    expect(
      screen.getByText("Pinned. Find this goal in Pinned."),
    ).not.toBeVisible();
    expect(screen.getByText("Goal pinned.")).toHaveAttribute("role", "status");
  });

  it("opens the expanded Goal view from company cards", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    );
    expect(
      await screen.findByRole("region", { name: "Where things stand" }),
    ).toHaveTextContent("Legal approval and rollback verification remain.");
    expect(
      within(
        screen.getByRole("region", { name: "Where things stand" }),
      ).getByText("Earlier assessment"),
    ).toBeVisible();
    expect(
      screen.getByRole("region", { name: "Path to completion" }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: /^Review decision(?::| →)/ }),
    ).toBeVisible();
    await user.click(screen.getByText("Goal record & sources"));
    expect(
      screen.queryByText("Inspect broader company records"),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Back to company goals" }),
    ).toBeVisible();
    await user.click(screen.getByText("Assessment & sources", { exact: true }));
    expect(
      within(
        screen.getByRole("region", { name: "Full saved assessment" }),
      ).getByRole("button", { name: "Atlas launch review ↗" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Review next step" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Refresh next" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Open question" }),
    ).not.toBeInTheDocument();
    await user.click(
      within(
        screen.getByRole("group", { name: "Goal completion map" }),
      ).getByRole("button", { name: /Rollback verification/ }),
    );
    await user.click(screen.getByText("Work details & sources"));
    const evolution = screen
      .getByText("Work details & sources")
      .closest("details")!;
    expect(
      within(evolution).getByText(/Rollback verification work started/i),
    ).toBeVisible();
    expect(
      within(evolution).getByText(
        /Rollback verification reached production testing/i,
      ),
    ).toBeVisible();
    await user.click(screen.getByText("Goal record and other context"));
    await user.click(screen.getByText("Evidence connected to this goal"));
    expect(
      await screen.findByText("The team can execute enterprise launches."),
    ).toBeVisible();
    expect(screen.getByText(/declared · Added explicitly/i)).toBeVisible();
  });

  it("does not offer commitment against an earlier assessment", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    );
    expect(
      screen.queryByRole("button", { name: "Review next step" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Open question" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByText("Goal record & sources"));
    expect(
      screen.queryByRole("button", { name: "Open question" }),
    ).not.toBeInTheDocument();
  });

  it("opens the Goal source and the decision that blocks it", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    );
    await user.click(screen.getByText("Assessment & sources", { exact: true }));
    await user.click(
      within(
        screen.getByRole("region", { name: "Full saved assessment" }),
      ).getByRole("button", { name: "Atlas launch review ↗" }),
    );
    const source = await screen.findByRole("dialog", {
      name: "Original source",
    });
    expect(source).toHaveTextContent(
      "Legal approval for the launch exception has not been recorded.",
    );
    await user.click(
      within(source).getByRole("button", { name: "Close source" }),
    );
    await user.click(
      screen.getByRole("button", { name: /^Review decision(?::| →)/ }),
    );
    const decision = await screen.findByRole("dialog", {
      name: "Decision workspace",
    });
    expect(decision).toBeVisible();
    expect(
      within(decision).getByText("Choose Atlas certification route"),
    ).toBeVisible();
    await user.click(
      within(decision).getByRole("button", {
        name: "Close decision workspace",
      }),
    );
    await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
    expect(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
    ).toHaveAttribute("placeholder", "Ask a question or share what changed…");
    expect(
      screen.getByText("Asking about: Atlas is live for enterprise customers"),
    ).toBeVisible();
    expect(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
    ).toHaveAccessibleDescription(
      "Enter to send · Shift + Enter for a new line",
    );
  });

  it("filters company cards and restores search and keyboard focus after reading a goal", async () => {
    const user = userEvent.setup();
    const { client } = await renderApp();
    const filter = await screen.findByRole("textbox", { name: "Search Goals" });
    await user.type(filter, "SOC2");
    await waitFor(() =>
      expect(client.getQueryState(["company", "SOC2", false])?.status).toBe(
        "success",
      ),
    );
    const card = screen.getByRole("button", {
      name: /^Open (?:goal: )?SOC2 readiness is established$/,
    });
    // JSDOM has no layout; represent the visible opener used by the browser guard.
    vi.spyOn(card, "getClientRects").mockReturnValue([
      {},
    ] as unknown as DOMRectList);
    await user.click(card);
    await waitFor(() =>
      expect(screen.getByRole("main", { name: "Goal detail" })).toHaveFocus(),
    );
    await user.click(
      screen.getByRole("button", { name: "Back to company goals" }),
    );
    expect(filter).toHaveValue("SOC2");
    await waitFor(() => expect(card).toHaveFocus());
    await user.clear(filter);
    await user.type(filter, "no-such-goal");
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("No goals match"),
    );
    await user.click(screen.getByRole("button", { name: "Show all goals" }));
    expect(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    ).toBeVisible();
    await user.click(screen.getByText("More filters", { exact: true }));
    await user.click(
      screen.getByRole("button", { name: "With an assessment" }),
    );
    expect(
      screen
        .getByRole("region", { name: "Company goal list" })
        .querySelectorAll("article"),
    ).toHaveLength(3);
    expect(
      screen.queryByRole("button", {
        name: /^Open (?:goal: )?SOC2 readiness is established$/,
      }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pinned" }));
    expect(screen.getByRole("status")).toHaveTextContent("No pinned goals yet");
  });

  it("commits a Waiting-on-You decision and removes it from the queue", async () => {
    const user = userEvent.setup();
    await renderApp();
    const atlas = await screen.findByRole("article", {
      name: "Atlas is live for enterprise customers",
    });
    await user.click(within(atlas).getByText("Preview"));
    await user.click(
      await screen.findByRole("button", {
        name: /Your decision · Choose Atlas certification route/,
      }),
    );
    expect(
      await screen.findByRole("dialog", { name: "Decision workspace" }),
    ).toBeVisible();
    await user.click(
      screen.getByRole("button", {
        name: /Request a formal launch exception review/i,
      }),
    );
    expect(screen.getByText("Record this choice?")).toBeVisible();
    expect(
      screen.getByRole("region", { name: "Review your choice" }),
    ).toHaveFocus();
    expect(
      screen.queryByRole("status", { name: "Decision recorded" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirm choice" }));
    expect(
      await screen.findByRole("status", { name: "Decision recorded" }),
    ).toHaveTextContent("No message was sent");
    expect(
      screen.getByRole("button", { name: "Copy decision to share" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("dialog", { name: "Decision workspace" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Home" }));
    // Known-empty Home removes the empty filter, rather than adding another step.
    expect(screen.queryByRole("button", { name: "Decisions" })).toBeNull();
    expect(
      screen.queryByRole("button", { name: /Open goal:.*Atlas/ }),
    ).toBeNull();
    expect(
      screen.getByRole("button", { name: "Browse company goals" }),
    ).toBeVisible();
  });

  it("opens a decision through the Home filter without another workspace", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(screen.getByRole("button", { name: "Home" }));
    await user.click(screen.getByRole("button", { name: "Decisions" }));
    expect(
      screen.queryByRole("dialog", { name: "waiting workspace" }),
    ).toBeNull();
    await user.click(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Atlas is live for enterprise customers$/,
      }),
    );
    await user.click(
      await screen.findByRole("button", { name: /^Review decision(?::| →)/ }),
    );
    expect(
      await screen.findByRole("dialog", { name: "Decision workspace" }),
    ).toBeVisible();
  });

  it("accepts a route scenario from its contextual workspace", async () => {
    const user = userEvent.setup();
    window.history.replaceState({}, "", "/?view=company");
    const preview = createPreviewApi();
    preview.delay(0);
    vi.stubGlobal("fetch", vi.fn(preview.fetch));
    vi.stubGlobal(
      "EventSource",
      class extends EventTarget {
        close() {}
      },
    );
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open .*Atlas/i,
      }),
    );
    await user.click(screen.getByText("More goal tools"));
    await user.click(
      await screen.findByRole("button", { name: "Review proposed approaches" }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Review proposed route" }),
    );
    expect(screen.getByText("Accept this route?")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Confirm accept" }));
    expect(await screen.findByText("accepted")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Review proposed route" }),
    ).not.toBeInTheDocument();
  });

  it("accepts delegated authority without inventing revocation rights", async () => {
    const user = userEvent.setup();
    window.history.replaceState({}, "", "/?view=company");
    const preview = createPreviewApi();
    preview.delay(0);
    vi.stubGlobal("fetch", vi.fn(preview.fetch));
    vi.stubGlobal(
      "EventSource",
      class extends EventTarget {
        close() {}
      },
    );
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open .*Atlas/i,
      }),
    );
    await user.click(screen.getByText("More goal tools"));
    await user.click(
      await screen.findByRole("button", {
        name: "Review delegated permissions",
      }),
    );
    await user.click(await screen.findByRole("button", { name: "Accept" }));
    expect(screen.getByText("Accept this delegated authority?")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Confirm accept" }));
    expect(await screen.findByText("accepted")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Revoke" }),
    ).not.toBeInTheDocument();
    expect(
      preview.requests.filter((request) => request.path.endsWith("/revoke")),
    ).toHaveLength(0);
  });

  it("acknowledges a material change and updates its unread count", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      (await screen.findAllByRole("button", { name: /Company updates/i }))[0],
    );
    await user.click(
      await screen.findByRole("button", { name: "Mark latest read" }),
    );
    expect(
      screen.queryByRole("button", { name: "Mark latest read" }),
    ).not.toBeInTheDocument();
    expect(
      (await screen.findAllByRole("button", { name: /Company updates/i }))[0],
    ).toBeVisible();
  });

  it("asks a grounded company question in context", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      (
        await screen.findAllByRole("button", {
          name: /Ask about your company/i,
        })
      )[0],
    );
    await user.type(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
      "Why is Atlas blocked?",
    );
    await user.keyboard("{Enter}");
    const answer = await screen.findByRole("main", { name: "Ask result" });
    const paragraph = answer.querySelector(".answer-segment")! as HTMLElement;
    expect(
      within(paragraph).getByText(
        /Legal review still does not establish launch or exception approval/i,
      ),
    ).toBeVisible();
    expect(screen.getByText("Why is Atlas blocked?")).toBeVisible();
    await user.click(
      within(answer).getByRole("button", { name: "Atlas launch review ↗" }),
    );
    expect(
      await screen.findByRole("dialog", { name: "Original source" }),
    ).toHaveTextContent(
      "Legal approval for the launch exception has not been recorded.",
    );
    await user.click(screen.getByRole("button", { name: "Close source" }));
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toBeVisible();
  });

  it("does not use an unrelated mock source to answer a new question", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      (
        await screen.findAllByRole("button", {
          name: /Ask about your company/i,
        })
      )[0],
    );
    await user.type(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
      "What did the board decide yesterday?",
    );
    await user.keyboard("{Enter}");
    expect(
      await screen.findByText(
        /This preview has no authored answer for that question/i,
      ),
    ).toBeVisible();
    expect(screen.queryByText("Atlas launch review")).not.toBeInTheDocument();
  });

  it("renders an authorized visual Ask result as Goal controls", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      (
        await screen.findAllByRole("button", {
          name: /Ask about your company/i,
        })
      )[0],
    );
    await user.type(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
      "What needs attention?{Enter}",
    );
    expect(
      await screen.findByRole("main", { name: "Ask result" }),
    ).toBeVisible();
    const result = screen.getByRole("main", { name: "Ask result" });
    expect(
      within(result).getByRole("button", {
        name: /Atlas is live for enterprise customers/i,
      }),
    ).toBeVisible();
  });

  it("automatically selects a bounded visual Ask mode from free text", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      (
        await screen.findAllByRole("button", {
          name: /Ask about your company/i,
        })
      )[0],
    );
    const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
    await user.clear(input);
    await user.type(input, "What needs attention?");
    await user.keyboard("{Enter}");

    const result = await screen.findByRole("main", { name: "Ask result" });
    expect(
      within(result).getByRole("button", {
        name: /Atlas is live for enterprise customers/i,
      }),
    ).toBeVisible();
  });

  it("requires confirmation before applying an Ask pin proposal", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Enterprise Growth is repeatable/i,
      }),
    );
    await user.click(
      await screen.findByRole("button", { name: /Ask Fyralis about/ }),
    );
    await user.type(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
      "Pin this Goal{Enter}",
    );

    const result = await screen.findByRole("main", { name: "Ask result" });
    expect(
      within(result).getByRole("region", { name: "Proposed change" }),
    ).toBeVisible();
    expect(within(result).getByText("Pin this goal?")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Unpin goal" }),
    ).not.toBeInTheDocument();

    await user.click(within(result).getByRole("button", { name: "Confirm" }));
    await user.click(
      within(result).getByRole("button", { name: /^Back from Ask result:/ }),
    );
    await user.click(screen.getByText("Goal options"));
    expect(
      await screen.findByRole("button", { name: "Unpin goal" }),
    ).toBeVisible();
  });

  it("does not offer a Next refresh shortcut for an earlier assessment", async () => {
    const user = userEvent.setup();
    await renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Open (?:goal: )?Atlas is live for enterprise customers/i,
      }),
    );
    await user.click(screen.getByText("Goal record & sources"));
    expect(
      screen.queryByRole("button", { name: "Refresh next" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
    expect(
      screen.queryByRole("button", { name: "Propose refresh Next" }),
    ).not.toBeInTheDocument();
  });
});

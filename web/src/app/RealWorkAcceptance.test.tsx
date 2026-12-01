import { findAskSurface, getAskReturn } from "../test/askSurface";
import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { PersonalGoalHome } from "./PersonalGoalHome";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";
import { fixtureFocus } from "../data/fixture";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  sessionStorage.clear();
  HTMLElement.prototype.scrollIntoView = vi.fn();
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
    selectedDecisionId: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
const json = (value: unknown, status = 200) =>
  new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
function mount(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <GoalDraftProvider>{ui}</GoalDraftProvider>
    </QueryClientProvider>,
  );
}
const homeProps = {
  loading: false,
  failed: false,
  waiting: [],
  onRetry: vi.fn(),
  onOpenGoal: vi.fn(),
  onOpenSource: vi.fn(),
  onOpenDecision: vi.fn(),
  onBrowseCompany: vi.fn(),
  onAsk: vi.fn(),
};

it("explains absent personal requests before asking the founder to choose where to start", async () => {
  const user = userEvent.setup();
  mount(
    <PersonalGoalHome
      {...homeProps}
      personName="Simanta"
      data={{ configured: true, person_id: "simanta", view: null }}
    />,
  );
  expect(
    screen.getByRole("heading", {
      name: "Start with a goal",
    }),
  ).toBeVisible();
  expect(
    screen.getByText(/Your personal priorities aren’t available yet/),
  ).toBeVisible();
  expect(
    screen.queryByText(/all clear|nothing needs your attention/i),
  ).not.toBeInTheDocument();
  expect(
    screen.getByText(
      /Fyralis uses recorded ownership, involvement and requests/,
    ),
  ).not.toBeVisible();
  expect(screen.queryByRole("button", { name: "Ask Fyralis" })).toBeNull();
  await user.click(
    screen.getByRole("button", { name: "Browse company goals" }),
  );
  expect(homeProps.onBrowseCompany).toHaveBeenCalledOnce();
});

it("lets an unassigned viewer draft from an exact open check without making it an assignment or sending", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(preview.fetch);
  vi.stubGlobal("fetch", fetch);
  const focus = fixtureFocus("atlas");
  focus.gap = {
    ...focus.gap,
    freshness: "current",
    assessment_id: "saved-roadmap",
    conditions: [
      {
        condition_id: "coordination",
        label: "Coordination authority and signoff boundary",
        status: "unknown",
        summary: "Coordination scope was proposed; agreement is unconfirmed.",
        evidence_ids: [],
      },
      {
        condition_id: "gates",
        label: "Readiness gates and announcement decision",
        status: "unknown",
        summary: "Final signoffs are not established.",
        evidence_ids: [],
      },
    ],
  };
  const props = {
    goal: focus.goal,
    focus,
    loading: false,
    failed: false,
    waiting: [],
    onRetry: vi.fn(),
    onOpenDecision: vi.fn(),
    onOpenEvidence: vi.fn(),
  };
  mount(<GoalBrief {...props} />);
  const user = userEvent.setup();
  const path = screen.getByRole("region", { name: "Path to completion" });
  expect(
    within(path).getByText("No input requested from you in this assessment."),
  ).toBeVisible();
  await user.click(
    within(
      screen.getByRole("group", { name: "Goal completion map" }),
    ).getByRole("button", {
      name: /Readiness gates and announcement decision/,
    }),
  );
  await user.click(
    screen.getByRole("button", {
      name: "Draft follow-up for Readiness gates and announcement decision",
    }),
  );
  const dialog = screen.getByRole("dialog", { name: "Draft follow-up" });
  const field = within(dialog).getByRole("textbox", {
    name: "Follow-up message",
  });
  await waitFor(() => expect(field).toHaveFocus());
  expect((field as HTMLTextAreaElement).value).toContain(
    "Readiness gates and announcement decision",
  );
  expect((field as HTMLTextAreaElement).value).not.toContain(
    "Coordination authority and signoff boundary",
  );
  expect(
    within(dialog).getByRole("textbox", {
      name: "Who would you like to ask?",
      hidden: true,
    }),
  ).toHaveValue("");
  fireEvent.change(field, {
    target: {
      value:
        "Monika, which readiness gates have lead signoff? Keep final launch approval separate — 東京 / مرحبا.",
    },
  });
  await user.click(within(dialog).getByRole("button", { name: "Done" }));
  await user.click(
    screen.getByRole("button", {
      name: "Draft follow-up for Readiness gates and announcement decision",
    }),
  );
  expect(
    screen.getByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue(
    "Monika, which readiness gates have lead signoff? Keep final launch approval separate — 東京 / مرحبا.",
  );
  expect(
    fetch.mock.calls.filter(
      ([, init]) => init?.method && init.method !== "GET",
    ),
  ).toHaveLength(0);
});

it.each(["bookmark", "pending", "retry"] as const)(
  "retains neutral company scope and exact writing for a %s replay through a goal detour",
  async (origin) => {
    window.history.replaceState(
      {},
      "",
      origin === "pending" ? "/" : "/?ask=saved-company-answer",
    );
    if (origin === "pending")
      sessionStorage.setItem(
        "fyralis.pendingAskRequest",
        "saved-company-answer",
      );
    let savedReads = 0;
    const preview = createPreviewApi();
    preview.delay(0);
    const fetch = vi.fn((path: RequestInfo | URL, init?: RequestInit) =>
      String(path) === "/api/ask/saved-company-answer"
        ? Promise.resolve(
            origin === "retry" && ++savedReads === 1
              ? json({ error: "controlled_saved_read_failure" }, 503)
              : json({
                  conversation_id: "saved-company-answer",
                  status: "completed",
                  mode: "quick_answer",
                  query: "What changed at Alpen?",
                  answer: "Reported private operation is not public readiness.",
                  goal_id: null,
                }),
          )
        : preview.fetch(path, init),
    );
    vi.stubGlobal("fetch", fetch);
    vi.stubGlobal(
      "EventSource",
      class extends EventTarget {
        close() {}
      },
    );
    mount(<App />);
    const user = userEvent.setup();
    if (origin === "retry")
      await user.click(
        await screen.findByRole("button", { name: "Retry saved work" }),
      );
    if (origin !== "bookmark") {
      await user.click(
        await screen.findByRole("button", { name: /Return to answer/ }),
      );
    } else {
      // Ordinary completed bookmarks now open directly; recovery remains explicitly revealed.
      expect(await findAskSurface()).toBeVisible();
      expect(
        screen.getByText("What changed at Alpen?", {
          selector: ".conversation-question",
        }),
      ).toBeVisible();
    }
    const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
    fireEvent.change(input, {
      target: { value: "Which readiness gates still need signoff?" },
    });
    await user.click(screen.getByRole("button", { name: "Company goals" }));
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
      }),
    );
    await user.click(
      screen.getByRole("button", { name: /Return to conversation/ }),
    );
    expect(
      await screen.findByRole("textbox", { name: "Ask Fyralis" }),
    ).toHaveValue("Which readiness gates still need signoff?");
    expect(getAskReturn("← Your company")).toBeVisible();
    expect(
      fetch.mock.calls.filter(
        ([path]) => String(path) === "/api/ask/saved-company-answer",
      ),
    ).not.toHaveLength(0); // Native reauthorization may reread the saved original on return.
    expect(
      fetch.mock.calls.some(
        ([url, init]) =>
          init?.method === "POST" && String(url) !== "/api/ask/threads/draft",
      ),
    ).toBe(false);
  },
);

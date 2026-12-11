import { getAskReturn } from "../test/askSurface";
import { findAskSurface } from "../test/askSurface";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  render,
  screen,
  within,
  waitFor,
  fireEvent,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";
import { sourceReading } from "./SourceReading";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  HTMLElement.prototype.scrollIntoView = vi.fn();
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
function setup(
  configure?: (preview: ReturnType<typeof createPreviewApi>) => void,
  override?: (
    input: RequestInfo | URL,
    init: RequestInit | undefined,
    preview: ReturnType<typeof createPreviewApi>,
  ) => Response | Promise<Response> | undefined,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  configure?.(preview);
  const fetch = vi.fn(
    (input: RequestInfo | URL, init?: RequestInit) =>
      override?.(input, init, preview) ?? preview.fetch(input, init),
  );
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  return { preview, fetch, user: userEvent.setup(), client };
}

it("shows the saved consequence beside the exact Home request without creating another action", async () => {
  const { user, fetch } = setup();
  const home = await screen.findByRole("main", { name: "Your relevant goals" });
  const row = await within(home).findByRole("article", {
    name: "Keep Acme’s renewal on track",
  });
  expect(row).toHaveTextContent(
    "Let Maya take a credible recovery commitment back to Acme.",
  );
  expect(within(row).getAllByRole("button")).toHaveLength(2);
  expect(
    within(row).getAllByRole("button", { name: "Read original update" }),
  ).toHaveLength(1);
  await user.click(within(row).getByRole("button", { name: /^Open goal:/ }));
  expect(
    await screen.findByRole("button", { name: /Review blocker: Review Maya/ }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("prepares the actual staffing step without requesting imaginary material and preserves edits", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  );
  const review = await screen.findByRole("dialog", { name: "Review details" });
  await user.click(
    within(review).getByRole("button", { name: "Prepare follow-up" }),
  );
  const text = within(review).getByRole("textbox", {
    name: "Follow-up message",
  });
  expect((text as HTMLTextAreaElement).value).toContain(
    "Confirm the release engineer’s allocation",
  );
  expect((text as HTMLTextAreaElement).value).not.toContain(
    "share the document",
  );
  fireEvent.change(text, {
    target: { value: "Noah — keep this exact staffing question. 東京" },
  });
  await user.click(within(review).getByRole("button", { name: "Done" }));
  await user.click(
    screen.getByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  );
  expect(
    screen.getByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue("Noah — keep this exact staffing question. 東京");
});

it("gives disconnected Home one reachable starting action without pretending personal priority exists", async () => {
  const { user, fetch } = setup((p) => {
    p.incomplete(true);
    p.data.decisions = [];
  });
  const home = await screen.findByRole("main", { name: "Your relevant goals" });
  expect(
    await within(home).findByRole("heading", { name: "Start with a goal" }),
  ).toBeVisible();
  await user.click(
    within(home).getByRole("button", { name: "Browse company goals" }),
  );
  expect(
    await screen.findByRole("main", { name: "Your company goals" }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("uses the original document heading and preserves exact source bytes", () => {
  const content =
    "# Funding milestone discussion\nParticipants: Alex, Maya\n\nThe milestone is not confirmed.";
  const source = {
    evidence_id: "original",
    content,
    kind: "document",
    source_locator: "local://source",
    source_item_key: "1",
    source_created_at: null,
    recorded_at: "2026-11-03T00:00:00Z",
  };
  expect(sourceReading(source).title).toBe("Funding milestone discussion");
  expect(sourceReading(source).body).toContain(
    "The milestone is not confirmed.",
  );
  expect(source.content).toBe(content);
});

it("identifies the follow-up question after Explain and retains the explanation in history", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: "Explain more: Where things stand",
    }),
  );
  const result = await findAskSurface();
  await within(result).findByText("Explain Where things stand", {
    selector: ".conversation-question",
  });
  await waitFor(() =>
    expect(result.querySelector(".conversation-answer")).not.toBeNull(),
  );
  const question = "Which allocation is still waiting on me?";
  fireEvent.change(
    await within(result).findByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: question } },
  );
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(result).findByText(question, {
    selector: ".conversation-question",
  });
  expect(
    within(result).getByText("Explain Where things stand", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(2);
  const explanation = fetch.mock.calls.find(
    ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
  );
  expect(JSON.parse(String(explanation?.[1]?.body)).question).toContain(
    "Explain where this goal stands.",
  );
});

it("resumes the exact private follow-up directly from Unsent writing", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  );
  await user.click(screen.getByRole("button", { name: "Prepare follow-up" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Follow-up message" }), {
    target: { value: "Keep this exact allocation draft. 東京" },
  });
  await user.click(screen.getByRole("button", { name: "Done" }));
  await user.click(screen.getByRole("button", { name: "Today" }));
  await user.click(screen.getByRole("button", { name: "Unsent writing" }));
  await user.click(screen.getByRole("button", { name: "Resume follow-up" }));
  expect(
    await screen.findByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue("Keep this exact allocation draft. 東京");
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        init?.method === "POST" && String(url) !== "/api/ask/follow-up-drafts",
    ),
  ).toHaveLength(0);
  await waitFor(() => {
    const privateSaves = fetch.mock.calls.filter(
      ([url, init]) =>
        String(url) === "/api/ask/follow-up-drafts" && init?.method === "POST",
    );
    expect(privateSaves.length).toBeGreaterThan(0);
    for (const [, init] of privateSaves)
      expect(JSON.parse(String(init?.body))).toMatchObject({
        goal_id: "atlas",
        recovery: { goalId: "atlas" },
      });
    expect(
      JSON.stringify(JSON.parse(String(privateSaves.at(-1)?.[1]?.body)).value),
    ).toContain("Keep this exact allocation draft. 東京");
  });
});

it("retains a follow-up for a replaced assessment without retargeting the draft", async () => {
  const { user, preview, client, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  );
  await user.click(screen.getByRole("button", { name: "Prepare follow-up" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Follow-up message" }), {
    target: { value: "Private original allocation draft. 東京" },
  });
  await user.click(screen.getByRole("button", { name: "Done" }));
  await user.click(screen.getByRole("button", { name: "Today" }));
  preview.data.focuses.atlas.gap.assessment_id = "replacement-assessment";
  await client.invalidateQueries({ queryKey: ["focus", "atlas"] });
  await user.click(screen.getByRole("button", { name: "Unsent writing" }));
  await user.click(screen.getByRole("button", { name: "Resume follow-up" }));
  expect(
    await screen.findByText(/This request has changed. Your original writing/),
  ).toBeVisible();
  expect(
    screen.queryByRole("textbox", { name: "Follow-up message" }),
  ).toBeNull();
  await user.click(screen.getByRole("button", { name: "Unsent writing" }));
  await user.click(
    screen.getByText("Private original allocation draft. 東京", {
      selector: "summary",
    }),
  );
  expect(screen.getByRole("textbox", { name: /Saved writing:/ })).toHaveValue(
    "Private original allocation draft. 東京",
  );
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("returns a source-scoped Ask to the original source and its exact search", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(screen.getByText("How we know", { exact: true }));
  await user.click(screen.getByRole("button", { name: "Read Goal source 1" }));
  const source = await screen.findByRole("dialog", { name: "Original source" });
  fireEvent.change(
    await within(source).findByRole("searchbox", {
      name: "Find in this source",
    }),
    { target: { value: "rollback" } },
  );
  expect(
    within(source).getByRole("region", { name: "Matching original passages" }),
  ).toHaveTextContent("rollback");
  await user.click(
    within(source).getByRole("button", { name: "Ask about this source" }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Which part needs clarification?" },
  });
  await user.click(getAskReturn(/^← /));
  const abandoned = await screen.findByRole("dialog", {
    name: "Original source",
  });
  expect(
    within(abandoned).getByRole("searchbox", { name: "Find in this source" }),
  ).toHaveValue("rollback");
  await user.click(
    within(abandoned).getByRole("button", { name: "Ask about this source" }),
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Which part needs clarification?",
  );
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await findAskSurface();
  await user.click(getAskReturn(/^← /));
  const restored = await screen.findByRole("dialog", {
    name: "Original source",
  });
  expect(
    within(restored).getByRole("searchbox", { name: "Find in this source" }),
  ).toHaveValue("rollback");
});

it("opens a different original without carrying the previous source search or title", async () => {
  const { user } = setup((p) => {
    p.data.evidence["second-original"] = {
      ...p.data.evidence["synthetic-atlas-source"],
      evidence_id: "second-original",
      content:
        "# Second original\n\n" +
        "Earlier unrelated account. ".repeat(150) +
        "\n\nDelivery is not confirmed.",
    };
    p.data.focuses.atlas.goal.source_evidence_ids = [
      "synthetic-atlas-source",
      "second-original",
    ];
  });
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(screen.getByText("How we know", { exact: true }));
  await user.click(screen.getByRole("button", { name: "Read Goal source 1" }));
  let source = await screen.findByRole("dialog", { name: "Original source" });
  fireEvent.change(
    await within(source).findByRole("searchbox", {
      name: "Find in this source",
    }),
    { target: { value: "rollback" } },
  );
  await user.click(
    within(source).getByRole("button", { name: "Close source" }),
  );
  await user.click(screen.getByRole("button", { name: "Read Goal source 2" }));
  source = await screen.findByRole("dialog", { name: "Original source" });
  expect(
    await within(source).findByRole("heading", { name: "Second original" }),
  ).toBeVisible();
  expect(
    within(source).getByRole("searchbox", { name: "Find in this source" }),
  ).toHaveValue("");
  expect(within(source).getByText("Delivery is not confirmed.")).toBeVisible();
  fireEvent.change(
    within(source).getByRole("searchbox", { name: "Find in this source" }),
    { target: { value: "Delivery is not confirmed" } },
  );
  await user.click(
    within(source).getByRole("button", { name: "Ask about this source" }),
  );
  await user.click(
    screen.getByText("Matching original-source passages", { exact: true }),
  );
  expect(screen.getByText("Delivery is not confirmed.")).toBeVisible();
  expect(screen.getByText(/Matching original-source passages/)).toBeVisible();
  expect(screen.queryByText(/Earlier unrelated account/)).toBeNull();
});

it("keeps search pending until the remote match arrives instead of declaring absence", async () => {
  let directoryRequested!: () => void;
  const directoryStarted = new Promise<void>((resolve) => {
    directoryRequested = resolve;
  });
  let releaseDirectory!: () => void;
  const directoryHeld = new Promise<void>((resolve) => {
    releaseDirectory = resolve;
  });
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const { user } = setup(undefined, (input, init, preview) => {
    const url = new URL(String(input), location.origin);
    const needle = {
      ...preview.data.goals[0],
      goal_id: "remote-needle",
      version_id: "remote-needle-v1",
      desired_state: "Needle outcome",
    };
    if (
      url.pathname === "/api/goals" &&
      url.searchParams.get("q") === "Needle"
    ) {
      directoryRequested();
      return directoryHeld.then(
        () =>
          new Response(JSON.stringify({ goals: [needle], next_cursor: null }), {
            headers: { "Content-Type": "application/json" },
          }),
      );
    }
    if (
      url.pathname === "/api/company/cards" &&
      url.searchParams.get("q") === "Needle"
    )
      return (async () => {
        await held;
        const data = await (
          await preview.fetch("/api/company/cards", init)
        ).json();
        return new Response(
          JSON.stringify({
            ...data,
            goal_gaps: [],
            goal_index: {
              ...data.goal_index,
              goals: [needle],
              next_cursor: null,
            },
          }),
          { headers: { "Content-Type": "application/json" } },
        );
      })();
  });
  await user.click(await screen.findByRole("button", { name: "Company" }));
  await screen.findByRole("button", {
    name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
  });
  fireEvent.change(screen.getByRole("textbox", { name: "Search Goals" }), {
    target: { value: "Needle" },
  });
  expect(await screen.findByText("Searching company goals…")).toBeVisible();
  expect(
    screen.queryByRole("heading", { name: /No (goals match|matches)/ }),
  ).toBeNull();
  await directoryStarted;
  releaseDirectory();
  expect(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Needle outcome$/,
    }),
  ).toBeVisible();
  expect(
    screen.getByText("Reading saved progress… You can open a goal now."),
  ).toBeVisible();
  // The authorized match is usable before its assessment arrives. Both native
  // producers name the same Goal; an empty directory is not a matching fixture.
  release();
  await waitFor(() =>
    expect(
      screen.queryByText("Reading saved progress… You can open a goal now."),
    ).toBeNull(),
  );
  expect(
    screen.getByRole("button", { name: /^Open (?:goal: )?Needle outcome$/ }),
  ).toBeVisible();
});

it("opens an independently authorized goal while progress loads, then withdraws a denied read", async () => {
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const { user, fetch } = setup(undefined, (input, init, preview) => {
    if (new URL(String(input), location.origin).pathname === "/api/goals")
      return preview.fetch(input, init).then(async (response) => {
        const data = await response.json();
        while (data.goals.length < 20)
          data.goals.push({
            ...data.goals[0],
            goal_id: `directory-${data.goals.length}`,
            version_id: `directory-v-${data.goals.length}`,
          });
        return new Response(
          JSON.stringify({
            ...data,
            next_cursor: "held-directory-continuation",
          }),
          { headers: { "Content-Type": "application/json" } },
        );
      });
    if (
      new URL(String(input), location.origin).pathname === "/api/company/cards"
    )
      return (async () => {
        await held;
        return new Response(JSON.stringify({ error: "denied" }), {
          status: 403,
        });
      })();
  });
  await user.click(await screen.findByRole("button", { name: "Company" }));
  const catalog = await screen.findByRole("main", {
    name: "Your company goals",
  });
  expect(await within(catalog).findByRole("status")).toHaveTextContent(
    "Reading saved progress… You can open a goal now.",
  );
  await user.click(
    within(catalog).getByRole("button", { name: "Show more goals" }),
  );
  await user.click(
    within(catalog).getByRole("button", { name: "Show more goals" }),
  );
  expect(
    within(catalog).getByRole("button", { name: "Show more goals" }),
  ).toHaveFocus();
  expect(
    within(catalog).getByRole("button", { name: "Show more goals" }),
  ).toHaveAttribute("aria-disabled", "true");
  await user.click(
    within(catalog).getByRole("button", { name: "Show more goals" }),
  );
  expect(
    fetch.mock.calls.some(([url]) =>
      String(url).includes("held-directory-continuation"),
    ),
  ).toBe(false);
  await user.click(
    within(catalog).getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  expect(
    await screen.findByRole("region", { name: "Where things stand" }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.some(([url]) => String(url).startsWith("/api/goals?")),
  ).toBe(true);
  release();
  await user.click(
    screen.getByRole("button", { name: "Back to company goals" }),
  );
  await waitFor(() =>
    expect(
      within(catalog).queryByRole("button", {
        name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
      }),
    ).toBeNull(),
  );
});

it("presents restricted requests as awareness and keeps decision commitments disabled", async () => {
  const { user, fetch } = setup(undefined, (input, init, preview) => {
    if (new URL(String(input), location.origin).pathname === "/api/session")
      return preview.fetch(input, init).then(async (response) => {
        const data = await response.json();
        return new Response(
          JSON.stringify({
            ...data,
            operations: Object.fromEntries(
              Object.keys(data.operations).map((key) => [key, false]),
            ),
          }),
          { headers: { "Content-Type": "application/json" } },
        );
      });
  });
  await waitFor(() =>
    expect(
      screen.getByRole("main", { name: "Your relevant goals" }),
    ).toHaveTextContent("Recording a choice is unavailable here."),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: "View decision: Choose Atlas’s certification route",
    }),
  );
  const decision = await screen.findByRole("dialog", {
    name: "Decision workspace",
  });
  expect(
    await within(decision).findByRole("button", {
      name: /Request a formal limited-launch exception/,
    }),
  ).toBeDisabled();
  expect(
    within(decision).getByText(/Recording a choice is unavailable/),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("lets the founder leave an all-checks-met goal without marking the goal achieved", async () => {
  const { user, fetch, preview } = setup();
  await user.click(await screen.findByRole("button", { name: "Company" }));
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Build 3× qualified pipeline coverage$/,
    }),
  );
  expect(
    await screen.findByText(/The goal has not been marked achieved/),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Return to priorities" }),
  );
  expect(
    screen.getByRole("main", { name: "Your relevant goals" }),
  ).toBeVisible();
  expect(
    preview.data.goals.find((goal) => goal.goal_id === "pipeline")?.status,
  ).toBe("active");
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

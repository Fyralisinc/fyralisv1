import { findAskSurface } from "../test/askSurface";
import type { ComponentProps } from "react";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import {
  act,
  render,
  screen,
  within,
  waitFor,
  fireEvent,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./App";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";
import { questionWithContext, selectedPassage } from "./readingContext";

const legacyConversationFixture = vi.hoisted(() => ({
  enabled: false,
  seeded: false,
}));
vi.mock("./GoalConversation", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./GoalConversation")>();
  const { useGoalDraft } = await import("./GoalDrafts");
  const { useLayoutEffect } = await import("react");
  return {
    ...actual,
    GoalConversation: (
      props: ComponentProps<typeof actual.GoalConversation>,
    ) => {
      const [, setDraft] = useGoalDraft(
        `goal-reading:${props.goal.goal_id}:${props.goal.version_id}:draft`,
        "",
      );
      useLayoutEffect(() => {
        if (
          legacyConversationFixture.enabled &&
          !legacyConversationFixture.seeded &&
          props.goal.goal_id === "atlas"
        ) {
          legacyConversationFixture.seeded = true;
          setDraft("Recovered Goal draft.");
        }
      }, []);
      return <actual.GoalConversation {...props} />;
    },
  };
});
beforeEach(() => {
  HTMLElement.prototype.scrollIntoView = vi.fn();
  legacyConversationFixture.enabled = false;
  legacyConversationFixture.seeded = false;
  window.history.replaceState({}, "", "/");
  sessionStorage.clear();
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.getSelection()?.removeAllRanges();
});
function setup(manyLinkedGoals = false) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const response = await preview.fetch(input, init);
    if (manyLinkedGoals && String(input).includes("/api/company/context")) {
      const data = await response.json();
      data.state_changes[0].goal_impacts = Array.from(
        { length: 400 },
        (_, i) => ({
          ...data.state_changes[0].goal_impacts[0],
          goal_id: `assessed-${i}`,
          goal_title: `Assessed goal ${i}`,
        }),
      );
      return new Response(JSON.stringify(data), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return response;
  });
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
  return { user: userEvent.setup(), preview, fetch, client };
}

function setupLegacyReading() {
  legacyConversationFixture.enabled = true;
  return setup();
}
async function openGoalReading(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  if ((input as HTMLTextAreaElement).value === "Recovered Goal draft.")
    await user.clear(input);
  return input;
}
describe("continue reading with Ask", () => {
  it("keeps hundreds of linked goals out of the default news card and reveals them in bounded groups", async () => {
    const { user } = setup(true);
    await screen.findByRole("region", { name: "Where things stand" });
    await user.click(
      screen.getAllByRole("button", { name: "Company updates" })[0],
    );
    const disclosure = await screen.findByText("Why this matters to 400 Goals");
    const card = disclosure.closest("article")!;
    expect(
      within(card).queryAllByRole("button", { name: /^Assessed goal/ }),
    ).toHaveLength(0);
    await user.click(disclosure);
    expect(
      within(card).getByText(
        /These completion checks cite this version of the update/,
      ),
    ).toBeVisible();
    await waitFor(() =>
      expect(
        within(card).getAllByRole("button", { name: /^Assessed goal/ }),
      ).toHaveLength(4),
    );
    await user.click(
      within(card).getByRole("button", { name: "Show more assessed Goals" }),
    );
    expect(
      within(card).getAllByRole("button", { name: /^Assessed goal/ }),
    ).toHaveLength(16);
    expect(
      within(card).getAllByText("Security approved").length,
    ).toBeGreaterThan(0);
    expect(
      within(card).getAllByText("The security team has approved the release.")
        .length,
    ).toBeGreaterThan(0);
    await user.click(disclosure);
    await waitFor(() =>
      expect(
        within(card).queryAllByRole("button", { name: /^Assessed goal/ }),
      ).toHaveLength(0),
    );
  });
  it("reveals the saved explanation without a modal or model call, and keeps follow-ups inline", async () => {
    const { user, fetch } = setupLegacyReading();
    const position = await screen.findByRole("region", {
      name: "How we know",
    });
    const summary = screen
      .getByRole("region", { name: "Where things stand" })
      .querySelector("[data-ask-passage]")!.textContent!;
    await openGoalReading(user);
    const conversation = within(position).getByLabelText(
      "Conversation about this goal",
    );
    expect(conversation).not.toBeVisible();
    expect(screen.getAllByRole("region", { name: "Ask Fyralis" })).toHaveLength(
      1,
    );
    expect(
      fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
    ).toHaveLength(0);
    expect(within(conversation).queryByText(/More context/)).toBeNull();
    const input = screen.getByRole("textbox", {
      name: "Ask Fyralis",
    });
    expect(input).toHaveFocus();
    await user.type(input, "Why is this still open?{Enter}");
    await within(conversation).findByRole("article", {
      name: "Why is this still open?",
    });
    await waitFor(() =>
      expect(within(conversation).queryByRole("status")).toBeNull(),
    );
    const request = fetch.mock.calls.find(
      ([url]) => String(url) === "/api/ask",
    )!;
    const body = JSON.parse(String(request[1]?.body));
    expect(body.goal_id).toBe("atlas");
    expect(body.mode).toBe("auto");
    expect(body.message_text).toBe("Why is this still open?");
    expect(body.goal_version_id).toBe("atlas-v1");
    expect(body.question.replace(/\s+/g, " ")).toContain(
      summary.replace(/\s+/g, " "),
    );
    expect(body.question).toContain("not independent evidence");
    expect(screen.queryByRole("main", { name: "Ask result" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Read reply" }));
    await waitFor(() =>
      expect(
        within(conversation).getByRole("article", {
          name: "Why is this still open?",
        }),
      ).toHaveFocus(),
    );
    await user.type(input, "Explain that more simply{Enter}");
    await waitFor(() =>
      expect(within(conversation).queryByRole("status")).toBeNull(),
    );
    const followup = fetch.mock.calls.filter(
      ([url]) => String(url) === "/api/ask",
    )[1];
    expect(JSON.parse(String(followup[1]?.body)).question).toContain(
      "Why is this still open?",
    );
    await user.type(input, "Keep this question");
    await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
    await openGoalReading(user);
    expect(input).toHaveValue("Keep this question");
    expect(within(conversation).getAllByRole("article")).toHaveLength(2);
    expect(
      within(conversation).queryByRole("button", {
        name: "Share an update or correction",
      }),
    ).toBeNull();
    expect(screen.getAllByRole("region", { name: "Ask Fyralis" })).toHaveLength(
      1,
    );
  });

  it("keeps an in-flight reply and the next draft when collapsing or visiting another Goal", async () => {
    const { user, fetch } = setupLegacyReading();
    const position = await screen.findByRole("region", {
      name: "How we know",
    });
    await openGoalReading(user);
    let conversation = within(position).getByLabelText(
      "Conversation about this goal",
    );
    const original = fetch.getMockImplementation()!;
    let complete!: (response: Response) => void;
    fetch.mockImplementation((url, init) =>
      String(url) === "/api/ask"
        ? new Promise<Response>((resolve) => {
            complete = resolve;
          })
        : original(url, init),
    );
    await user.type(
      screen.getByRole("textbox", {
        name: "Ask Fyralis",
      }),
      "What does this mean?{Enter}",
    );
    await within(conversation).findByRole("status");
    await user.type(
      screen.getByRole("textbox", {
        name: "Ask Fyralis",
      }),
      "Keep my next thought",
    );
    await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
    await act(async () => {
      useUI.getState().selectGoal("growth");
    });
    await act(async () => {
      useUI.getState().selectGoal("atlas");
    });
    const returned = await screen.findByRole("region", {
      name: "How we know",
    });
    await openGoalReading(user);
    conversation = within(returned).getByRole("region", {
      name: "Conversation about this goal",
      hidden: true,
    });
    expect(
      screen.getByRole("textbox", {
        name: "Ask Fyralis",
      }),
    ).toHaveValue("Keep my next thought");
    expect(
      fetch.mock.calls.filter(
        ([url, init]) =>
          String(url).startsWith("/api/ask/") &&
          !String(url).startsWith("/api/ask/history") &&
          !(String(url) === "/api/ask/follow-up-drafts" && !init?.method),
      ),
    ).toHaveLength(0);
    await act(async () => {
      complete(
        new Response(
          JSON.stringify({
            status: "completed",
            conversation_id: "pending-inline",
            mode: "quick_answer",
            goal_id: "atlas",
            query: "What does this mean?",
            answer: "The original still needs verification.",
            segments: [
              {
                text: "The original still needs verification.",
                factual: true,
                citations: [
                  {
                    evidence_id: "synthetic-atlas-source",
                    document_title: "Team update",
                  },
                ],
              },
            ],
          }),
          { status: 200 },
        ),
      );
    });
    await within(conversation).findByText(
      "The original still needs verification.",
    );
    expect(within(conversation).queryByRole("status")).toBeNull();
    expect(screen.queryByRole("main", { name: "Ask result" })).toBeNull();
    await user.click(
      within(conversation).getByRole("button", { name: "Team update ↗" }),
    );
    const source = await screen.findByRole("dialog", {
      name: "Original source",
    });
    expect(
      await within(source).findByText(
        /should be checked against it and newer evidence/,
      ),
    ).toBeVisible();
    await user.click(
      within(source).getByRole("button", { name: "Close source" }),
    );
    expect(
      screen.getByRole("textbox", {
        name: "Ask Fyralis",
      }),
    ).toHaveValue("Keep my next thought");
  });

  it("recovers an interrupted inline answer using its native request instead of issuing another", async () => {
    const { user, fetch } = setupLegacyReading();
    const position = await screen.findByRole("region", {
      name: "How we know",
    });
    await openGoalReading(user);
    const conversation = within(position).getByLabelText(
      "Conversation about this goal",
    );
    const original = fetch.getMockImplementation()!;
    let requestId = "";
    fetch.mockImplementation(async (url, init) => {
      if (String(url) === "/api/ask") {
        requestId = "product-ask:" + JSON.parse(String(init?.body)).request_id;
        return new Response(
          JSON.stringify({ status: "pending", conversation_id: requestId }),
          { status: 202 },
        );
      }
      if (String(url).endsWith("/events"))
        throw new TypeError("connection lost");
      if (String(url).startsWith("/api/ask/"))
        return new Response(
          JSON.stringify({
            status: "completed",
            conversation_id: requestId,
            mode: "quick_answer",
            goal_id: "atlas",
            query: "What remains?",
            answer: "The certificate is still required.",
          }),
        );
      return original(url, init);
    });
    await user.type(
      screen.getByRole("textbox", {
        name: "Ask Fyralis",
      }),
      "What remains?{Enter}",
    );
    await within(conversation).findByRole("alert");
    await user.click(
      within(conversation).getByRole("button", { name: "Try again" }),
    );
    await within(conversation).findByText("The certificate is still required.");
    expect(
      fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
    ).toHaveLength(1);
    expect(
      fetch.mock.calls.some(
        ([url]) => String(url) === "/api/ask/" + encodeURIComponent(requestId),
      ),
    ).toBe(true);
    expect(
      sessionStorage.getItem(
        "fyralis.pendingAskRequest:goal-reading:atlas:atlas-v1",
      ),
    ).toBeNull();
  });

  it("offers selected-text Ask only for a passage inside the overview", async () => {
    const scroll = vi.fn();
    HTMLElement.prototype.scrollIntoView = scroll;
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({
        matches: false,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );
    const { user, client } = setupLegacyReading();
    const position = await screen.findByRole("region", {
      name: "Where things stand",
    });
    const passage = position.querySelector("[data-ask-passage]")!;
    const range = document.createRange();
    range.selectNodeContents(passage);
    Object.defineProperty(range, "getBoundingClientRect", {
      value: () => ({ left: 30, bottom: 100 }),
    });
    const selection = window.getSelection()!;
    selection.removeAllRanges();
    selection.addRange(range);
    fireEvent(document, new Event("selectionchange"));
    expect(
      screen.queryByRole("button", { name: /Ask about selection/ }),
    ).toBeNull();
    await act(async () => {
      await client.invalidateQueries({ queryKey: ["focus"] });
    });
    await openGoalReading(user);
    const conversation = within(
      screen.getByRole("region", { name: "How we know" }),
    ).getByLabelText("Conversation about this goal");
    expect(screen.getByText("About this passage")).toBeVisible();
    expect(
      screen.getByRole("textbox", {
        name: "Ask Fyralis",
      }),
    ).toHaveValue("");
    expect(screen.getAllByRole("region", { name: "Ask Fyralis" })).toHaveLength(
      1,
    );
    await waitFor(() => {
      expect(scroll).toHaveBeenCalledWith({
        block: "nearest",
        behavior: "smooth",
      });
      expect(
        screen.getByRole("textbox", {
          name: "Ask Fyralis",
        }),
      ).toHaveFocus();
    });
    range.selectNodeContents(document.querySelector("header")!);
    selection.addRange(range);
    expect(selectedPassage(position, selection)).toBeUndefined();
  });

  it("handles a mixed correction inline, retains failed receipt across collapse and retries the same native turn", async () => {
    const { user, preview, fetch } = setupLegacyReading();
    const position = await screen.findByRole("region", {
      name: "How we know",
    });
    const original = fetch.getMockImplementation()!;
    const message = "Correction: the review is still pending. What remains?";
    const id = "product-ask:unified-report";
    const reply = {
      conversation_id: id,
      mode: "quick_answer",
      query: message,
      goal_id: "atlas",
      segments: [
        {
          text: "Given your correction, verification remains open.",
          factual: false,
          citations: [],
        },
      ],
      message_receipt: {
        report: {
          status: "not_saved",
          kind: "correction",
          message: "Your update could not be saved. You can retry here.",
          retry: { goal_id: "atlas", goal_version_id: "atlas-v1" },
        },
      },
    };
    fetch.mockImplementation(async (input, init) => {
      if (String(input) === "/api/ask") {
        expect(JSON.parse(String(init?.body)).message_text).toBe(message);
        return new Response(JSON.stringify(reply), { status: 200 });
      }
      if (String(input) === `/api/ask/${encodeURIComponent(id)}/report`) {
        const response = await preview.fetch("/api/ask/feedback", {
          method: "POST",
          body: JSON.stringify({
            command_id: id + ":report:atlas-v1",
            kind: "correction",
            text: message,
            goal_id: "atlas",
            goal_version_id: "atlas-v1",
          }),
        });
        if (!response.ok) return response;
        const saved = await response.json();
        return new Response(
          JSON.stringify({
            ...reply,
            message_receipt: { report: { kind: "correction", ...saved } },
          }),
          { status: 200 },
        );
      }
      return original(input, init);
    });
    await openGoalReading(user);
    let conversation = within(position).getByLabelText(
      "Conversation about this goal",
    );
    await user.type(
      screen.getByRole("textbox", {
        name: "Ask Fyralis",
      }),
      message + "{Enter}",
    );
    await within(conversation).findByText(
      "Given your correction, verification remains open.",
    );
    await within(conversation).findByRole("button", {
      name: "Retry saving this update",
    });
    await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
    await openGoalReading(user);
    conversation = within(position).getByLabelText(
      "Conversation about this goal",
    );
    preview.failNextReport();
    await user.click(
      within(conversation).getByRole("button", {
        name: "Retry saving this update",
      }),
    );
    await within(conversation).findByText(
      "The update could not be saved. Your message is still here.",
    );
    await user.click(
      within(conversation).getByRole("button", {
        name: "Retry saving this update",
      }),
    );
    await within(conversation).findByText(/Your correction is recorded/);
    const retries = fetch.mock.calls.filter(([url]) =>
      String(url).endsWith("/report"),
    );
    expect(retries).toHaveLength(2);
    expect(retries[0][1]?.body).toBe(retries[1][1]?.body);
    expect(
      fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
    ).toHaveLength(1);
    expect(screen.queryByLabelText("Type of contribution")).toBeNull();
    await user.click(
      within(conversation).getByRole("button", {
        name: /Read your saved report/,
      }),
    );
    expect(
      await screen.findByRole("dialog", { name: "Original source" }),
    ).toHaveTextContent(message);
  });

  it("opens a single feed with stable reading order, filters, sources, history and contextual Ask", async () => {
    const { user } = setup();
    await screen.findByRole("region", { name: "Where things stand" });
    await user.click(
      screen.getAllByRole("button", { name: "Company updates" })[0],
    );
    const feed = await screen.findByRole("feed", {
      name: "Company updates feed",
    });
    await waitFor(() =>
      expect(within(feed).getAllByRole("article").length).toBeGreaterThan(0),
    );
    const dates = within(feed)
      .getAllByRole("article")
      .map((article) => article.querySelector("time")!.dateTime);
    expect(dates).toEqual([...dates].sort().reverse());
    await user.click(screen.getByRole("button", { name: "Company records" }));
    await waitFor(() =>
      expect(
        within(feed)
          .getAllByRole("article")
          .every((article) => !article.textContent?.includes("Goal update")),
      ).toBe(true),
    );
    const item = within(feed).getAllByRole("article")[0];
    await user.click(
      within(item).getByRole("button", { name: /Ask about this/ }),
    );
    const dialog = await findAskSurface();
    await within(dialog).findByRole("textbox");
    await user.click(dialog.querySelector(".conversation-selection summary")!);
    expect(dialog.querySelector(".conversation-selection p")).toBeVisible();
    expect(
      within(dialog).getByRole("textbox", { name: "Ask Fyralis" }),
    ).toBeVisible();
    expect(
      within(dialog).queryByRole("group", {
        name: "What would you like to do?",
      }),
    ).toBeNull();
  });

  it("keeps native question limits and excludes selection from controls", () => {
    const text = questionWithContext("Why?", {
      text: "x".repeat(2200),
      label: "Overview",
    });
    expect(text.length).toBeLessThan(4000);
    expect(questionWithContext("What changed?")).toBe("What changed?");
    const box = document.createElement("div");
    box.innerHTML =
      "<p data-ask-passage>Known position</p><button>Read source</button>";
    document.body.append(box);
    const range = document.createRange();
    range.selectNodeContents(box);
    const selection = window.getSelection()!;
    selection.addRange(range);
    expect(selectedPassage(box, selection)).toBeUndefined();
    box.remove();
  });
});

it("keeps a long original message available without making it the answer-page headline", async () => {
  const { user, fetch } = setup();
  await screen.findByRole("region", { name: "Where things stand" });
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  const message =
    "From the newest company records you can read, what is the most consequential recent development? Explain why it matters, distinguish reported progress from unresolved readiness, and state the source dates so I do not confuse old records with today.";
  await user.type(
    screen.getByRole("textbox", { name: "Ask Fyralis" }),
    message + "{Enter}",
  );
  const answer = await findAskSurface();
  const original = await within(answer).findByText(message, {
    selector: ".conversation-question",
  });
  expect(original).toBeVisible();
  expect(original.tagName).toBe("P");
  expect(within(answer).queryByRole("heading", { name: message })).toBeNull();
  expect(original.textContent).toBe(message);
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

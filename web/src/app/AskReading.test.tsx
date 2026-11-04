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

beforeEach(() => {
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
    const { user, fetch } = setup();
    const position = await screen.findByRole("region", {
      name: "Where things stand",
    });
    const summary = position.querySelector("[data-ask-passage]")!.textContent!;
    const explain = within(position).getByRole("button", {
      name: /Read assessment detail|Ask a follow-up/,
    });
    await user.click(explain);
    const conversation = within(position).getByRole("region", {
      name: "Conversation about this goal",
    });
    expect(conversation).toBeVisible();
    expect(screen.queryByRole("dialog", { name: "Ask Fyralis" })).toBeNull();
    expect(
      fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
    ).toHaveLength(0);
    expect(within(conversation).queryByText(/More context/)).toBeNull();
    const input = within(conversation).getByRole("textbox", {
      name: "Follow up about this goal",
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
    await user.click(
      within(position).getByRole("button", {
        name: /Show less|Close conversation/,
      }),
    );
    await user.click(
      within(position).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    expect(input).toHaveValue("Keep this question");
    expect(within(conversation).getAllByRole("article")).toHaveLength(2);
    expect(
      within(conversation).queryByRole("button", {
        name: "Share an update or correction",
      }),
    ).toBeNull();
    expect(screen.queryByRole("dialog", { name: "Ask Fyralis" })).toBeNull();
  });

  it("keeps an in-flight reply and the next draft when collapsing or visiting another Goal", async () => {
    const { user, fetch } = setup();
    const position = await screen.findByRole("region", {
      name: "Where things stand",
    });
    await user.click(
      within(position).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    let conversation = within(position).getByRole("region", {
      name: "Conversation about this goal",
    });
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
      within(conversation).getByRole("textbox", {
        name: "Follow up about this goal",
      }),
      "What does this mean?{Enter}",
    );
    await within(conversation).findByRole("status");
    await user.type(
      within(conversation).getByRole("textbox", {
        name: "Follow up about this goal",
      }),
      "Keep my next thought",
    );
    await user.click(
      within(position).getByRole("button", {
        name: /Show less|Close conversation/,
      }),
    );
    await act(async () => {
      useUI.getState().selectGoal("growth");
    });
    await act(async () => {
      useUI.getState().selectGoal("atlas");
    });
    const returned = await screen.findByRole("region", {
      name: "Where things stand",
    });
    await user.click(
      within(returned).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    conversation = within(returned).getByRole("region", {
      name: "Conversation about this goal",
    });
    expect(
      within(conversation).getByRole("textbox", {
        name: "Follow up about this goal",
      }),
    ).toHaveValue("Keep my next thought");
    expect(
      fetch.mock.calls.filter(([url]) => String(url).startsWith("/api/ask/")),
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
    await user.click(
      within(source).getByRole("button", { name: "Close source" }),
    );
    expect(
      within(conversation).getByRole("textbox", {
        name: "Follow up about this goal",
      }),
    ).toHaveValue("Keep my next thought");
  });

  it("recovers an interrupted inline answer using its native request instead of issuing another", async () => {
    const { user, fetch } = setup();
    const position = await screen.findByRole("region", {
      name: "Where things stand",
    });
    await user.click(
      within(position).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    const conversation = within(position).getByRole("region", {
      name: "Conversation about this goal",
    });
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
      within(conversation).getByRole("textbox", {
        name: "Follow up about this goal",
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
      vi.fn(() => ({ matches: false })),
    );
    const { user, client } = setup();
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
    await screen.findByRole("button", { name: /Ask about selection/ });
    await act(async () => {
      await client.invalidateQueries({ queryKey: ["focus"] });
    });
    await user.click(
      await screen.findByRole("button", { name: /Ask about selection/ }),
    );
    const conversation = within(position).getByRole("region", {
      name: "Conversation about this goal",
    });
    expect(within(conversation).getByText("About this passage")).toBeVisible();
    expect(
      within(conversation).getByRole("textbox", {
        name: "Follow up about this goal",
      }),
    ).toHaveValue("");
    expect(screen.queryByRole("dialog", { name: "Ask Fyralis" })).toBeNull();
    await waitFor(() => {
      expect(scroll).toHaveBeenCalledWith({
        block: "nearest",
        behavior: "smooth",
      });
      expect(
        within(conversation).getByRole("textbox", {
          name: "Follow up about this goal",
        }),
      ).toHaveFocus();
    });
    range.selectNodeContents(document.querySelector("header")!);
    selection.addRange(range);
    expect(selectedPassage(position, selection)).toBeUndefined();
  });

  it("handles a mixed correction inline, retains failed receipt across collapse and retries the same native turn", async () => {
    const { user, preview, fetch } = setup();
    const position = await screen.findByRole("region", {
      name: "Where things stand",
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
    await user.click(
      within(position).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    let conversation = within(position).getByRole("region", {
      name: "Conversation about this goal",
    });
    await user.type(
      within(conversation).getByRole("textbox", {
        name: "Follow up about this goal",
      }),
      message + "{Enter}",
    );
    await within(conversation).findByText(
      "Given your correction, verification remains open.",
    );
    await within(conversation).findByRole("button", {
      name: "Retry saving this update",
    });
    await user.click(
      within(position).getByRole("button", {
        name: /Show less|Close conversation/,
      }),
    );
    await user.click(
      within(position).getByRole("button", {
        name: /Read assessment detail|Ask a follow-up/,
      }),
    );
    conversation = within(position).getByRole("region", {
      name: "Conversation about this goal",
    });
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
    const dialog = await screen.findByRole("dialog", { name: "Ask Fyralis" });
    await user.click(
      within(dialog).getByText("Read selected context", { exact: true }),
    );
    expect(dialog.querySelector("blockquote")).toBeVisible();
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
  await user.click(screen.getByRole("button", { name: /Ask about this goal/ }));
  const message =
    "From the newest company records you can read, what is the most consequential recent development? Explain why it matters, distinguish reported progress from unresolved readiness, and state the source dates so I do not confuse old records with today.";
  await user.type(
    screen.getByRole("textbox", { name: "Ask Fyralis" }),
    message + "{Enter}",
  );
  const answer = await screen.findByRole("main", { name: "Ask result" });
  expect(
    within(answer).getByRole("heading", { level: 1, name: "Ask Fyralis" }),
  ).toBeVisible();
  const original = within(answer).getByText(message, { selector: "p" });
  expect(original).not.toBeVisible();
  await user.click(within(answer).getByText("Your message", { exact: true }));
  expect(original).toBeVisible();
  expect(original.textContent).toBe(message);
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

import { findAskSurface } from "../test/askSurface";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  HTMLElement.prototype.scrollIntoView = vi.fn();
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function setup() {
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
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), fetch, preview };
}
async function firstAnswer(
  user: ReturnType<typeof userEvent.setup>,
  question = "What prevents Atlas launch?",
) {
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: question },
  });
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const result = await findAskSurface();
  await waitFor(() =>
    expect(result.querySelector(".conversation-answer")).not.toBeNull(),
  );
  return result;
}
const askPosts = (fetch: ReturnType<typeof vi.fn>) =>
  fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );

it("Back keeps the conversation and unsent follow-up; returning does not regenerate it", async () => {
  const { user, fetch } = setup();
  let result = await firstAnswer(user);
  fireEvent.change(within(result).getByRole("textbox"), {
    target: { value: "Keep my next question — 東京 / مرحبا" },
  });
  await user.click(within(result).getByRole("button", { name: /^← / }));
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  result = await findAskSurface();
  expect(await within(result).findByRole("textbox")).toHaveValue(
    "Keep my next question — 東京 / مرحبا",
  );
  expect(
    await within(result).findByText("What prevents Atlas launch?", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  expect(askPosts(fetch)).toHaveLength(1);
});

it("the follow-up shortcut continues the existing answer at its persistent composer", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(
    screen.getAllByRole("main", { name: "Ask Fyralis conversation" }),
  ).toHaveLength(1);
  const input = within(result).getByRole("textbox");
  expect(input).toHaveFocus();
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(input).toHaveFocus();
  fireEvent.change(input, {
    target: { value: "And what remains unapproved?" },
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() =>
    expect(result.querySelectorAll(".conversation-answer")).toHaveLength(2),
  );
  const bodies = askPosts(fetch).map(([, init]) =>
    JSON.parse(String(init?.body)),
  );
  expect(bodies[1].thread_id).toBe(bodies[0].thread_id);
  expect(bodies[1].parent_request_id).toBeTruthy();
  expect(
    within(result).getByText("What prevents Atlas launch?", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
});

it("keeps both turns in chronological order without moving focus away from the composer", async () => {
  const { user } = setup();
  const result = await firstAnswer(user);
  const input = within(result).getByRole("textbox");
  fireEvent.change(input, {
    target: { value: "What does that choice authorize?" },
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await user.click(input);
  await waitFor(() =>
    expect(result.querySelectorAll(".conversation-answer")).toHaveLength(2),
  );
  const questions = result.querySelectorAll(".conversation-question");
  expect(questions[0]).toHaveTextContent("What prevents Atlas launch?");
  expect(questions[1]).toHaveTextContent("What does that choice authorize?");
  expect(input).toHaveFocus();
  const earlier = within(questions[0].closest("article")!);
  await user.click(earlier.getByText(/How we know/));
  expect(
    earlier.getByRole("button", { name: "Read original source ↗" }),
  ).toBeVisible();
  expect(earlier.getByText(/team update/)).toBeVisible();
  expect(result.querySelector(".ask-conversation-history")).toBeNull();
});

it("keeps answer context when asking about an original source", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
  await user.click(within(result).getByText(/How we know/));
  await user.click(
    within(result).getByRole("button", { name: "Read original source ↗" }),
  );
  const source = await screen.findByRole("dialog", { name: "Original source" });
  await user.click(
    await within(source).findByRole("button", {
      name: "Ask about this source",
    }),
  );
  const chat = await findAskSurface();
  const input = await within(chat).findByRole("textbox");
  expect(within(chat).getByText("Original source excerpt")).toBeVisible();
  fireEvent.change(input, {
    target: { value: "Does this change your answer?" },
  });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() =>
    expect(chat.querySelectorAll(".conversation-answer")).toHaveLength(2),
  );
  const bodies = askPosts(fetch).map(([, init]) =>
    JSON.parse(String(init?.body)),
  );
  expect(bodies[1].thread_id).toBe(bodies[0].thread_id);
  expect(bodies[1].parent_request_id).toBeTruthy();
  expect(bodies[1].question).toContain("source synthetic-atlas-source");
  expect(bodies[1].question).toContain("Alex owns that route decision");
  expect(bodies[1].message_text).toBe("Does this change your answer?");
  // An attachment belongs to its submitted turn; later turns retain conversation identity.
  expect(within(chat).queryByText("Original source excerpt")).toBeNull();
  fireEvent.change(input, {
    target: {
      value: "Keep discussing the answer without that attached passage.",
    },
  });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(askPosts(fetch)).toHaveLength(3));
  const next = JSON.parse(String(askPosts(fetch)[2][1]?.body));
  expect(next.thread_id).toBe(bodies[1].thread_id);
  expect(next.parent_request_id).toBeTruthy();
  expect(next.question).not.toContain("Reading context (");
});

it("includes supported-summary citations in the complete source catalog", async () => {
  const { user, fetch, preview } = setup();
  preview.data.evidence["summary-only-source"] = {
    ...preview.data.evidence["synthetic-atlas-source"],
    evidence_id: "summary-only-source",
  };
  const base = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (path, init) => {
    const response = await base(path, init);
    if (String(path) !== "/api/ask" || init?.method !== "POST") return response;
    const answer = await response.json();
    answer.summary_segment = {
      text: "A route choice still needs review.",
      factual: true,
      citations: [
        {
          evidence_id: "summary-only-source",
          document_title: "Summary-only basis",
        },
      ],
    };
    return new Response(JSON.stringify(answer), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  const result = await firstAnswer(user);
  await user.click(within(result).getByText(/How we know/));
  const catalog = result.querySelector(".answer-source-inventory")!;
  expect(within(catalog as HTMLElement).getAllByRole("article")).toHaveLength(
    2,
  );
  const record = within(catalog as HTMLElement)
    .getByText("Summary-only basis", { exact: true })
    .closest("article")!;
  await user.click(
    within(record).getByRole("button", { name: "Read original source ↗" }),
  );
  expect(
    await screen.findByRole("dialog", { name: "Original source" }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.some(
      ([path]) => String(path) === "/api/evidence/summary-only-source",
    ),
  ).toBe(true);
});

it("returns to the same conversation after a failed follow-up and completes an explicit corrected retry", async () => {
  const { user, fetch } = setup();
  let result = await firstAnswer(user);
  const base = fetch.getMockImplementation()!;
  let fail = true;
  fetch.mockImplementation(async (path, init) => {
    if (String(path) === "/api/ask" && init?.method === "POST" && fail) {
      fail = false;
      return new Response(JSON.stringify({ error: "unavailable" }), {
        status: 503,
      });
    }
    return base(path, init);
  });
  fireEvent.change(within(result).getByRole("textbox"), {
    target: { value: "Can this go live?" },
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(result).findByRole("alert");
  await user.click(within(result).getByRole("button", { name: /^← / }));
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  result = await findAskSurface();
  const input = await within(result).findByRole("textbox");
  expect(input).toHaveValue("Can this go live?");
  fireEvent.change(input, {
    target: { value: "What remains unapproved before launch?" },
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() =>
    expect(result.querySelectorAll(".conversation-answer")).toHaveLength(2),
  );
  const posts = askPosts(fetch);
  expect(posts).toHaveLength(3);
  expect(JSON.parse(String(posts[2][1]?.body)).thread_id).toBe(
    JSON.parse(String(posts[0][1]?.body)).thread_id,
  );
});

it("keeps a returned pending conversation open when its reply arrives, without replacing newer writing", async () => {
  const { user, fetch } = setup();
  let result = await firstAnswer(user);
  const base = fetch.getMockImplementation()!;
  let deliver: (() => void) | undefined;
  fetch.mockImplementation(async (path, init) => {
    const response = await base(path, init);
    if (String(path) === "/api/ask" && init?.method === "POST")
      return new Promise<Response>((resolve) => {
        deliver = () => resolve(response);
      });
    return response;
  });
  fireEvent.change(within(result).getByRole("textbox"), {
    target: { value: "What should I check next?" },
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(deliver).toBeDefined());
  await user.click(within(result).getByRole("button", { name: /^← / }));
  expect(
    screen.queryByRole("button", { name: "Dismiss saved answer" }),
  ).toBeNull();
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  result = await findAskSurface();
  const input = await within(result).findByRole("textbox");
  await user.click(input);
  fireEvent.change(input, {
    target: { value: "Keep this next thought while I wait." },
  });
  await act(async () => deliver!());
  await waitFor(() =>
    expect(result.querySelectorAll(".conversation-answer")).toHaveLength(2),
  );
  expect(input).toHaveFocus();
  expect(input).toHaveValue("Keep this next thought while I wait.");
  expect(askPosts(fetch)).toHaveLength(2);
});

it("starts an explicitly new company conversation from Updates without borrowing the old dialogue or attachment", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
  await user.click(within(result).getByText(/How we know/));
  await user.click(
    within(result).getByRole("button", { name: "Read original source ↗" }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Ask about this source" }),
  );
  let chat = await findAskSurface();
  await within(chat).findByRole("textbox");
  await user.click(screen.getByRole("button", { name: "Company updates" }));
  await screen.findByRole("main", { name: "Company updates" });
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  chat = await findAskSurface();
  await user.click(within(chat).getByRole("button", { name: "Conversations" }));
  await user.click(
    within(chat).getByRole("button", { name: "New conversation" }),
  );
  expect(within(chat).queryByText("Original source excerpt")).toBeNull();
  fireEvent.change(await within(chat).findByRole("textbox"), {
    target: { value: "What do the company updates show?" },
  });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(askPosts(fetch)).toHaveLength(2));
  const [first, next] = askPosts(fetch).map(([, init]) =>
    JSON.parse(String(init?.body)),
  );
  expect(next.goal_id).toBeUndefined();
  expect(next.parent_request_id).toBeUndefined();
  expect(next.thread_id).not.toBe(first.thread_id);
  expect(next.message_context).toBeUndefined();
});

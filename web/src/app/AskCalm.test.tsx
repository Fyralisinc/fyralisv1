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
  const result = await screen.findByRole("main", { name: "Ask result" });
  await within(result).findByRole("heading", { name: question });
  return result;
}
const askPosts = (fetch: ReturnType<typeof vi.fn>) =>
  fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );

it("Back keeps the conversation and unsent follow-up; returning does not regenerate it", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
  expect(
    within(result).getByText(/route\. Confirm the release engineer/),
  ).toBeVisible();
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "Keep my next question — 東京 / مرحبا" } },
  );
  await user.click(
    screen.getByRole("button", { name: /^Back from Ask result:/ }),
  );
  await user.click(screen.getByRole("button", { name: /Return to answer/ }));
  expect(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
  ).toHaveValue("Keep my next question — 東京 / مرحبا");
  expect(
    within(result).getByRole("heading", {
      name: "What prevents Atlas launch?",
    }),
  ).toBeVisible();
  expect(askPosts(fetch)).toHaveLength(1);
});

it("the follow-up shortcut continues the existing answer at its persistent composer", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(
    screen.queryByRole("region", { name: "Ask Fyralis" }),
  ).not.toBeInTheDocument();
  const input = within(result).getByRole("textbox", { name: "Ask Fyralis" });
  expect(input).toHaveFocus();
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(input).toHaveFocus();
  fireEvent.change(input, {
    target: { value: "And what remains unapproved?" },
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(result).findByRole("heading", {
    name: "And what remains unapproved?",
  });
  const body = JSON.parse(String(askPosts(fetch)[1][1]?.body));
  expect(body.message_context).toContain("What prevents Atlas launch?");
  expect(body.message_context).toContain("certification route");
});

it("leads with the latest reply, reveals the prior turn on demand and reads a clean new reply from its start", async () => {
  const { user } = setup();
  const result = await firstAnswer(user);
  result.scrollTop = 600;
  const reading = result.querySelector<HTMLElement>(".ask-result-content")!;
  reading.scrollTop = 600;
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "What does that choice authorize?" } },
  );
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  const latest = await within(result).findByRole("heading", {
    name: "What does that choice authorize?",
  });
  await waitFor(() => expect(result).toHaveFocus());
  expect(result.scrollTop).toBe(0);
  expect(reading.scrollTop).toBe(0);
  const history = within(result)
    .getByText(/Earlier messages/)
    .closest("details")!;
  expect(history.open).toBe(false);
  expect(
    latest.compareDocumentPosition(history) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  await user.click(within(result).getByText(/Earlier messages/));
  await user.click(
    within(history).getByText("What prevents Atlas launch?", {
      selector: "summary",
    }),
  );
  expect(
    within(history).getByRole("button", { name: /team update/ }),
  ).toBeVisible();
});

it("keeps answer context when asking about an original source", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
  await user.click(within(result).getByRole("button", { name: /team update/ }));
  const source = await screen.findByRole("dialog", { name: "Original source" });
  await user.click(
    await within(source).findByRole("button", {
      name: "Ask about this source",
    }),
  );
  const composer = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(document.querySelector(".ask-launcher")).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  expect(document.querySelector(".ask-launcher")).toHaveAttribute(
    "aria-controls",
    "ask-entry",
  );
  fireEvent.change(within(composer).getByRole("textbox"), {
    target: { value: "Does this change your answer?" },
  });
  await user.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );
  await screen.findByRole("heading", { name: "Does this change your answer?" });
  const body = JSON.parse(String(askPosts(fetch)[1][1]?.body));
  expect(body.message_context).toContain("What prevents Atlas launch?");
  expect(body.message_context).toContain("Alex owns that route decision");
  expect(body.question).toContain("source synthetic-atlas-source");
  expect(body.message_text).toBe("Does this change your answer?");
  const followUp = screen.getByRole("main", { name: "Ask result" });
  expect(within(followUp).getByText("Original source excerpt")).toBeVisible();
  await user.click(
    within(followUp).getByRole("button", { name: "Remove reading context" }),
  );
  fireEvent.change(
    within(followUp).getByRole("textbox", { name: "Ask Fyralis" }),
    {
      target: {
        value: "Keep discussing the answer without that attached passage.",
      },
    },
  );
  await user.click(
    within(followUp).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(followUp).findByRole("heading", {
    name: "Keep discussing the answer without that attached passage.",
  });
  const next = JSON.parse(String(askPosts(fetch)[2][1]?.body));
  expect(next.message_context).toContain("Does this change your answer?");
  expect(next.message_context).not.toContain("Alex owns that route decision");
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
  await user.click(within(result).getByText(/Sources & context/));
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
  const result = await firstAnswer(user);
  const base = fetch.getMockImplementation()!;
  let fail = true;
  fetch.mockImplementation(async (path, init) => {
    if (String(path) === "/api/ask" && init?.method === "POST" && fail) {
      fail = false;
      return new Response(JSON.stringify({ error: "unavailable" }), {
        status: 503,
        headers: { "Content-Type": "application/json" },
      });
    }
    return base(path, init);
  });
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "Can this go live?" } },
  );
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(result).findByRole("alert");
  await user.click(
    screen.getByRole("button", { name: /^Back from Ask result:/ }),
  );
  await user.click(screen.getByRole("button", { name: /Return to answer/ }));
  const input = within(result).getByRole("textbox", { name: "Ask Fyralis" });
  expect(input).toHaveValue("Can this go live?");
  fireEvent.change(input, {
    target: { value: "What remains unapproved before launch?" },
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(
    await within(result).findByRole("heading", {
      name: "What remains unapproved before launch?",
    }),
  ).toBeVisible();
  const posts = askPosts(fetch);
  expect(posts).toHaveLength(3);
  expect(JSON.parse(String(posts[2][1]?.body)).message_context).toContain(
    "What prevents Atlas launch?",
  );
});

it("keeps a returned pending conversation open when its reply arrives, without replacing newer writing", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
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
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "What should I check next?" } },
  );
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(deliver).toBeDefined());
  await user.click(
    screen.getByRole("button", { name: /^Back from Ask result:/ }),
  );
  expect(
    screen.queryByRole("button", { name: "Dismiss saved answer" }),
  ).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /Return to answer/ }));
  const input = within(result).getByRole("textbox", { name: "Ask Fyralis" });
  await user.click(input);
  fireEvent.change(input, {
    target: { value: "Keep this next thought while I wait." },
  });
  await act(async () => deliver!());
  expect(
    await within(result).findByRole("heading", {
      name: "What should I check next?",
    }),
  ).toBeVisible();
  expect(input).toHaveFocus();
  expect(input).toHaveValue("Keep this next thought while I wait.");
  expect(askPosts(fetch)).toHaveLength(2);
});

it("starts a company Ask from Updates without inheriting the old dialogue, while keeping any explicit attachment visible", async () => {
  const { user, fetch } = setup();
  const result = await firstAnswer(user);
  await user.click(within(result).getByRole("button", { name: /team update/ }));
  const source = await screen.findByRole("dialog", { name: "Original source" });
  await user.click(
    await within(source).findByRole("button", {
      name: "Ask about this source",
    }),
  );
  let composer = screen.getByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(within(composer).getByRole("textbox"), {
    target: { value: "Keep this source in view." },
  });
  await user.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );
  await screen.findByRole("heading", { name: "Keep this source in view." });
  await user.click(screen.getByRole("button", { name: "Company updates" }));
  await screen.findByRole("main", { name: "Company updates" });
  const entry = screen.getByRole("button", {
    name: /Ask a follow-up|Ask about your company/,
  });
  expect(entry).toHaveAttribute("aria-controls", "ask-entry");
  expect(entry).not.toHaveAttribute("aria-haspopup");
  expect(entry).toHaveTextContent("Ask about your company");
  await user.click(entry);
  composer = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(within(composer).getByText("Original source excerpt")).toBeVisible();
  fireEvent.change(within(composer).getByRole("textbox"), {
    target: { value: "What do the company updates show?" },
  });
  await user.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );
  await screen.findByRole("heading", {
    name: "What do the company updates show?",
  });
  const body = JSON.parse(String(askPosts(fetch)[2][1]?.body));
  expect(body.goal_id).toBeUndefined();
  expect(body.message_context).toContain("Alex owns that route decision");
  expect(body.message_context).not.toContain("What prevents Atlas launch?");
  expect(body.message_context).not.toContain("Keep this source in view.");
});

import { findAskSurface } from "../test/askSurface";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  within,
  waitFor,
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
it("opens a linked older reply in its own place without resubmitting the thread", async () => {
  const preview = createPreviewApi();
  const thread = "linked-thread";
  const target = "product-ask:linked-older";
  const latest = "product-ask:linked-newer";
  window.history.replaceState(
    {},
    "",
    `/?thread=${thread}&reply=${encodeURIComponent(target)}`,
  );
  const base = `/api/ask/threads/${thread}`;
  const row = (id: string, text: string) => ({
    conversation_id: id,
    status: "completed",
    mode: "quick_answer",
    query: text,
    answer: text,
  });
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    if (
      path === base ||
      path === `${base}?before=${encodeURIComponent(latest)}`
    ) {
      return Response.json({
        thread_id: thread,
        goal_id: null,
        title: "Saved discussion",
        updated_at: "",
        draft: "",
        draft_revision: 0,
        messages:
          path === base
            ? [row(latest, "Current reply")]
            : [row(target, "Requested older reply")],
        earlier_cursor: path === base ? latest : null,
      });
    }
    return preview.fetch(input, init);
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  );
  const chat = await findAskSurface();
  const linked = await within(chat).findByText("Requested older reply", {
    selector: ".conversation-question",
  });
  expect(linked.closest("article")).toHaveFocus();
  expect(new URLSearchParams(location.search).get("reply")).toBe(target);
  expect(
    fetch.mock.calls.some(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toBe(false);
});

it("lets a reopened failed question return to the composer without resending it", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  const thread = "failed-reply-thread";
  const requestId = "product-ask:failed-reply";
  const question = "Which proposal has an independent check?";
  const submissions: Record<string, unknown>[] = [];
  window.history.replaceState({}, "", `/?thread=${thread}`);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      if (path === `/api/ask/threads/${thread}`) {
        return Response.json({
          thread_id: thread,
          goal_id: null,
          title: question,
          updated_at: "2026-11-21T18:00:00Z",
          draft: "",
          draft_revision: 0,
          latest_request_id: requestId,
          latest_request_status: "failed",
          messages: [
            {
              conversation_id: requestId,
              status: "failed",
              query: question,
              mode: "quick_answer",
            },
          ],
        });
      }
      if (path === "/api/ask" && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        submissions.push(body);
        return Response.json({
          conversation_id: `product-ask:${body.request_id}`,
          status: "completed",
          query: body.question,
          mode: "quick_answer",
          answer: "The independent check is saved.",
        });
      }
      return preview.fetch(input, init);
    }),
  );
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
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
  const chat = await findAskSurface();
  const input = await within(chat).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  const useQuestion = await within(chat).findByRole("button", {
    name: "Use question again",
  });
  fireEvent.change(input, { target: { value: "Keep my next question" } });
  expect(
    within(chat).queryByRole("button", { name: "Use question again" }),
  ).toBeNull();
  expect(input).toHaveValue("Keep my next question");
  fireEvent.change(input, { target: { value: "" } });
  await user.click(
    await within(chat).findByRole("button", { name: "Use question again" }),
  );
  expect(useQuestion).not.toBeInTheDocument();
  expect(input).toHaveValue(question);
  expect(input).toHaveFocus();
  expect(submissions).toHaveLength(0);
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(
    await within(chat).findByText("The independent check is saved."),
  ).toBeVisible();
  expect(submissions).toHaveLength(1);
  expect(submissions[0]).toMatchObject({
    question,
    thread_id: thread,
    parent_request_id: requestId,
  });
});

it("does not claim an offline question was saved and explicitly recovers exact writing", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  let offline = false;
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    if (offline && String(input).startsWith("/api/ask"))
      throw new TypeError("Offline");
    return preview.fetch(input, init);
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const user = userEvent.setup();
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  const chat = await findAskSurface();
  const input = await within(chat).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  const text = "Keep this exact thought — 東京";
  offline = true;
  fireEvent.change(input, { target: { value: text } });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(chat).findByRole("alert");
  expect(chat).not.toHaveTextContent("Your question is saved");
  expect(input).toHaveValue(text);
  expect(
    within(chat).queryByRole("heading", {
      name: "What would help you move forward?",
    }),
  ).toBeNull();
  offline = false;
  await user.click(
    within(chat).getByRole("button", { name: "Check saved reply" }),
  );
  expect(
    await within(chat).findByText(
      /wasn’t received|couldn’t confirm|not received/i,
    ),
  ).toBeVisible();
  expect(input).toHaveValue(text);
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() =>
    expect(chat.querySelectorAll(".conversation-turn")).toHaveLength(1),
  );
  expect(
    within(chat).getByText(text, { selector: ".conversation-question" }),
  ).toBeVisible();
  await waitFor(() => expect(input).toHaveValue(""));
  expect(chat.querySelector(".conversation-save")).not.toHaveTextContent(
    "Writing hasn’t saved",
  );
});
it("keeps follow-ups in one transcript and reopens separate saved threads and writing", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", vi.fn(preview.fetch));
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const user = userEvent.setup();
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  const chat = await findAskSurface();
  const input = await within(chat).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  fireEvent.change(input, {
    target: { value: "What does Atlas need from me?" },
  });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await within(chat).findByText("What does Atlas need from me?", {
    selector: ".conversation-question",
  });
  await waitFor(() => expect(input).toHaveValue(""));
  fireEvent.change(input, {
    target: { value: "Explain the remaining Atlas decision." },
  });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() =>
    expect(chat.querySelectorAll(".conversation-turn")).toHaveLength(2),
  );
  await waitFor(() => expect(input).toHaveValue(""));
  expect(
    within(chat).getByText("What does Atlas need from me?", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  expect(chat.querySelectorAll(".conversation-date")).toHaveLength(2);
  const reading = chat.querySelector<HTMLElement>(".conversation-transcript")!;
  Object.defineProperty(reading, "scrollHeight", {
    configurable: true,
    value: 2000,
  });
  Object.defineProperty(reading, "clientHeight", {
    configurable: true,
    value: 300,
  });
  reading.scrollTop = 137;
  fireEvent.scroll(reading);
  await user.click(
    within(chat).getByRole("button", { name: "New conversation" }),
  );
  const second = within(chat).getByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(second, {
    target: { value: "Keep my private next thought 東京" },
  });
  await within(chat).findByText("Draft saved");
  await user.click(within(chat).getByRole("button", { name: "Conversations" }));
  await user.click(
    await within(chat).findByRole("button", {
      name: /What does Atlas need from me/,
    }),
  );
  await waitFor(() =>
    expect(chat.querySelectorAll(".conversation-turn")).toHaveLength(2),
  );
  expect(chat.querySelector(".conversation-transcript")?.scrollTop).toBe(137);
  expect(within(chat).getByRole("textbox")).toHaveValue("");
  await user.click(within(chat).getByRole("button", { name: "Conversations" }));
  await user.click(
    await within(chat).findByRole("button", {
      name: /Unfinished conversation/,
    }),
  );
  expect(await within(chat).findByRole("textbox")).toHaveValue(
    "Keep my private next thought 東京",
  );
});

it("recovers the exact accepted request without clearing an identical newer draft", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  let issued = "";
  let thread = "";
  let posts = 0;
  let recovered = false;
  const text = "Keep the Friday constraint";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      if (path === "/api/ask" && init?.method === "POST") {
        posts++;
        const body = JSON.parse(String(init.body));
        issued = "product-ask:" + body.request_id;
        thread = body.thread_id;
        return new Response(
          JSON.stringify({ conversation_id: issued, status: "pending" }),
          { status: 202 },
        );
      }
      if (path.endsWith("/events"))
        throw new TypeError("connection interrupted");
      if (issued && path === "/api/ask/" + encodeURIComponent(issued)) {
        recovered = true;
        return new Response(
          JSON.stringify({
            conversation_id: issued,
            status: "completed",
            query: text,
            mode: "quick_answer",
            goal_id: null,
            answer: "The original reply is recovered.",
          }),
        );
      }
      if (thread && path === "/api/ask/threads/" + thread)
        return new Response(
          JSON.stringify({
            thread_id: thread,
            goal_id: null,
            title: text,
            updated_at: new Date().toISOString(),
            draft: "",
            draft_revision: 0,
            messages: [],
          }),
        );
      return preview.fetch(input, init);
    }),
  );
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const user = userEvent.setup();
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  const chat = await findAskSurface();
  const input = await within(chat).findByRole("textbox");
  fireEvent.change(input, { target: { value: text } });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(input).toHaveValue(""));
  fireEvent.change(input, { target: { value: text } });
  await user.click(
    await within(chat).findByRole("button", { name: "Check saved reply" }),
  );
  await within(chat).findByText("The original reply is recovered.");
  expect(input).toHaveValue(text);
  expect(posts).toBe(1);
  expect(recovered).toBe(true);
});

it("stops only the active reply and preserves a newer unfinished thought", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  let issued = "",
    thread = "",
    stopped = false;
  let stream: ReadableStreamDefaultController<Uint8Array> | undefined;
  const query = "Explain the company situation";
  const reply = () => ({
    conversation_id: issued,
    status: stopped ? "cancelled" : "pending",
    query,
    goal_id: null,
    mode: "quick_answer",
  });
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    if (path === "/api/ask" && init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      issued = "product-ask:" + body.request_id;
      thread = body.thread_id;
      return new Response(JSON.stringify(reply()), { status: 202 });
    }
    if (issued && path === `/api/ask/${encodeURIComponent(issued)}/events`)
      return new Response(
        new ReadableStream<Uint8Array>({
          start(controller) {
            stream = controller;
          },
        }),
      );
    if (issued && path === `/api/ask/${encodeURIComponent(issued)}/cancel`) {
      stopped = true;
      stream?.enqueue(
        new TextEncoder().encode("data: " + JSON.stringify(reply()) + "\n\n"),
      );
      stream?.close();
      return new Response(JSON.stringify(reply()));
    }
    if (issued && path === `/api/ask/${encodeURIComponent(issued)}`)
      return new Response(JSON.stringify(reply()));
    if (thread && path === "/api/ask/threads/" + thread)
      return new Response(
        JSON.stringify({
          thread_id: thread,
          goal_id: null,
          title: query,
          updated_at: "",
          draft: "",
          draft_revision: 0,
          messages: [reply()],
        }),
      );
    return preview.fetch(input, init);
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const user = userEvent.setup();
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  const chat = await findAskSurface();
  const input = await within(chat).findByRole("textbox");
  fireEvent.change(input, { target: { value: query } });
  await user.click(
    within(chat).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(stream).toBeDefined());
  fireEvent.change(input, {
    target: { value: "Keep this newer thought — 東京" },
  });
  await user.click(within(chat).getByRole("button", { name: "Stop reply" }));
  await waitFor(() => expect(chat).toHaveTextContent("Reply stopped."));
  expect(input).toHaveValue("Keep this newer thought — 東京");
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).endsWith("/cancel") && init?.method === "POST",
    ),
  ).toHaveLength(1);
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

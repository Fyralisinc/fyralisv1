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
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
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
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function setup(
  override?: (
    path: RequestInfo | URL,
    init?: RequestInit,
  ) => Response | Promise<Response> | undefined,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(
    (path: RequestInfo | URL, init?: RequestInit) =>
      override?.(path, init) ?? preview.fetch(path, init),
  );
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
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
  return { user: userEvent.setup(), fetch, preview };
}
const input = () => screen.getByRole("textbox", { name: "Ask Fyralis" });
function write(text: string) {
  fireEvent.change(input(), { target: { value: text } });
}
async function send(user: ReturnType<typeof userEvent.setup>, text: string) {
  write(text);
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const result = await findAskSurface();
  await within(result).findByText(text, { selector: ".conversation-question" });
  await waitFor(() =>
    expect(result.querySelector(".conversation-answer")).not.toBeNull(),
  );
  return result;
}
const posts = (fetch: ReturnType<typeof vi.fn>) =>
  fetch.mock.calls
    .filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    )
    .map(([, init]) => JSON.parse(String(init?.body)));

it("returns a goal conversation's exact draft and scope after a Home detour, then sends successfully", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  let result = await send(user, "What needs me on this goal?");
  expect(
    within(result).queryByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  ).toBeNull();
  write("And who is waiting for me — 東京 / مرحبا?");
  await user.click(screen.getByRole("button", { name: "Home" }));
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  result = await findAskSurface();
  await within(result).findByRole("textbox");
  expect(input()).toHaveValue("And who is waiting for me — 東京 / مرحبا?");
  expect(
    within(result).getByRole("button", { name: /^← Launch Atlas/ }),
  ).toBeVisible();
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(input()).toHaveFocus();
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await within(result).findByText("And who is waiting for me — 東京 / مرحبا?", {
    selector: ".conversation-question",
  });
  expect(posts(fetch)).toHaveLength(2);
  expect(posts(fetch)[1]).toMatchObject({
    goal_id: "atlas",
    message_text: "And who is waiting for me — 東京 / مرحبا?",
  });
  expect(posts(fetch)[1].goal_version_id).toBe(posts(fetch)[0].goal_version_id);
  expect(posts(fetch)[1].thread_id).toBe(posts(fetch)[0].thread_id);
  expect(posts(fetch)[1].parent_request_id).toBeTruthy();
});

it("keeps a company conversation broad and its draft intact after inspecting the inferred goal", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  let result = await send(user, "What needs my attention on Atlas?");
  write("How does this compare across the company?");
  await user.click(
    within(result).getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  result = await findAskSurface();
  await within(result).findByRole("textbox");
  expect(input()).toHaveValue("How does this compare across the company?");
  expect(
    within(result).getByRole("button", { name: "← Your company" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await within(result).findByText("How does this compare across the company?", {
    selector: ".conversation-question",
  });
  expect(posts(fetch)[1].goal_id).toBeUndefined();
  expect(posts(fetch)[1].goal_version_id).toBeUndefined();
  expect(posts(fetch)[1].thread_id).toBe(posts(fetch)[0].thread_id);
  expect(posts(fetch)[1].parent_request_id).toBeTruthy();
});

it("keeps older messages readable without borrowing them into a new question's follow-up", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  await send(user, "Atlas route question — previous thread");
  await user.click(screen.getByRole("button", { name: "Home" }));
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  expect(
    screen.queryByText("Your reply is ready when you are."),
  ).not.toBeInTheDocument();
  let result = await send(user, "What does hiring need from me?");
  expect(posts(fetch)[1].message_context).toBeUndefined();
  await send(user, "Who should I follow up with?");
  expect(posts(fetch)[2].thread_id).toBe(posts(fetch)[1].thread_id);
  expect(posts(fetch)[2].thread_id).not.toBe(posts(fetch)[0].thread_id);
  expect(posts(fetch)[2].parent_request_id).toBeTruthy();
  expect(
    within(result).queryByText("Atlas route question — previous thread", {
      selector: ".conversation-question",
    }),
  ).toBeNull();
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(screen.getByRole("button", { name: "Conversations" }));
  await user.click(
    await screen.findByRole("button", {
      name: /Atlas route question — previous thread/,
    }),
  );
  expect(
    await screen.findByText("Atlas route question — previous thread", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  expect(posts(fetch)).toHaveLength(3);
});

it("restores an earlier method's original goal scope after Dismiss and an unrelated company answer", async () => {
  const workflow = {
    format_version: 1,
    authoring_id: "journey-method",
    revision: 1,
    phase: "needs_input",
    instruction: "Prepare Atlas review",
    question: "What cutoff applies?",
    feedback: [],
    values: {},
    can_author: true,
    can_promote: true,
    sources: [],
  };
  const saved = {
    conversation_id: "journey-method-answer",
    status: "completed",
    mode: "quick_answer",
    query: "Prepare Atlas review",
    goal_id: "atlas",
    answer: "",
    message_receipt: { workflow },
  };
  const json = (value: unknown) =>
    new Response(JSON.stringify(value), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  let first = true;
  let methodThread = "";
  const { user, fetch } = setup((path, init) => {
    if (methodThread && String(path) === "/api/ask/threads/" + methodThread)
      return json({
        thread_id: methodThread,
        goal_id: "atlas",
        title: saved.query,
        updated_at: "2026-11-10T00:00:00Z",
        draft: "",
        draft_revision: 0,
        messages: [saved],
      });
    if (String(path).startsWith("/api/workflows/authoring/"))
      return json({ workflow });
    if (String(path) === "/api/ask/journey-method-answer") return json(saved);
    if (String(path) === "/api/ask" && init?.method === "POST" && first) {
      first = false;
      methodThread = JSON.parse(String(init.body)).thread_id;
      return json(saved);
    }
  });
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  await send(user, "Prepare Atlas review");
  fireEvent.change(
    await screen.findByRole("textbox", { name: "Your answer" }),
    { target: { value: "Use the Friday cutoff — 東京." } },
  );
  await user.click(screen.getByRole("button", { name: "Home" }));

  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  await send(user, "What does hiring need from me?");
  await user.click(screen.getByRole("button", { name: "Unsent writing" }));
  await user.click(
    screen.getByRole("button", { name: "Resume method correction" }),
  );
  await waitFor(() =>
    expect(
      screen.getByDisplayValue("Use the Friday cutoff — 東京."),
    ).toHaveFocus(),
  );
  expect(screen.getByRole("button", { name: /^← Launch Atlas/ })).toBeVisible();
  await send(user, "Who is waiting on this review?");
  expect(posts(fetch)[2].goal_id).toBe("atlas");
  expect(posts(fetch)[2].thread_id).toBe(posts(fetch)[0].thread_id);
  expect(posts(fetch)[2].thread_id).not.toBe(posts(fetch)[1].thread_id);
  expect(posts(fetch)[2].parent_request_id).toBe("journey-method-answer");
  expect(
    fetch.mock.calls.filter(
      ([path]) => String(path) === "/api/ask/threads/" + methodThread,
    ),
  ).not.toHaveLength(0);
});

it("shows the choice once in its goal while retaining the receipt's copy action and Home return", async () => {
  let failFocus = false;
  const { user, fetch } = setup((path) =>
    failFocus && String(path).includes("/goals/atlas/focus")
      ? new Response(JSON.stringify({ error: "controlled_focus_failure" }), {
          status: 503,
          headers: { "Content-Type": "application/json" },
        })
      : undefined,
  );
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: "Review decision: Choose Atlas’s certification route",
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /Request a formal limited-launch exception review/,
    }),
  );
  await user.click(screen.getByRole("button", { name: "Confirm choice" }));
  const receipt = await screen.findByRole("status", {
    name: "Decision recorded",
  });
  expect(
    within(receipt).queryByRole("button", { name: "View related goal" }),
  ).toBeNull();
  const goal = await screen.findByRole("main", { name: "Goal detail" });
  await within(goal).findByRole("heading", {
    name: "Your decision is recorded",
  });
  expect(within(receipt).queryByRole("heading")).not.toBeInTheDocument();
  expect(
    within(receipt).queryByText(
      "Request a formal limited-launch exception review.",
    ),
  ).not.toBeInTheDocument();
  expect(
    within(receipt).getByRole("button", { name: "Copy decision to share" }),
  ).toBeVisible();
  expect(within(receipt).getByText(/No message was sent/)).toBeVisible();
  expect(
    within(receipt).queryByRole("button", { name: "View related goal" }),
  ).not.toBeInTheDocument();
  expect(
    within(goal).getByText("Request a formal limited-launch exception review."),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Home" }));
  expect(
    within(receipt).getByRole("heading", {
      name: "Choose Atlas’s certification route",
    }),
  ).toBeVisible();
  failFocus = true;
  await user.click(
    within(receipt).getByRole("button", { name: "View related goal" }),
  );
  await screen.findByRole("heading", {
    name: "The saved assessment couldn’t be loaded",
  });
  expect(
    within(receipt).getByRole("heading", {
      name: "Choose Atlas’s certification route",
    }),
  ).toBeVisible();
  expect(
    within(receipt).getByText(
      "Request a formal limited-launch exception review.",
    ),
  ).toBeVisible();
  failFocus = false;
  await user.click(within(goal).getByRole("button", { name: "Try again" }));
  await within(goal).findByRole("heading", {
    name: "Your decision is recorded",
  });
  expect(within(receipt).queryByRole("heading")).not.toBeInTheDocument();
  expect(
    fetch.mock.calls.filter(
      ([path, init]) =>
        String(path).endsWith("/commit") && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

it("announces a newly deferred inline reply in another composer without stealing its newer writing", async () => {
  let count = 0;
  let resolve!: (response: Response) => void;
  let pending!: [RequestInfo | URL, RequestInit | undefined];
  const { user, fetch, preview } = setup((path, init) => {
    if (
      String(path) === "/api/ask" &&
      init?.method === "POST" &&
      ++count === 2
    ) {
      pending = [path, init];
      return new Promise<Response>((done) => {
        resolve = done;
      });
    }
  });
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  await send(user, "What needs my attention on Atlas?");
  write("Keep both Atlas requests in view.");
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await user.click(screen.getByRole("button", { name: "Home" }));
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  const dialog = await findAskSurface();
  await within(dialog).findByRole("textbox");
  write("My new topic must stay intact.");
  within(dialog).getByRole("textbox").focus();
  await act(async () => resolve(await preview.fetch(...pending)));
  await waitFor(() =>
    expect(dialog.querySelectorAll(".conversation-answer")).toHaveLength(2),
  );
  expect(within(dialog).getByRole("textbox")).toHaveValue(
    "My new topic must stay intact.",
  );
  expect(within(dialog).getByRole("textbox")).toHaveFocus();

  await screen.findByText("Keep both Atlas requests in view.", {
    selector: ".conversation-question",
  });
  expect(input()).toHaveValue("My new topic must stay intact.");
  expect(posts(fetch)).toHaveLength(2);
});

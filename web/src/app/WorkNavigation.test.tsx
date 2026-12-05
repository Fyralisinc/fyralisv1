import { openRecentConversation } from "../test/askSurface";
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
import { createPreviewApi } from "../preview/api";
import { api } from "../api/client";
import { useUI } from "../state/ui";
import { App } from "./App";
import type { WorkflowProjection } from "../api/workflows";

const { useWork } = vi.hoisted(() => ({ useWork: vi.fn() }));
vi.mock("./WorkHub", () => ({
  WorkHub: () => (
    <section aria-label="Installed company work">
      <button onClick={useWork}>Open installed work</button>
    </section>
  ),
}));

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=work");
  sessionStorage.clear();
  useWork.mockClear();
  useUI.setState({
    section: "work",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());

function setup(staffOperations = false) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    if (staffOperations && String(input) === "/api/work/staff-questions")
      return Response.json({ questions: [] });
    if (staffOperations && String(input) === "/api/work/staff-cases")
      return Response.json({ subscription_ids: [] });
    const response = await preview.fetch(input, init);
    if (String(input) !== "/api/session") return response;
    const session = await response.json();
    return new Response(
      JSON.stringify({
        ...session,
        operations: {
          ...session.operations,
          work: !staffOperations,
          work_read: !staffOperations,
          understanding: true,
          simulated_staff_questions: staffOperations,
          staff_case_subscriptions: staffOperations,
        },
      }),
      {
        status: response.status,
        headers: { "Content-Type": "application/json" },
      },
    );
  });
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
  return { fetch, user: userEvent.setup() };
}

async function askFromWork(
  user: ReturnType<typeof userEvent.setup>,
  question = "What needs my attention first?",
) {
  await user.click(
    (
      await screen.findAllByRole("button", { name: /Ask about your company/ })
    )[0],
  );
  const dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(
    within(dialog).getByRole("textbox", { name: "Ask Fyralis" }),
    {
      target: { value: question },
    },
  );
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  const answer = await screen.findByRole("main", {
    name: "Ask Fyralis conversation",
  });
  await waitFor(() =>
    expect(answer.querySelector(".conversation-answer")).not.toBeNull(),
  );
  return answer;
}

it("keeps the Work overview focused on assignments", async () => {
  setup();
  expect(
    await screen.findByRole("region", { name: "Installed company work" }),
  ).toBeVisible();
  expect(screen.queryByText("Understand this work")).toBeNull();
  expect(screen.queryByRole("region", { name: "Case follow-ups" })).toBeNull();
  expect(
    screen.queryByRole("region", { name: "Simulated WhatsApp inbox" }),
  ).toBeNull();
});

it("opens Work for signed staff with only simulated case and inbox operations", async () => {
  setup(true);
  expect(await screen.findByText("No questions have arrived.")).toBeVisible();
  expect(
    await screen.findByText("No follow-up rules have been activated."),
  ).toBeVisible();
  expect(
    screen.queryByRole("region", { name: "Installed company work" }),
  ).toBeNull();
});

it("returns to Work from an answer when Work is already the selected section, preserving the reply", async () => {
  const { fetch, user } = setup();
  const work = await screen.findByRole("region", {
    name: "Installed company work",
  });
  const answer = await askFromWork(user);
  expect(work).not.toBeVisible();
  expect(useUI.getState().section).toBe("work");
  await user.click(screen.getByRole("button", { name: "Work" }));
  expect(useUI.getState().section).toBe("work");
  expect(answer).not.toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Return to conversation" }),
  ).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Continue conversation" }),
  ).toBeNull();
  expect(
    screen.getByRole("region", { name: "Installed company work" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Open installed work" }));
  expect(useWork).toHaveBeenCalledTimes(1);
  await openRecentConversation(user);
  const returned = await screen.findByRole("main", {
    name: "Ask Fyralis conversation",
  });
  expect(
    await within(returned).findByText("What needs my attention first?"),
  ).toBeVisible();
  expect(
    screen.queryByRole("region", { name: "Installed company work" }),
  ).toBeNull();
  expect(
    fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
  ).toHaveLength(1);
});

it("keeps a late inline reply saved after explicit same-section Work navigation", async () => {
  const { fetch, user } = setup();
  const answer = await askFromWork(user);
  const original = fetch.getMockImplementation()!;
  let complete!: () => void;
  fetch.mockImplementation(async (input, init) => {
    const response = await original(input, init);
    if (String(input) === "/api/ask") {
      await new Promise<void>((resolve) => {
        complete = resolve;
      });
    }
    return response;
  });
  fireEvent.change(
    within(answer).getByRole("textbox", { name: "Ask Fyralis" }),
    {
      target: { value: "Which work can proceed?" },
    },
  );
  await user.click(
    within(answer).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(complete).toBeTypeOf("function"));
  await user.click(screen.getByRole("button", { name: "Work" }));
  expect(answer).not.toBeVisible();
  await act(async () => complete());
  expect(answer).not.toBeVisible();
  expect(
    screen.getByRole("region", { name: "Installed company work" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("region", { name: "Ask Fyralis" }),
  ).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Open installed work" }));
  expect(useWork).toHaveBeenCalledTimes(1);
  await openRecentConversation(user);
  const returned = await screen.findByRole("main", {
    name: "Ask Fyralis conversation",
  });
  expect(
    await within(returned).findByText("Which work can proceed?"),
  ).toBeVisible();
  await waitFor(() =>
    expect(returned.querySelectorAll(".conversation-answer")).toHaveLength(2),
  );
  expect(
    fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
  ).toHaveLength(2);
});

it("advances a newly submitted teaching intent once and never advances it on navigation or refresh", async () => {
  const { fetch, user } = setup();
  const original = fetch.getMockImplementation()!;
  const initial: WorkflowProjection = {
    format_version: 1,
    authoring_id: "workflow:new-intent",
    revision: 1,
    phase: "drafting",
    instruction: "Prepare a source packet.",
    feedback: [],
    values: {},
    can_author: true,
    can_promote: false,
    sources: [],
  };
  const advanced: WorkflowProjection = {
    ...initial,
    revision: 3,
    phase: "needs_input",
    question: "Who should review this packet?",
  };
  let issuedRequest: string;
  fetch.mockImplementation(async (input, init) => {
    const url = String(input);
    if (url === "/api/workflows/authoring/workflow%3Anew-intent/commands")
      return new Response(JSON.stringify({ workflow: advanced }), {
        headers: { "Content-Type": "application/json" },
      });
    if (url === "/api/workflows/authoring/workflow%3Anew-intent")
      return new Response(JSON.stringify({ workflow: advanced }), {
        headers: { "Content-Type": "application/json" },
      });
    const response = await original(input, init);
    if (
      url.startsWith("/api/ask/threads/") &&
      !init?.method &&
      response.ok &&
      issuedRequest
    ) {
      const thread = await response.json();
      return Response.json({
        ...thread,
        messages: thread.messages.map((message: { conversation_id: string }) =>
          message.conversation_id === issuedRequest
            ? { ...message, message_receipt: { workflow: advanced } }
            : message,
        ),
      });
    }
    if (url !== "/api/ask") return response;
    const answer = await response.json();
    issuedRequest = answer.conversation_id;
    return new Response(
      JSON.stringify({ ...answer, message_receipt: { workflow: initial } }),
      { headers: { "Content-Type": "application/json" } },
    );
  });
  await askFromWork(user, "Prepare a source packet for review.");
  await screen.findByText("Who should review this packet?");
  const commands = () =>
    fetch.mock.calls.filter(([url]) => String(url).endsWith("/commands"));
  expect(commands()).toHaveLength(1);
  expect(JSON.parse(String(commands()[0][1]?.body))).toEqual({
    command_id: "workflow:new-intent:first-plan",
    expected_revision: 1,
    operation: "advance",
    payload: {},
  });
  const threadId = new URLSearchParams(window.location.search).get("thread");
  expect(threadId).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Refresh method" }));
  await user.click(screen.getByRole("button", { name: "Work" }));
  await openRecentConversation(user);
  await screen.findByText("Who should review this packet?");
  expect(new URLSearchParams(window.location.search).get("thread")).toBe(
    threadId,
  );
  expect(commands()).toHaveLength(1);
});

it("discards a delayed first-plan response after logout without revealing the old teaching result", async () => {
  const { fetch, user } = setup();
  const original = fetch.getMockImplementation()!;
  const workflow: WorkflowProjection = {
    format_version: 1,
    authoring_id: "workflow:old-session",
    revision: 1,
    phase: "drafting",
    instruction: "Prepare a private source packet.",
    feedback: [],
    values: {},
    can_author: true,
    can_promote: false,
    sources: [],
  };
  let complete!: () => void;
  fetch.mockImplementation(async (input, init) => {
    const url = String(input);
    if (url === "/api/workflows/authoring/workflow%3Aold-session/commands") {
      await new Promise<void>((resolve) => {
        complete = resolve;
      });
      return new Response(
        JSON.stringify({
          workflow: {
            ...workflow,
            revision: 3,
            phase: "needs_input",
            question: "Private old-session reviewer question",
          },
        }),
        { headers: { "Content-Type": "application/json" } },
      );
    }
    const response = await original(input, init);
    if (url !== "/api/ask") return response;
    const answer = await response.json();
    return new Response(
      JSON.stringify({ ...answer, message_receipt: { workflow } }),
      { headers: { "Content-Type": "application/json" } },
    );
  });
  await user.click(
    (
      await screen.findAllByRole("button", { name: /Ask about your company/ })
    )[0],
  );
  const dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(
    within(dialog).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "Prepare a private source packet." } },
  );
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  await waitFor(() => expect(complete).toBeTypeOf("function"));
  await act(async () => {
    await api.logout();
  });
  await act(async () => {
    complete();
  });
  await screen.findByRole("heading", { name: "Open Fyralis" });
  expect(
    screen.queryByText("Private old-session reviewer question"),
  ).not.toBeInTheDocument();
  expect(
    fetch.mock.calls.some(
      ([url]) =>
        String(url) === "/api/workflows/authoring/workflow%3Aold-session",
    ),
  ).toBe(false);
});

it("opens Work without hydrating company Goals, then loads the catalog when requested", async () => {
  const { fetch, user } = setup();
  expect(
    await screen.findByRole("region", { name: "Installed company work" }),
  ).toBeVisible();
  const catalogReads = () =>
    fetch.mock.calls.filter(([input]) =>
      /^\/api\/(company\/cards|goals\?)/.test(String(input)),
    );
  expect(catalogReads()).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  expect(
    await screen.findByRole("main", { name: "Your company goals" }),
  ).toBeVisible();
  await waitFor(() => expect(catalogReads().length).toBeGreaterThan(0));
});

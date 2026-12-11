import { getAskSurface } from "../test/askSurface";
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
import type { WorkFrame } from "../model";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

const { mounted } = vi.hoisted(() => ({ mounted: vi.fn() }));
const first: WorkFrame = {
  request: {
    command_id: "work:release/F-77?R3",
    outcome: "Prepare the current release evidence",
  },
  status: "waiting",
  version: 4,
  wait: {
    key: "reviewer",
    question: "Who will review?",
    reason: "human_decision",
  },
  pending: null,
  messages: [],
  results: [],
};
const second: WorkFrame = {
  ...first,
  request: {
    command_id: "work:report 2",
    outcome: "Reconcile supplier exceptions",
  },
};
vi.mock("./WorkHub", async () => {
  const { useEffect, useState } = await import("react");
  return {
    WorkHub: ({
      selectedWorkId,
      onSelectWork,
      onAsk,
    }: {
      selectedWorkId?: string;
      onSelectWork?: (id: string) => void;
      onAsk?: (work?: WorkFrame) => void;
    }) => {
      const [preview, setPreview] = useState("");
      useEffect(() => {
        mounted();
      }, []);
      const selected = [first, second].find(
        (work) => work.request.command_id === selectedWorkId,
      );
      return (
        <section aria-label="Installed company work">
          <button onClick={() => onSelectWork?.(first.request.command_id)}>
            Select release job
          </button>
          <button onClick={() => onSelectWork?.(second.request.command_id)}>
            Select supplier job
          </button>
          <p data-testid="selected-job">
            {selectedWorkId ?? "No selected job"}
          </p>
          <button
            disabled={!selected}
            onClick={() =>
              setPreview(`Preview for ${selected!.request.command_id}`)
            }
          >
            Preview selected result
          </button>
          {preview && <p>{preview}</p>}
          <button onClick={() => onAsk?.(selected)}>
            Ask about selected job
          </button>
        </section>
      );
    },
  };
});

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=work");
  sessionStorage.clear();
  mounted.mockClear();
  useUI.setState({
    section: "work",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    headers: { "Content-Type": "application/json" },
  });
function setup() {
  const preview = createPreviewApi();
  preview.delay(0);
  let turns = 0;
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    if (path === "/api/ask" && init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      return json({
        conversation_id: `work-conversation-${++turns}`,
        status: "completed",
        mode: "quick_answer",
        query: body.message_text,
        goal_id: body.goal_id ?? null,
        answer: `Answer to ${body.message_text}`,
        answer_origin: "synthesis",
        semantic_calls: 0,
        segments: [
          {
            text: `Answer to ${body.message_text}`,
            factual: false,
            citations: [],
          },
        ],
      });
    }
    const response = await preview.fetch(input, init);
    if (path !== "/api/session") return response;
    const session = await response.json();
    return json({
      ...session,
      operations: { ...session.operations, work: true },
    });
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
function askBodies(fetch: ReturnType<typeof setup>["fetch"]) {
  return fetch.mock.calls
    .filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    )
    .map(([, init]) => JSON.parse(String(init?.body)));
}
async function selectRelease() {
  const work = await screen.findByRole("region", {
    name: "Installed company work",
  });
  fireEvent.click(
    within(work).getByRole("button", { name: "Select release job" }),
  );
  return work;
}
async function submit(surface: HTMLElement, text: string) {
  fireEvent.change(
    within(surface).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: text } },
  );
  fireEvent.click(
    within(surface).getByRole("button", { name: "Send to Fyralis" }),
  );
  const answer = await screen.findByRole("main", {
    name: surface.classList.contains("ask-conversation")
      ? "Ask Fyralis conversation"
      : "Ask result",
  });
  await within(answer).findByText(`Answer to ${text}`);
  return answer;
}

it("mounts Work on first visit and preserves its selected job and file preview through Home", async () => {
  window.history.replaceState({}, "", "/");
  useUI.setState({ section: "home" });
  const { user } = setup();
  await screen.findAllByRole("button", { name: /Ask about your company/ });
  expect(
    screen.queryByRole("region", { name: "Installed company work" }),
  ).not.toBeInTheDocument();
  expect(mounted).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Work" }));
  const work = await selectRelease();
  await user.click(
    within(work).getByRole("button", { name: "Preview selected result" }),
  );
  expect(
    within(work).getByText(`Preview for ${first.request.command_id}`),
  ).toBeVisible();
  expect(new URLSearchParams(window.location.search).get("work")).toBe(
    first.request.command_id,
  );
  await user.click(screen.getByRole("button", { name: "Today" }));
  expect(work).toBeInTheDocument();
  expect(work).not.toBeVisible();
  await user.click(screen.getByRole("button", { name: "Work" }));
  expect(work).toBeVisible();
  expect(within(work).getByTestId("selected-job")).toHaveTextContent(
    first.request.command_id,
  );
  expect(
    within(work).getByText(`Preview for ${first.request.command_id}`),
  ).toBeVisible();
  expect(mounted).toHaveBeenCalledTimes(1);
});

it("restores opaque work identity from browser history without remounting the existing Work surface", async () => {
  const { user } = setup();
  const work = await selectRelease();
  const firstUrl = window.location.href;
  await user.click(
    within(work).getByRole("button", { name: "Select supplier job" }),
  );
  expect(new URLSearchParams(window.location.search).get("work")).toBe(
    second.request.command_id,
  );
  act(() => {
    window.history.replaceState({}, "", firstUrl);
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  await waitFor(() =>
    expect(useUI.getState().selectedWorkId).toBe(first.request.command_id),
  );
  expect(within(work).getByTestId("selected-job")).toHaveTextContent(
    first.request.command_id,
  );
  expect(mounted).toHaveBeenCalledTimes(1);
});

it("sends selected Work as typed context with clean messages and retains it through follow-up and return", async () => {
  const { fetch, user } = setup();
  const work = await selectRelease();
  await user.click(
    within(work).getByRole("button", { name: "Ask about selected job" }),
  );
  let dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(within(dialog).getByText("Selected work")).toBeVisible();
  expect(within(dialog).getByText("Asking about: this work")).toBeVisible();
  let answer = await submit(dialog, "What does this release job still need?");
  expect(
    screen.getByRole("button", { name: /^Back from Ask result:/ }),
  ).toHaveTextContent("Work");
  answer = await submit(answer, "Which file revision is missing?");
  const bodies = askBodies(fetch);
  expect(bodies).toHaveLength(2);
  for (const body of bodies)
    expect(body.work_id).toBe(first.request.command_id);
  expect(bodies[0].message_text).toBe("What does this release job still need?");
  expect(bodies[1].message_text).toBe("Which file revision is missing?");
  expect(bodies[0].message_context).toContain(first.request.command_id);
  expect(bodies[1].message_context).toContain(
    "What does this release job still need?",
  );
  expect(bodies[1].message_context).toContain(first.request.command_id);
  await user.click(
    screen.getByRole("button", { name: /^Back from Ask result:/ }),
  );
  expect(work).toBeVisible();
  expect(within(work).getByTestId("selected-job")).toHaveTextContent(
    first.request.command_id,
  );
  expect(answer).not.toBeVisible();
});

it("clears work context for fresh company and unrelated Goal questions", async () => {
  const { fetch, user } = setup();
  const work = await selectRelease();
  await user.click(
    within(work).getByRole("button", { name: "Ask about selected job" }),
  );
  await submit(
    screen.getByRole("region", { name: "Ask Fyralis" }),
    "What is waiting in this job?",
  );
  await user.click(screen.getByRole("button", { name: "Today" }));
  await user.click(
    (
      await screen.findAllByRole("button", { name: /Ask about your company/ })
    )[0],
  );
  const company = getAskSurface();
  expect(within(company).queryByText("Selected work")).not.toBeInTheDocument();
  await submit(company, "How is the company doing?");
  await user.click(screen.getByRole("button", { name: "Company" }));
  act(() => useUI.getState().selectGoal("atlas"));
  await user.click(
    (await screen.findAllByRole("button", { name: /Ask Fyralis about/ }))[0],
  );
  const goal = getAskSurface();
  expect(within(goal).queryByText("Selected work")).not.toBeInTheDocument();
  await submit(goal, "What blocks the Atlas launch?");
  const bodies = askBodies(fetch);
  expect(bodies[0].work_id).toBe(first.request.command_id);
  expect(bodies[1]).not.toHaveProperty("work_id");
  expect(bodies[1].message_context ?? "").not.toContain(
    first.request.command_id,
  );
  expect(bodies[2]).not.toHaveProperty("work_id");
  expect(bodies[2].goal_id).toBe("atlas");
  expect(bodies[2].message_context ?? "").not.toContain(
    first.request.command_id,
  );
});

it("resumes a private work-scoped draft against its original work after the visible job changes", async () => {
  const { fetch, user } = setup();
  const work = await selectRelease();
  await user.click(
    within(work).getByRole("button", { name: "Ask about selected job" }),
  );
  const draft = "Keep this question about the original release job.";
  let dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(
    within(dialog).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: draft } },
  );
  await user.click(
    within(dialog).getByRole("button", { name: "Close Ask Fyralis" }),
  );
  await user.click(
    within(work).getByRole("button", { name: "Select supplier job" }),
  );
  await user.click(screen.getByRole("button", { name: "Today" }));
  await user.click(
    screen.getAllByRole("button", { name: "Unsent writing" })[0],
  );
  const recovery = screen.getByRole("dialog", { name: "Unsent writing" });
  expect(
    within(recovery).getByRole("heading", { name: "Ask · selected work" }),
  ).toBeVisible();
  await user.click(
    within(recovery).getByRole("button", { name: "Resume conversation" }),
  );
  dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(
    within(dialog).getByRole("textbox", { name: "Ask Fyralis" }),
  ).toHaveValue(draft);
  expect(within(dialog).getByText("Selected work")).toBeVisible();
  await submit(dialog, draft);
  const body = askBodies(fetch)[0];
  expect(body.message_text).toBe(draft);
  expect(body.work_id).toBe(first.request.command_id);
  expect(body.work_id).not.toBe(second.request.command_id);
  expect(useUI.getState().selectedWorkId).toBe(second.request.command_id);
});

it("scopes the Ask dock to the goal assignment opened from a Work link", async () => {
  const id = "goal-pursuit:pending-handoff";
  window.history.replaceState(
    {},
    "",
    `/?view=work&work=${encodeURIComponent(id)}`,
  );
  useUI.setState({ selectedWorkId: id });
  const { fetch, user } = setup();
  expect(await screen.findByTestId("selected-job")).toHaveTextContent(id);
  await user.click(
    (
      await screen.findAllByRole("button", {
        name: /Ask Fyralis Ask about/,
      })
    )[0],
  );
  const dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  await submit(dialog, "Where are you blocked and how can I help?");
  expect(askBodies(fetch)).toEqual([
    expect.objectContaining({
      work_id: id,
      message_text: "Where are you blocked and how can I help?",
    }),
  ]);
});

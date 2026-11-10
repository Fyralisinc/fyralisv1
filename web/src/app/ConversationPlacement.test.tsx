import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  sessionStorage.clear();
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    selectedWorkId: undefined,
    inspectorOpen: true,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());

function setup(
  override?: (
    input: RequestInfo | URL,
    init?: RequestInit,
  ) => Response | undefined,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(
    (input: RequestInfo | URL, init?: RequestInit) =>
      override?.(input, init) ?? preview.fetch(input, init),
  );
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), fetch };
}

it("keeps the visible goal editor in control of Cmd+K and resumes its private writing", async () => {
  const { user, fetch } = setup();
  await screen.findByRole("region", { name: "Where things stand" });
  await user.click(screen.getByText("Goal options", { exact: true }));
  await user.click(screen.getByRole("button", { name: "Edit goal statement" }));
  const editor = screen.getByRole("dialog", { name: "Edit goal" });
  const writing = within(editor).getByRole("textbox");
  expect(writing).toHaveFocus();
  fireEvent.change(writing, {
    target: { value: "Preserve this unsent review of the release goal." },
  });
  fireEvent.keyDown(writing, { key: "k", metaKey: true });
  expect(
    screen.queryByRole("region", { name: "Ask Fyralis" }),
  ).not.toBeInTheDocument();
  expect(writing).toHaveFocus();
  await user.keyboard(" More context.");
  expect(writing).toHaveValue(
    "Preserve this unsent review of the release goal. More context.",
  );
  fireEvent.keyDown(writing, { key: "Escape" });
  await user.click(
    screen.getAllByRole("button", { name: "Unsent writing" })[0],
  );
  await user.click(screen.getByRole("button", { name: "Resume goal draft" }));
  expect(screen.getByRole("dialog", { name: "Edit goal" })).toBeVisible();
  expect(
    screen.getByRole("textbox", {
      name: "What should be true when this goal is achieved?",
    }),
  ).toHaveValue(
    "Preserve this unsent review of the release goal. More context.",
  );
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(0);
});

it("reveals and focuses the exact earlier method writing on every explicit resume", async () => {
  const scroll = vi.fn();
  HTMLElement.prototype.scrollIntoView = scroll;
  let askCount = 0;
  const workflow = (id: string) => ({
    format_version: 1,
    authoring_id: id,
    revision: 1,
    phase: "needs_input",
    instruction:
      id === "supplier" ? "Prepare supplier exceptions" : "Prepare onboarding",
    question:
      id === "supplier"
        ? "What is the supplier cutoff?"
        : "Who owns onboarding?",
    feedback: [],
    values: {},
    can_author: true,
    can_promote: true,
    sources: [],
  });
  const json = (value: unknown) =>
    new Response(JSON.stringify(value), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  const { user, fetch } = setup((input, init) => {
    const path = String(input);
    if (path.startsWith("/api/workflows/authoring/"))
      return json({ workflow: workflow(path.split("/").at(-1)!) });
    if (path === "/api/ask" && init?.method === "POST") {
      const id = ++askCount === 1 ? "supplier" : "onboarding";
      return json({
        conversation_id: `ask-${id}`,
        query: JSON.parse(String(init.body)).message_text,
        status: "completed",
        answer: "",
        message_receipt: { workflow: workflow(id) },
      });
    }
  });
  fireEvent.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  const composer = screen.getByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(within(composer).getByRole("textbox"), {
    target: { value: "Prepare supplier exceptions" },
  });
  fireEvent.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );
  fireEvent.change(
    await screen.findByRole("textbox", { name: "Your answer" }),
    {
      target: { value: "Use the finance cutoff at 5pm." },
    },
  );
  const result = screen.getByRole("main", { name: "Ask result" });
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    {
      target: { value: "Prepare onboarding" },
    },
  );
  fireEvent.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await screen.findByText("Who owns onboarding?");
  const resume = async () => {
    fireEvent.click(
      screen.getByText("Unsent writing", { selector: ".drafts-entry" }),
    );
    fireEvent.click(
      within(screen.getByRole("dialog", { name: "Unsent writing" })).getByText(
        "Resume method correction",
        { selector: "button" },
      ),
    );
    const recovered = screen.getByDisplayValue(
      "Use the finance cutoff at 5pm.",
    );
    await waitFor(() => {
      expect(recovered).toHaveFocus();
      expect(recovered).toBeVisible();
      expect(recovered.closest("details")).toHaveAttribute("open");
    });
    expect(scroll.mock.contexts.at(-1)).toBe(recovered);
    return recovered;
  };
  const recovered = await resume();
  const history = within(result)
    .getByText(/Earlier messages/)
    .closest("details")!;
  await user.click(within(result).getByText(/Earlier messages/));
  expect(history.open).toBe(false);
  expect(recovered).not.toBeVisible();
  await resume();
  expect(history.open).toBe(true);
  const other = within(result)
    .getAllByRole("textbox", {
      name: "Your answer",
    })
    .find((input) => input !== recovered)!;
  other.focus();
  await resume();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(2);
  expect(
    fetch.mock.calls.some(
      ([url, init]) =>
        String(url).includes("/commands") && init?.method === "POST",
    ),
  ).toBe(false);
});

it("returns to Home from an answer even when Home is already the underlying section", async () => {
  window.history.replaceState({}, "", "/");
  useUI.setState({
    section: "home",
    selectedGoalId: undefined,
    inspectorOpen: false,
  });
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  const composer = screen.getByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(within(composer).getByRole("textbox"), {
    target: { value: "What needs my attention?" },
  });
  await user.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );
  const answer = await screen.findByRole("main", { name: "Ask result" });
  await user.click(screen.getByRole("button", { name: "Home" }));
  expect(answer).not.toBeVisible();
  expect(
    screen.getByRole("main", { name: "Your relevant goals" }),
  ).toBeVisible();
  const resume = screen.getByRole("button", { name: /Return to answer/ });
  await user.click(resume);
  expect(answer).toBeVisible();
});

it("marks Updates as the foreground destination and returns explicitly to the main view", async () => {
  const { user } = setup();
  await screen.findByRole("region", { name: "Where things stand" });
  await user.click(
    screen.getAllByRole("button", { name: "Company updates" })[0],
  );
  expect(screen.getByRole("main", { name: "Company updates" })).toBeVisible();
  expect(
    screen.getAllByRole("button", { name: "Company updates" })[0],
  ).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("button", { name: "Company goals" })).not.toHaveClass(
    "active",
  );
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  expect(
    screen.queryByRole("main", { name: "Company updates" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("main", { name: "Your company goals" }),
  ).toBeVisible();
});

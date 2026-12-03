import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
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
it("keeps Home visible while typing and opens the same composer on Send before a response arrives", async () => {
  const { user, fetch, preview } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  const entry = await screen.findByRole("region", { name: "Ask Fyralis" });
  expect(
    screen.queryByRole("main", { name: "Ask Fyralis conversation" }),
  ).toBeNull();
  expect(
    screen.getByRole("main", { name: "Your relevant goals" }),
  ).toBeVisible();
  const input = await within(entry).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  fireEvent.change(input, {
    target: { value: "What should I focus on first?" },
  });
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url).endsWith("/ask") && init?.method === "POST",
    ),
  ).toHaveLength(0);
  let release!: (value: Response) => void;
  fetch.mockImplementation((url, init) =>
    String(url).endsWith("/ask") && init?.method === "POST"
      ? new Promise<Response>((resolve) => {
          release = resolve;
        })
      : preview.fetch(url, init),
  );
  await user.click(
    within(entry).getByRole("button", { name: "Send to Fyralis" }),
  );
  const chat = await screen.findByRole("main", {
    name: "Ask Fyralis conversation",
  });
  expect(
    within(chat).getByText("What should I focus on first?", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  expect(within(chat).getByRole("textbox", { name: "Ask Fyralis" })).toBe(
    input,
  );
  expect(
    screen.queryByRole("main", { name: "Your relevant goals" }),
  ).toBeNull();
  await waitFor(() => expect(release).toBeTypeOf("function"));
  release(
    new Response(JSON.stringify({ error: "unavailable" }), {
      status: 503,
      headers: { "Content-Type": "application/json" },
    }),
  );
  expect(await within(chat).findByRole("alert")).toHaveTextContent(
    /saved|preserved/,
  );
  expect(input).toHaveValue("What should I focus on first?");
});
it("closes without navigation and restores exact private writing and keyboard focus", async () => {
  const { user } = setup();
  const trigger = await screen.findByRole("button", {
    name: /Ask about your company/,
  });
  await user.click(trigger);
  const input = await screen.findByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(input, { target: { value: "Keep this thought — 東京" } });
  fireEvent.keyDown(input, { key: "Escape" });
  expect(
    screen.getByRole("main", { name: "Your relevant goals" }),
  ).toBeVisible();
  expect(trigger).toHaveFocus();
  expect(new URL(location.href).searchParams.has("thread")).toBe(false);
  await user.click(trigger);
  expect(
    await screen.findByRole("textbox", { name: "Ask Fyralis" }),
  ).toHaveValue("Keep this thought — 東京");
});

it("keeps the Goal landscape in view and retains exact Goal scope on submission", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  await screen.findByRole("region", { name: "Where things stand" });
  const trigger = screen.getByRole("button", {
    name: "Ask Fyralis about Keep Acme’s renewal on track",
  });
  await user.click(trigger);
  const entry = await screen.findByRole("region", { name: "Ask Fyralis" });
  expect(
    screen.getByRole("region", { name: "Where things stand" }),
  ).toBeVisible();
  expect(
    within(entry).getByText("About Keep Acme’s renewal on track"),
  ).toBeVisible();
  const input = await within(entry).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  fireEvent.change(input, {
    target: { value: "What should I clarify about this renewal?" },
  });
  fireEvent.keyDown(input, { key: "Escape" });
  expect(trigger).toHaveFocus();
  await user.click(trigger);
  const resumed = await screen.findByRole("region", { name: "Ask Fyralis" });
  expect(await within(resumed).findByRole("textbox")).toHaveValue(
    "What should I clarify about this renewal?",
  );
  await user.click(
    within(resumed).getByRole("button", { name: "Send to Fyralis" }),
  );
  await screen.findByRole("main", { name: "Ask Fyralis conversation" });
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(
        ([u, i]) => String(u).endsWith("/ask") && i?.method === "POST",
      ),
    ).toBe(true),
  );
  const call = fetch.mock.calls.find(
    ([u, i]) => String(u).endsWith("/ask") && i?.method === "POST",
  )!;
  expect(JSON.parse(String(call[1]?.body))).toMatchObject({
    goal_id: "acme",
    goal_version_id: "acme-v1",
    message_text: "What should I clarify about this renewal?",
  });
});
it("keeps invalid writing on the current page and opens saved history directly", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  const entry = await screen.findByRole("region", { name: "Ask Fyralis" });
  const input = await within(entry).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  fireEvent.change(input, { target: { value: "x".repeat(4100) } });
  fireEvent.keyDown(input, { key: "Enter" });
  expect(
    screen.getByRole("main", { name: "Your relevant goals" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("main", { name: "Ask Fyralis conversation" }),
  ).toBeNull();
  expect(input).toHaveValue("x".repeat(4100));
  expect(
    fetch.mock.calls.some(
      ([u, i]) => String(u).endsWith("/ask") && i?.method === "POST",
    ),
  ).toBe(false);
  fireEvent.keyDown(input, { key: "Escape" });
  await user.click(
    screen.getByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Conversations" }),
  );
  const chat = await screen.findByRole("main", {
    name: "Ask Fyralis conversation",
  });
  expect(
    within(chat).getByRole("heading", { name: "Conversations" }),
  ).toBeVisible();
});

it("keeps Company updates while composing, then shows only the conversation and restores updates on return", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: "Company updates" }),
  );
  const updates = await screen.findByRole("main", { name: "Company updates" });
  const search = within(updates).getByRole("textbox", {
    name: "Find company updates",
  });
  fireEvent.change(search, { target: { value: "Atlas" } });
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  const entry = await screen.findByRole("region", { name: "Ask Fyralis" });
  const input = await within(entry).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  fireEvent.change(input, { target: { value: "What changed around Atlas?" } });
  expect(updates).toBeVisible();
  const dock = document.querySelector("footer.ask-dock")!;
  expect(
    updates.compareDocumentPosition(dock) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  await user.click(
    within(entry).getByRole("button", { name: "Send to Fyralis" }),
  );
  const chat = await screen.findByRole("main", {
    name: "Ask Fyralis conversation",
  });
  expect(updates).not.toBeVisible();
  await waitFor(() =>
    expect(
      within(chat).queryByText("Reading the relevant context…"),
    ).toBeNull(),
  );
  const followup = within(chat).getByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(followup, { target: { value: "Keep my follow-up — 東京" } });
  await user.click(within(chat).getByRole("button", { name: /Your company/ }));
  expect(await screen.findByRole("main", { name: "Company updates" })).toBe(
    updates,
  );
  expect(search).toHaveValue("Atlas");
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  expect(
    await screen.findByRole("textbox", { name: "Ask Fyralis" }),
  ).toHaveValue("Keep my follow-up — 東京");
});

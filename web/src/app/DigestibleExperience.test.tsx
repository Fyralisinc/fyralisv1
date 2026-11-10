import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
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
import { sourceReading, SourceReading } from "./SourceReading";

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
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
  return { user: userEvent.setup(), fetch, client, preview };
}
it("keeps cited answers and follow-up in one view across two turns", async () => {
  const { user, fetch, preview } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  const dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(within(dialog).getByRole("textbox"), {
    target: { value: "What prevents launch?" },
  });
  expect(
    within(dialog).queryByRole("button", { name: "Pin this goal" }),
  ).not.toBeInTheDocument();
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  const result = await screen.findByRole("main", { name: "Ask result" });
  expect(result.tagName).toBe("MAIN");
  expect(
    within(result).getByRole("heading", {
      name: "What prevents launch?",
      level: 1,
    }),
  ).toBeVisible();
  expect(screen.getAllByRole("textbox", { name: "Ask Fyralis" })).toHaveLength(
    1,
  );
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "What should happen next?" } },
  );
  const sourceInventory = result.querySelector(
    ".answer-source-inventory summary",
  )!;
  const priorSources = sourceInventory.textContent;
  expect(sourceInventory).toHaveTextContent(/Sources & context · [1-9]/);
  preview.delay(150);
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  ).toBeDisabled();
  expect(
    result.querySelector(".answer-source-inventory summary")?.textContent,
  ).toBe(priorSources);
  await within(result).findByRole("heading", {
    name: "What should happen next?",
  });
  await user.click(within(result).getByText(/Earlier messages/));
  expect(
    within(result).getByText("What prevents launch?", { selector: "summary" }),
  ).toBeVisible();
  const earlier = within(result).getByText("What prevents launch?", {
    selector: "summary",
  });
  await user.click(earlier);
  expect(
    within(earlier.closest("details")!).getByRole("button", {
      name: /team update/,
    }),
  ).toBeVisible();
  expect(
    within(result).getAllByRole("button", { name: /team update/ }).length,
  ).toBeGreaterThan(0);
  const sent = fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );
  const second = JSON.parse(String(sent.at(-1)?.[1]?.body));
  expect(second.message_text).toBe("What should happen next?");
  expect(second.message_context).toContain("What prevents launch?");
});
it("keeps the inline conversation and next thought visible when a reply finishes", async () => {
  const { user, fetch, preview } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "What prevents launch?" },
  });
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const result = await screen.findByRole("main", { name: "Ask result" });
  await within(result).findByRole("heading", { name: "What prevents launch?" });
  const input = within(result).getByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(input, { target: { value: "What should happen next?" } });
  preview.delay(250);
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await user.click(input);
  fireEvent.change(input, {
    target: { value: "Keep this next thought while I read." },
  });
  expect(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  ).toBeDisabled();
  await within(result).findByText("What should happen next?", {
    selector: "h1",
  });
  expect(result).toBeVisible();
  expect(input).toBeVisible();
  expect(input).toHaveValue("Keep this next thought while I read.");
  expect(input).toHaveFocus();
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(2);
});

it("resumes the original Ask draft directly", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Keep this unfinished thought" },
  });
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  await user.click(screen.getByRole("button", { name: "Unsent writing" }));
  const recovery = screen.getByRole("dialog", { name: "Unsent writing" });
  expect(
    within(recovery).getByRole("heading", { name: /Launch Atlas/ }),
  ).toBeVisible();
  await user.click(
    within(recovery).getByRole("button", { name: "Resume conversation" }),
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep this unfinished thought",
  );
});
it("resumes Goal writing in the single dock without a new Ask dialog", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "My inline follow-up" },
  });
  await user.click(screen.getByRole("button", { name: "Unsent writing" }));
  await user.click(
    within(screen.getByRole("dialog", { name: "Unsent writing" })).getByRole(
      "button",
      { name: "Resume conversation" },
    ),
  );
  expect(screen.getAllByRole("textbox", { name: "Ask Fyralis" })).toHaveLength(
    1,
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "My inline follow-up",
  );
  await waitFor(() =>
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveFocus(),
  );
  await user.clear(screen.getByRole("textbox", { name: "Ask Fyralis" }));
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  expect(
    screen.getByRole("button", { name: /Ask Fyralis about/ }),
  ).toHaveFocus();
});
it("opens Updates as a reading destination with source return and normal navigation", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: "Company updates" }),
  );
  const feed = await screen.findByRole("main", { name: "Company updates" });
  await waitFor(() =>
    expect(within(feed).getAllByRole("article").length).toBeGreaterThan(0),
  );
  await user.click(
    within(feed).getAllByRole("button", { name: /Read source/ })[0],
  );
  await screen.findByRole("dialog", { name: "Original source" });
  await user.click(screen.getByRole("button", { name: "Close source" }));
  expect(feed).toBeVisible();
  expect(window.location.search).toContain("panel=updates");
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  expect(
    screen.queryByRole("main", { name: "Company updates" }),
  ).not.toBeInTheDocument();
  expect(window.location.search).not.toContain("panel=updates");
});
it("starts with finding goals and recorded grouping while keeping specialist filters behind disclosure", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: "Company goals" }),
  );
  const catalog = await screen.findByRole("main", {
    name: "Your company goals",
  });
  expect(
    within(catalog).getByRole("textbox", { name: "Search Goals" }),
  ).toBeVisible();
  expect(
    within(catalog).queryByRole("button", { name: "Zoom in Goals" }),
  ).not.toBeInTheDocument();
  expect(
    within(catalog).getByRole("button", { name: "All goals" }),
  ).toBeVisible();
  expect(within(catalog).getByRole("button", { name: "Pinned" })).toBeVisible();
  expect(
    await within(catalog).findByRole("button", { name: "Grouped" }),
  ).toBeVisible();
  await user.click(within(catalog).getByText("More filters", { exact: true }));
  expect(
    within(catalog).getAllByRole("button", { name: "Grouped" }),
  ).toHaveLength(1);
  for (const name of ["Blocked", "Needs verification"])
    expect(within(catalog).getByRole("button", { name })).toBeVisible();
  expect(
    within(catalog).getByRole("button", { name: "Needs your decision" }),
  ).toBeVisible();
});
it("formats source headings and code without executing source markup", () => {
  const source = {
    content:
      "Jira issue: STR-1\nJira status: Draft\n\nActual ticket title\n\nh3. Primary ask\n\nReturn {{-32601}}. <script>bad()</script>",
    kind: "ticket",
    evidence_id: "e",
    source_locator: "jira:test",
    source_item_key: "1",
    source_created_at: null,
    recorded_at: "2026-10-23",
  };
  const reading = sourceReading(source);
  expect(reading.ticket).toBe("STR-1");
  expect(reading.title).toBe("Actual ticket title");
  render(<SourceReading text={reading.body} />);
  expect(screen.getByRole("heading", { name: "Primary ask" })).toBeVisible();
  expect(screen.getByText("-32601").tagName).toBe("CODE");
  expect(screen.getByText(/<script>bad/)).toBeVisible();
  expect(source.content).toContain("Jira status: Draft");
});

it("starts a company-scoped Ask from Updates even with a Goal open underneath", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", { name: "Company updates" }),
  );
  await screen.findByRole("main", { name: "Company updates" });
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  const dialog = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(within(dialog).getByText(/Asking about: your company/)).toBeVisible();
  fireEvent.change(within(dialog).getByRole("textbox"), {
    target: { value: "What needs attention?" },
  });
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(await screen.findByRole("main", { name: "Ask result" })).toBeVisible();
  const sent = fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );
  expect(JSON.parse(String(sent.at(-1)?.[1]?.body)).goal_id).toBeUndefined();
});
